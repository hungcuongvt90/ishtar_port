package android.app;

import android.content.*;
import android.content.pm.PackageInfo;
import android.os.Build;
import android.os.Looper;
import dalvik.system.PathClassLoader;
import java.io.File;
import java.lang.reflect.*;
import java.util.*;
import java.util.concurrent.*;

/** Runs in an isolated shell process against synthetic preferences. */
public final class AppFixesCheck {
    static void check(boolean ok,String why) { if (!ok) throw new AssertionError(why); }
    static void identity() throws Exception {
        String model=Build.MODEL,device=Build.DEVICE,brand=Build.BRAND;
        String fingerprint=Build.FINGERPRINT,release=Build.VERSION.RELEASE;
        int api=Build.VERSION.SDK_INT;
        String[] abi=Build.SUPPORTED_ABIS.clone();
        check(!IshtarAppFixes.photos("other","other"),"unrelated app");
        check(!IshtarAppFixes.photos(IshtarAppFixes.PHOTOS,IshtarAppFixes.PHOTOS+".other"),"process prefix");
        check(!IshtarAppFixes.photos("other",IshtarAppFixes.PHOTOS),"package mismatch");
        check(model.equals(Build.MODEL) && device.equals(Build.DEVICE) && brand.equals(Build.BRAND),"other apps preserved");
        check(IshtarAppFixes.photos(IshtarAppFixes.PHOTOS,IshtarAppFixes.PHOTOS),"Photos primary");
        check("Pixel".equals(Build.MODEL) && "sailfish".equals(Build.DEVICE) && "sailfish".equals(Build.PRODUCT),"Pixel identity");
        check("Google".equals(Build.MANUFACTURER) && "google".equals(Build.BRAND),"Pixel manufacturer");
        check(api==Build.VERSION.SDK_INT && release.equals(Build.VERSION.RELEASE)  && Arrays.equals(abi,Build.SUPPORTED_ABIS),"OS and ABI preserved");
        check(IshtarAppFixes.photos(IshtarAppFixes.PHOTOS,IshtarAppFixes.PHOTOS+":worker"),"Photos worker");
        check("google/sailfish/sailfish:10/QP1A.191005.007.A3/5972272:user/release-keys".equals(Build.FINGERPRINT),"Pixel fingerprint");
        for (String flag:new String[]{"com.google.android.apps.photos.NEXUS_PRELOAD","com.google.android.apps.photos.nexus_preload",
                "com.google.android.feature.PIXEL_EXPERIENCE","com.google.android.apps.photos.PIXEL_PRELOAD",
                "com.google.android.apps.photos.PIXEL_2016_PRELOAD"}) check(IshtarAppFixes.photoFeature(flag)==1,"2016 feature "+flag);
        for (int year=2017;year<=2025;year++) {
            check(IshtarAppFixes.photoFeature("com.google.android.feature.PIXEL_"+year+"_EXPERIENCE")==0,"later generation");
            if (year>=2019) check(IshtarAppFixes.photoFeature("com.google.android.feature.PIXEL_"+year+"_MIDYEAR_EXPERIENCE")==0,"later midyear");
        }
        check(IshtarAppFixes.photoFeature(null)==-1 && IshtarAppFixes.photoFeature("android.hardware.camera")==-1,"defer normal features");
        System.out.println("PASS complete Pixel feature enable/block/defer profile");
        check(!IshtarAppFixes.process(IshtarAppFixes.CLOUD,IshtarAppFixes.CLOUD+"other",IshtarAppFixes.CLOUD),"Cloud process prefix");
        System.out.println("PASS isolated Photos Pixel, sailfish, Google, google identity with original API, release and ABIs");
        System.out.println("PASS unrelated packages and process prefixes retain the original identity");
    }
    static void cloud(Context shell,File directory) throws Exception {
        String pkg=IshtarAppFixes.CLOUD;
        PackageInfo info=shell.getPackageManager().getPackageInfo(pkg,0);
        String source=info.applicationInfo.sourceDir;
        ClassLoader cloud=new PathClassLoader(source,AppFixesCheck.class.getClassLoader());
        Object logger=cloud.loadClass("z.b").getConstructor(String.class).newInstance("ARouter::");
        int loggerFields=0;
        for (Field field:cloud.loadClass("x.a").getDeclaredFields()) {
            if (Modifier.isStatic(field.getModifiers()) && field.getType().getName().equals("com.alibaba.android.arouter.facade.template.ILogger")) {
                field.setAccessible(true);
                field.set(null,logger);
                loggerFields++;
            }
        }
        check(loggerFields==1,"actual router logger initialized");
        String present="com.alibaba.android.arouter.routes.ARouter$$Providers$$cloud_lv4_router";
        String missing="com.alibaba.android.arouter.routes.ARouter$$Providers$$cloud_lv2_expapi";
        Class.forName(present,false,cloud);
        try { Class.forName(missing,false,cloud);throw new AssertionError("missing route exists"); }
        catch (ClassNotFoundException expected) {}
        Constructor<?> make=Class.forName("android.app.SharedPreferencesImpl").getDeclaredConstructor(File.class,int.class);
        make.setAccessible(true);
        SharedPreferences prefs=(SharedPreferences)make.newInstance(new File(directory,"router-test.xml"),0);
        prefs.edit().putStringSet("ROUTER_MAP",new HashSet<>(Arrays.asList(missing)))
                .putString("LAST_VERSION_NAME",info.versionName).putInt("LAST_VERSION_CODE",info.versionCode)
                .putString("unrelated_sentinel","preserve").commit();
        check(IshtarAppFixes.stale(prefs.getAll(),cloud),"stale route detection");
        ThreadPoolExecutor pool=new ThreadPoolExecutor(1,2,1,TimeUnit.SECONDS,new LinkedBlockingQueue<Runnable>());
        Context wrapper=new ContextWrapper(shell) {
            public String getPackageName() { return pkg; }
            public ClassLoader getClassLoader() { return cloud; }
            public SharedPreferences getSharedPreferences(String name,int mode) {
                check(IshtarAppFixes.ROUTER.equals(name),"unexpected preference file");
                return prefs;
            }
        };
        Method init=cloud.loadClass("w.c").getMethod("d",Context.class,ThreadPoolExecutor.class);
        try {
            try { init.invoke(null,wrapper,pool);throw new AssertionError("expected old cache failure"); }
            catch (InvocationTargetException error) {
                check(error.getCause().toString().contains("cloud_lv2_expapi"),"original routing crash");
            }
            check(IshtarAppFixes.repair(prefs,cloud),"repair committed");
            check("preserve".equals(prefs.getString("unrelated_sentinel",null)),"unrelated data preserved");
            check(!prefs.contains("ROUTER_MAP") && !prefs.contains("LAST_VERSION_NAME") && !prefs.contains("LAST_VERSION_CODE"),"rebuild requested");
            init.invoke(null,wrapper,pool);
            Set<String> rebuilt=prefs.getStringSet("ROUTER_MAP",Collections.emptySet());
            check(!rebuilt.isEmpty() && !rebuilt.contains(missing) && rebuilt.contains(present),"CN routes were rebuilt from the actual APK");
            check(!IshtarAppFixes.stale(prefs.getAll(),cloud),"new routes are valid");
            check(!IshtarAppFixes.repair(prefs,cloud),"migration idempotent");
            check("preserve".equals(prefs.getString("unrelated_sentinel",null)),"sentinel after init");
            System.out.println("PASS reproduced CN Cloud routing crash and initialized the actual router after targeted cache migration");
            System.out.println("PASS Cloud cache rebuild, unrelated keys preserved and valid cache untouched");
        } finally { pool.shutdownNow(); }
    }
    public static void main(String[] args) {
        try {
            Looper.prepareMainLooper();
            Class<?> mem=Class.forName("com.android.internal.os.ApplicationSharedMemory");
            mem.getMethod("setInstance",mem).invoke(null,mem.getMethod("create").invoke(null));
            Class<?> at=Class.forName("android.app.ActivityThread");
            Object thread=at.getMethod("systemMain").invoke(null);
            Context context=(Context)at.getMethod("getSystemContext").invoke(thread);
            cloud(context.createPackageContext("com.android.shell",0),new File(args[0]));
            identity();
            System.exit(0);
        } catch (Throwable error) { error.printStackTrace();System.exit(1); }
    }
}
