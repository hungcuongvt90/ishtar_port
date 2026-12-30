"""Boot packing must retain all metadata outside the replaced kernel."""
from pathlib import Path
import struct
from unittest import TestCase

from kernel_port import boot_payload
from kernel_verify import configuration


class KernelPortTests(TestCase):
    def fixture(self):
        header = bytearray(4096)
        header[:8] = b'ANDROID!'
        struct.pack_into('<I', header, 8, 100)
        struct.pack_into('<I', header, 20, 1584)
        struct.pack_into('<I', header, 40, 4)
        original = bytes(header) + b'K' * 100 + bytes(3996) + b'original inactive legacy trailer'
        kernel = bytearray(4200)
        kernel[56:60] = b'ARM\x64'
        return original, bytes(kernel)

    def test_kernel_resize_preserves_header_and_original_trailer(self):
        original, kernel = self.fixture()
        packed = boot_payload(original, kernel)
        header = bytearray(packed[:4096])
        self.assertEqual(struct.unpack_from('<I', header, 8)[0], len(kernel))
        struct.pack_into('<I', header, 8, 100)
        self.assertEqual(header, original[:4096])
        self.assertEqual(packed[4096:4096 + len(kernel)], kernel)
        self.assertEqual(packed[4096 + 8192:], original[8192:])
        self.assertFalse(any(packed[4096 + len(kernel):4096 + 8192]))

    def test_unrecognized_ramdisk_signature_header_and_padding_are_rejected(self):
        original, kernel = self.fixture()
        for offset, value in ((12, 4), (20, 1580), (40, 3), (1580, 16384)):
            bad = bytearray(original)
            struct.pack_into('<I', bad, offset, value)
            with self.assertRaises(ValueError):
                boot_payload(bytes(bad), kernel)
        bad = bytearray(original)
        bad[4096 + 100] = 1
        with self.assertRaises(ValueError):
            boot_payload(bytes(bad), kernel)

    def test_kernel_configuration_parser_preserves_disabled_options(self):
        parsed = configuration('CONFIG_A=y\n# CONFIG_B is not set\nCONFIG_C="value"\n')
        self.assertEqual(parsed, {'CONFIG_A': 'y', 'CONFIG_B': 'n', 'CONFIG_C': '"value"'})
