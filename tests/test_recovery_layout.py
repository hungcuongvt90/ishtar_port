import hashlib
import tempfile
import unittest
from pathlib import Path
import zipfile
import recovery_pack as rp
import recovery_layout as v5


class SkywardV5Tests(unittest.TestCase):
    def test_replaces_fixed_members_without_moving_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'sample.zip'
            with zipfile.ZipFile(file,'w') as z:
                z.writestr('manifest', b'aaaa')
                with z.open('images/system_a.img','w',force_zip64=True) as f:
                    f.write(b'unchanged image')
                z.writestr('helper', b'bbbb')
            with zipfile.ZipFile(file) as z:
                offset = rp.data_offset(z,z.getinfo('images/system_a.img'))
            v5.replace_stored(file, {'helper':b'cccc','manifest':b'dddd'})
            with zipfile.ZipFile(file) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(z.read('helper'),b'cccc')
                self.assertEqual(z.read('manifest'),b'dddd')
                self.assertEqual(rp.data_offset(z,z.getinfo('images/system_a.img')),offset)
                self.assertEqual(z.read('images/system_a.img'),b'unchanged image')
            before = file.read_bytes()
            with self.assertRaises(ValueError):
                v5.replace_stored(file, {'helper':b'oversized'})
            self.assertEqual(file.read_bytes(),before)

    def test_preflight_exits_before_write(self):
        manifest = b'title=TEST\nhelper=120,256,'+b'a'*64+b'\n'
        script = v5.render(manifest, 420, 50000)
        self.assertEqual(len(script),rp.RESERVE)
        self.assertIn(hashlib.sha256(manifest).hexdigest().encode(),script)
        self.assertEqual(rp.LINE.search(script).group(1),b'420')
        self.assertLess(script.index(b'--mode preflight'),script.index(b'exit 0'))
        self.assertLess(script.index(b'exit 0'),script.index(b'--mode write'))
        self.assertLess(script.index(b'--mode write'),script.index(b'--mode verify'))
        for forbidden in (b'resize', b'bootctl', b'fastboot', b'mkfs', b'--wipe'):
            self.assertNotIn(forbidden,script)
