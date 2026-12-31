"""Preserve complete removed app trees and install only tested framework bytes."""
from pathlib import PurePosixPath, Path
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
import stat
import hashlib
import json
from images import Node
import release as package
import bootanimation as boot
from test_bootanimation import fixture


class ReleasePackageTests(TestCase):
    def test_installer_binds_the_entire_final_manifest_including_padding(self):
        old = b'title=SKYWARD_OLD test\nsystem_a=1,2,' + b'1' * 64 + b'\n'
        old = old.ljust(4096, b' ')
        new = old.replace(b'OLD', b'NEW').replace(b'1' * 64, b'2' * 64)
        pin = hashlib.sha256(old).hexdigest().encode()
        line = b'check manifest ' + pin + b'\n'
        script = (b'#!/sbin/sh\nwork=/tmp/ishtar-old.XXXXXX\ncheck helper ' + b'a' * 64
                  + b'\ncheck bootctl ' + b'b' * 64 + b'\n' + line + b'echo OLD verified\n')
        def render(data, before=old):
            return package.release_installer(data.ljust(package.rp.RESERVE, b' '), before, new, b'OLD', b'NEW')
        result = render(script)
        self.assertEqual(len(result), package.rp.RESERVE)
        self.assertIn(b'check manifest ' + hashlib.sha256(new).hexdigest().encode() + b'\n', result)
        self.assertNotIn(pin, result)
        self.assertIn(b'check helper ' + b'a' * 64, result)
        self.assertIn(b'check bootctl ' + b'b' * 64, result)
        with self.assertRaisesRegex(ValueError, 'Base installer manifest'):
            render(script, old[:-1] + b'\n')
        for invalid in (script + line, script.replace(line, b''), script.replace(pin, b'f' * 63)):
            with self.subTest(length=len(invalid)), self.assertRaises(ValueError):
                render(invalid)

    def fixture(self):
        tree = {}
        attrs = {'security.selinux': b'u:object_r:system_file:s0'}
        def add(path, data=None):
            for parent in reversed(PurePosixPath(path).parents):
                if str(parent) not in tree:
                    tree[str(parent)] = Node(None, len(tree) + 1, 0, stat.S_IFDIR | 0o755, 0, 0, attrs, b'')
            tree[path] = Node(None, len(tree) + 1, len(data or b''),
                (stat.S_IFDIR | 0o755) if data is None else (stat.S_IFREG | 0o644), 0, 0, attrs, data or b'')
        add('/my_stock/etc')
        original = fixture()
        add(boot.PATH, original)
        packages = {}
        for folder, (name, apk, pin) in package.PACKAGES.items():
            payload = (name + ' signed original').encode()
            add(folder + '/' + apk, payload)
            packages[folder] = (name, apk, hashlib.sha256(payload).hexdigest())
        add('/my_stock/priv-app/StdSP/oat/arm64/StdSP.vdex', b'original compiled data')
        add(package.MARKET, b'preserved original market')
        add('/system/framework/services.jar', b'old services')
        add('/system/framework/services.jar.fsv_meta', b'old fs-verity metadata')
        return tree, original, packages

    def test_entire_stdsp_compiled_tree_and_all_original_bytes_are_preserved(self):
        tree, animation, packages = self.fixture()
        with patch.object(package, 'PACKAGES', packages), patch.object(boot, 'SOURCE_SHA', boot.sha(animation)):
            result, delta, receipt = package.compose(tree, {'/system/framework/services.jar': b'new verified services'})
        self.assertEqual(result['/system/framework/services.jar'].read(), b'new verified services')
        for old, new in receipt['relocated'].items():
            self.assertNotIn(old, result)
            self.assertIs(result[new], tree[old])
        saved = package.REFERENCE + '/StdSP/oat/arm64/StdSP.vdex'
        self.assertEqual(result[saved].read(), b'original compiled data')
        self.assertIn('/my_stock/priv-app/.wh.StdSP', delta)
        self.assertIn('/system/framework/.wh.services.jar.fsv_meta', delta)
        self.assertEqual(result[boot.PATH + '.reference'].read(), animation)
        self.assertIs(result[package.MARKET], tree[package.MARKET])
        self.assertEqual(receipt['removed_without_reference'], [])
        self.assertTrue(all(result[p].metadata() == tree[p].metadata() for p in receipt['modified']))

    def test_cn_updates_only_framework_and_preserves_native_package_tree(self):
        tree, _, packages = self.fixture()
        path = '/system/framework/services.jar'
        result, delta, receipt = package.compose(tree, {path: b'CN service'}, cn=True)
        self.assertEqual(receipt['modified'], [path])
        self.assertFalse(receipt['disabled_packages'])
        self.assertEqual(result[path].read(), b'CN service')
        for original in tree.keys() - {path, path + '.fsv_meta'}:
            self.assertIs(result[original], tree[original])
        self.assertIs(result[path + '.fsv_meta.ishtar-reference'], tree[path + '.fsv_meta'])
        self.assertIn('/system/framework/.wh.services.jar.fsv_meta', delta)

    def test_unrecognized_apk_aborts_without_mutating_source_tree(self):
        tree, animation, packages = self.fixture()
        before = dict(tree)
        with patch.object(boot, 'SOURCE_SHA', boot.sha(animation)):
            with self.assertRaisesRegex(ValueError, 'Audited signed APK'):
                package.compose(tree, {})
        self.assertEqual(tree, before)

    def test_package_cannot_publish_without_bound_native_probe_receipt(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaises(FileNotFoundError):
                package.package(root/'absent-base.zip', root, root/'out.zip', {}, {})
            self.assertFalse((root/'out.zip').exists())

    def test_stock_kernel_rejects_boot_or_metadata_replacement(self):
        base = json.loads((package.SRC / 'kernel/inputs.json').read_text())
        rows = {'boot_a': (0, 0, base['global_boot_sha256']), 'vbmeta_a': (0, 0, 'root')}
        images = {'system_a': 'system', 'vbmeta_system_a': 'system root'}
        with TemporaryDirectory() as td:
            work = Path(td)
            result = package.kernel_metadata(work, rows, images, True)
            self.assertFalse(result['kernel_forwarding_and_idle_patch_included'])
            self.assertEqual(result['kernel_release'], base['release'])
            for name in ('boot_a', 'vbmeta_a', 'vendor_boot_a', 'init_boot_a'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    package.kernel_metadata(work, rows, {**images, name: 'substitution'}, True)
            with self.assertRaises(ValueError):
                package.kernel_metadata(work, rows, images, False)
            rows['boot_a'] = (0, 0, 'different kernel')
            with self.assertRaises(ValueError):
                package.kernel_metadata(work, rows, images, True)
