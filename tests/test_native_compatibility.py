from java_sources import source_text
"""Host checks for the Global .300 ishtar port. No connected device needed."""
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from checks import Failures
from images import Node
from ishtar_display import (DISPLAY, FDH, LINEAR, NATIVE_ZOOM, PINS, PRODUCT, QDH,
                            RING, SWITCH, declarations, native_zoom, remove_feature)
from package import NAMES
import framework_base as r5


def node(raw):
    return Node(None, 1, 0, 0, 0, 0, {}).changed(raw)


class NativeCompatibilityChecks(TestCase):
    def test_output_name_and_digest_formats(self):
        self.assertEqual(NAMES['gl'], 'ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8')
        self.assertEqual(set(r5.BASE), set(r5.RESULT))
        digests = [r5.SERVICES, r5.TELEPHONY_META_SHA, r5.ART_SET, r5.D8, *r5.VENDOR.values()]
        for group in (PINS, r5.BASE, r5.RESULT):
            for source, output in group.values():
                self.assertNotEqual(source, output)
                digests += [source, output]
        for value in digests:
            self.assertRegex(value, '^[0-9a-f]{64}$')

    def test_only_the_intended_feature_is_removed(self):
        for key in (LINEAR, SWITCH):
            with self.subTest(feature=key):
                keep = b'    <oplus-feature name="oplus.software.vibration_keyboard_convert" />\r\n'
                remove = b'    <oplus-feature name="' + key + b'" />\r\n'
                document = b'<permissions>\r\n' + keep + remove + b'</permissions>'
                self.assertEqual(remove_feature(document, key), document.replace(remove, b''))
                for edited in (document.replace(remove, b''), document.replace(remove, remove*2),
                               document.replace(key, key + b'_other')):
                    with self.assertRaises(ValueError):
                        remove_feature(edited, key)

    def test_ringtone_audio_channel(self):
        from ishtar_display import AUDIO, HAPTIC_CHANNEL
        self.assertIn(AUDIO, PINS)
        tag = b'    <oplus-feature name="oplus.software.audio.haptic_channel_support"/>\n'
        keep = b'    <oplus-feature name="oplus.software.haptic_vibrator_v1.support"/>\n'
        raw = b'<permissions>\n' + tag + keep + b'</permissions>\n'
        self.assertEqual(remove_feature(raw, HAPTIC_CHANNEL), raw.replace(tag, b''))
        for malformed in (raw.replace(tag, b''), raw.replace(tag, tag*2),
                          raw.replace(b'channel_support', b'channel_support_ext')):
            with self.assertRaises(ValueError):
                remove_feature(malformed, HAPTIC_CHANNEL)

    def test_native_zoom_keeps_five_settings(self):
        raw = (FDH + b'380,420,480,510,540\n' + QDH + NATIVE_ZOOM + b'\n'
               b'ro.oplus.density.fhd_default=640\nro.oplus.density.qhd_default=640\n'
               b'ro.sf.lcd_density=640\nro.product.locale=en-VN\n')
        out = native_zoom(raw)
        self.assertEqual(out.splitlines()[:2], [FDH + NATIVE_ZOOM, QDH + NATIVE_ZOOM])
        self.assertEqual(out.splitlines()[2:], raw.splitlines()[2:])
        self.assertEqual(NATIVE_ZOOM.split(b',')[2], b'640')
        self.assertEqual(len(set(NATIVE_ZOOM.split(b','))), 5)
        for data in (raw+raw, out, raw.replace(b'640', b'480'), raw.replace(b'720', b'800')):
            with self.assertRaises(ValueError):
                native_zoom(data)

    def test_declarations_fail_together_without_mutation(self):
        tree = {k: node(b'bad') for k in (RING, DISPLAY, PRODUCT)}
        with self.assertRaises(Failures) as errors:
            declarations(tree, 'gl')
        self.assertEqual(len(errors.exception.errors), len(PINS))
        self.assertIn('ringtone audio haptics', errors.exception.errors)
        self.assertEqual({value.read() for value in tree.values()}, {b'bad'})

    def test_missing_donors_aggregate_and_block_dependents(self):
        tree = {}
        with TemporaryDirectory() as folder, patch('framework.classpath', side_effect=ValueError('SDK')), \
                patch.object(r5, 'compile_client', side_effect=RuntimeError('D8')), \
                self.assertRaises(Failures) as failed:
            r5.apply_system(tree, Path(folder), 'gl')
        errors = failed.exception.errors
        self.assertIn('dexlib', errors)
        self.assertIn('compile MiCharge', errors)
        self.assertIn('old ART and fs-verity metadata', errors)
        self.assertIn('ringtone vibrator capability', errors)
        self.assertIn('native screen zoom', errors)
        self.assertIn('ringtone audio haptics', errors)
        for name in r5.BASE:
            self.assertIn('donor '+name, errors)
            self.assertIn('blocked by', errors[name])
        self.assertEqual(tree, {})

    def test_missing_hardware_rejects_all_components(self):
        with self.assertRaises(Failures) as failed:
            r5.verify_vendor({})
        self.assertEqual(set(failed.exception.errors), set(r5.VENDOR))

    def test_old_art_is_scoped_to_boot_image(self):
        paths = ['arm64/boot.art', 'boot-telephony-common.vdex', 'arm64/boot-ims-common.oat.fsv_meta']
        kept = ['telephony-common.jar', 'arm64/boot-other.jar', 'oat/arm64/services.odex',
                'boot-extra.prof', 'framework.jar', 'bootloader.art']
        tree = {r5.PREFIX+p:node(b'data') for p in paths+kept}
        self.assertEqual(r5.boot_artifacts(tree), sorted(r5.PREFIX+p for p in paths))
        with self.assertRaises(ValueError):
            r5.precompiled(tree, 'gl')

    def test_unsupported_archives_fail_before_compilation(self):
        for name in r5.BASE:
            with self.assertRaisesRegex(ValueError, 'Unsupported input'):
                r5.rebuild(name, b'bad', None, None, 'gl')
            with self.assertRaisesRegex(ValueError, 'Unexpected rebuilt'):
                r5.verify_jar(name, b'bad', 'gl')

    def test_charge_client_host_contract(self):
        # These classes run only in a host JVM. The release includes just
        # IshtarCharge and calls Android's actual HwBinder implementation.
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            files = []
            for k, v in r5.API.items():
                p = folder / (k+'.java')
                p.write_text('package android.os;\n'+v)
                files.append(p)
            harness = Path(__file__).with_name('ChargeChecks.java')
            subprocess.run(['javac','-d',folder,*files,r5.source_path('IshtarCharge.java', folder),harness],check=True)
            subprocess.run(['java','-cp',folder,'com.android.server.ChargeChecks'],check=True)

    def test_additional_notify_only_when_source_absent(self):
        # Run each case in a fresh VM so the declaration cache starts empty.
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            files = []
            for k, v in r5.API.items():
                if k == 'ServiceManager':
                    v = """public final class ServiceManager {
                        public static int calls;
                        public static boolean isDeclared(String s) {
                            if (!s.equals("vendor.oplus.hardware.charger.ICharger/default"))
                                throw new AssertionError(s);
                            calls++;
                            if (System.getProperty("source").equals("denied"))
                                throw new SecurityException();
                            return System.getProperty("source").equals("present");
                        }
                    }"""
                f = folder / (k+'.java')
                f.write_text('package android.os;\n'+v)
                files.append(f)
            run = folder/'AlertCheck.java'
            run.write_text("""package com.android.server;
                import android.os.ServiceManager;
                class AlertCheck {
                    public static void main(String[] args) {
                        int mask = (1<<28) | (1<<29) | 4;
                        if (IshtarCharge.additionalNotifyFlags(mask)!=mask || ServiceManager.calls!=0)
                            throw new AssertionError("real flags changed");
                        int expected = Integer.parseInt(args[0]);
                        for (int i=0; i<2; i++) {
                            if (IshtarCharge.additionalNotifyFlags(-1)!=expected)
                                throw new AssertionError("wrong missing-source handling");
                        }
                        if (ServiceManager.calls!=Integer.parseInt(args[1]))
                            throw new AssertionError("declaration cache");
                    }
                }""")
            subprocess.run(['javac','-d',folder,*files,r5.source_path('IshtarCharge.java', folder),run],check=True)
            for source,flags,calls in [('absent','0','1'),('present','-1','1'),('denied','-1','2')]:
                with self.subTest(source=source):
                    subprocess.run(['java','-Dsource='+source,'-cp',folder,
                                    'com.android.server.AlertCheck',flags,calls],check=True)

    def test_only_read_operations_and_no_worker(self):
        text = source_text('IshtarCharge.java')
        self.assertEqual(set(re.findall(r'private static final int ([A-Z_]+) = (\d+);', text)),
                         {('BATTERY_SOH','2'),('QUICK_TYPE','16'),('FAST_MODE','26'),('POWER_MAX','36')})
        self.assertEqual(text.count('.transact('),1)
        self.assertIn('getService(INTERFACE, "default", false)',text)
        self.assertIn('request.releaseTemporaryStorage()', text)
        self.assertIn('reply.release()',text)
        self.assertEqual(re.findall(r'\.write(\w+)\(', text), ['InterfaceToken'])
        self.assertNotRegex(text, r'new (Thread|Timer)|acquire\(|setRepeating\(')
