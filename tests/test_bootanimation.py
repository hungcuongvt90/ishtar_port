import io
import struct
import unittest
from unittest.mock import patch
import zipfile

import bootanimation as boot


def fixture(names=boot.ENTRIES, compression=zipfile.ZIP_STORED):
    # Non-seekable output exercises data descriptors, as used by the donor ZIP.
    class Sink(io.BytesIO):
        def seek(self, *args):
            raise OSError('not seekable')
    stream = Sink()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.comment = b'preserve this archive comment'
        for name in names:
            info = zipfile.ZipInfo(name, (2025, 11, 21, 7, 40, 18))
            info.compress_type = compression
            info.comment = b'preserve entry metadata'
            info.external_attr = (0o40755 if name.endswith('/') else 0o100644) << 16
            archive.writestr(info, name.encode() + b'\x00unchanged frame data')
    return stream.getvalue()


class BootAnimationTests(unittest.TestCase):
    def trim_fixture(self, data):
        with patch.object(boot, 'SOURCE_SHA', boot.sha(data)):
            return boot.trim(data)

    def test_preserves_every_retained_local_record_including_data_descriptors(self):
        source = fixture()
        result = self.trim_fixture(source)
        with zipfile.ZipFile(io.BytesIO(source)) as before, zipfile.ZipFile(io.BytesIO(result)) as after:
            self.assertEqual(len(after.infolist()), 276)
            self.assertEqual(after.namelist()[2], 'part0/FINDX_032.png')
            for index, info in enumerate(after.infolist()):
                old = before.getinfo(info.filename)
                old_index = before.namelist().index(info.filename)
                old_end = before.infolist()[old_index + 1].header_offset if old_index + 1 < len(before.infolist()) else before.start_dir
                new_end = after.infolist()[index + 1].header_offset if index + 1 < len(after.infolist()) else after.start_dir
                self.assertEqual(source[old.header_offset:old_end], result[info.header_offset:new_end])
                self.assertTrue(info.flag_bits & 8)
            self.assertEqual(after.read('desc.txt'), before.read('desc.txt'))
            self.assertEqual([n for n in after.namelist() if n in boot.LOOP], boot.LOOP)

    def test_rejects_unrecognized_donor_before_editing(self):
        with self.assertRaises(ValueError):
            boot.trim(fixture())

    def test_rejects_compressed_frames(self):
        with self.assertRaises(ValueError):
            self.trim_fixture(fixture(compression=zipfile.ZIP_DEFLATED))

    def test_rejects_missing_loop_frame(self):
        with self.assertRaises(ValueError):
            self.trim_fixture(fixture(boot.ENTRIES[:-1]))

    def test_crc_validation_detects_changed_retained_frame(self):
        source = fixture()
        result = bytearray(self.trim_fixture(source))
        with zipfile.ZipFile(io.BytesIO(result)) as archive:
            info = archive.getinfo(boot.LOOP[-1])
            nl, xl = struct.unpack_from('<HH', result, info.header_offset + 26)
            result[info.header_offset + 30 + nl + xl] ^= 1
        with self.assertRaises((ValueError, zipfile.BadZipFile)):
            boot.verify(source, bytes(result))


if __name__ == '__main__':
    unittest.main()
