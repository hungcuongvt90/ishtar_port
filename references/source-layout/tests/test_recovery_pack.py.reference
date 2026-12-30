import hashlib
import tempfile
import zipfile
from pathlib import Path
import unittest

import recovery_pack


class RecoveryPackerTests(unittest.TestCase):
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
