"""V20 publication gates, exact policy exceptions and non-destructive app preinstall."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import hashlib
import json
import stat
import zipfile
import subprocess
import os
from xml.etree import ElementTree as ET
from images import Node
import cn_gms as gms
import photos as photos
import verify_cloud as proof
import build_cloud as driver
import recovery_cloud as archive
import test_recovery_verified
from framework import classpath
from java_sources import source_path

class CloudInstallerTests(test_recovery_verified.RecoveryVerifiedTests):
    def simulate(self,*args,**kwargs):
        with patch('recovery_verified.render',side_effect=lambda *a:archive.installer(*a).replace(b'/tmp/ishtar-v20.',b'/tmp/ishtar-v14.')):
            return super().simulate(*args,**kwargs)

class CNCloudInstallerTests(test_recovery_verified.RecoveryVerifiedTests):
    def simulate(self,*args,**kwargs):
        with patch('recovery_verified.render',side_effect=lambda *a:archive.installer(*a,region='cn').replace(b'/tmp/ishtar-cn-v20.',b'/tmp/ishtar-v14.')):
            return super().simulate(*args,**kwargs)

class CloudIntegrationTests(TestCase):
    def test_display_inverse_comparison_rejects_untouched_code_and_metadata_changes(self):
        fixture='''
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.instruction.*;
import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile;
import java.util.*;
public class CompareFixture {
 static DexFile make(int constant,String source) {
  var body=new ImmutableMethodImplementation(1,List.of(
    new ImmutableInstruction11n(Opcode.CONST_4,0,constant),new ImmutableInstruction11x(Opcode.RETURN,0)),List.of(),List.of());
  var method=new ImmutableMethod("LFixture;","keep",List.of(),"I",9,Set.of(),Set.of(),body);
  return new ImmutableDexFile(Opcodes.getDefault(),List.of(new ImmutableClassDef(
    "LFixture;",1,"Ljava/lang/Object;",List.of(),source,Set.of(),List.of(),List.of(method))));
 }
 public static void main(String[] args)throws Exception {
  DexFile original=make(4,"Fixture.java");
  PanelHooks.compareClasses(original,new DexBackedDexFile(original.getOpcodes(),SensorHooks.encode(original,Map.of())));
  for(DexFile changed:List.of(make(5,"Fixture.java"),make(4,"Changed.java"))) {
   boolean rejected=false;try{PanelHooks.compareClasses(original,changed);}catch(IllegalStateException expected){rejected=true;}
   if(!rejected)throw new AssertionError("Unrelated change was accepted");
  }
  System.out.println("PASS complete class comparison rejects code and source metadata mutations");
 }
}'''
        with TemporaryDirectory() as td:
            root=Path(td);(root/'CompareFixture.java').write_text(fixture);cp=classpath()
            subprocess.run(['javac','-cp',cp,'-d',root,
                *(source_path(n+'.java',root) for n in ('IshtarHooks','IshtarDex','SensorHooks','PanelHooks')),
                root/'CompareFixture.java'],check=True,capture_output=True)
            result=subprocess.check_output(['java','-cp',str(root)+os.pathsep+cp,'CompareFixture'],text=True)
            self.assertIn('PASS complete class comparison',result)

    def test_policy_scan_rejects_unknown_malformed_google_policy(self):
        good=b'<permissions><disabled-package name="com.android.vending"/></permissions>'
        doc,note=gms.policy_document('system','/etc/sysconfig/google.xml',good)
        self.assertIsNone(note);self.assertEqual(doc[0].get('name'),'com.android.vending')
        with self.assertRaisesRegex(ValueError,'Unexpected malformed policy XML'):
            gms.policy_document('system','/etc/sysconfig/google.xml',good+b'junk')
        key=('system','/my_product/product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml')
        data=b'<? xml version="1.0"?><permissions><library name="OEM" file="/system/framework/oem.jar"/></permissions>'
        with patch.dict(gms.UNRELATED_DONOR_XML,{key:hashlib.sha256(data).hexdigest()}):
            root,note=gms.policy_document(*key,data);self.assertEqual(root[0].tag,'library');self.assertTrue(note)
            with self.assertRaisesRegex(ValueError,'Unexpected malformed'):gms.policy_document(*key,data+b' ')
        for body in (b'<feature name="changed"/>',b'<disabled-package name="com.android.vending"/>'):
            dangerous=b'<? xml version="1.0"?><permissions>'+body+b'</permissions>'
            with patch.dict(gms.UNRELATED_DONOR_XML,{key:hashlib.sha256(dangerous).hexdigest()}):
                with self.assertRaises(ValueError):gms.policy_document(*key,dangerous)

    def test_photos_preinstall_retains_every_existing_path_and_requires_native_set(self):
        attrs={'security.selinux':b'u:object_r:system_file:s0'}
        directory=Node(None,1,0,stat.S_IFDIR|0o755,0,0,attrs)
        file=Node(None,2,4,stat.S_IFREG|0o644,0,0,attrs,b'keep')
        tree={'/my_product/app':directory,'/my_product/app/Keep/Keep.apk':file,'/system/etc':directory,'/untouched':file}
        with TemporaryDirectory() as td:
            folder=Path(td);(folder/'lib/arm64').mkdir(parents=True);pins={}
            for n in photos.APKS:(folder/n).write_bytes(n.encode());pins[n]=hashlib.sha256(n.encode()).hexdigest()
            native=b'ELF example';(folder/'lib/arm64/libexample.so').write_bytes(native)
            (folder/'PixelMask-MIT.txt').write_bytes((photos.SRC/'licenses/PixelMask-MIT.txt').read_bytes())
            receipt={'package':photos.PACKAGE,'apks':pins,'certificate':photos.CERT,'native':{'libexample.so':hashlib.sha256(native).hexdigest()},
                     'files':{str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()}}
            (folder/'verified.json').write_text(json.dumps(receipt))
            with patch.object(photos,'APKS',pins):
                combined=tree|photos.assets(tree,folder);photos.verify_tree(combined,folder)
                self.assertTrue(tree.keys()<=combined.keys())
                self.assertTrue(all(combined[p] is n for p,n in tree.items()))
                combined.pop(photos.DEST+'/lib/arm64/libexample.so')
                with self.assertRaises(ValueError):photos.verify_tree(combined,folder)
                with self.assertRaises(ValueError):photos.assets(tree|{photos.DEST:directory},folder)

    def test_v20_receipt_binds_all_native_assets_styles_and_sources(self):
        with TemporaryDirectory() as td:
            root=Path(td);paths=proof.PROBE_PATHS|{'photos/lib/arm64/example.so'}
            for name in paths:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(name.encode())
            (root/'build/source-sha256.json').write_text(json.dumps(proof.source_pins()))
            (root/'photos/verified.json').write_text(json.dumps({'native':{'example.so':'example'}}))
            receipt={n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in paths}
            (root/'probe-verified.json').write_text(json.dumps(receipt));proof.check_probe(root)
            for name in ('photos/lib/arm64/example.so','permission-overlay/IshtarPermissionControllerOverlay.apk','build/services.jar'):
                p=root/name;b=p.read_bytes();p.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'Build differs'):proof.check_probe(root)
                p.write_bytes(b)
            with patch.object(proof,'source_pins',return_value={}):
                with self.assertRaisesRegex(ValueError,'Source differs'):proof.check_probe(root)

    def test_probe_failure_prevents_images_signing_and_publication(self):
        with TemporaryDirectory() as td:
            root=Path(td);template=root/'v19.zip';prior=root/'v19-final-complete'
            for n in ('remote','android-auto'):(prior/n).mkdir(parents=True,exist_ok=True)
            with zipfile.ZipFile(template,'w') as z:z.writestr('helper',b'helper');z.writestr('bootctl',b'bootctl')
            def stage(name,*unused):
                if name=='probe':raise RuntimeError('V20 probe failed')
            with (patch.object(driver,'V19',hashlib.sha256(template.read_bytes()).hexdigest()),
                  patch.object(driver,'LENGTH',template.stat().st_size),
                  patch.object(driver,'from_rom',return_value=root/'target.apk'),
                  patch.object(driver,'run_stage',side_effect=stage) as call):
                with self.assertRaisesRegex(RuntimeError,'V20 probe failed'):
                    driver.build('gl',root,root/'work',root/'out.zip','device',template,root/'base')
            self.assertEqual([c.args[0] for c in call.call_args_list],['photos','permission-overlay','tests','framework','probe'])
            self.assertFalse((root/'out.zip').exists());self.assertFalse((root/'work/signed').exists())

    def test_overlay_maps_only_styles_and_keeps_security_attributes_in_target(self):
        root=ET.fromstring((photos.SRC/'assets/permission-overlay/res/xml/overlays.xml').read_bytes())
        self.assertEqual(len(root),40);self.assertTrue(all(n.get('target','').startswith('style/PermissionGrant') for n in root))
        styles=ET.fromstring((photos.SRC/'assets/permission-overlay/res/values/styles.xml').read_bytes())
        forbidden={'android:filterTouchesWhenObscured','android:clickable','android:enabled','android:visibility'}
        self.assertTrue(all(n.get('name') not in forbidden for s in styles for n in s))
        self.assertNotIn('GrantPermissions',{s.get('name') for s in styles})
