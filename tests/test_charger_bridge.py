"""Stock OTG protocol and scoped Settings installation, without a physical write."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import subprocess
from java_sources import source_path


class ChargerBridgeTests(TestCase):
    def test_protocol_scope_and_no_rate_control(self):
        files = {
            'android/util/Log.java': 'package android.util;public class Log {public static int w(String t,String m){return 0;}public static int i(String t,String m){return 0;}}',
            'android/os/Process.java': 'package android.os;public class Process {public static final int SYSTEM_UID=1000;public static int uid=1000;public static int myUid(){return uid;}}',
            'android/os/IInterface.java': 'package android.os;public interface IInterface {IBinder asBinder();}',
            'android/os/IBinder.java': 'package android.os;public interface IBinder {IInterface queryLocalInterface(String descriptor);}',
            'android/os/Binder.java': '''package android.os;public class Binder implements IBinder {
private String descriptor;private IInterface owner;
public void attachInterface(IInterface owner,String descriptor){this.owner=owner;this.descriptor=descriptor;}
public IInterface queryLocalInterface(String value){return value.equals(descriptor)?owner:null;}}''',
            'android/os/ServiceManager.java': '''package android.os;public class ServiceManager {
public static java.util.Map<String,IBinder> sCache=new java.util.HashMap<>();public static boolean declared;
public static boolean isDeclared(String value){return declared;} }''',
            'android/os/SystemProperties.java': '''package android.os;public class SystemProperties {
public static String device="ishtar";public static String get(String key,String fallback){if(!key.equals("ro.product.odm.device"))throw new AssertionError(key);return device;} }''',
            'android/os/Looper.java': 'package android.os;public class Looper {public static void prepareMainLooper(){throw new AssertionError("phone-only");}}',
            'android/content/pm/ApplicationInfo.java': 'package android.content.pm;public class ApplicationInfo {public int uid=1000;public String sourceDir;}',
            'android/content/Context.java': '''package android.content;public class Context {
public static final int CONTEXT_INCLUDE_CODE=1,CONTEXT_IGNORE_SECURITY=2;
public android.content.pm.ApplicationInfo info=new android.content.pm.ApplicationInfo();public String pkg="com.android.settings";
public String getPackageName(){return pkg;}public android.content.pm.ApplicationInfo getApplicationInfo(){return info;}
public android.content.res.Resources getResources(){return new android.content.res.Resources();}
public ClassLoader getClassLoader(){return getClass().getClassLoader();}public Context createPackageContext(String name,int flags){throw new AssertionError();}}''',
            'android/content/res/Resources.java': '''package android.content.res;public class Resources {
public static class NotFoundException extends RuntimeException {}
public String pkg="com.android.settings",entry="device_wired_charging";
public int getIdentifier(String name,String kind,String pkg){return 1;}
public String getResourcePackageName(int id){return pkg;}public String getResourceEntryName(int id){return entry;}
public String getString(int id,Object... args){throw new AssertionError("phone-only");}}''',
            'android/app/Application.java': 'package android.app;public class Application {public static String process="com.android.settings";public static String getProcessName(){return process;}}',
            'dalvik/system/PathClassLoader.java': 'package dalvik.system;public class PathClassLoader extends ClassLoader {public PathClassLoader(String p,ClassLoader c){super(c);}}',
            'vendor/oplus/hardware/charger/ICharger.java': '''package vendor.oplus.hardware.charger;
public interface ICharger extends android.os.IInterface {int getPsyOtgSwitch();int getPsyOtgOnline();int setPsyOtgSwitch(String value);int getInterfaceVersion();}''',
            'android/os/IHwBinder.java': 'package android.os;public interface IHwBinder {void transact(int code,HwParcel q,HwParcel r,int flags);}',
            'android/os/HwParcel.java': '''package android.os;public class HwParcel {
public String token;public java.util.List<String> args=new java.util.ArrayList<>();public Object result;public boolean released,temporary;
public HwParcel(){HwBinder.parcels.add(this);}public void writeInterfaceToken(String s){token=s;}public void writeString(String s){args.add(s);}
public String readString(){return (String)result;}public int readInt32(){return (Integer)result;}public void verifySuccess(){}
public void release(){released=true;}public void releaseTemporaryStorage(){temporary=true;} }''',
            'android/os/HwBinder.java': '''package android.os;public class HwBinder {
public static String state="0";public static int writes;public static java.util.List<HwParcel> parcels=new java.util.ArrayList<>();
public static IHwBinder getService(String iface,String instance,boolean retry){
if(!iface.equals("vendor.xiaomi.hardware.micharge@1.0::IMiCharge")||!instance.equals("default")||retry)throw new AssertionError("HIDL lookup");
return (code,q,r,flags)->{if(flags!=0||!iface.equals(q.token))throw new AssertionError("HIDL token");
if(code==47){if(q.args.size()!=1)throw new AssertionError("read payload");String key=q.args.get(0);
 if(key.equals("otg_ui_support"))r.result="1";else if(key.equals("cid_status"))r.result="0";else if(key.equals("cc_toggle"))r.result=state;else throw new AssertionError(key);}
else if(code==46){if(q.args.size()!=2||!q.args.get(0).equals("cc_toggle")||!(q.args.get(1).equals("0")||q.args.get(1).equals("1")))throw new AssertionError("Only OTG write permitted");state=q.args.get(1);writes++;r.result=0;}
else throw new AssertionError("Charging opcode not permitted: "+code);};} }''',
            'android/os/ChargerProtocolCheck.java': '''package android.os;import android.content.Context;import java.lang.reflect.*;
public class ChargerProtocolCheck {
static void check(boolean ok){if(!ok)throw new AssertionError();}
public static void main(String[] ignored)throws Exception {
Context context=new Context();IBinder retained=new Binder();ServiceManager.sCache.put("retained",retained);
for(String pkg:new String[]{"other","com.android.settings.other","com.android.settings"})
 for(String process:new String[]{null,"other","com.android.settings.other","com.android.settings","com.android.settings:background"})
  for(int uid:new int[]{1000,10001})for(int appUid:new int[]{1000,10001}){
   ServiceManager.sCache.remove(IshtarCharger.SERVICE);context.pkg=pkg;context.info.uid=appUid;
   Process.uid=uid;android.app.Application.process=process;IshtarCharger.attach(context);
   boolean allowed=pkg.equals("com.android.settings")&&process!=null&&(process.equals("com.android.settings")||process.equals("com.android.settings:background"))&&uid==1000&&appUid==1000;
   check(ServiceManager.sCache.containsKey(IshtarCharger.SERVICE)==allowed);
   check(ServiceManager.sCache.get("retained")==retained);
 }
context.pkg="com.android.settings";context.info.uid=Process.uid=1000;android.app.Application.process="com.android.settings";
ServiceManager.sCache.clear();ServiceManager.declared=true;IshtarCharger.attach(context);check(ServiceManager.sCache.isEmpty());
ServiceManager.declared=false;ServiceManager.sCache.put(IshtarCharger.SERVICE,retained);IshtarCharger.attach(context);check(ServiceManager.sCache.get(IshtarCharger.SERVICE)==retained);
ServiceManager.sCache.clear();IshtarCharger.attach(context);
IBinder binder=ServiceManager.sCache.get(IshtarCharger.SERVICE);Object api=binder.queryLocalInterface(IshtarCharger.API);
Class<?> type=Class.forName(IshtarCharger.API);check(type.getMethod("asBinder").invoke(api)==binder);
check(type.getMethod("getPsyOtgSwitch").invoke(api).equals(0));
check(type.getMethod("setPsyOtgSwitch",String.class).invoke(api,"1").equals(0));check(HwBinder.writes==1&&type.getMethod("getPsyOtgSwitch").invoke(api).equals(1));
check(type.getMethod("setPsyOtgSwitch",String.class).invoke(api,"0").equals(0));check(HwBinder.writes==2);
try{type.getMethod("getInterfaceVersion").invoke(api);throw new AssertionError();}catch(InvocationTargetException expected){check(expected.getCause() instanceof UnsupportedOperationException);}
SystemProperties.device="other";check(IshtarCharger.getConfig(2,"",0)==null);SystemProperties.device="ishtar";
check(IshtarCharger.getConfig(2,"",0).equals("90")&&HwBinder.writes==2);
android.content.res.Resources resources=new android.content.res.Resources();
check(IshtarCharger.label(resources,1,"90W SuperVOOC").equals("90 W"));
check(IshtarCharger.label(resources,2,"other").equals("other"));
resources.pkg="other";check(IshtarCharger.label(resources,1,"other").equals("other"));resources.pkg="com.android.settings";
resources.entry="other";check(IshtarCharger.label(resources,1,"other").equals("other"));
IshtarCharger.settingsProcess=false;check(IshtarCharger.label(resources,1,"other").equals("other"));
for(int i=0;i<HwBinder.parcels.size();i+=2){check(HwBinder.parcels.get(i).released&&HwBinder.parcels.get(i).temporary&&HwBinder.parcels.get(i+1).released);}
System.out.println("PASS exact HIDL 46/47 OTG payloads, parcel cleanup, Settings process/UID scope and no charging-rate control");
}}''',
        }
        with TemporaryDirectory() as td:
            work = Path(td)
            paths = []
            for name, body in files.items():
                path = work / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(body)
                paths.append(path)
            subprocess.run(['javac', '--release', '8', '-Xlint:-options', '-d', work,
                            *paths, source_path('IshtarCharger.java', work),
                            Path(__file__).with_name('ChargerBridgeCheck.java')], check=True, capture_output=True)
            for name, args in [('android.os.ChargerBridgeCheck', ['host']), ('android.os.ChargerProtocolCheck', [])]:
                result = subprocess.check_output(['java', '-cp', td, name, *args], text=True)
                self.assertIn('PASS ', result)
