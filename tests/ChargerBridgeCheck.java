package android.os;

import android.content.Context;
import java.lang.reflect.*;
import java.util.*;

/** Real signed Settings and patched server paths, with every HAL call recorded. */
public final class ChargerBridgeCheck {
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    static final class Recording implements IshtarCharger.Backend {
        String support="1",state="0",online="0";int writes,reads,result;boolean fail,unchanged;
        public String read(String key)throws Exception {
            reads++;if(fail)throw new Exception("expected");
            if(key.equals("otg_ui_support"))return support;
            if(key.equals("cc_toggle"))return state;
            if(key.equals("cid_status"))return online;
            throw new AssertionError("Unmapped key: "+key);
        }
        public int write(String key,String value)throws Exception {
            check(key.equals("cc_toggle")&&(value.equals("0")||value.equals("1")),"only stock OTG control is writable");
            writes++;if(fail)throw new Exception("expected");
            if(result==0&&!unchanged)state=value;
            return result;
        }
    }
    public static void main(String[] args)throws Exception {
        IshtarCharger.Backend previous=IshtarCharger.backend;Recording hardware=new Recording();
        try{
            IshtarCharger.backend=hardware;
            for(int flag:new int[]{-1,0,1,3,5,21,Integer.MAX_VALUE})
                check(IshtarCharger.getConfig(flag,"",0)==null,"unknown configuration defers");
            for(String value:new String[]{null,"0","1"," ","90"})
                check(IshtarCharger.getConfig(2,value,0)==null,"only exact specification request");
            check(IshtarCharger.getConfig(2,"",1)==null,"unrelated caller defers");
            check("90".equals(IshtarCharger.getConfig(2,"",0)),"ishtar rated wired specification");
            check(hardware.reads==0&&hardware.writes==0,"specification never calls charging hardware");
            for(String invalid:new String[]{null,"","01","-1","2","1\n"," 1"})
                check(!IshtarCharger.setSwitch(invalid),"invalid OTG value rejected");
            check(hardware.reads==0&&hardware.writes==0,"invalid input never reaches hardware");
            check(IshtarCharger.otgSwitch()==0&&IshtarCharger.online()==0,"stock switch/status reads");
            check(IshtarCharger.setSwitch("1")&&hardware.writes==1&&IshtarCharger.otgSwitch()==1,"stock enable with readback");
            hardware.online="1";
            check(!IshtarCharger.setSwitch("0")&&hardware.writes==1,"connected USB/Android Auto session retained");
            check(IshtarCharger.setSwitch("1")&&hardware.writes==1,"matching state never rewritten");
            hardware.online="-1";check(!IshtarCharger.setSwitch("0")&&hardware.writes==1,"unknown connection never changed");
            hardware.online="0";hardware.result=-1;
            check(!IshtarCharger.setSwitch("0"),"HAL rejection is failure");
            hardware.result=0;hardware.unchanged=true;
            check(!IshtarCharger.setSwitch("0"),"unconfirmed write is failure");
            hardware.unchanged=false;check(IshtarCharger.setSwitch("0"),"confirmed disable");
            int writes=hardware.writes;
            for(String support:new String[]{null,"","0","-1","true","1\n"}){
                hardware.support=support;
                check(IshtarCharger.otgSwitch()==-1&&IshtarCharger.online()==-1&&!IshtarCharger.setSwitch("1"),"unsupported OTG unavailable");
            }
            check(hardware.writes==writes,"unsupported device never written");
            hardware.support="1";hardware.fail=true;
            check(IshtarCharger.otgSwitch()==-1&&IshtarCharger.online()==-1&&!IshtarCharger.setSwitch("1"),"HAL failures contained");
            hardware.fail=false;
            IshtarCharger.NativeBackend nativeClient=new IshtarCharger.NativeBackend();
            for(String key:new String[]{null,"","../cc_toggle","input_suspend","night_charging","power_max","constant_charge_current_max"}){
                try{nativeClient.read(key);throw new AssertionError("Unmapped read");}catch(IllegalArgumentException expected){}
                try{nativeClient.write(key,"1");throw new AssertionError("Unmapped write");}catch(IllegalArgumentException expected){}
            }
            try{nativeClient.write("cc_toggle",null);throw new AssertionError("Null write");}catch(IllegalArgumentException expected){}
            try{nativeClient.write("cc_toggle","2");throw new AssertionError("Invalid write");}catch(IllegalArgumentException expected){}
            if(args.length==0||!args[0].equals("host"))signedCallers(hardware);
            System.out.println("PASS OTG capability, connected-session guard, readback, failure handling and read-only specifications; no charging-rate writes");
        }finally{IshtarCharger.backend=previous;}
        System.exit(0);
    }
    static void signedCallers(Recording hardware)throws Exception {
        Looper.prepareMainLooper();
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> at=Class.forName("android.app.ActivityThread");Object thread=at.getMethod("systemMain").invoke(null);
        Context system=(Context)at.getMethod("getSystemContext").invoke(thread);
        // Use the installed package loader, including its declared charger library.
        Context settings=system.createPackageContext("com.android.settings",Context.CONTEXT_INCLUDE_CODE|Context.CONTEXT_IGNORE_SECURITY);
        ClassLoader loader=settings.getClassLoader();
        Field field=Class.forName("android.os.ServiceManager").getDeclaredField("sCache");field.setAccessible(true);
        @SuppressWarnings("unchecked") Map<String,IBinder> cache=(Map<String,IBinder>)field.get(null);
        IBinder before=cache.get(IshtarCharger.SERVICE);
        check(before==null,"no existing Settings charger service shadowed");
        try{
            IshtarCharger.attach(settings);
            check(!cache.containsKey(IshtarCharger.SERVICE),"shell VM cannot install a system-UID facade");
            IshtarCharger.Facade facade=new IshtarCharger.Facade(loader);
            cache.put(IshtarCharger.SERVICE,facade);
            Class<?> charger=loader.loadClass("com.oplus.settings.hardwarenode.Charger");
            Object node=charger.getConstructor().newInstance();
            Field serviceField=charger.getSuperclass().getDeclaredField("mService");serviceField.setAccessible(true);
            check(serviceField.get(node)!=null&&Proxy.isProxyClass(serviceField.get(node).getClass()),"signed Settings actually obtained the local facade");
            hardware.state="0";hardware.online="0";int writes=hardware.writes;
            check(Integer.valueOf(0).equals(charger.getMethod("getPsyOtgSwitch").invoke(node)),"signed Settings switch reaches native adapter");
            charger.getMethod("setPsyOtgSwitch",String.class).invoke(node,"1");
            check(hardware.writes==writes+1&&Integer.valueOf(1).equals(charger.getMethod("getPsyOtgSwitch").invoke(node)),"signed reflective Settings writer and readback");
            hardware.online="1";
            check(Integer.valueOf(1).equals(charger.getMethod("getPsyOtgOnline").invoke(node)),"signed Settings connected status");
            charger.getMethod("setPsyOtgSwitch",String.class).invoke(node,"0");
            check(hardware.writes==writes+1,"signed Settings cannot disrupt connected USB");
            Object local=facade.queryLocalInterface(IshtarCharger.API);
            Class<?> api=loader.loadClass(IshtarCharger.API);
            check(api.getMethod("asBinder").invoke(local)==facade,"local AIDL identity retained");
            check(Integer.valueOf(-1).equals(api.getMethod("setPsyOtgSwitch",String.class).invoke(local,"0")),"original integer failure status retained while connected");
            try{api.getMethod("getInterfaceVersion").invoke(local);throw new AssertionError("Unsupported charger capability");}
            catch(InvocationTargetException expected){check(expected.getCause() instanceof UnsupportedOperationException,"unmapped methods fail explicitly");}
            android.content.res.Resources resources=settings.getResources();
            int resource=resources.getIdentifier("device_wired_charging","string","com.android.settings");
            check(resource!=0,"signed Settings charging resource");
            boolean oldProcess=IshtarCharger.settingsProcess;int oldResource=IshtarCharger.wiredResource;
            try{
                IshtarCharger.wiredResource=resource;IshtarCharger.settingsProcess=true;
                check("90 W".equals(resources.getString(resource,"90")),"rebuilt native resource route removes incorrect SuperVOOC claim");
                IshtarCharger.settingsProcess=false;
                check(!"90 W".equals(resources.getString(resource,"90")),"unrelated processes retain the original resource");
            }finally{IshtarCharger.settingsProcess=oldProcess;IshtarCharger.wiredResource=oldResource;}
        }finally{if(before==null)cache.remove(IshtarCharger.SERVICE);else cache.put(IshtarCharger.SERVICE,before);}
        Class<?> unsafeType=Class.forName("jdk.internal.misc.Unsafe");Object unsafe=unsafeType.getMethod("getUnsafe").invoke(null);
        Class<?> feature=Class.forName("com.android.server.OplusBatteryServiceFeature",true,ClassLoader.getSystemClassLoader());
        Object service=unsafeType.getMethod("allocateInstance",Class.class).invoke(unsafe,feature);
        int reads=hardware.reads,writes=hardware.writes;
        check("90".equals(feature.getMethod("getChgConfig",int.class,String.class,int.class).invoke(service,2,"",0)),"patched server configuration path");
        check(hardware.reads==reads&&hardware.writes==writes,"server specification path is metadata only");
        System.out.println("PASS signed ColorOS Charger reflection, local AIDL facade, rebuilt battery specification endpoint and unchanged connected USB state");
    }
}
