from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET
import subprocess
import json
import hashlib
import test_recovery_verified
import recovery_display as archive
import system_display as system
from framework import android_jar
from framework_display import change
from java_sources import source_path, source_text


class ReleaseTests(test_recovery_verified.RecoveryVerifiedTests):
    def simulate(self, *args, **kwargs):
        with patch('recovery_verified.render',side_effect=lambda *a:archive.installer(*a).replace(b'/tmp/ishtar-v16.', b'/tmp/ishtar-v14.')):
            return super().simulate(*args, **kwargs)


class DisplayIntegrationTests(TestCase):
    def test_probe_receipt(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            paths=['build/framework.jar','build/services.jar','build/boot/classes.dex','probe/classes.dex']
            receipt={}
            for name in paths:
                p=root/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(name.encode())
                receipt[name]=hashlib.sha256(p.read_bytes()).hexdigest()
            (root/'probe-verified.json').write_text(json.dumps(receipt))
            archive.check_probe(root)
            (root/paths[0]).write_bytes(b'changed after probe')
            with self.assertRaisesRegex(ValueError,'successful Android probe'):
                archive.check_probe(root)
            (root/paths[0]).write_bytes(paths[0].encode())
            receipt.pop(paths[-1])
            (root/'probe-verified.json').write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError,'successful Android probe'):
                archive.check_probe(root)

    def test_source_pins(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            src=root/'other.zip'
            src.write_bytes(b'Foreign archive')
            with self.assertRaisesRegex(ValueError,'verified Global V15'):
                archive.build(src,root,root/'out.zip')
            self.assertFalse((root/'out.zip').exists())
            (root/'out.zip').write_bytes(b'keep')
            with self.assertRaises(FileExistsError): archive.build(src,root,root/'out.zip')
            self.assertEqual((root/'out.zip').read_bytes(),b'keep')

    def test_resolution_tables(self):
        rows=['ro.sf.lcd_density=640','ro.oplus.density.fhd_default=640','ro.oplus.density.qhd_default=640',
              'ro.oplus.resolution.low=1080,2400','ro.oplus.resolution.high=1440,3200',
              'ro.density.screenzoom.fdh=500,560,640,680,720','ro.density.screenzoom.qdh=500,560,640,680,720',
              'persist.sys.oplus.region=VN']
        src=chr(10).join(rows).encode()
        result=system.properties(src,True)
        for x in (b'ro.sf.lcd_density=560',b'fhd_default=420',b'qhd_default=560',b'fdh=360,390,420,450,480',
                  b'qdh=480,520,560,600,640',b'persist.sys.oplus.region=VN'):
            self.assertIn(x,result)
        for lo,hi in zip(system.LOW,system.HIGH,strict=True): self.assertEqual(1080*hi,1440*lo)
        for bad in [src+bytes([10])+rows[0].encode(),src.replace(b'1080,2400',b'990,2200'),result]:
            with self.assertRaises(ValueError):system.properties(bad,True)
        prop=system.properties(b'ro.sf.lcd_density=640'+bytes([10])+b'ro.boot.lcd_density=640',False)
        self.assertEqual(prop.count(b'=560'),2)

    def test_switches(self):
        src=b'<features><oplus-feature name="oplus.software.app_resolution_switch" /></features>'
        data=system.features(src)
        self.assertEqual(len(ET.fromstring(data)),3)
        self.assertIn(system.SWITCH,data)
        self.assertIn(b'wm_size_resolution_switch_support',data)
        with self.assertRaises(ValueError):system.features(data)
        with self.assertRaises(ValueError):system.features(src.replace(b'</features>',b'<oplus-feature name="oplus.software.display.resolution_switch_disableauto_support"/></features>'))

    def test_features(self):
        src=b'<features><app_feature name="os.graphic.gallery.photoeditor.aibesttake" args="int:1"/></features>'
        out=system.app_features(src)
        values={x.get('name'):x.get('args') for x in ET.fromstring(out)}
        self.assertEqual(list(values.values()).count('boolean:true'),4)
        self.assertEqual(values['oplus.software.quick_lunch_app_by_chop'],'boolean:true')
        self.assertIn('int:1',values.values())
        with self.assertRaises(ValueError):system.app_features(out)

    def test_motion_and_panel(self):
        here=Path(__file__).resolve().parent
        with TemporaryDirectory() as td:
            tmp=Path(td)
            (tmp/'DisplayTransformManager.java').write_text('package com.android.server.display.color; class DisplayTransformManager { public void setColorMatrix(int level,float[] matrix) {} public boolean setColorMode(int mode,float[] night,float[] dim,int gamut) {return true;} }')
            (tmp/'ActivityThread.java').write_text('package android.app; public class ActivityThread {public static native Application currentApplication();}')
            src=source_text('IshtarPanel.java')
            src=change(src,'mode == VIVID ? 1.10f : mode == NATURAL ? 1.04f : 1f','com.android.server.IshtarScreen.saturation(mode)')
            src=change(src,'float[] gain = gains(rgb);','float[] gain = gains(com.android.server.IshtarScreen.white(mode,rgb));')
            (tmp/'IshtarPanel.java').write_text(src)
            subprocess.run(['javac','--release','8','-Xlint:-options','-cp',android_jar(),'-d',tmp,
                            *tmp.glob('*.java'),source_path('IshtarMotion.java', tmp),source_path('IshtarScreen.java', tmp),
                            here/'MotionChecks.java',here/'PanelProfileChecks.java'],check=True)
            for test in ['android.hardware.MotionChecks','com.android.server.display.color.PanelProfileChecks']:
                subprocess.run(['java','-cp',str(tmp)+':'+str(android_jar()),test],check=True)
