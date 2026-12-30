package android.app;

import android.content.*;
import android.content.pm.*;
import android.os.*;
import java.lang.reflect.*;

/** Actual Instrumentation construction and both real PackageManager entry points. */
public final class PhotosEarlyCheck {
    static void check(boolean ok,String why) {if(!ok)throw new AssertionError(why);}
    public static void main(String[] args)throws Exception {
        Looper.prepareMainLooper();
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> at=Class.forName("android.app.ActivityThread");
        Object thread=at.getMethod("systemMain").invoke(null);
        Context shell=((Context)at.getMethod("getSystemContext").invoke(thread)).createPackageContext("com.android.shell",0);
        PackageManager pm=shell.getPackageManager();String original=Build.MODEL;
        boolean camera=pm.hasSystemFeature("android.hardware.camera");
        check(IshtarAppFixes.photoFeature("com.google.android.feature.PIXEL_EXPERIENCE")==-1,"unrelated feature scope");
        ApplicationInfo info=new ApplicationInfo(shell.getApplicationInfo());
        info.packageName=IshtarAppFixes.PHOTOS;info.processName=info.packageName;info.uid=android.os.Process.myUid()+1;
        IshtarAppFixes.beforeBind(info,info.processName);
        check(Build.MODEL.equals(original)&&IshtarAppFixes.photoFeature("com.google.android.feature.PIXEL_EXPERIENCE")==-1,"UID rejection");
        info.uid=android.os.Process.myUid();
        IshtarAppFixes.beforeBind(null,info.processName);
        IshtarAppFixes.beforeBind(info,info.processName+".wrong");
        check(Build.MODEL.equals(original)&&IshtarAppFixes.photoFeature("com.google.android.feature.PIXEL_EXPERIENCE")==-1,"null and process rejection");
        Class<?> data=Class.forName("android.app.ActivityThread$AppBindData");
        Constructor<?> make=data.getDeclaredConstructor();make.setAccessible(true);Object bound=make.newInstance();
        for(String key:new String[]{"appInfo","processName"}) {Field f=data.getDeclaredField(key);f.setAccessible(true);f.set(bound,key.equals("appInfo")?info:info.processName);}
        Field field=at.getDeclaredField("mBoundApplication");field.setAccessible(true);field.set(thread,bound);
        Context fake=new ContextWrapper(shell) {
            public String getPackageName(){return IshtarAppFixes.PHOTOS;}
            public ApplicationInfo getApplicationInfo(){return info;}
        };
        Application app=new Instrumentation().newApplication(PhotosEarlyCheck.class.getClassLoader(),
            "android.app.PhotosEarlyApplication",fake);
        check(app.getClass().getField("initializedModel").get(null).equals("Pixel"),"identity before static initializer");
        check(app.getClass().getField("constructedDevice").get(app).equals("sailfish"),"identity before constructor");
        check(app.getClass().getField("initializedFingerprint").get(null).equals(Build.FINGERPRINT)
            && Build.FINGERPRINT.startsWith("google/sailfish/sailfish:10/"),"early fingerprint");
        for(String key:new String[]{"com.google.android.apps.photos.NEXUS_PRELOAD","com.google.android.apps.photos.nexus_preload",
                "com.google.android.feature.PIXEL_EXPERIENCE","com.google.android.apps.photos.PIXEL_PRELOAD","com.google.android.apps.photos.PIXEL_2016_PRELOAD"})
            check(pm.hasSystemFeature(key)&&pm.hasSystemFeature(key,0)&&pm.hasSystemFeature(key,99),"both real enabled overloads "+key);
        for(int year=2017;year<=2025;year++) {
            String key="com.google.android.feature.PIXEL_"+year+"_EXPERIENCE";
            check(!pm.hasSystemFeature(key)&&!pm.hasSystemFeature(key,0),"both real blocked overloads");
        }
        check(pm.hasSystemFeature("android.hardware.camera")==camera,"ordinary feature fallback");
        check(!pm.hasSystemFeature("ishtar.test.absent")&&!pm.hasSystemFeature("ishtar.test.absent",123),"unknown feature fallback");
        System.out.println("PASS actual Instrumentation static initializer/constructor, Photos UID/process scope and both real PM overloads");
        System.exit(0);
    }
}
