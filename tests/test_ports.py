"""Canonical source, caller isolation and release verification regressions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import hashlib
import json
import subprocess
import zipfile
import stat
from dataclasses import replace
from images import Node, Image, pack, verify
from system_ports import share_identical_files
import android_auto as auto
import java_sources as sources
from source_layout import normalize_java, reference_name
import build_ports as driver
import recovery_ports as archive
import test_recovery_verified
from framework_ports import source_pins


class PortReleaseTests(test_recovery_verified.RecoveryVerifiedTests):
    def simulate(self,*args,**kwargs):
        with patch('recovery_verified.render',side_effect=lambda *a:archive.installer(*a).replace(b'/tmp/ishtar-v19.',b'/tmp/ishtar-v14.')):
            return super().simulate(*args,**kwargs)


class PortTests(TestCase):
    def test_canonical_export_and_preserved_reference_files(self):
        self.assertEqual(len(sources.UNITS),28)
        with TemporaryDirectory() as td:
            folder=Path(td)/'export';sources.export(folder)
            self.assertEqual({p.name for p in folder.iterdir()},sources.UNITS)
            for name in sources.UNITS:
                self.assertEqual((folder/name).read_bytes(),sources.source_bytes(name))
                if name not in ('IshtarHookAudit.java','IshtarAutoUnlock.java','IshtarHooks.java',
                                'IshtarPhoneApps.java','IshtarParkedApps.java','IshtarPanel.java',
                                'IshtarScreen.java','PanelHooks.java','IshtarAppFixes.java','AppHooks.java',
                                'IshtarHaptics.java','HapticHooks.java','IshtarTouch.java','TouchHooks.java',
                                'IshtarReverse.java','ReverseHooks.java','IshtarCharger.java','IshtarTethering.java'):
                    original = (sources.REFERENCES/(reference_name(name)+'.reference')).read_text()
                    self.assertEqual(normalize_java(original), sources.source_text(name))
            saved=json.loads((sources.REFERENCES/'preserved.json').read_text())
            self.assertEqual(len(saved),19)
            self.assertEqual({p.name for p in sources.SRC.glob('*.java')},{'IshtarPort.java'})
            for name,row in saved.items():
                self.assertEqual(hashlib.sha256((sources.SRC/row['path']).read_bytes()).hexdigest(),row['sha256'])
            with self.assertRaises(FileExistsError):sources.export(folder)
            with self.assertRaises(KeyError):sources.source_path('../escape.java',td)
            generated=sources.source_path('IshtarSensors.java',td)
            self.assertEqual(generated.parent,Path(td)/'java-sources')
            self.assertNotEqual(generated.resolve(),sources.SRC/'IshtarSensors.java')
        pins=source_pins()
        self.assertIn('IshtarPort.java',pins);self.assertIn('java_sources.py',pins)
        self.assertIn('ir_remote.py',pins);self.assertIn('probe_ports.sh',pins)
        self.assertEqual({name:pins['assets/android-auto-18.2.664664/'+name] for name in auto.APKS},auto.APKS)
        self.assertNotIn('IshtarAutoUnlock.java',pins)

    def test_category_adapter_preserves_non_host_callers_and_original_objects(self):
        stubs={
          'android/content/Context.java':'''package android.content;
public class Context {public String pkg; public Context(String p){pkg=p;} public String getPackageName(){return pkg;}
public ClassLoader getClassLoader(){return getClass().getClassLoader();}}''',
          'android/app/Application.java':'''package android.app; public class Application extends android.content.Context {
public static String process="other"; public Application(String p){super(p);} public static String getProcessName(){return process;}}''',
          'android/app/ActivityThread.java':'''package android.app; public class ActivityThread {
public static Application app;public static Application currentApplication(){return app;}}''',
          'android/app/Activity.java':'''package android.app;public class Activity extends android.content.Context {
public Activity(){super("other");}public android.content.Context getApplicationContext(){return this;}}''',
          'android/content/pm/ApplicationInfo.java':'''package android.content.pm;public class ApplicationInfo {
public static final int CATEGORY_GAME=0;public int category=7;public String packageName="queried";
public ApplicationInfo(){} public ApplicationInfo(ApplicationInfo a){category=a.category;packageName=a.packageName;}}''',
          'android/os/Handler.java':'''package android.os;public class Handler {public Handler(Looper l){} public boolean postDelayed(Runnable r,long d){return true;}}''',
          'android/os/Looper.java':'''package android.os;public class Looper {public static Looper getMainLooper(){return null;}}''',
          'android/util/Log.java':'''package android.util;public class Log {public static int i(String t,String m){return 0;}public static int w(String t,String m){return 0;}}''',
          'mlb.java':'''public enum mlb {CAR_MOVING,CAR_PARKED,UNKNOWN}''',
          'ewi.java':'''public class ewi {public Object value;public int publishes;public boolean i,j;
public void m(Object state){if(!(state instanceof mlb))throw new AssertionError("Wrong event type");value=state;publishes++;}}''',
          'mlh.java':'''public class mlh {public static mlh current=new mlh();public final ewi b=new ewi();
public static mlh b(){return current;}}''',
          'android/app/CategoryScopeCheck.java':'''package android.app;import android.content.pm.ApplicationInfo;
public class CategoryScopeCheck {
static void check(boolean v){if(!v)throw new AssertionError();}
public static void main(String[] ignored)throws Exception {
String host="com.google.android.projection.gearhead"; ApplicationInfo info=new ApplicationInfo();
check(IshtarAutoUnlock.downgradeCategory(null)==null);
check(IshtarAutoUnlock.downgradeCategory(info)==info && info.category==7);
for(String pkg:new String[]{"other",host,host+"other"}) for(String process:new String[]{"other",host,host+":car",host+":projection",host+"other",host+":other"}) {
ActivityThread.app=new Application(pkg);Application.process=process;
boolean allowed=host.equals(pkg) && (host.equals(process)||(host+":car").equals(process)||(host+":projection").equals(process));
ApplicationInfo result=IshtarAutoUnlock.downgradeCategory(info);
check(info.category==7 && "queried".equals(info.packageName));
check(allowed ? result!=info && result.category==0 && "queried".equals(result.packageName) : result==info && result.category==7);
}
info.category=0;check(IshtarAutoUnlock.downgradeCategory(info)==info);
java.lang.reflect.Method force=IshtarAutoUnlock.class.getDeclaredMethod("forceParked",android.content.Context.class);force.setAccessible(true);
force.invoke(null,new android.content.Context(host));
Class<?> model=Class.forName("mlh");Object instance=model.getField("current").get(null);
Object emitter=model.getField("b").get(instance);Class<?> observable=emitter.getClass();
check("CAR_PARKED".equals(((Enum<?>)observable.getField("value").get(emitter)).name()));
check(observable.getField("publishes").getInt(emitter)==1);
check(!observable.getField("i").getBoolean(emitter)&&!observable.getField("j").getBoolean(emitter));
model.getField("current").set(null,null);force.invoke(null,new android.content.Context(host));
System.out.println("PASS caller scope, process prefixes, nulls, copies and existing game categories");}}
'''}
        with TemporaryDirectory() as td:
            root=Path(td);inputs=[]
            for name,text in stubs.items():
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text);inputs.append(path)
            subprocess.run(['javac','--release','8','-d',root,
                sources.source_path('IshtarAutoUnlock.java',root),*inputs],check=True,capture_output=True)
            result=subprocess.check_output(['java','-cp',root,'android.app.CategoryScopeCheck'],text=True)
            self.assertIn('PASS caller scope',result)

    def test_probe_receipt_binds_ir_libraries_hooks_and_source(self):
        with TemporaryDirectory() as td:
            root=Path(td);receipt={}
            for name in archive.PROBE_PATHS:
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(json.dumps(source_pins()).encode() if name=='build/source-sha256.json' else name.encode())
                receipt[name]=hashlib.sha256(path.read_bytes()).hexdigest()
            (root/'probe-verified.json').write_text(json.dumps(receipt));archive.check_probe(root)
            with patch.object(archive,'source_pins',return_value={}):
                with self.assertRaisesRegex(ValueError,'Source differs'):archive.check_probe(root)
            for changed in ('remote/lib/arm64/libkksdk.so','android-auto/split_config.arm64_v8a.apk'):
                path=root/changed;original=path.read_bytes();path.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'Build differs'):archive.check_probe(root)
                path.write_bytes(original)
            receipt.pop('build/hooks.tsv');(root/'probe-verified.json').write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError,'Build differs'):archive.check_probe(root)

    def test_driver_stages_and_probe_failure_block_publication(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=root/'source.zip'
            with zipfile.ZipFile(source,'w') as z:
                z.writestr('helper',b'helper');z.writestr('bootctl',b'bootctl')
            pin=hashlib.sha256(source.read_bytes()).hexdigest()
            with patch.object(driver,'LENGTH',source.stat().st_size),patch.object(driver,'V18',pin),patch.object(driver,'run_stage') as stage:
                driver.build(source,root,root/'fresh',root/'out.zip','device',True)
            self.assertEqual([c.args[0] for c in stage.call_args_list],['framework','remote','android-auto','tests','probe','system','package','copy'])
            def failed(name,*unused):
                if name=='probe':raise RuntimeError('failed probe')
            with patch.object(driver,'LENGTH',source.stat().st_size),patch.object(driver,'V18',pin),patch.object(driver,'run_stage',side_effect=failed) as stage:
                with self.assertRaisesRegex(RuntimeError,'failed probe'):
                    driver.build(source,root,root/'failed',root/'failed.zip','device')
            self.assertEqual([c.args[0] for c in stage.call_args_list],['framework','remote','android-auto','tests','probe'])
            self.assertFalse((root/'failed.zip').exists())

    def test_split_preinstall_preserves_stub_and_rejects_missing_or_duplicate_apks(self):
        stub=b'original signed stub'
        template=Node(None,1,len(stub),stat.S_IFREG|0o644,0,0,
            {'security.selinux':b'u:object_r:system_file:s0'},stub)
        tree={auto.BASE:template,'/my_product/etc/permissions/retained.xml':template.changed(b'<permissions/>'),
              '/unrelated':template.changed(b'keep')}
        with TemporaryDirectory() as td:
            folder=Path(td)
            pins={}
            for name in auto.APKS:
                data=name.encode();(folder/name).write_bytes(data);pins[name]=hashlib.sha256(data).hexdigest()
            receipt={'package':auto.PACKAGE,'apks':pins,'certificate':auto.CERT,
                'files':{name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in pins}}
            (folder/'verified.json').write_text(json.dumps(receipt))
            with patch.object(auto,'APKS',pins),patch.object(auto,'STUB_SHA',hashlib.sha256(stub).hexdigest()):
                changes=auto.assets(tree,folder)
                combined=tree|changes;auto.verify_tree(combined,folder)
                self.assertEqual(combined[auto.BACKUP].read(),stub)
                self.assertEqual(combined[auto.BASE].read(),b'base.apk')
                self.assertEqual(changes[auto.BASE].metadata(),template.metadata())
                self.assertIs(combined['/unrelated'],tree['/unrelated'])
                self.assertTrue(tree.keys()<=combined.keys())
                self.assertEqual(auto.allowlist(combined),auto.ADDITIONAL)
                with self.assertRaisesRegex(ValueError,'One base APK'):
                    auto.verify_tree(combined|{auto.DEST+'/duplicate.apk':template},folder)
                combined.pop(auto.DEST+'/split_config.en.apk')
                with self.assertRaises(KeyError):auto.verify_tree(combined,folder)
                (folder/'split_config.arm64_v8a.apk').write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'asset changed'):auto.assets(tree,folder)

    def test_identical_file_sharing_preserves_paths_bytes_and_distinct_permissions(self):
        origin=object()
        folder=Node(origin,1,0,stat.S_IFDIR|0o755,0,0,{})
        data=bytes(range(256))*512
        first=Node(origin,2,0,stat.S_IFREG|0o644,0,0,{}).changed(data)
        other=replace(first,nid=3)
        restricted=replace(first,nid=4,mode=stat.S_IFREG|0o600)
        tree={'/':folder,'/one':first,'/two':other,'/restricted':restricted}
        with TemporaryDirectory() as td:
            root=Path(td);source=root/'source.img';target=root/'target.img'
            pack(tree,source);baseline=Image(source);combined=dict(baseline)
            self.assertNotEqual(baseline['/one'].nid,baseline['/two'].nid)
            sharing=share_identical_files(combined)
            self.assertEqual(sharing,{'/two':'/one'})
            pack(combined,target);result=Image(target);verify(baseline,result)
            self.assertEqual(result['/one'].nid,result['/two'].nid)
            self.assertNotEqual(result['/one'].nid,result['/restricted'].nid)
