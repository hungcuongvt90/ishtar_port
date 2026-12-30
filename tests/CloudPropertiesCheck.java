package android.app;

import android.content.*;
import android.content.pm.*;
import android.os.*;
import java.lang.reflect.Method;

/** Local VM properties only; no account, restore, network or cloud operation. */
public final class CloudPropertiesCheck {
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    public static void main(String[] args)throws Exception {
        Looper.prepareMainLooper();
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> at=Class.forName("android.app.ActivityThread");Object thread=at.getMethod("systemMain").invoke(null);
        Context context=(Context)at.getMethod("getSystemContext").invoke(thread);
        Class<?> props=Class.forName("android.os.SystemProperties");
        Method one=props.getMethod("get",String.class),two=props.getMethod("get",String.class,String.class);
        String region=(String)one.invoke(null,"persist.sys.oplus.region");
        String device=(String)one.invoke(null,"ro.product.device");
        ApplicationInfo info=new ApplicationInfo(context.getPackageManager().getApplicationInfo(IshtarAppFixes.CLOUD,0));
        info.uid=android.os.Process.myUid()+1;IshtarAppFixes.beforeBind(info,IshtarAppFixes.CLOUD);
        check(IshtarAppFixes.cloudProperty("persist.sys.oplus.region")==null,"Cloud UID rejection");
        info.uid=android.os.Process.myUid();IshtarAppFixes.beforeBind(info,IshtarAppFixes.CLOUD+"other");
        check(IshtarAppFixes.cloudProperty("persist.sys.oplus.region")==null,"Cloud process rejection");
        ApplicationInfo changed=new ApplicationInfo(info);changed.sourceDir="/does/not/exist.apk";
        IshtarAppFixes.beforeBind(changed,IshtarAppFixes.CLOUD);
        check(IshtarAppFixes.cloudProperty("persist.sys.oplus.region")==null,"unknown client hash rejection");
        check(one.invoke(null,"persist.sys.oplus.region").equals(region),"region preserved before matching client");
        IshtarAppFixes.beforeBind(info,IshtarAppFixes.CLOUD+":worker");
        for(String key:new String[]{"persist.sys.oplus.region","ro.oplus.pipeline.region","ro.vendor.oplus.regionmark","ro.vendor.oplus.euex.country"})
            check(one.invoke(null,key).equals("CN")&&two.invoke(null,key,"fallback").equals("CN"),"both real property overloads "+key);
        check(IshtarAppFixes.cloudProperty(null)==null&&IshtarAppFixes.cloudProperty("ro.product.device")==null,"unknown helper keys defer");
        check(one.invoke(null,"ro.product.device").equals(device),"ordinary property preserved");
        check(one.invoke(null,"ishtar.test.absent").equals("")&&two.invoke(null,"ishtar.test.absent","fallback").equals("fallback"),"native default preserved");
        System.out.println("PASS real SystemProperties overloads: exact bundled CN client, UID/process rejection, four local routing keys and native fallback");
        System.exit(0);
    }
}
