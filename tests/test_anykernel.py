"""Exercise the recovery script on regular files; never enable a device test mode."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import anykernel as ak


class AnyKernelTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.old = b'old boot'
        self.meta = b'x' * 8192
        self.new = b'new boot'
        self.next_meta = b'y' * 8192
        self.tail = b'do not overwrite'
        self.files = {'boot': self.old, 'vbmeta': self.meta + self.tail,
                      'boot-new.img': self.new, 'vbmeta.img': self.next_meta, 'kernel': b'kernel'}
        with patch.multiple(ak, OLD_BOOT=ak.sha(self.old), OLD_META=ak.sha(self.meta), OLD_IMAGE=ak.sha(b'kernel')):
            script = ak.install_script('test', {'boot_a': ak.sha(self.new), 'vbmeta_a': ak.sha(self.next_meta)})
        # Execute the actual slot checks, copy, readback and rollback functions.
        self.functions = script.decode().split('\nselect_slot ||', 1)[0].replace('/proc/bootconfig', 'bootconfig')

    def test_identity_and_active_slot_must_agree(self):
        for sku, state, slot, active, valid in [('ishtar', 'unlocked', '_a', 0, True),
                ('ishtar', 'unlocked', '_b', 1, True), ('wrong', 'unlocked', '_b', 1, False),
                ('ishtar', 'locked', '_b', 1, False), ('ishtar', 'unlocked', '_b', 0, False),
                ('ishtar', 'unlocked', '_c', 1, False)]:
            with self.subTest(sku=sku, state=state, slot=slot, active=active):
                (self.work / 'bootconfig').write_text(f'androidboot.hardware.sku = "{sku}"\n'
                    f'androidboot.vbmeta.device_state = "{state}"\nandroidboot.slot_suffix = "{slot}"\n')
                command = self.functions + f'\nbootctl() {{ echo {active}; }}\nselect_slot'
                result = subprocess.run(['sh', '-c', command], cwd=self.work)
                self.assertEqual(result.returncode == 0, valid)

    def simulate(self, damage=None, fault=None):
        for name, data in self.files.items():
            (self.work / name).write_bytes((b'bad' if damage == name else b'') + data)
        script = self.functions + r'''
BLOCK=boot
META=vbmeta
BOOTIMG=backup
SPLITIMG=.
sha256sum() { openssl dgst -sha256 -r "$1"; }
split_boot() { cp boot backup; }
ui_print() { echo "$1"; }
abort() { echo "$1"; exit 1; }
dd() {
    command dd "$@" || return 1
    case "$2" in of=boot|of=vbmeta) echo "$2" >> writes ;; esac
    if [ "$1" = "if=$fault" ]; then
        printf '!' | command dd "$2" conv=notrunc
    fi
}
install_pair
'''
        result = subprocess.run(['sh', '-c', 'fault=' + (fault or 'none') + '\n' + script],
                                cwd=self.work, capture_output=True, text=True)
        return result

    def test_rejects_wrong_base_or_corruption_before_writing(self):
        for name in self.files:
            with self.subTest(damaged=name):
                result = self.simulate(damage=name)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((self.work / 'writes').exists())

    def test_matching_images_and_preserved_metadata_tail(self):
        result = self.simulate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.work / 'boot').read_bytes(), self.new)
        self.assertEqual((self.work / 'vbmeta').read_bytes(), self.next_meta + self.tail)

    def test_failed_readback_restores_previous_images(self):
        for fault in ('boot-new.img', 'vbmeta.img'):
            with self.subTest(fault=fault):
                result = self.simulate(fault=fault)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('restored', result.stdout)
                self.assertEqual((self.work / 'boot').read_bytes(), self.old)
                self.assertEqual((self.work / 'vbmeta').read_bytes(), self.meta + self.tail)
