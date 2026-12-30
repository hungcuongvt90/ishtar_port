"""R4 Global device adaptations, strict patch checks and release gating."""
import os
import tempfile
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import builder
from checks import Checks, Failures
from color import BASE, BRIDGE_RC, EARLY, RUNTIME_SH, clean_rc, regional_clients, native_display
from hardware import PORTS, PORTS_SOURCE, PORTS_FIXED, PORTS_OFFSET, fix_ports, verify_ports
from images import Image, Node
from oplus_clients import INPUT, AUDIO, VIDEO, PERF, SITES, OUTPUTS, check_site, fix_client, sha, call
from superimg import Original


def node(data):
    return Node(None,23509241,0,0,0,0,{}).changed(data)


class GlobalDeviceAdaptations(TestCase):
    def test_volume_keys_unchanged_and_exact_power_branch(self):
        self.assertEqual(call(0x4b24,0x5920),bytes.fromhex('7f030094'))
        self.assertEqual(call(0x4b24,0x58d8),bytes.fromhex('6d030094'))
        self.assertEqual(set(SITES),{INPUT,AUDIO,VIDEO,PERF})
        self.assertEqual(set(SITES),set(OUTPUTS))
        for name in SITES:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError,'donor'):
                fix_client(b'wrong version',name,'gl')

    def test_corrupt_site_even_with_correct_name(self):
        with self.assertRaises(ValueError):
            check_site(bytes(60000), INPUT, False, 'gl')

    def test_native_density_respects_settings(self):
        raw=b'ro.sf.lcd_density=640\nro.boot.lcd_density=640\nqemu.sf.lcd_density=640\npersist.sys.display.density=640\n'
        self.assertEqual(native_display(raw),raw.split(b'qemu.')[0])
        for bad in (raw.replace(b'640',b'480'),raw+raw,raw.split(b'qemu.')[0]):
            with self.assertRaises(ValueError):
                native_display(bad)

    def test_boot_scripts_removed_only_for_known_source(self):
        raw=Original(BASE['gl']).image('system')[BRIDGE_RC].read()
        result=clean_rc(raw)
        self.assertIn(b'service poweroffm64 ',result)
        self.assertIn(b'ro.media.xml_variant.codecs ',result)
        self.assertNotIn(b'service ishtar-',result)
        self.assertNotIn(b'seclabel u:r:su:s0',result)
        with self.assertRaises(ValueError):
            clean_rc(raw.replace(b'restart_period 5',b'restart_period 4'))

    def test_independent_clients_and_scripts_report_together(self):
        tree={key:node(b'bad') for key in (BRIDGE_RC,EARLY,RUNTIME_SH,VIDEO,PERF)}
        with self.assertRaises(Failures) as caught:
            regional_clients(tree,'system','gl')
        self.assertEqual(set(caught.exception.errors),set(tree)|{'native display density'})
        self.assertTrue(all(n.read()==b'bad' for n in tree.values()))

    def test_vendor_inline_extent_and_root(self):
        tree=Original(BASE['gl']).image('vendor')
        self.assertEqual(tree[PORTS].read(),PORTS_SOURCE)
        with tempfile.TemporaryFile() as f:
            f.seek(PORTS_OFFSET)
            f.write(PORTS_SOURCE+b'x')
            fix_ports(tree,f)
            f.seek(PORTS_OFFSET)
            self.assertEqual(f.read(),PORTS_FIXED+b'x')
            with self.assertRaisesRegex(ValueError,'extent'):
                fix_ports(tree,f)
        verify_ports({PORTS:node(PORTS_FIXED)})
        with self.assertRaisesRegex(ValueError,'port'):
            verify_ports(tree)


class BatchTests(TestCase):
    def test_independent_failures_and_blocked_dependencies(self):
        checks=Checks()
        touched=[]
        checks.run('bad vendor',int,'x')
        checks.run('bad audio',int,'y')
        checks.run('ok',touched.append,'ok')
        checks.run('package',touched.append,'bad',needs=('bad audio',))
        checks.run('publish',touched.append,'bad',needs=('package',))
        self.assertEqual(touched,['ok'])
        self.assertEqual(len(checks.errors),2)
        self.assertEqual(set(checks.blocked),{'package','publish'})
        with self.assertRaises(Failures):
            checks.finish()

    def test_no_publication_on_multiple_bad_inputs(self):
        import json
        with tempfile.TemporaryDirectory() as base:
            stage=Path(base)
            with redirect_stdout(io.StringIO()),patch.dict(os.environ,{},clear=True),patch.object(builder,'confirm',side_effect=ValueError('bad donor')), \
                    patch.object(builder,'publish') as publish, self.assertRaises(Failures):
                builder.build('gl',stage,stage/'patched')
            publish.assert_not_called()
            report=json.loads((stage/'build-report.json').read_text())
            self.assertTrue(set(builder.inputs()).issubset(report['failed']))
            self.assertIn('AVB tool',report['failed'])
            self.assertIn('EROFS',report['failed'])
            self.assertIn('gl sign',report['blocked'])
            self.assertIn('publication',report['blocked'])
            self.assertFalse((stage/'patched').exists())

    def test_collision_preserves_release(self):
        with tempfile.TemporaryDirectory() as base:
            work=Path(base)
            out=work/'out'
            out.mkdir()
            (work/'candidates').mkdir()
            pairs=list(builder.destinations(('gl',),work,out))
            for src,_ in pairs:
                src.write_bytes(b'new')
            pairs[-1][1].write_bytes(b'old')
            with self.assertRaises(ValueError):
                builder.publish(('gl',),work,out)
            self.assertEqual(pairs[-1][1].read_bytes(),b'old')
            self.assertFalse(pairs[0][1].exists())
