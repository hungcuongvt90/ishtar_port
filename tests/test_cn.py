"""Offline PMA120 release checks. No phone or Android services are required."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from xml.etree import ElementTree

import color
import hardware
import ishtar_display as display
import oplus_clients as clients
import framework_base as framework
from checks import Checks, Failures
from images import Node
from package import NAMES
from verify_build import verify_embedded, verify_startup


def node(data):
    return Node(None, 0, 0, 0, 0, 0, {}).changed(data)


class CNReleaseTests(TestCase):
    xml = (b'<extend_features><app_feature name="com.android.launcher.REGION_NAME" args="String:CN"/>'
           b'<app_feature name="com.android.launcher.CN_VERSION"/></extend_features>')

    def test_separate_donors(self):
        self.assertEqual(NAMES['cn'], 'ColorOS17_PMA120_17.0.2.300_CN_GMS_R8')
        self.assertEqual(set(clients.CN_SITES), set(clients.CN_OUTPUTS))
        for name, (digest, pc, target, convert) in clients.CN_SITES.items():
            self.assertNotEqual(digest, clients.SITES[name][0])
            self.assertNotEqual(pc, clients.SITES[name][1])
            self.assertNotEqual(clients.CN_OUTPUTS[name], clients.OUTPUTS[name])
            self.assertEqual(len(clients.call(pc, target)), 4)
            self.assertEqual(len(clients.call(pc+16, convert)), 4)
            with self.assertRaisesRegex(ValueError, 'donor'):
                clients.fix_client(b'wrong', name, 'cn')
        self.assertEqual(clients.POWER['cn'], (0x450c,0x4534,0x4860,0x37c4,0x48d8))
        self.assertEqual(clients.call(0x3b24,0x48d8), bytes.fromhex('6d030094'))
        self.assertEqual(clients.call(0x3b24,0x4920), bytes.fromhex('7f030094'))

    def test_language_is_independent_from_services(self):
        out = color.setup_language(self.xml, 'cn')
        entries = {n.get('name'): n.get('args') for n in ElementTree.fromstring(out)}
        self.assertEqual(entries['com.android.launcher.REGION_NAME'], 'String:CN')
        self.assertEqual(entries['com.oplus.bootreg.default_language'], 'String:en_VN')
        self.assertIn('com.android.launcher.CN_VERSION', entries)
        self.assertFalse(any('region' in k or 'pipeline' in k for v in color.REGIONAL['cn'].values() for k in v))
        for bad in (self.xml.replace(b'String:CN', b'String:VN'), self.xml.replace(b'CN_VERSION',b'EX_VERSION'), out):
            with self.assertRaises(ValueError):
                color.setup_language(bad,'cn')
        with self.assertRaises(ValueError):
            color.region_xml(self.xml,'cn')

    def test_service_region_drift_is_reported_together(self):
        tree = {path: node(b''.join((k+'=VN\n').encode() for k in values))
                for path, values in color.CN_SERVICES.items()}
        with self.assertRaises(Failures) as failed:
            color.properties(tree, color.CN_SERVICES)
        self.assertEqual(len(failed.exception.errors), sum(map(len,color.CN_SERVICES.values())))

    def test_native_vendor_and_rejection(self):
        raw = b'x=1\nro.zygote=zygote64_32\n'
        self.assertEqual(hardware.vendor_properties(raw, 'cn'), raw)
        self.assertNotEqual(hardware.vendor_properties(raw, 'gl'), raw)
        for bad in (raw+raw, b'ro.zygote=zygote64\n'):
            with self.assertRaises(ValueError):
                hardware.vendor_properties(bad,'cn')

    def test_full_art_layout(self):
        paths = [framework.PREFIX+arch+'boot-telephony-common.'+suffix
                 for arch in ('arm/','arm64/','oplus/arm64/','')
                 for suffix in ('oat','art','vdex','vdex.fsv_meta')]
        kept = [framework.PREFIX+'telephony-common.jar','/system/etc/boot-image.prof']
        self.assertEqual(framework.boot_artifacts(paths+kept), sorted(paths))
        self.assertEqual(framework.BOOT_IMAGES['cn'][0], 480)
        with self.assertRaisesRegex(ValueError, 'image set'):
            framework.precompiled({p:node(b'bad') for p in paths},'cn')

    def test_no_wrong_region_substitution(self):
        for key in framework.CN_BASE:
            self.assertNotEqual(framework.CN_BASE[key], framework.BASE[key])
            self.assertNotEqual(framework.CN_RESULT[key], framework.RESULT[key])
            with self.assertRaisesRegex(ValueError,'Unsupported input'):
                framework.rebuild(key, b'bad', None, None, 'cn')
        for key in (display.PRODUCT, display.AUDIO):
            self.assertNotEqual(display.CN_PINS[key], display.PINS[key])
        with self.assertRaises(KeyError):
            display.declarations({},'unknown')
        with self.assertRaises(ValueError):
            color.setup_language(self.xml, 'unknown')

    def test_reject_root_workers_and_forced_density(self):
        for command in (b'start ishtar-fod', b'service ishtar-cts /system/bin/ishtar-cts',
                        b'write /sys/fs/selinux/enforce 0', b'setenforce 0',
                        b'exec -- /system/bin/wm density 480'):
            with self.assertRaisesRegex(ValueError, 'startup'):
                verify_startup({'/etc/init/watch.rc':node(b'   '+command+b'\n')})
        verify_startup({'/etc/init/media.rc':node(b'on early-init\n    setprop media.settings.xml /odm/etc/media.xml\n')})

    def test_batch_collects_cn_failures(self):
        checks = Checks()
        checks.run('CN system', color.regional_clients, {}, 'system', 'cn')
        checks.run('CN display', display.declarations, {}, 'cn')
        checks.run('publish', self.fail, needs=('CN system','CN display'))
        self.assertEqual(len(checks.errors), 2+len(color.LEGACY)+len(color.CN_WORKERS)+1+len(display.CN_PINS))
        self.assertEqual(checks.blocked['publish'], ['CN system','CN display'])

    def test_nested_blocked_dependency(self):
        inner = Checks()
        inner.run('bad input', int, 'bad')
        inner.run('patch', self.fail, needs=('bad input',))
        outer = Checks()
        outer.run('CN', inner.finish)
        self.assertEqual(set(outer.errors), {'CN / bad input'})
        self.assertEqual(outer.blocked, {'CN / patch':['CN / bad input']})

    def test_embedded_bytes_not_only_size(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            raw = root/'super'
            raw.write_bytes(b'xabcdef')
            image = SimpleNamespace(path=raw,base=1,parts={'system':(0,3),'vendor':(3,3)})
            (root/'system.img').write_bytes(b'abc')
            (root/'vendor.img').write_bytes(b'def')
            verify_embedded(image,root)
            raw.write_bytes(b'xAbcdeF')
            with self.assertRaises(Failures) as failed:
                verify_embedded(image,root)
            self.assertEqual(set(failed.exception.failed), {'system','vendor'})
