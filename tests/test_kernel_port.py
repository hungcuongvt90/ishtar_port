"""Boot packing must retain all metadata outside the replaced kernel."""
import gzip
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase

import kernel_ci
from kernel_port import boot_payload
from kernel_verify import check_embedded_config, configuration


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

    def test_ci_requires_the_config_embedded_in_the_image(self):
        config = b'CONFIG_CFI_CLANG=y\n'
        image = b'Image payload IKCFG_ST' + gzip.compress(config) + b'IKCFG_EDtail'
        check_embedded_config(image, config)
        for payload, settings in ((image, config.replace(b'=y', b'=n')), (image[:-5], config), (b'', config)):
            with self.subTest(size=len(payload)), self.assertRaises(ValueError):
                check_embedded_config(payload, settings)

    def test_ci_boot_requires_every_case_once_and_the_correct_kernel(self):
        packets = list(kernel_ci.packet_results())
        self.assertEqual(len(set(packets)), 28)
        log = '\n'.join(['Linux version ' + kernel_ci.RELEASE + ' (runner)', 'ISHTAR EMULATED BOOT', 'Y',
                         'PASS ISHTAR LZ4 24 kernel round trips', 'LZ4_STATUS=0', *packets,
                         'PASS COMPLETE EMULATED KERNEL BOOT AND FORWARDING', 'NETCHECK_STATUS=0', ''])
        kernel_ci.check_boot(log)
        for broken in (log + packets[0], log.replace(packets[8], ''), log.replace(kernel_ci.RELEASE, 'wrong'),
                       log.replace('NETCHECK_STATUS=0', 'NETCHECK_STATUS=1'), log + 'Kernel panic'):
            with self.assertRaises(ValueError):
                kernel_ci.check_boot(broken)

    def test_ci_boot_must_use_the_preflight_cpu(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            preflight = root / 'qemu-preflight.log'
            boot = root / 'emulation-setup.log'
            preflight.write_text('Ishtar QEMU CPU: cortex-a72\n')
            boot.write_bytes(preflight.read_bytes())
            self.assertEqual(kernel_ci.check_cpu(root), 'cortex-a72')
            boot.write_text('Ishtar QEMU CPU: cortex-a76\n')
            with self.assertRaises(ValueError):
                kernel_ci.check_cpu(root)
