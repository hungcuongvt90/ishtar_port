import hashlib
import tempfile
import zipfile
from pathlib import Path
import unittest

import recovery_pack
import recovery_layout
import recovery_verified


class RecoveryPackerTests(unittest.TestCase):
    def skyward_fixture(self, *, bundled_bootctl=True):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / 'skyward.zip'
        arm64 = bytes.fromhex('7f454c460201') + bytes(12) + bytes.fromhex('b700')
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr(recovery_pack.INSTALLER, b' ' * recovery_pack.RESERVE)
            z.writestr('helper', arm64 + b'helper')
            if bundled_bootctl:
                z.writestr('bootctl', arm64 + b'bootctl')
            z.writestr('manifest', b' ' * 4096)
            z.writestr('images/system_a.img', b'unchanged system image')
        with zipfile.ZipFile(path) as z:
            rows = ['title=TEST']
            for name, member in [('helper', 'helper'), ('system_a', 'images/system_a.img')]:
                data = z.read(member)
                offset = recovery_pack.data_offset(z, z.getinfo(member))
                rows.append(f'{name}={offset},{len(data)},{hashlib.sha256(data).hexdigest()}')
            manifest = ('\n'.join(rows) + '\n').encode().ljust(4096, b' ')
            if bundled_bootctl:
                script = recovery_verified.render(z, manifest, path.stat().st_size)
            else:
                offset = recovery_pack.data_offset(z, z.getinfo('manifest'))
                script = recovery_layout.render(manifest, offset, path.stat().st_size)
        recovery_layout.replace_stored(path, {'manifest': manifest, recovery_pack.INSTALLER: script})
        return path, script, manifest

    def test_accepts_earlier_skyward_without_bundled_bootctl(self):
        path, _, _ = self.skyward_fixture(bundled_bootctl=False)
        recovery_pack.audit(path, verify_hashes=True)

    def test_rejects_stale_installer_hash_even_with_valid_crcs_and_partition_hashes(self):
        path, _, manifest = self.skyward_fixture()
        recovery_pack.audit(path, verify_hashes=True)
        # Changing just the title leaves every image digest and offset intact.
        revised = manifest.replace(b'title=TEST', b'title=NEXT')
        self.assertEqual(recovery_pack.read_manifest(revised), recovery_pack.read_manifest(manifest))
        recovery_layout.replace_stored(path, {'manifest': revised})
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip())
        for hashes in (False, True):
            with self.assertRaisesRegex(ValueError, 'Installer SHA-256 mismatch for manifest'):
                recovery_pack.audit(path, verify_hashes=hashes)

    def test_rejects_bad_raw_bindings_for_each_installer_member(self):
        path, script, _ = self.skyward_fixture()
        for member in (b'helper', b'bootctl', b'manifest'):
            check = next(line for line in script.splitlines() if line.startswith(b'check ' + member + b' '))
            seek = next(line for line in script.splitlines() if line.startswith(b'raw_seek ')
                        and b'"$work/' + member + b'"' in line)
            _, offset, size, rest = seek.split(b' ', 3)
            variants = {
                'wrong pin': (check, check[:-64] + b'0' * 64),
                'bad pin': (check, check[:-1] + b'z'),
                'missing check': (check, b''),
                'duplicate check': (check, check + b'\n' + check),
                'wrong offset': (seek, b'raw_seek 1 ' + size + b' ' + rest),
                'wrong length': (seek, b'raw_seek ' + offset + b' 1 ' + rest),
                'bad seek': (seek, seek.replace(b' > ', b' >> ')),
                'missing seek': (seek, b''),
                'duplicate seek': (seek, seek + b'\n' + seek),
            }
            for case, (old, new) in variants.items():
                with self.subTest(member=member, case=case):
                    modified = script.replace(old, new).rstrip(b' ').ljust(recovery_pack.RESERVE, b' ')
                    recovery_layout.replace_stored(path, {recovery_pack.INSTALLER: modified})
                    with self.assertRaisesRegex(ValueError, '[Ii]nstaller'):
                        recovery_pack.audit(path, verify_hashes=False)

    def test_bootctl_archive_cannot_omit_all_hash_checks(self):
        path, script, _ = self.skyward_fixture()
        stripped = b'\n'.join(line for line in script.split(b'\n') if not line.startswith(b'check '))
        recovery_layout.replace_stored(path, {recovery_pack.INSTALLER: stripped.ljust(recovery_pack.RESERVE, b' ')})
        with self.assertRaisesRegex(ValueError, 'Missing installer check'):
            recovery_pack.audit(path, verify_hashes=False)

    def test_repairs_manifest_offset_from_final_zip_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'recovery.zip'
            helper = b'helper bytes'
            image = b'logical image bytes'
            names = [recovery_pack.INSTALLER, 'helper', 'images/system_a.img', 'manifest']
            contents = [
                b'#!/sbin/sh\nraw_seek 0000000000 512 > /tmp/ishtar-r8-recovery/manifest || fail\n',
                helper,
                image,
                b'',
            ]
            contents[0] = contents[0].ljust(recovery_pack.RESERVE, b' ')
            manifest_length = 512
            # ZIP local records have fixed headers, no extras and stored bytes.
            cursor = 0
            offsets = {}
            for name, data, size in zip(names, contents, (len(contents[0]), len(helper), len(image), manifest_length)):
                offsets[name] = cursor + 30 + len(name.encode())
                cursor = offsets[name] + size
            manifest = (
                'title=TEST\n'
                f"helper={offsets['helper']},{len(helper)},{hashlib.sha256(helper).hexdigest()}\n"
                f"system_a={offsets['images/system_a.img']},{len(image)},{hashlib.sha256(image).hexdigest()}\n"
            ).encode().ljust(manifest_length, b' ')
            contents[-1] = manifest
            with zipfile.ZipFile(path, 'w', allowZip64=True) as z:
                for name, data in zip(names, contents):
                    z.writestr(name, data, compress_type=zipfile.ZIP_STORED)

            recovery_pack.repair(path)
            recovery_pack.audit(path, verify_hashes=True)
            with zipfile.ZipFile(path) as z:
                installer = z.read(recovery_pack.INSTALLER)
                self.assertIn(f'raw_seek {offsets["manifest"]} 512'.encode(), installer)

    def test_rebuild_emits_a_valid_zip_with_the_helper_and_manifest_offsets(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            source = tmp / 'source.zip'
            output = tmp / 'output.zip'
            helper_path = tmp / 'helper'
            template_path = tmp / 'update-binary.in'
            helper_path.write_bytes(b'compiled helper')
            template_path.write_text(
                '#!/sbin/sh\n'
                'helper=@HELPER_OFFSET@ @HELPER_SIZE@ @HELPER_HASH@\n'
                'raw_seek @MANIFEST_OFFSET@ @MANIFEST_SIZE@ > /tmp/ishtar-r8-recovery/manifest\n'
                'title=@TITLE@\n'
            )
            image_names = [
                'system_a', 'system_ext_a', 'product_a', 'vendor_a', 'odm_a',
                'vendor_dlkm_a', 'system_dlkm_a', 'boot_a', 'init_boot_a',
                'vendor_boot_a', 'dtbo_a', 'vbmeta_system_a', 'vbmeta_a',
            ]
            with zipfile.ZipFile(source, 'w', allowZip64=True) as z:
                z.writestr(recovery_pack.INSTALLER, b'old template', compress_type=zipfile.ZIP_STORED)
                z.writestr('META-INF/com/google/android/updater-script', b'# stub\n', compress_type=zipfile.ZIP_STORED)
                z.writestr('helper', b'old helper', compress_type=zipfile.ZIP_STORED)
                z.writestr('manifest', b'old manifest', compress_type=zipfile.ZIP_STORED)
                for name in image_names:
                    z.writestr(f'images/{name}.img', (name + ' image').encode(), compress_type=zipfile.ZIP_STORED)

            recovery_pack.rebuild(source, output, helper_path, template_path)
            recovery_pack.audit(output, verify_hashes=True)
            with zipfile.ZipFile(output) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(z.read('META-INF/com/google/android/updater-script'), b'# stub\n')
                manifest_offset = recovery_pack.data_offset(z, z.getinfo('manifest'))
                script = z.read(recovery_pack.INSTALLER)
                self.assertIn(f'raw_seek {manifest_offset} 4096 > /tmp/ishtar-r8-recovery/manifest'.encode(), script)


if __name__ == '__main__':
    unittest.main()
