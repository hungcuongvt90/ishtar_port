from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import hashlib
import zipfile

import recovery_framework as v
import test_recovery_verified


class DisplayPackage(TestCase):
    def test_patch_stored_zip64_and_crc(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root/'system.img'
            archive = root/'package.zip'
            src = b'a'*(1024*1024 + 150)
            payload = b'Z' + src[1:-1] + b'Z'
            with zipfile.ZipFile(archive, 'x') as z:
                z.writestr('helper', b'unchanged')
                with z.open('system','w',force_zip64=True) as part:
                    part.write(src)
                z.writestr('manifest', b'preserved')
            size = archive.stat().st_size
            image.write_bytes(payload)
            v.patch_image(archive,'system',image,hashlib.sha256(payload).hexdigest())
            self.assertEqual(size, archive.stat().st_size)
            with zipfile.ZipFile(archive) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(z.read('system'),payload)
                self.assertEqual(z.read('helper'),b'unchanged')
                self.assertEqual(z.read('manifest'),b'preserved')
            image.write_bytes(payload[:-1])
            with self.assertRaises(ValueError):
                v.patch_image(archive,'system',image,hashlib.sha256(payload).hexdigest())

    def test_reject_foreign_source(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root/'unverified.zip'
            src.write_bytes(b'broken')
            with self.assertRaisesRegex(ValueError, 'verified Global V14'):
                v.build(src, root, root/'output.zip')
            self.assertFalse((root/'output.zip').exists())


class RecoveryFrameworkTests(test_recovery_verified.RecoveryVerifiedTests):
    def simulate(self, *args, **kwargs):
        # The simulator places its mock files in a host temporary directory.
        with patch('recovery_verified.render', side_effect=lambda *a: v.installer(*a).replace(b'/tmp/ishtar-v15.', b'/tmp/ishtar-v14.')):
            return super().simulate(*args, **kwargs)
