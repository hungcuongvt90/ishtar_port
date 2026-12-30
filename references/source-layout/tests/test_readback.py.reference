import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import readback
import update


class ReadbackTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.archive = Path(folder.name)/'test.zip'
        self.images = {p: {'size': 16, 'sha256': f'{i:064x}'}
                       for i, p in enumerate(update.TARGETS)}
        self.state = 'ishtar\n_a\nrunning'
        self.capacity = {p: 32 for p in update.TARGETS}
        self.capacity['super'] = 16
        self.hashes = {p: info['sha256'] for p, info in self.images.items()}
        self.commands = []
        self.write_zip()
        for cm in (patch.object(readback, 'SUPER_SIZE', 16),
                   patch('readback.subprocess.check_output', side_effect=self.adb),
                   contextlib.redirect_stdout(io.StringIO())):
            cm.__enter__()
            self.addCleanup(cm.__exit__, None, None, None)

    def write_zip(self):
        with ZipFile(self.archive, 'w') as z:
            for part in update.TARGETS:
                z.writestr('images/'+part.removesuffix('_a')+'.img', bytes(16))
            z.writestr('manifest.json', json.dumps({'device':'ishtar', 'images':self.images}))
        self.archive.with_suffix('.zip.sha256').write_text(update.digest(self.archive)+'  test.zip')

    def adb(self, cmd, **kwargs):
        self.assertEqual(cmd[:4], ['adb', '-s', 'target', 'shell'])
        self.assertEqual(len(cmd), 5)
        self.commands.append(cmd[-1])
        if cmd[-1] == 'getprop ro.product.device; getprop ro.boot.slot_suffix; getprop init.svc.recovery':
            return self.state
        for p in update.TARGETS:
            block = '/dev/block/by-name/'+p
            if cmd[-1] == 'blockdev --getsize64 '+block:
                return str(self.capacity[p])
            if cmd[-1] == f'set -o pipefail || exit 1; head -c 16 {block} | sha256sum':
                return self.hashes[p]+'  -'
        self.fail(cmd)

    def test_only_reads_image_lengths(self):
        readback.readback('target', self.archive)
        self.assertEqual(len(self.commands), 15)
        for p in update.TARGETS:
            self.assertEqual(sum(c.endswith('/'+p+' | sha256sum') for c in self.commands), 1)

    def test_local_build_checks_every_image_before_adb(self):
        folder = self.archive.parent/'local'
        (folder/'images').mkdir(parents=True)
        for index, part in enumerate(update.TARGETS):
            path = folder/'images'/(part.removesuffix('_a')+'.img')
            path.write_bytes(bytes([index])*16)
            self.hashes[part] = self.images[part]['sha256'] = update.digest(path)
        spec = folder/'manifest.json'
        spec.write_text(json.dumps({'device':'ishtar', 'images':self.images}))
        readback.readback('target', folder)
        self.assertEqual(len(self.commands), 15)
        self.commands.clear()
        for bad in (bytes(16), bytes(17)):
            path.write_bytes(bad)
            with self.assertRaisesRegex(ValueError, 'Local image mismatch for vbmeta_a'):
                readback.readback('target', folder)
        self.images['boot_a']['size'] = '16; exit'
        spec.write_text(json.dumps({'device':'ishtar', 'images':self.images}))
        with self.assertRaisesRegex(ValueError, 'Invalid image entry'):
            readback.readback('target', folder)
        self.assertEqual(self.commands, [])

    def test_bad_input_before_adb(self):
        self.archive.with_suffix('.zip.sha256').write_text('bad  test.zip')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            readback.readback('target', self.archive)
        for size in [17, 16.0, '16; exit']:
            self.images['boot_a']['size'] = size
            self.write_zip()
            with self.assertRaises(ValueError):
                readback.readback('target', self.archive)
        self.assertEqual(self.commands, [])

    def test_device_and_slot(self):
        for state in ['other\n_a\nrunning', 'ishtar\n_b\nrunning', 'ishtar\n_a\nstopped']:
            self.state = state
            with self.assertRaisesRegex(RuntimeError, 'recovery'):
                readback.readback('target', self.archive)
        self.assertTrue(all(c.startswith('getprop') for c in self.commands))

    def test_mismatch_and_adb_failure(self):
        self.capacity['super'] = 17
        with self.assertRaisesRegex(RuntimeError, 'capacity for super'):
            readback.readback('target', self.archive)
        self.hashes['boot_a'] = 'c'*64
        with self.assertRaisesRegex(RuntimeError, 'Readback failed for boot_a'):
            readback.readback('target', self.archive)
        with patch('readback.subprocess.check_output', side_effect=subprocess.CalledProcessError(1, 'adb')):
            with self.assertRaises(subprocess.CalledProcessError):
                readback.readback('target', self.archive)
