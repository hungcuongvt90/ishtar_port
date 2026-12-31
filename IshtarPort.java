import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Canonical source for every ishtar runtime helper and host DEX patcher.
 * Edit only this file. Former standalone files are archived with checksums
 * under references/standalone-java; temporary units stay in the build directory.
 *
 * Android package boundaries and package-private access must stay intact.
 * Usage: java --source 21 IshtarPort.java --dump
 *        java --source 21 IshtarPort.java --export NEW_DIRECTORY
 */
public final class IshtarPort {
    private static Map<String, String> sources() {
        Map<String, String> units = new LinkedHashMap<>();
        // ===== FodChecks.java =====
        units.put("FodChecks.java", """
package com.android.server;

import android.os.HwBinder;
import android.os.SystemProperties;
import android.view.Surface;
import android.view.SurfaceControl;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Objects;
import java.util.function.LongSupplier;

/** Host-only checks for the optical engine. No Android service is reachable here. */
final class FodChecks {
    private static final Object CLIENT = new Object();
    private static void startEnroll() {
        IshtarFodEngine.beforeStart(CLIENT);
        IshtarFodEngine.onEnrollStart(CLIENT);
    }
    private static void startAuth() {
        IshtarFodEngine.beforeStart(CLIENT);
        IshtarFodEngine.onAuthStart(CLIENT);
    }
    private static void checkLifecycle() {
        reset();
        settings();
        IshtarFodEngine.beforeStart(CLIENT);
        IshtarFodEngine.onEnrollError(CLIENT);
        IshtarFodEngine.onEnrollStart(CLIENT);
        IshtarFodEngine.beforeStart(CLIENT);
        IshtarFodEngine.onAuthError(CLIENT);
        IshtarFodEngine.onAuthStart(CLIENT);
        expect();
        startAuth();
        IshtarFodEngine.afterAuth(CLIENT, false);
        IshtarFodEngine.afterAuth(new Object(), true);
        expect("4/3", "7/0", "1/1");
        IshtarFodEngine.afterAuth(CLIENT, true);
        expect("4/3", "7/0", "1/1", "4/4", "1/0");
        equal(Surface.released, 1);
    }
    private static long clock = 1_000_000_000L;
    private static final LongSupplier TIME = () -> clock;

    private static void equal(Object a, Object b) {
        if (!Objects.equals(a, b)) throw new AssertionError(a + " != " + b);
    }

    private static List<String> commands() {
        return new ArrayList<>(HwBinder.commands);
    }

    private static void expect(String... values) {
        equal(commands(), Arrays.asList(values));
    }

    private static void reset() {
        // Close any session a previous check deliberately left behind before
        // clearing the recording counters.
        IshtarFodEngine.onEnrollStop(CLIENT);
        IshtarFodEngine.onAuthStop(CLIENT);
        HwBinder.commands.clear();
        HwBinder.reject.clear();
        HwBinder.denied = false;
        SurfaceControl.created = 0;
        SurfaceControl.released = 0;
        Surface.released = 0;
        Surface.valid = true;
        Surface.icons = Surface.scans = 0;
        Surface.failDraw = false;
        SystemProperties.values.clear();
        SystemProperties.values.put("ro.product.odm.device", "ishtar");
        SystemProperties.values.put("persist.vendor.sys.fp.vendor", "goodix_fod");
        SystemProperties.values.put("ro.hardware.fp.fod", "true");
        SystemProperties.values.put("ro.hardware.fp.fod.touch.ctl.version", "2.0");
        SystemProperties.values.put("persist.vendor.sys.fp.fod.location.X_Y", "597,2418");
        SystemProperties.values.put("persist.vendor.sys.fp.fod.size.width_height", "246,246");
        clock = 1_000_000_000L;
    }

    private static int count(String value) {
        int total = 0;
        for (String command : HwBinder.commands) if (command.equals(value)) total++;
        return total;
    }

    private static void settings() {
        IshtarFodEngine.nano = TIME;
    }

    private static void checkIndicator() {
        reset();
        settings();
        startAuth();
        equal(Surface.icons, 1);
        IshtarFodEngine.onAcquired(new Object(), 6, 22);
        IshtarFodEngine.onAcquired(CLIENT, 6, 20);
        IshtarFodEngine.onAcquired(CLIENT, 0, 22);
        equal(Surface.scans, 0);
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        equal(Surface.scans, 1);
        IshtarFodEngine.onAcquired(CLIENT, 6, 23);
        equal(Surface.icons, 2);
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        IshtarFodEngine.afterAuth(CLIENT, false);
        equal(Surface.icons, 3);
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        clock += 1_600_000_000L;
        IshtarFodEngine.sweep();
        equal(Surface.icons, 4);
        equal(Surface.scans, 3);
        Surface.failDraw = true;
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        Surface.failDraw = false;
        expect("4/3", "7/0", "1/1");
        IshtarFodEngine.afterAuth(CLIENT, true);
        IshtarFodEngine.onAcquired(CLIENT, 6, 23);
        equal(Surface.icons, 4);
        equal(Surface.released, 1);
        reset();
        startEnroll();
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        IshtarFodEngine.onEnrollResult(CLIENT, 7);
        equal(Surface.icons, 2);
        equal(Surface.scans, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
    }

    private static void checkEnrollment() {
        reset();
        settings();
        startEnroll();
        expect("4/1", "7/0", "1/1");
        equal(SurfaceControl.created, 1);
        equal(SurfaceControl.released, 0);
        equal(SurfaceControl.name, "gxzw_anim");
        equal(SurfaceControl.width, 246);
        equal(SurfaceControl.height, 246);
        equal(SurfaceControl.x, 597f);
        equal(SurfaceControl.y, 2418f);
        IshtarFodEngine.onEnrollResult(CLIENT, 2);
        expect("4/1", "7/0", "1/1");
        IshtarFodEngine.onEnrollResult(CLIENT, 0);
        expect("4/1", "7/0", "1/1", "4/2", "1/0");
        equal(Surface.released, 1);
        equal(SurfaceControl.released, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
        IshtarFodEngine.onEnrollError(CLIENT);
        expect("4/1", "7/0", "1/1", "4/2", "1/0");
    }

    private static void checkAuthentication() {
        reset();
        settings();
        startAuth();
        expect("4/3", "7/0", "1/1");
        startAuth();
        expect("4/3", "7/0", "1/1");
        IshtarFodEngine.onAuthStop(CLIENT);
        expect("4/3", "7/0", "1/1", "4/4", "1/0");
        equal(Surface.released, 1);
        IshtarFodEngine.onAuthStop(CLIENT);
        expect("4/3", "7/0", "1/1", "4/4", "1/0");
    }

    private static void checkHandover() {
        reset();
        settings();
        startEnroll();
        startAuth();
        expect("4/1", "7/0", "1/1", "4/2", "1/0", "4/3", "7/0", "1/1");
        equal(SurfaceControl.created, 2);
        equal(Surface.released, 1);
        IshtarFodEngine.onAuthError(CLIENT);
        expect("4/1", "7/0", "1/1", "4/2", "1/0", "4/3", "7/0", "1/1", "4/4", "1/0");
    }

    private static void checkStartFailure() {
        reset();
        settings();
        HwBinder.reject.add("4/3");
        startAuth();
        expect("4/3");
        equal(Surface.released, 1);
        equal(SurfaceControl.released, 1);
        HwBinder.reject.clear();
        HwBinder.commands.clear();
        startAuth();
        expect("4/3", "7/0", "1/1");
        IshtarFodEngine.onAuthStop(CLIENT);
        expect("4/3", "7/0", "1/1", "4/4", "1/0");
    }

    private static void checkReadinessFailure() {
        reset();
        settings();
        HwBinder.reject.add("1/1");
        startEnroll();
        expect("4/1", "7/0", "1/1", "4/2");
        equal(Surface.released, 1);
        equal(SurfaceControl.released, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
        expect("4/1", "7/0", "1/1", "4/2");
    }

    private static void checkStopFailureStillReleases() {
        reset();
        settings();
        HwBinder.reject.add("4/2");
        startEnroll();
        IshtarFodEngine.onEnrollStop(CLIENT);
        expect("4/1", "7/0", "1/1", "4/2", "1/0");
        equal(Surface.released, 1);
        equal(SurfaceControl.released, 1);
        equal(IshtarFodEngine.supported(), true);
        startEnroll();
        expect("4/1", "7/0", "1/1", "4/2", "1/0", "4/1", "7/0", "1/1");
    }

    private static void checkUnsupportedDevice() {
        reset();
        settings();
        for (String device : new String[]{"ishtar", "ishtar"}) {
            SystemProperties.values.put("ro.product.odm.device", device);
        }
        SystemProperties.values.remove("persist.vendor.sys.fp.vendor");
        startEnroll();
        startAuth();
        expect();
        equal(SurfaceControl.created, 0);
        for (String[] pair : new String[][]{{"ro.product.odm.device", "OP627CL1"},
                {"persist.vendor.sys.fp.vendor", "other"}, {"ro.hardware.fp.fod", "false"},
                {"ro.hardware.fp.fod.touch.ctl.version", "1.0"}}) {
            reset();
            settings();
            SystemProperties.values.put(pair[0], pair[1]);
            startAuth();
            expect();
        }
    }

    private static void checkBadGeometry() {
        for (String[] pair : new String[][]{{"persist.vendor.sys.fp.fod.size.width_height", "246,248"},
                {"persist.vendor.sys.fp.fod.size.width_height", "0,0"},
                {"persist.vendor.sys.fp.fod.size.width_height", "246"},
                {"persist.vendor.sys.fp.fod.size.width_height", "-246,246"},
                {"persist.vendor.sys.fp.fod.size.width_height", "wide,tall"},
                {"persist.vendor.sys.fp.fod.location.X_Y", "597"},
                {"persist.vendor.sys.fp.fod.location.X_Y", "597,-2418"}}) {
            reset();
            settings();
            SystemProperties.values.put(pair[0], pair[1]);
            startEnroll();
            expect();
            equal(SurfaceControl.created, 0);
        }
    }

    private static void checkDeniedBinder() {
        reset();
        settings();
        HwBinder.denied = true;
        startEnroll();
        expect();
        equal(Surface.released, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
        expect();
    }

    private static void checkWatchdogs() {
        reset();
        settings();
        startEnroll();
        clock += 179_000_000_000L;
        IshtarFodEngine.sweep();
        equal(count("4/2"), 0);
        clock += 2_000_000_000L;
        IshtarFodEngine.sweep();
        equal(count("4/2"), 1);
        equal(Surface.released, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
        equal(count("4/2"), 1);

        reset();
        settings();
        startAuth();
        clock += 899_000_000_000L;
        IshtarFodEngine.sweep();
        equal(count("4/4"), 0);
        clock += 2_000_000_000L;
        IshtarFodEngine.sweep();
        equal(count("4/4"), 1);
        equal(Surface.released, 1);

        reset();
        settings();
        startEnroll();
        for (int step = 0; step < 12; step++) {
            clock += 80_000_000_000L;
            IshtarFodEngine.onEnrollResult(CLIENT, 3);
        }
        IshtarFodEngine.sweep();
        equal(count("4/2"), 1);
        equal(Surface.released, 1);
    }

    public static void main(String[] args) {
        checkLifecycle();
        checkIndicator();
        checkEnrollment();
        checkAuthentication();
        checkHandover();
        checkStartFailure();
        checkReadinessFailure();
        checkStopFailureStillReleases();
        checkUnsupportedDevice();
        checkBadGeometry();
        checkDeniedBinder();
        checkWatchdogs();
        for (String line : android.util.Log.lines) {
            if (line.startsWith("e engine stopped") || line.startsWith("e unexpected")) {
                throw new AssertionError("unexpected log " + line);
            }
        }
        System.out.println("fod engine checks passed " + Arrays.toString(HwBinder.commands.toArray()));
    }
}
""");
        // ===== IshtarAppFixes.java =====
        units.put("IshtarAppFixes.java", """
package android.app;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.os.Build;
import android.os.Process;
import android.util.Log;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.Map;
import java.util.Set;
import java.util.Arrays;
import java.util.HashSet;
import java.io.FileInputStream;
import java.io.File;
import java.io.IOException;
import java.security.MessageDigest;

/** Process local device identity and a narrowly scoped CN Cloud cache migration. */
public final class IshtarAppFixes {
    // Xiaomi reports MiuiFaceConstants in the vendor field. Return Android
    // acquired codes; the existing enrollment bridge adds the AIDL offset.
    public static int enrollHelp(int code) {
        switch (code) {
            case 4: return 1;   // poor quality
            case 31: return 2;  // too bright
            case 30: return 3;  // too dark
            case 7: return 4;   // too close
            case 6: return 5;   // too far
            case 9: return 6;   // too high
            case 11: return 7;  // too low
            case 10: return 8;  // too right
            case 8: return 9;   // too left
            case 5: return 11;  // not detected
            case 12: return 14; // comparison failed
            default: return 0;  // no directional hint for other vendor events
        }
    }

    // The owner can opt in per app or for all normal application windows.
    // Leave policy, separate protected surfaces and system windows alone.
    public static void screenshotOption(android.view.Window window, android.view.WindowManager.LayoutParams attrs) {
        if (attrs==null || (attrs.flags & android.view.WindowManager.LayoutParams.FLAG_SECURE)==0
                || attrs.type<1 || attrs.type>99) return;
        try {
            Context context=window.getContext();
            String selected=android.provider.Settings.Secure.getString(context.getContentResolver(),"ishtar_screenshots");
            applyScreenshotOption(attrs,context.getPackageName(),selected);
        } catch (RuntimeException | LinkageError unavailable) { /* retain the requested flags */ }
    }
    static void applyScreenshotOption(android.view.WindowManager.LayoutParams attrs,String pkg,String selected) {
        if ("*".equals(selected) || (selected!=null && selected.equals(pkg)))
            attrs.flags &= ~android.view.WindowManager.LayoutParams.FLAG_SECURE;
    }
    static final String PHOTOS="com.google.android.apps.photos";
    static final String CLOUD="com.heytap.cloud";
    static final String ROUTER="SP_AROUTER_CACHE";
    private static final String TAG="IshtarAppFixes";
    // PixelMask profile and feature-list adaptation, MIT, BaltiApps 2021 and
    // kinginu 2026. Reference commit 8ebeedfad974d60fb8cfe5746b5d4e05cc1d9704.
    // The full notice is shipped at /system/etc/licenses/PixelMask-MIT.txt.
    private static final String[] FIELDS={"MANUFACTURER","BRAND","MODEL","DEVICE","PRODUCT","FINGERPRINT"};
    private static final String[] VALUES={"Google","google","Pixel","sailfish","sailfish",
        "google/sailfish/sailfish:10/QP1A.191005.007.A3/5972272:user/release-keys"};
    private static final Set<String> ENABLED=new HashSet<>(Arrays.asList(
        "com.google.android.apps.photos.NEXUS_PRELOAD",
        "com.google.android.apps.photos.nexus_preload",
        "com.google.android.feature.PIXEL_EXPERIENCE",
        "com.google.android.apps.photos.PIXEL_PRELOAD",
        "com.google.android.apps.photos.PIXEL_2016_PRELOAD"));
    private static final Set<String> BLOCKED=blocked();
    private static volatile boolean photosProcess,cnCloudProcess;
    private static boolean cloudRouteMigration;
    private static boolean photosApplied;
    private static Set<String> blocked() {
        Set<String> out=new HashSet<>();
        for (int year=2017;year<=2025;year++) {
            out.add("com.google.android.feature.PIXEL_"+year+"_EXPERIENCE");
            if (year<=2019) out.add("com.google.android.apps.photos.PIXEL_"+year+"_PRELOAD");
            if (year>=2019) out.add("com.google.android.feature.PIXEL_"+year+"_MIDYEAR_EXPERIENCE");
        }
        return out;
    }
    public static int photoFeature(String name) {
        if (!photosProcess || name==null) return -1;
        return ENABLED.contains(name) ? 1 : BLOCKED.contains(name) ? 0 : -1;
    }
    public static String cloudProperty(String key) {
        if (!cnCloudProcess) return null;
        return "persist.sys.oplus.region".equals(key) || "ro.oplus.pipeline.region".equals(key)
            || "ro.vendor.oplus.regionmark".equals(key) || "ro.vendor.oplus.euex.country".equals(key) ? "CN" : null;
    }
    private static boolean bundledCnCloud(ApplicationInfo info) {
        if (info.sourceDir==null) return false;
        try (FileInputStream stream=new FileInputStream(info.sourceDir)) {
            MessageDigest sha=MessageDigest.getInstance("SHA-256");byte[] buffer=new byte[65536];int count;
            while ((count=stream.read(buffer))!=-1) sha.update(buffer,0,count);
            StringBuilder pin=new StringBuilder();
            for (byte value:sha.digest()) pin.append(String.format(java.util.Locale.ROOT,"%02x",value&255));
            return "6132b43926152116bfd7d6b5e6ab7734581b110c6301cba851f1859fdfbefb89".equals(pin.toString());
        } catch (Exception unavailable) { return false; }
    }
    private static boolean overseasCloudRoute() {
        try {
            Method get=Class.forName("android.os.SystemProperties").getMethod("get",String.class,String.class);
            String region=(String)get.invoke(null,"ro.oplus.pipeline.region","");
            if (region.isEmpty()) region=(String)get.invoke(null,"persist.sys.oplus.region","");
            return !region.isEmpty() && !"CN".equalsIgnoreCase(region) && !"OC".equalsIgnoreCase(region);
        } catch (ReflectiveOperationException | RuntimeException unavailable) { return false; }
    }
    public static void beforeBind(ApplicationInfo info,String name) {
        if (info==null || Process.myUid()!=info.uid) return;
        if (process(info.packageName,name,CLOUD) && !cnCloudProcess && bundledCnCloud(info)) {
            // Read the real ROM route before enabling process-local CN routing.
            cloudRouteMigration=overseasCloudRoute();
            cnCloudProcess=true;
        }
        if (!process(info.packageName,name,PHOTOS)) return;
        photosProcess=true;
        try {
            if (!photosApplied && photos(info.packageName,name)) Log.i(TAG,"Applied Photos Pixel profile and local feature hooks");
        } catch (ReflectiveOperationException | RuntimeException | LinkageError failure) {
            Log.w(TAG,"Photos identity fallback ("+failure.getClass().getSimpleName()+")");
        }
    }
    public static void beforePhotos(Context context) {
        if (context==null) return;
        try { beforeBind(context.getApplicationInfo(),Application.getProcessName()); }
        catch (RuntimeException | LinkageError ignored) { /* attach remains a fallback */ }
    }
    private IshtarAppFixes() {}
    static boolean process(String pkg,String name,String expected) {
        return expected.equals(pkg) && name!=null && (expected.equals(name) || name.startsWith(expected+":"));
    }
    static synchronized boolean photos(String pkg,String process) throws ReflectiveOperationException {
        if (!process(pkg,process,PHOTOS)) return false;
        photosProcess=true;
        Field[] fields=new Field[FIELDS.length];
        Object[] old=new Object[FIELDS.length];
        Object[] bases=new Object[FIELDS.length];
        long[] offsets=new long[FIELDS.length];
        Class<?> type=Class.forName("jdk.internal.misc.Unsafe");
        Object unsafe=type.getMethod("getUnsafe").invoke(null);
        Method base=type.getMethod("staticFieldBase",Field.class);
        Method offset=type.getMethod("staticFieldOffset",Field.class);
        Method put=type.getMethod("putObjectVolatile",Object.class,long.class,Object.class);
        for (int i=0;i<fields.length;i++) {
            fields[i]=Build.class.getDeclaredField(FIELDS[i]);
            fields[i].setAccessible(true);
            old[i]=fields[i].get(null);
            bases[i]=base.invoke(unsafe,fields[i]);
            offsets[i]=((Long)offset.invoke(unsafe,fields[i])).longValue();
        }
        int changed=0;
        try {
            for (;changed<fields.length;changed++) put.invoke(unsafe,bases[changed],offsets[changed],VALUES[changed]);
            for (int i=0;i<fields.length;i++) {
                if (!VALUES[i].equals(fields[i].get(null))) throw new IllegalStateException("Identity write failed");
            }
        } catch (ReflectiveOperationException | RuntimeException e) {
            for (int i=0;i<changed;i++) put.invoke(unsafe,bases[i],offsets[i],old[i]);
            throw e;
        }
        photosApplied=true;return true;
    }
    static boolean stale(Map<String,?> cache,ClassLoader loader) {
        Object value=cache.get("ROUTER_MAP");
        if (value==null) return cache.containsKey("LAST_VERSION_CODE") || cache.containsKey("LAST_VERSION_NAME");
        if (!(value instanceof Set) || ((Set<?>)value).isEmpty()) return true;
        for (Object item:(Set<?>)value) {
            if (!(item instanceof String) || !((String)item).startsWith("com.alibaba.android.arouter.routes.")) return true;
            try { Class.forName((String)item,false,loader); }
            catch (ClassNotFoundException | LinkageError missing) { return true; }
        }
        return false;
    }
    static synchronized boolean repair(SharedPreferences prefs,ClassLoader loader) {
        if (!stale(prefs.getAll(),loader)) return false;
        // Leave every account, consent, database, rule and unrelated key intact.
        boolean done=prefs.edit().remove("ROUTER_MAP").remove("LAST_VERSION_NAME").remove("LAST_VERSION_CODE").commit();
        if (done) Log.i(TAG,"Invalidated incompatible Cloud routing cache");
        return done;
    }
    static synchronized boolean migrateCloudConfig(File files,SharedPreferences state) throws IOException {
        if (state.getBoolean("cn_restore_config_v20",false)) return false;
        File parent=new File(files,"module_configs");
        File current=new File(parent,"full"),saved=new File(parent,"full.ishtar-v20-reference");
        if (!parent.getCanonicalFile().equals(new File(files.getCanonicalFile(),"module_configs"))) return false;
        // This is only the native server rule cache. Preserve backup_config,
        // restore jobs, selections, databases, account tokens and cloud data.
        if (current.exists()) {
            if (!current.isDirectory() || !current.getCanonicalFile().equals(new File(parent.getCanonicalFile(),"full"))
                    || saved.exists() || !current.renameTo(saved)) return false;
        }
        boolean done=state.edit().putBoolean("cn_restore_config_v20",true).commit();
        if (done) Log.i(TAG,"CN restore configuration will refresh; original cache retained");
        return done;
    }
    static void cloudUi(Context context) {
        // OEM homepage visibility gate; do not change Find My activation state.
        SharedPreferences features=context.getSharedPreferences("com.heytap.cloudfeature_status",0);
        if (features.getBoolean("key_home_find_device",true))
            features.edit().putBoolean("key_home_find_device",false).commit();
    }
    public static void before(Context context) {
        if (context==null) return;
        try {
            String pkg=context.getPackageName(),name=Application.getProcessName();
            if (Process.myUid()!=context.getApplicationInfo().uid) return;
            beforePhotos(context);
            if (process(pkg,name,"com.android.settings")) android.os.IshtarCharger.attach(context);
            if ("com.android.settings".equals(pkg) && pkg.equals(name)) IshtarHaptics.attach(context);
            if (cnCloudProcess && process(pkg,name,CLOUD)) {
                repair(context.getSharedPreferences(ROUTER,0),context.getClassLoader());
                if (CLOUD.equals(name)) {
                    cloudUi(context);
                    if (cloudRouteMigration) {
                        try { migrateCloudConfig(context.getFilesDir(),context.getSharedPreferences("ishtar_cn_cloud_compat",0)); }
                        catch (IOException unavailable) { Log.w(TAG,"Cloud configuration migration unavailable"); }
                    }
                }
            }
        } catch (RuntimeException | LinkageError e) {
            Log.w(TAG,"App initialization fallback ("+e.getClass().getSimpleName()+")");
        }
    }
}
""");
        // ===== IshtarCharger.java =====
        units.put("IshtarCharger.java", """
package android.os;

import android.app.Application;
import android.content.Context;
import android.content.res.Resources;
import android.util.Log;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.Map;

/** Stock OTG controls and read-only ishtar specifications; no charging-rate writes. */
public final class IshtarCharger {
    static final String HAL="vendor.xiaomi.hardware.micharge@1.0::IMiCharge";
    static final String API="vendor.oplus.hardware.charger.ICharger";
    static final String SERVICE=API+"/default";
    interface Backend {String read(String key)throws Exception;int write(String key,String value)throws Exception;}
    static Backend backend=new NativeBackend();
    static volatile boolean settingsProcess;
    static volatile int wiredResource;
    private IshtarCharger(){}
    static int bit(String value){return "0".equals(value)?0:"1".equals(value)?1:-1;}
    static boolean supported()throws Exception {return "1".equals(backend.read("otg_ui_support"));}
    static int otgSwitch(){
        try{return supported()?bit(backend.read("cc_toggle")):-1;}
        catch(Exception|LinkageError unavailable){return -1;}
    }
    public static int online(){
        try{return supported()?bit(backend.read("cid_status")):-1;}
        catch(Exception|LinkageError unavailable){return -1;}
    }
    static synchronized boolean setSwitch(String value){
        if(bit(value)<0)return false;
        try{
            if(!supported())return false;
            String before=backend.read("cc_toggle");
            if(bit(before)<0)return false;
            if(value.equals(before))return true;
            // Stock Settings disables this switch while cid_status is 1.
            // Never renegotiate a connected USB/Android Auto session.
            if(!"0".equals(backend.read("cid_status")))return false;
            return backend.write("cc_toggle",value)==0&&value.equals(backend.read("cc_toggle"));
        }catch(Exception|LinkageError unavailable){return false;}
    }
    /** OPPO flag 2 is the phone's rated wired watts, not live negotiated power. */
    public static String getConfig(int flag,String data,int caller){
        if(flag!=2||caller!=0||!"".equals(data))return null;
        try{
            String device=(String)Class.forName("android.os.SystemProperties")
                .getMethod("get",String.class,String.class).invoke(null,"ro.product.odm.device","");
            // Xiaomi 13 Ultra specification: 90 W wired. This is metadata only.
            return "ishtar".equals(device)?"90":null;
        }catch(ReflectiveOperationException|RuntimeException|LinkageError unavailable){return null;}
    }
    /** The donor's specification string says SuperVOOC; ishtar uses Xiaomi charging. */
    public static String label(Resources resources,int id,String original){
        if(!settingsProcess||id==0||id!=wiredResource||resources==null||original==null)return original;
        try{
            return "com.android.settings".equals(resources.getResourcePackageName(id))
                &&"device_wired_charging".equals(resources.getResourceEntryName(id))?"90 W":original;
        }catch(Resources.NotFoundException unavailable){return original;}
    }
    /** A local, unexported facade for the three methods used by signed Settings. */
    static final class Facade extends Binder implements InvocationHandler {
        Facade(ClassLoader loader)throws ReflectiveOperationException {
            Class<?> api=Class.forName(API,false,loader);
            if(!api.isInterface()||!IInterface.class.isAssignableFrom(api))throw new IllegalStateException("Charger interface");
            Object local=Proxy.newProxyInstance(loader,new Class<?>[]{api},this);
            ((Binder)this).attachInterface((IInterface)local,API);
        }
        public Object invoke(Object proxy,Method method,Object[] args){
            String name=method.getName();
            int count=args==null?0:args.length;
            if(method.getDeclaringClass()==Object.class){
                if(name.equals("equals"))return proxy==args[0];
                if(name.equals("hashCode"))return System.identityHashCode(proxy);
                if(name.equals("toString"))return "Ishtar Settings OTG";
            }
            if(name.equals("asBinder")&&count==0)return this;
            if(name.equals("getPsyOtgSwitch")&&count==0&&method.getReturnType()==int.class)return otgSwitch();
            if(name.equals("getPsyOtgOnline")&&count==0&&method.getReturnType()==int.class)return online();
            if(name.equals("setPsyOtgSwitch")&&count==1&&method.getParameterTypes()[0]==String.class
                    &&method.getReturnType()==int.class){
                return setSwitch((String)args[0])?0:-1;
            }
            throw new UnsupportedOperationException("Unmapped charger method: "+name);
        }
    }
    /** Install only in the system-UID Settings package, including its boot process. */
    public static synchronized void attach(Context context){
        if(context==null||Process.myUid()!=Process.SYSTEM_UID||context.getApplicationInfo().uid!=Process.SYSTEM_UID
                ||!"com.android.settings".equals(context.getPackageName()))return;
        String process=Application.getProcessName();
        if(process==null||!(process.equals("com.android.settings")||process.startsWith("com.android.settings:")))return;
        try{
            if(getConfig(2,"",0)==null)return;
            wiredResource=context.getResources().getIdentifier("device_wired_charging","string","com.android.settings");
            settingsProcess=true;
            Class<?> manager=Class.forName("android.os.ServiceManager");
            if((Boolean)manager.getMethod("isDeclared",String.class).invoke(null,SERVICE)||!supported())return;
            Field field=manager.getDeclaredField("sCache");field.setAccessible(true);
            @SuppressWarnings("unchecked") Map<String,IBinder> cache=(Map<String,IBinder>)field.get(null);
            synchronized(cache){
                if(cache.containsKey(SERVICE))return;
                // No service registration, global declaration, APK or signature edit.
                cache.put(SERVICE,new Facade(context.getClassLoader()));
            }
            Log.i("IshtarCharger","Settings OTG uses the stock Xiaomi switch");
        }catch(Exception|LinkageError unavailable){
            Log.w("IshtarCharger","OTG unavailable ("+unavailable.getClass().getSimpleName()+")");
        }
    }
    static final class NativeBackend implements Backend {
        private Object transact(String key,String value)throws Exception {
            boolean write=value!=null;
            if(write?(!"cc_toggle".equals(key)||bit(value)<0)
                    :!("otg_ui_support".equals(key)||"cc_toggle".equals(key)||"cid_status".equals(key)))
                throw new IllegalArgumentException("Unmapped OTG request");
            Object binder=Class.forName("android.os.HwBinder").getMethod("getService",String.class,String.class,boolean.class)
                .invoke(null,HAL,"default",false);
            if(binder==null)return write?Integer.valueOf(-1):null;
            Class<?> parcel=Class.forName("android.os.HwParcel");
            Object request=parcel.getConstructor().newInstance(),reply=parcel.getConstructor().newInstance();
            try{
                parcel.getMethod("writeInterfaceToken",String.class).invoke(request,HAL);
                Method put=parcel.getMethod("writeString",String.class);put.invoke(request,key);
                if(write)put.invoke(request,value);
                Class.forName("android.os.IHwBinder").getMethod("transact",int.class,parcel,parcel,int.class)
                    .invoke(binder,write?46:47,request,reply,0);
                parcel.getMethod("verifySuccess").invoke(reply);
                return parcel.getMethod(write?"readInt32":"readString").invoke(reply);
            }finally{
                try{parcel.getMethod("releaseTemporaryStorage").invoke(request);}
                finally{try{parcel.getMethod("release").invoke(request);}finally{parcel.getMethod("release").invoke(reply);}}
            }
        }
        public String read(String key)throws Exception{return (String)transact(key,null);}
        public int write(String key,String value)throws Exception{
            if(value==null)throw new IllegalArgumentException("Null OTG value");
            return (Integer)transact(key,value);
        }
    }
}
""");
        // ===== IshtarReverse.java =====
        units.put("IshtarReverse.java", """
package com.android.server;

import android.util.Log;

/** OPPO's existing permission-protected charging APIs to Xiaomi MiCharge. */
public final class IshtarReverse {
    static final String HAL="vendor.xiaomi.hardware.micharge@1.0::IMiCharge";
    interface Backend {int supported()throws Exception;String state()throws Exception;int set(boolean enabled)throws Exception;}
    interface LimitBackend {String state()throws Exception;int set(String paused)throws Exception;}
    static Backend backend=new NativeBackend();
    static LimitBackend limitBackend=new NativeLimit();
    static int pauseVotes;
    static final int UNHANDLED=Integer.MIN_VALUE;
    private IshtarReverse(){}
    /** Original Battery app: flag 5, caller 2, 4++stop+level+reason+level. */
    static int[] pauseRequest(int flag,String value,int caller){
        if(flag!=5||caller!=2||value==null||value.length()>40)return null;
        String[] fields=value.split("[+]",-1);
        if(fields.length!=6||!"4".equals(fields[0])||!fields[1].isEmpty()
                ||!("0".equals(fields[2])||"1".equals(fields[2]))
                ||!("0".equals(fields[4])||"1".equals(fields[4]))
                ||!fields[3].equals(fields[5]))return null;
        try{
            int level=Integer.parseInt(fields[3]);
            if(level<80||level>100||!Integer.toString(level).equals(fields[3]))return null;
            return new int[]{Integer.parseInt(fields[2]),Integer.parseInt(fields[4])};
        }catch(NumberFormatException invalid){return null;}
    }
    public static synchronized int setConfig(int flag,String value,int caller){
        int[] request=pauseRequest(flag,value,caller);
        if(request==null)return UNHANDLED;
        int bit=1<<request[1];
        pauseVotes=request[0]==1?pauseVotes|bit:pauseVotes&~bit;
        String paused=pauseVotes==0?"0":"1";
        try{
            String before=limitBackend.state();
            if(!("0".equals(before)||"1".equals(before)))return -1;
            // OPPO retains threshold, unplug, resume and notification policy.
            // Xiaomi's dedicated pause vote leaves its thermal voters intact.
            if(limitBackend.set(paused)==0&&paused.equals(limitBackend.state()))return 0;
            Log.w("IshtarReverse","MiCharge protection request not confirmed");
        }catch(Exception|LinkageError failure){
            Log.w("IshtarReverse","Charge protection unavailable ("+failure.getClass().getSimpleName()+")");
        }
        return -1;
    }
    public static String get(){
        try{
            if(backend.supported()!=1)return null;
            String state=backend.state();
            return "1".equals(state)?"enable":"0".equals(state)?"disable":null;
        }catch(Exception|LinkageError failure){return null;}
    }
    public static boolean set(String value){
        if(!("0".equals(value)||"1".equals(value)))return false;
        try{
            if(backend.supported()!=1)return false;
            boolean enabled="1".equals(value);
            int result=backend.set(enabled);
            // Read the hardware state, never report charging from the request.
            String actual=backend.state();
            if(result!=0||!value.equals(actual))Log.w("IshtarReverse","MiCharge reverse request not confirmed; result="+result+", state="+actual);
        }catch(Exception|LinkageError failure){
            Log.w("IshtarReverse","Reverse charge unavailable ("+failure.getClass().getSimpleName()+")");
        }
        return true;
    }
    private static final class NativeBackend implements Backend {
        public int supported()throws Exception{return (Integer)transact(21,null,false);}
        public String state()throws Exception{return (String)transact(23,null,true);}
        public int set(boolean enabled)throws Exception{return (Integer)transact(22,enabled,false);}
        private static Object transact(int code,Object enable,boolean string)throws Exception {
            if(!(code==21&&enable==null&&!string || code==23&&enable==null&&string
                    || code==22&&enable instanceof Boolean&&!string
                    || code==32&&enable==null&&string
                    || code==33&&("0".equals(enable)||"1".equals(enable))&&!string))
                throw new IllegalArgumentException("Unmapped MiCharge operation");
            Object service=Class.forName("android.os.HwBinder").getMethod("getService",String.class,String.class,boolean.class)
                .invoke(null,HAL,"default",false);
            if(service==null)return string?null:Integer.valueOf(-1);
            Class<?> parcel=Class.forName("android.os.HwParcel");
            Object request=parcel.getConstructor().newInstance(),reply=parcel.getConstructor().newInstance();
            try{
                parcel.getMethod("writeInterfaceToken",String.class).invoke(request,HAL);
                if(enable instanceof Boolean)parcel.getMethod("writeBool",boolean.class).invoke(request,((Boolean)enable).booleanValue());
                else if(enable instanceof String)parcel.getMethod("writeString",String.class).invoke(request,enable);
                Class.forName("android.os.IHwBinder").getMethod("transact",int.class,parcel,parcel,int.class)
                    .invoke(service,code,request,reply,0);
                parcel.getMethod("verifySuccess").invoke(reply);
                parcel.getMethod("releaseTemporaryStorage").invoke(request);
                return parcel.getMethod(string?"readString":"readInt32").invoke(reply);
            }finally{
                try{parcel.getMethod("release").invoke(request);}
                finally{parcel.getMethod("release").invoke(reply);}
            }
        }
    }
    private static final class NativeLimit implements LimitBackend {
        public String state()throws Exception{return (String)NativeBackend.transact(32,null,true);}
        public int set(String value)throws Exception{return (Integer)NativeBackend.transact(33,value,false);}
    }
}
""");
        // ===== IshtarTouch.java =====
        units.put("IshtarTouch.java", """
package com.android.server;

import android.util.Log;
import java.lang.reflect.Method;

/** Stock-verified single-panel double-tap and screen-direction protocols. */
public final class IshtarTouch {
    static final String HAL="vendor.xiaomi.hw.touchfeature@1.0::ITouchFeature";
    interface Backend { boolean available(int node) throws Exception; int transact(int code,int... values) throws Exception; }
    interface Guard { boolean blocked(int node,String value) throws Exception; }
    static Backend backend=new NativeBackend();
    static Guard guard=new Guard() {
        public boolean blocked(int node,String value)throws Exception {
            Class<?> controller=Class.forName("com.android.server.input.ColorTouchNodeController");
            Object instance=controller.getMethod("getInstance").invoke(null);
            return (Boolean)controller.getMethod("skipNodeFileWrite",int.class,String.class).invoke(instance,node,value);
        }
    };
    private IshtarTouch() {}
    /** Follow Xiaomi's stock game-entry modes and its mode-0 exit reset. */
    public static void game(boolean enabled){
        boolean attempted=false;
        try{
            if(!backend.available(0))return;
            for(int mode=0;mode<=1;mode++)
                if(backend.transact(4,0,mode)!=0||backend.transact(3,0,mode)!=1)return;
            attempted=true;
            if(!enabled){
                if(backend.transact(6,0,0)!=0)Log.w("IshtarTouch","Xiaomi game exit reset rejected");
                return;
            }
            if(backend.transact(1,0,0,1)==0&&backend.transact(1,0,1,1)==0)return;
            backend.transact(6,0,0);
            Log.w("IshtarTouch","Xiaomi game entry rejected; defaults requested");
        }catch(Exception|LinkageError failure){
            if(attempted)try{backend.transact(6,0,0);}catch(Exception|LinkageError ignored){}
            Log.w("IshtarTouch","Xiaomi game touch unavailable ("+failure.getClass().getSimpleName()+")");
        }
    }
    static int mode(int node){return node==1?14:node==5?8:-1;}
    static int encode(int node,String value){
        if("0".equals(value))return 0;
        if("1".equals(value))return 1;
        // OPPO encodes ROTATION_270 as 2; Xiaomi uses Surface.ROTATION_270.
        if(node==5&&"2".equals(value))return 3;
        return -1;
    }
    public static int support(int device,int node) {
        if(mode(node)<0 || device<0 || device>1)return -1;
        if(device==1)return 0;
        try {return backend.available(node)?1:0;}
        catch(Exception | LinkageError failure){return 0;}
    }
    public static String read(int device,int node) {
        int mode=mode(node);
        if(device!=0 || mode<0)return null;
        try {
            if(!backend.available(node))return null;
            int value=backend.transact(2,0,mode);
            if(node==5)return value==0||value==2?"0":value==1?"1":value==3?"2":null;
            return value==0?"0":value==1?"1":null;
        } catch(Exception | LinkageError failure){return null;}
    }
    /** -1 defers to the original handler, 0 is rejected/failed, 1 is accepted. */
    public static int write(int device,int node,String value) {
        int mode=mode(node),encoded=encode(node,value);
        if(mode<0 || device<0 || device>1)return -1;
        if(device!=0 || encoded<0)return 0;
        try {
            // Recheck the existing proximity lock when the queued write runs.
            if(guard.blocked(node,value)||!backend.available(node))return 0;
            int result=backend.transact(1,0,mode,encoded);
            if(result==0)return 1;
            Log.w("IshtarTouch","Xiaomi touch request rejected: "+result);
        } catch(Exception | LinkageError failure){
            Log.w("IshtarTouch","Xiaomi touch unavailable ("+failure.getClass().getSimpleName()+")");
        }
        return 0;
    }
    private static final class NativeBackend implements Backend {
        private Object service()throws Exception {
            return Class.forName("android.os.HwBinder").getMethod("getService",String.class,String.class,boolean.class)
                .invoke(null,HAL,"default",false);
        }
        public boolean available(int node)throws Exception {
            int properties=(Integer)Class.forName("android.os.SystemProperties").getMethod("getInt",String.class,int.class)
                .invoke(null,"ro.vendor.touchfeature.type",0);
            int mask=node==0?32:node==1?1:node==5?2:0;
            return mask!=0 && (properties&mask)!=0 && service()!=null;
        }
        public int transact(int code,int... values)throws Exception {
            if(!((code==1&&values.length==3) || (code==2||code==3||code==4||code==6)&&values.length==2)||values[0]!=0
                    || !(values[1]==14||values[1]==8||values[1]==0||values[1]==1)
                    || (code==3||code==4)&&values[1]>1 || code==6&&values[1]!=0
                    || code==1&&(values[2]<0||values[2]>(values[1]==8?3:1)))
                throw new IllegalArgumentException("Unmapped touch request");
            Object binder=service();if(binder==null)return -1;
            Class<?> parcel=Class.forName("android.os.HwParcel");
            Object request=parcel.getConstructor().newInstance(),reply=parcel.getConstructor().newInstance();
            try {
                parcel.getMethod("writeInterfaceToken",String.class).invoke(request,HAL);
                Method put=parcel.getMethod("writeInt32",int.class);
                for(int value:values)put.invoke(request,value);
                Class.forName("android.os.IHwBinder").getMethod("transact",int.class,parcel,parcel,int.class)
                    .invoke(binder,code,request,reply,0);
                parcel.getMethod("verifySuccess").invoke(reply);
                parcel.getMethod("releaseTemporaryStorage").invoke(request);
                return (Integer)parcel.getMethod("readInt32").invoke(reply);
            } finally {
                try {parcel.getMethod("release").invoke(request);}
                finally {parcel.getMethod("release").invoke(reply);}
            }
        }
    }
}
""");
        // ===== IshtarTethering.java =====
        units.put("IshtarTethering.java", """
package android.app;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkRequest;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Looper;
import android.os.Process;
import android.provider.Settings;
import android.util.Log;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.net.NetworkInterface;
import java.util.Collection;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.Executor;

/** Selects active tether links; all packet changes happen in the matching kernel. */
public final class IshtarTethering {
    static final String PARAMETER="ishtar_tether_ttl";
    // netd rejects the pseudo-interfaces "all" and "default". lo is permanent;
    // it hosts the control file, never a forwarding selection.
    static final String CONTROL="lo";
    private static final String TAG="IshtarTethering";
    private static final String HARDWARE_OFFLOAD="tether_offload_disabled";
    private static boolean scheduled;
    private static Handler worker;
    private static volatile IshtarTethering instance;
    private final Handler handler;
    private final ConnectivityManager connectivity;
    private final Object manager;
    private final Set<String> downstream=new TreeSet<>();
    private final Set<String> upstream=new TreeSet<>();
    private final Kernel kernel;
    private Network network;
    private Object callback;
    private ConnectivityManager.NetworkCallback listener;
    private int retries;
    private boolean closed;
    private final Runnable refresh=new Runnable() {
        @Override public void run() { updateLinks(true); }
    };

    interface Kernel {
        void write(String policy) throws Exception;
        String read() throws Exception;
    }

    static final class Netd implements Kernel {
        static final String DESCRIPTOR="android.net.INetd";
        static final int GET=17,SET=18;
        final IBinder service;
        Netd() throws Exception {
            this((IBinder)Class.forName("android.os.ServiceManager")
                .getMethod("getService",String.class).invoke(null,"netd"));
        }
        Netd(IBinder binder) throws Exception {
            service=binder;
            if (service==null || !DESCRIPTOR.equals(service.getInterfaceDescriptor()))
                throw new IllegalStateException("Pinned netd Binder contract unavailable");
        }
        private String call(int transaction,String value) throws Exception {
            android.os.Parcel request=android.os.Parcel.obtain(),reply=android.os.Parcel.obtain();
            try {
                request.writeInterfaceToken(DESCRIPTOR);
                request.writeInt(4);request.writeInt(1);request.writeString(CONTROL);request.writeString(PARAMETER);
                if(transaction==SET) request.writeString(value);
                if(!service.transact(transaction,request,reply,0))
                    throw new IllegalStateException("Netd transaction unavailable");
                try { reply.readException(); }
                catch (RuntimeException failure) {
                    if (transaction==GET && failure.getClass().getName().equals("android.os.ServiceSpecificException")
                        && failure.getClass().getField("errorCode").getInt(failure)==android.system.OsConstants.ENOENT)
                        throw new java.io.FileNotFoundException(PARAMETER);
                    throw failure;
                }
                return transaction==GET ? reply.readString().trim() : null;
            } finally { reply.recycle();request.recycle(); }
        }
        public String read() throws Exception {
            return call(GET,null);
        }
        public void write(String policy) throws Exception {
            call(SET,policy);
        }
    }

    static String policy(Set<Integer> down,Set<Integer> up) {
        if (down.isEmpty() || up.isEmpty()) return ";";
        if (down.size()>16 || up.size()>16) throw new IllegalArgumentException("Too many tether links");
        StringBuilder text=new StringBuilder();
        for (Set<Integer> side:java.util.Arrays.asList(new TreeSet<>(down),new TreeSet<>(up))) {
            boolean first=true;
            for (int index:side) {
                if (index<=0) throw new IllegalArgumentException("Invalid interface");
                if (!first) text.append(',');
                text.append(index);first=false;
            }
            text.append(';');
        }
        for (int index:down) if (up.contains(index)) throw new IllegalArgumentException("Overlapping tether links");
        return text.substring(0,text.length()-1);
    }

    static void apply(Kernel kernel,String policy) throws Exception {
        try {
            kernel.write(policy);
            if (!policy.equals(kernel.read())) throw new IllegalStateException("Kernel tether readback differs");
        } catch (Exception failure) {
            try { kernel.write(";"); } catch (Exception clearing) { failure.addSuppressed(clearing); }
            throw failure;
        }
    }

    private static Set<Integer> indices(Set<String> names) {
        Set<Integer> result=new TreeSet<>();
        for (String name:names) {
            try {
                NetworkInterface link=NetworkInterface.getByName(name);
                if (link!=null && link.getIndex()>0 && link.isUp()) result.add(link.getIndex());
            } catch (java.net.SocketException changing) { /* Retry this link without losing its peers. */ }
        }
        return result;
    }

    private IshtarTethering(Context context,Handler handler,Kernel kernel) throws Exception {
        this.handler=handler;this.kernel=kernel;
        connectivity=context.getSystemService(ConnectivityManager.class);
        manager=context.getSystemService("tethering");
        if (connectivity==null || manager==null) throw new IllegalStateException("Missing tethering service");
    }

    private void update() {
        handler.removeCallbacks(refresh);
        retries=0;
        updateLinks(false);
    }

    // RNDIS and stacked upstream interfaces may appear after their callback.
    // Resolve the current names again, never a previously queued pair of indices.
    private void updateLinks(boolean retry) {
        if (closed) return;
        boolean pending;
        try {
            if (retry && network!=null && !downstream.isEmpty())
                readUpstream(connectivity.getLinkProperties(network));
            Set<Integer> down=indices(downstream),up=indices(upstream);
            String selection=policy(down,up);
            apply(kernel,selection);
            pending=!downstream.isEmpty() && network!=null &&
                (up.isEmpty() || up.size()!=upstream.size() || down.size()!=downstream.size());
            if (!pending || retries==5) Log.i(TAG,"Tether links: "+selection);
        } catch (Exception | LinkageError failure) {
            try { kernel.write(";"); } catch (Exception | LinkageError clearing) { failure.addSuppressed(clearing); }
            Log.w(TAG,"Kernel tether policy unavailable",failure);
            pending=true;
        }
        if (pending && retries<5) handler.postDelayed(refresh,250L << retries++);
    }

    private void readUpstream(LinkProperties properties) throws Exception {
        upstream.clear();
        if (properties!=null) {
            Collection<?> names=(Collection<?>)LinkProperties.class.getMethod("getAllInterfaceNames").invoke(properties);
            for (Object name:names) upstream.add((String)name);
        }
    }

    static boolean tetherType(int type) { return type==0 || type==1 || type==4; }

    static Set<String> downstreamNames(Object manager,Collection<?> links) throws Exception {
        Set<String> names=new TreeSet<>();
        for (Object link:links) {
            if (link instanceof String) {
                String name=(String)link;
                for (String getter:new String[]{"getTetherableWifiRegexs","getTetherableUsbRegexs"}) {
                    String[] regexs=(String[])manager.getClass().getMethod(getter).invoke(manager);
                    for (String regex:regexs) if (name.matches(regex)) names.add(name);
                }
            } else {
                int type=((Integer)link.getClass().getMethod("getType").invoke(link)).intValue();
                if (tetherType(type)) names.add((String)link.getClass().getMethod("getInterface").invoke(link));
            }
        }
        return names;
    }

    private void downlinks(Collection<?> links) throws Exception {
        downstream.clear();
        downstream.addAll(downstreamNames(manager,links));
        update();
    }

    void registerTethering() throws Exception {
        Class<?> type=Class.forName("android.net.TetheringManager$TetheringEventCallback");
        callback=Proxy.newProxyInstance(type.getClassLoader(),new Class<?>[]{type},new java.lang.reflect.InvocationHandler() {
            @Override public Object invoke(Object proxy,Method method,Object[] args) {
                return dispatch(proxy,method,args);
            }
        });
        Executor executor=new Executor() {
            @Override public void execute(Runnable command) { handler.post(command); }
        };
        manager.getClass().getMethod("registerTetheringEventCallback",Executor.class,type).invoke(manager,executor,callback);
    }

    private void register() throws Exception {
        registerTethering();
        listener=new ConnectivityManager.NetworkCallback() {
                public void onLinkPropertiesChanged(Network changed,LinkProperties properties) {
                    if (closed || !changed.equals(network)) return;
                    try { readUpstream(properties); }
                    catch (Exception | LinkageError failure) { upstream.clear();Log.w(TAG,"Upstream unavailable",failure); }
                    update();
                }
                public void onLost(Network lost) {
                    if (!closed && lost.equals(network)) { network=null;upstream.clear();update(); }
                }
            };
        connectivity.registerNetworkCallback(new NetworkRequest.Builder().clearCapabilities().build(),listener,handler);
    }

    private void close() {
        closed=true;
        handler.removeCallbacks(refresh);
        if (listener!=null) {
            try { connectivity.unregisterNetworkCallback(listener); }
            catch (RuntimeException | LinkageError failure) { Log.w(TAG,"Network cleanup",failure); }
        }
        if (callback!=null) {
            try {
                Class<?> type=Class.forName("android.net.TetheringManager$TetheringEventCallback");
                manager.getClass().getMethod("unregisterTetheringEventCallback",type).invoke(manager,callback);
            } catch (Exception | LinkageError failure) { Log.w(TAG,"Tether cleanup",failure); }
        }
    }

    private Object dispatch(Object proxy,Method method,Object[] args) {
        if (method.getDeclaringClass()==Object.class) {
            if (method.getName().equals("hashCode")) return System.identityHashCode(proxy);
            if (method.getName().equals("equals")) return proxy==args[0];
            return TAG;
        }
        if (closed) return null;
        try {
            if (method.getName().equals("onTetheredInterfacesChanged")) downlinks((Collection<?>)args[0]);
            else if (method.getName().equals("onUpstreamChanged")) {
                network=(Network)args[0];
                upstream.clear();
                if (network!=null) readUpstream(connectivity.getLinkProperties(network));
                update();
            }
        } catch (Exception | LinkageError failure) {
            if (method.getName().equals("onUpstreamChanged")) upstream.clear();
            else downstream.clear();
            update();
            Log.w(TAG,"Tether callback unavailable",failure);
        }
        return null;
    }

    public static synchronized void attach(Context context) {
        try {
            if (scheduled || context==null || Process.myUid()!=1000 || !"android".equals(context.getPackageName())) return;
            Class<?> properties=Class.forName("android.os.SystemProperties");
            if (!"ishtar".equals(properties.getMethod("get",String.class).invoke(null,"ro.product.odm.device"))) return;
            // This runs in system_server before boot completes. Do not use a lambda
            // here: the donor ART boot class path has a stub LambdaMetafactory.
            Handler main=new Handler(Looper.getMainLooper());
            Runnable start=bootTask(context);
            if ("1".equals(properties.getMethod("get",String.class).invoke(null,"sys.boot_completed"))) {
                scheduled=main.post(start);return;
            }
            // The vibration service can be created before broadcasts are ready.
            // Fall back to the boot property if registration or delivery fails.
            Runnable fallback=new Runnable() {
                int remaining=30;
                @Override public void run() {
                    try {
                        if ("1".equals(properties.getMethod("get",String.class).invoke(null,"sys.boot_completed")))
                            start.run();
                        else if (--remaining>0) main.postDelayed(this,5000);
                    } catch (Exception | LinkageError failure) { Log.w(TAG,"Boot status unavailable",failure); }
                }
            };
            scheduled=main.postDelayed(fallback,5000);
            android.content.BroadcastReceiver boot=new android.content.BroadcastReceiver() {
                public void onReceive(Context ignored,android.content.Intent intent) {
                    main.removeCallbacks(fallback);
                    try { context.unregisterReceiver(this); } catch (IllegalArgumentException alreadyRemoved) {}
                    main.post(start);
                }
            };
            android.content.IntentFilter filter=new android.content.IntentFilter(android.content.Intent.ACTION_LOCKED_BOOT_COMPLETED);
            filter.addAction(android.content.Intent.ACTION_BOOT_COMPLETED);
            context.registerReceiver(boot,filter,Context.RECEIVER_NOT_EXPORTED);
            if ("1".equals(properties.getMethod("get",String.class).invoke(null,"sys.boot_completed"))) {
                main.removeCallbacks(fallback);
                try { context.unregisterReceiver(boot); } catch (IllegalArgumentException alreadyRemoved) {}
                main.post(start);
            }
        } catch (Exception | LinkageError failure) { Log.w(TAG,"Boot observer unavailable",failure); }
    }

    static Runnable bootTask(Context context) {
        return new Runnable() {
            @Override public void run() {
                try { initialize(context); }
                catch (RuntimeException | LinkageError failure) { Log.w(TAG,"Tether startup unavailable",failure); }
            }
        };
    }

    private static synchronized void initialize(Context context) {
        if (worker!=null || instance!=null) return;
        HandlerThread thread=new HandlerThread(TAG);thread.start();
        Handler handler=new Handler(thread.getLooper());
        worker=handler;
        handler.post(new Runnable() {
            int attempts;
            @Override public void run() {
                IshtarTethering candidate=null;
                try {
                    Netd kernel=new Netd();
                    kernel.read();
                    apply(kernel,";");
                    candidate=new IshtarTethering(context,handler,kernel);
                    // Callbacks are serialized on this handler, after successful setup.
                    candidate.register();
                    // IPA bypasses both hooks. Retain Android's BPF acceleration and quotas.
                    if (Settings.Global.getInt(context.getContentResolver(),HARDWARE_OFFLOAD,0)!=1
                        && !Settings.Global.putInt(context.getContentResolver(),HARDWARE_OFFLOAD,1))
                        throw new IllegalStateException("Cannot select kernel tether forwarding");
                    instance=candidate;
                    Log.i(TAG,"Kernel tether observer ready");
                    return;
                } catch (Exception | LinkageError failure) {
                    if (candidate!=null) candidate.close();
                    if (failure instanceof java.io.FileNotFoundException) {
                        Log.i(TAG,"Kernel has no tether selector");
                    } else {
                        Log.w(TAG,"Tether setup failed on attempt "+(attempts+1),failure);
                        if (attempts<5 && handler.postDelayed(this,1000L << attempts++)) return;
                    }
                }
                synchronized (IshtarTethering.class) { worker=null; }
                thread.quit();
            }
        });
    }
}
""");
        // ===== IshtarHaptics.java =====
        units.put("IshtarHaptics.java", """
package android.app;

import android.content.Context;
import android.database.ContentObserver;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Process;
import android.os.SystemClock;
import android.os.VibrationAttributes;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.provider.Settings;
import android.util.Log;
import java.lang.ref.WeakReference;
import java.lang.reflect.Field;
import java.lang.reflect.Method;

/** ColorOS intensity controls backed by the native Android vibrator. */
public final class IshtarHaptics {
    static final String TOUCH="touch_stepless_vibration_intensity";
    static final String RING="ring_stepless_vibration_intensity";
    static final String NOTIFICATION="notification_stepless_vibration_intensity";
    static final String[] KEYS={TOUCH,RING,NOTIFICATION};
    private static final String TAG="IshtarHaptics";
    private static volatile float touchScale=Float.NaN,ringScale=Float.NaN,notificationScale=Float.NaN;
    private static boolean attached;
    private static Preview preview;
    private IshtarHaptics() {}

    static int index(String key) {
        if ("haptic_feedback_intensity".equals(key) || "hardware_haptic_feedback_intensity".equals(key)
                || "keyboard_vibration_intensity".equals(key)) return 0;
        if ("ring_vibration_intensity".equals(key)) return 1;
        if ("notification_vibration_intensity".equals(key)) return 2;
        return -1;
    }
    static int minimum(int index) { return index==0 ? 1200 : 700; }
    static int bounded(int index,int value) { return Math.max(minimum(index),Math.min(2400,value)); }
    static int level(int index,int value) {
        float progress=(bounded(index,value)-minimum(index))/(float)(2400-minimum(index));
        return 1+Math.min(2,(int)(progress*3));
    }
    static float factor(int index,int value) {
        return .35f+.65f*(bounded(index,value)-minimum(index))/(2400f-minimum(index));
    }
    private static String read(Context context,String key,int user) throws ReflectiveOperationException {
        return (String)Settings.System.class.getMethod("getStringForUser",android.content.ContentResolver.class,
                String.class,int.class).invoke(null,context.getContentResolver(),key,user);
    }
    public static int intensity(Context context,String key,int original,int user) {
        int index=index(key);
        if (index<0 || context==null) return original;
        float scale=Float.NaN;int result=original;
        try {
            String raw=read(context,KEYS[index],user);
            if (raw!=null) {
                int value=Integer.parseInt(raw);
                if (value>=minimum(index) && value<=2400) {
                    scale=factor(index,value);
                    // An existing OFF setting remains OFF. Native master,
                    // keyboard, ringer, DND and power policies still decide.
                    if (original!=0) result=level(index,value);
                }
            }
        } catch (ReflectiveOperationException | RuntimeException unavailable) { /* native fallback */ }
        if (index==0) touchScale=scale;
        else if (index==1) ringScale=scale;
        else notificationScale=scale;
        return result;
    }
    public static float scale(float original,int usage,boolean external,int intensity) {
        if (external || intensity==0) return original;
        float value=usage==33 ? ringScale : usage==49 ? notificationScale
            : usage==18 || usage==34 || usage==50 || usage==82 ? touchScale : Float.NaN;
        return Float.isNaN(value) ? original : value;
    }
    public static void observeServer(Object settings) {
        if (settings==null) return;
        try {
            Method observe=settings.getClass().getDeclaredMethod("registerSettingsObserver",Uri.class);
            observe.setAccessible(true);
            for (String key:KEYS) observe.invoke(settings,Settings.System.getUriFor(key));
        } catch (ReflectiveOperationException | RuntimeException failure) {
            Log.w(TAG,"Native intensity observer unavailable ("+failure.getClass().getSimpleName()+")");
        }
    }
    public static VibrationEffect feedback(int constant) {
        // Only the OEM constants missing from Xiaomi's HAL. Original Android
        // feedback, app effects, vibration attributes and policy stay native.
        switch (constant) {
            case 300: return VibrationEffect.createWaveform(new long[]{0,18,45,18},new int[]{0,255,0,255},-1);
            case 301: return VibrationEffect.createOneShot(8,255);
            case 302: return VibrationEffect.createOneShot(18,255);
            case 303: return VibrationEffect.createOneShot(12,255);
            case 304: return VibrationEffect.createOneShot(6,255);
            case 305: return VibrationEffect.createOneShot(9,255);
            case 306: return VibrationEffect.createOneShot(12,255);
            case 307: return VibrationEffect.createOneShot(5,255);
            case 308: return VibrationEffect.createOneShot(8,255);
            case 309: return VibrationEffect.createOneShot(40,255);
            default: return null;
        }
    }
    static boolean enableUi(ClassLoader loader) throws ReflectiveOperationException {
        Class<?> feature=Class.forName("com.oplus.settings.utils.FeatureUtils",true,loader);
        Field field;
        try { field=feature.getDeclaredField("isSupportLinearVibration$delegate"); }
        catch (NoSuchFieldException alternate) { field=feature.getDeclaredField("isSupportLinearVibration"); }
        if (!"kotlin.Lazy".equals(field.getType().getName())) return false;
        field.setAccessible(true);Object before=field.get(null);
        Object value=java.lang.reflect.Proxy.newProxyInstance(loader,new Class<?>[]{field.getType()},new LinearUi(before));
        Class<?> unsafeType=Class.forName("jdk.internal.misc.Unsafe");
        Object unsafe=unsafeType.getMethod("getUnsafe").invoke(null);
        Object base=unsafeType.getMethod("staticFieldBase",Field.class).invoke(unsafe,field);
        long offset=((Long)unsafeType.getMethod("staticFieldOffset",Field.class).invoke(unsafe,field)).longValue();
        Method put=unsafeType.getMethod("putObjectVolatile",Object.class,long.class,Object.class);
        put.invoke(unsafe,base,offset,value);
        try {
            if (field.get(null)==value && java.lang.reflect.Proxy.isProxyClass(value.getClass())) return true;
        } catch (ReflectiveOperationException | RuntimeException failure) {
            put.invoke(unsafe,base,offset,before);throw failure;
        }
        put.invoke(unsafe,base,offset,before);return false;
    }
    private static final class LinearUi implements java.lang.reflect.InvocationHandler {
        private final Object original;
        LinearUi(Object original){this.original=original;}
        public Object invoke(Object proxy,Method method,Object[] args)throws Throwable {
            if("getValue".equals(method.getName())) {
                for(StackTraceElement frame:Thread.currentThread().getStackTrace()){
                    String name=frame.getClassName();
                    if(name.equals("com.oplus.settings.feature.sound.controller.StepLessVibrationPreferenceController")
                        ||name.startsWith("com.oplus.settings.feature.sound.stepless."))return Boolean.TRUE;
                }
            }
            try{return method.invoke(original,args);}
            catch(java.lang.reflect.InvocationTargetException failure){throw failure.getCause();}
        }
    }
    public static synchronized void attach(final Context context) {
        if (attached || context==null || !"com.android.settings".equals(context.getPackageName())
                || Process.myUid()!=context.getApplicationInfo().uid) return;
        try {
            final Vibrator vibrator=context.getSystemService(Vibrator.class);
            if (vibrator==null || !vibrator.hasVibrator() || !vibrator.hasAmplitudeControl() || !enableUi(context.getClassLoader())) return;
            new Handler(Looper.getMainLooper()).post(new Runnable() {
                public void run() {
                    try {
                        Context app=context.getApplicationContext();
                        if (!(app instanceof Application)) return;
                        preview=new Preview(app,vibrator);
                        ((Application)app).registerActivityLifecycleCallbacks(preview);
                        for (String key:KEYS) app.getContentResolver().registerContentObserver(Settings.System.getUriFor(key),false,preview);
                    } catch (RuntimeException failure) { Log.w(TAG,"Native preview unavailable"); }
                }
            });
            attached=true;Log.i(TAG,"ColorOS intensity controls use the native amplitude-capable vibrator");
        } catch (ReflectiveOperationException | RuntimeException | LinkageError failure) {
            Log.w(TAG,"Intensity UI unavailable ("+failure.getClass().getSimpleName()+")");
        }
    }
    private static final class Preview extends ContentObserver implements Application.ActivityLifecycleCallbacks {
        private final Context context;private final Vibrator vibrator;
        private WeakReference<Activity> resumed=new WeakReference<>(null);
        private final int[] previous=new int[3];private long last;
        Preview(Context context,Vibrator vibrator) {
            super(new Handler(Looper.getMainLooper()));this.context=context;this.vibrator=vibrator;
            for (int i=0;i<KEYS.length;i++) previous[i]=Settings.System.getInt(context.getContentResolver(),KEYS[i],-1);
        }
        public void onChange(boolean self,Uri uri) {
            if (uri==null) return;
            for (int i=0;i<KEYS.length;i++) if (Settings.System.getUriFor(KEYS[i]).equals(uri)) {
                int value=Settings.System.getInt(context.getContentResolver(),KEYS[i],-1);
                if (value==previous[i]) return;previous[i]=value;
                if (resumed.get()==null || value<minimum(i) || value>2400 || SystemClock.uptimeMillis()-last<60) return;
                if (i==0 && Settings.System.getInt(context.getContentResolver(),"haptic_feedback_enabled",1)==0) return;
                int usage=i==0 ? VibrationAttributes.USAGE_TOUCH : i==1 ? VibrationAttributes.USAGE_RINGTONE : VibrationAttributes.USAGE_NOTIFICATION;
                last=SystemClock.uptimeMillis();
                vibrator.vibrate(VibrationEffect.createOneShot(i==0?12:35,255),VibrationAttributes.createForUsage(usage));
            }
        }
        public void onActivityResumed(Activity activity) { resumed=new WeakReference<>(activity); }
        public void onActivityPaused(Activity activity) { if (resumed.get()==activity) resumed.clear(); }
        public void onActivityCreated(Activity activity,Bundle state) {}
        public void onActivityStarted(Activity activity) {}
        public void onActivityStopped(Activity activity) {}
        public void onActivitySaveInstanceState(Activity activity,Bundle state) {}
        public void onActivityDestroyed(Activity activity) { if (resumed.get()==activity) resumed.clear(); }
    }
}
""");
        // ===== IshtarAutoUnlock.java =====
        units.put("IshtarAutoUnlock.java", """
package android.app;

import android.app.Activity;
import android.app.Application;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import java.lang.reflect.Field;
import java.lang.reflect.Method;

/**
 * Force Android Auto parking state to CAR_PARKED inside the gearhead process
 * and keep it forced. This unlocks video playback on the front display while
 * navigation runs in the background.
 *
 * Discovery is by class/field names only (no ordinals, no method bodies), so
 * APK updates that keep the same class surface do not break the hook. A
 * Handler-based periodic re-force loop makes it durable against the head
 * unit pushing fresh moving/gear updates.
 *
 * Attach hook: Activity.onPostCreate (patched into framework.jar by the
 * CompatibilityHooks DEX editor, retained through V17/V18). Runs once per process.
 */
public final class IshtarAutoUnlock {
    private static final String TAG = "IshtarAutoUnlock";
    private static final String HOST = "com.google.android.projection.gearhead";
    private static final long REFORCE_MS = 2000L;

    private static volatile boolean sInstalled = false;

    public static void attach(Activity a) {
        if (sInstalled) return;
        String pkg = a.getPackageName();
        String proc = Application.getProcessName();
        if (!HOST.equals(pkg)) return;
        boolean inGearhead = HOST.equals(proc)
                || (HOST + ":projection").equals(proc)
                || (HOST + ":car").equals(proc);
        if (!inGearhead) return;

        try {
            sInstalled = true;
            final Context ctx = a.getApplicationContext();
            forceParked(ctx);
            final Handler h = new Handler(Looper.getMainLooper());
            h.postDelayed(new Runnable() {
                public void run() {
                    try { forceParked(ctx); } catch (Throwable ignored) { }
                    h.postDelayed(this, REFORCE_MS);
                }
            }, REFORCE_MS);
            Log.i(TAG, "AA parking force installed (durable)");
        } catch (RuntimeException | LinkageError e) {
            Log.w(TAG, "auto-unlock attach failed: " + e.getClass().getSimpleName());
            sInstalled = false;
        }
    }

    private static void forceParked(Context ctx) {
        ClassLoader cl = ctx.getClassLoader();
        Object model = resolveMlh(cl);
        if (model == null) return;
        Object source = emitter(model);
        if (source == null) return;
        try {
            Class<?> state = cl.loadClass("mlb");
            if (!state.isEnum()) return;
            Object parked = null;
            for (Object value : state.getEnumConstants()) {
                if ("CAR_PARKED".equals(((Enum<?>) value).name())) { parked = value; break; }
            }
            if (parked == null) return;
            Method publish = source.getClass().getMethod("m", Object.class);
            if (publish.getReturnType() != void.class) return;
            publish.invoke(source, parked);
        } catch (ReflectiveOperationException | RuntimeException ignored) { }
    }

    private static Object resolveMlh(ClassLoader cl) {
        try {
            Class<?> model = cl.loadClass("mlh");
            Method current = model.getMethod("b");
            if (!java.lang.reflect.Modifier.isStatic(current.getModifiers())
                    || current.getReturnType() != model) return null;
            return current.invoke(null);
        } catch (ReflectiveOperationException | RuntimeException e) {
            return null;
        }
    }

    private static Object emitter(Object model) {
        try {
            Field source = model.getClass().getDeclaredField("b");
            source.setAccessible(true);
            return source.get(model);
        } catch (ReflectiveOperationException | RuntimeException ignored) {
            return null;
        }
    }

    /** Adjust category metadata only for the host's three exact processes.
     * Other callers and the original ApplicationInfo object remain unchanged. */
    static boolean categoryCaller(String pkg, String process) {
        return HOST.equals(pkg) && (HOST.equals(process)
                || (HOST + ":projection").equals(process)
                || (HOST + ":car").equals(process));
    }

    public static ApplicationInfo downgradeCategory(ApplicationInfo ai) {
        if (ai == null || ai.category == ApplicationInfo.CATEGORY_GAME) return ai;
        Application caller = ActivityThread.currentApplication();
        if (caller == null || !categoryCaller(caller.getPackageName(), Application.getProcessName())) return ai;
        ApplicationInfo copy = new ApplicationInfo(ai);
        copy.category = ApplicationInfo.CATEGORY_GAME;
        return copy;
    }
}
""");
        // ===== IshtarCharge.java =====
        units.put("IshtarCharge.java", """
package com.android.server;

import android.os.HwBinder;
import android.os.HwParcel;
import android.os.IHwBinder;
import android.os.ServiceManager;
import java.io.PrintWriter;

/** Read-only client for the ishtar MiCharge HAL. No service, timer, alarm or wakelock. */
final class IshtarCharge {
    private static final String INTERFACE = "vendor.xiaomi.hardware.micharge@1.0::IMiCharge";
    private static final String OPLUS = "vendor.oplus.hardware.charger.ICharger/default";
    private static final int BATTERY_SOH = 2;
    private static final int QUICK_TYPE = 16;
    private static final int FAST_MODE = 26;
    private static final int POWER_MAX = 36;
    private static final int UNAVAILABLE = -1;
    private static volatile boolean wiredCharging;
    private static volatile int quickType = UNAVAILABLE;

    private IshtarCharge() {}

    // VINTF declarations are fixed for a boot. Avoid the donor's repeated
    // getService attempts for every status field at each HealthInfo event.
    private static volatile int oplusDeclared;

    static boolean hasOplusCharger() {
        if (oplusDeclared == 0) {
            try {
                oplusDeclared = ServiceManager.isDeclared(OPLUS) ? 1 : -1;
            } catch (SecurityException denied) {
                return false;
            }
        }
        return oplusDeclared == 1;
    }

    // Only for ADDITIONAL_BATTERY_CHANGED. The OPPO Battery app treats
    // notifycode as an event bitmask. Its missing-extra default is -1,
    // which sets both long-charge bits. With no OPPO event source there
    // are no OPPO events to deliver. Preserve every actual event mask.
    static int additionalNotifyFlags(int code) {
        if (code == UNAVAILABLE && !hasOplusCharger() && oplusDeclared == -1) return 0;
        return code;
    }

    static int number(String raw, int max) {
        if (raw == null) return UNAVAILABLE;
        int start = 0, end = raw.length();
        while (start < end && whitespace(raw.charAt(start))) start++;
        while (end > start && whitespace(raw.charAt(end - 1))) end--;
        if (end <= start || end - start > 9) return UNAVAILABLE;
        int value = 0;
        for (int i = start; i < end; i++) {
            int digit = raw.charAt(i) - '0';
            if (digit < 0 || digit > 9) return UNAVAILABLE;
            value = 10 * value + digit;
        }
        return value <= max ? value : UNAVAILABLE;
    }

    private static boolean whitespace(char c) {
        return c == ' ' || c == '\\t' || c == '\\r' || c == '\\n';
    }

    private static int read(int code) {
        final int max;
        switch (code) {
            case BATTERY_SOH: max = 100; break;
            case QUICK_TYPE: max = 4; break;
            case FAST_MODE: max = 1; break;
            case POWER_MAX: max = 999999999; break;
            default: throw new IllegalArgumentException("Unsupported MiCharge read");
        }
        try {
            IHwBinder service = HwBinder.getService(INTERFACE, "default", false);
            if (service == null) return UNAVAILABLE;
            HwParcel request = new HwParcel();
            HwParcel reply = new HwParcel();
            try {
                request.writeInterfaceToken(INTERFACE);
                service.transact(code, request, reply, 0);
                reply.verifySuccess();
                return number(reply.readString(), max);
            } finally {
                try {
                    request.releaseTemporaryStorage();
                } finally {
                    reply.release();
                }
            }
        } catch (Exception unavailable) {
            return UNAVAILABLE;
        }
    }

    // Called only through the existing READ_COMMON-protected service path.
    static int health() {
        int value = read(BATTERY_SOH);
        return value > 0 ? value : UNAVAILABLE;
    }

    // Called at the original HealthInfo notification, before ColorOS gathers
    // battery extras. Never query the charging HAL in standby on battery.
    static void onHealth(int plug, int status) {
        boolean wired = (plug == 1 || plug == 2) && status == 2;
        int type = wired ? read(QUICK_TYPE) : UNAVAILABLE;
        quickType = type;
        wiredCharging = wired;
    }

    static int fastCharge() {
        if (!wiredCharging) return 0;
        int type = quickType;
        return type == UNAVAILABLE ? UNAVAILABLE : type == 0 ? 0 : 1;
    }

    // Part of the existing privileged dumpsys battery report. Xiaomi power_max
    // is a capability value. Do not advertise it as measured wattage or VOOC.
    static void dump(PrintWriter out) {
        if (!wiredCharging) {
            out.println("  MiCharge: no wired charging");
            return;
        }
        out.println("  MiCharge: quick_type=" + quickType
                + " fast_mode=" + read(FAST_MODE) + " power_max_raw=" + read(POWER_MAX));
    }
}
""");
        // ===== IshtarFodEngine.java =====
        units.put("IshtarFodEngine.java", """
package com.android.server;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PorterDuff;
import android.os.HwBinder;
import android.os.HwParcel;
import android.os.IHwBinder;
import android.os.SystemProperties;
import android.util.Log;
import android.view.Surface;
import android.view.SurfaceControl;
import java.util.function.LongSupplier;

/**
 * Enables the ishtar optical engine for the lifetime of Android's own
 * fingerprint operations.
 *
 * system_server already holds the binder grant to the vendor fingerprint
 * daemon, so the engine needs no helper process, root domain, property
 * override or policy change. Android keeps ownership of every session: the
 * enrollment overlay, keyguard and app prompts, touch checks, authentication,
 * cancellation and cleanup are untouched. This class only adds what the
 * Xiaomi HAL expects and ColorOS never asks for: the engine enable for the
 * current operation, the indicator surface and the readiness handshake.
 *
 * Enrollment and authentication use different engine commands because the
 * vendor daemon keeps separate state for them. The donor trial proved both
 * pairs (enrollment 1/2, authentication 3/4) on this sensor, so the engine
 * never guesses: a session records the pair it used and always reverses the
 * same pair.
 *
 * Every start is matched by a stop on completion, error, cancel, client
 * teardown or the bounded watchdog, so the engine can never be left on.
 * Nothing here throws into the framework; a failed helper leaves the stock
 * ColorOS flow exactly as it was.
 */
public final class IshtarFodEngine implements Runnable {
    private static final String TAG = "IshtarFodEngine";
    private static final String INTERFACE =
            "vendor.xiaomi.hardware.fingerprintextension@1.0::IXiaomiFingerprint";
    private static final String POSITION = "persist.vendor.sys.fp.fod.location.X_Y";
    private static final String SIZE = "persist.vendor.sys.fp.fod.size.width_height";

    // The only commands the donor engine ever issued. Nothing outside this
    // allow-list, and no read path, is reachable from here.
    private static final int TRANSACTION = 1;
    private static final int INDICATOR = 1;
    private static final int ENGINE = 4;
    private static final int POLICY = 7;
    private static final int INDICATOR_RELEASE = 0;
    private static final int INDICATOR_READY = 1;
    private static final int ENROLL_START = 1;
    private static final int ENROLL_STOP = 2;
    private static final int AUTH_START = 3;
    private static final int AUTH_STOP = 4;
    private static final int OPERATION_POLICY = 0;

    private static final int NONE = 0;
    private static final int ENROLL = 1;
    private static final int AUTH = 2;

    private static final int LAYER_STACK = 0;
    private static final int LAYER = 2000000;
    private static final int FORMAT_RGBA_8888 = 1;
    private static final int MIN_SIZE = 64;
    private static final int MAX_SIZE = 512;
    private static final String SURFACE_NAME = "gxzw_anim";
    private static final long SURFACE_WAIT_MS = 300L;
    // The ishtar daemon reports these immediately after physical down/up.
    // 6/20 reports local HBM readiness, not a new touch.
    private static final int VENDOR = 6;
    private static final int FINGER_DOWN = 22;
    private static final int FINGER_UP = 23;
    private static final long PRESS_LIMIT_NS = 1_500_000_000L;

    // One enrollment can take a while; progress extends it up to a hard cap.
    private static final long ENROLL_IDLE_MS = 180000L;
    private static final long ENROLL_EXTEND_MS = 90000L;
    private static final long ENROLL_LIMIT_MS = 900000L;
    // Keyguard authentication can stay armed while the screen is on; the
    // cap only bounds a session whose stop callback never arrives.
    private static final long AUTH_LIMIT_MS = 900000L;

    private static final Object LOCK = new Object();
    private static Session session;
    private static Thread watchdog;

    /** Host tests replace this to drive the watchdog without sleeping. */
    static LongSupplier nano;
    private static long now() {
        return nano == null ? System.nanoTime() : nano.getAsLong();
    }

    // A synchronous error may finish the client inside startHalOperation.
    private static java.lang.ref.WeakReference<Object> pending;
    public static void beforeStart(Object client) {
        synchronized (LOCK) {
            pending = new java.lang.ref.WeakReference<>(client);
        }
    }

    public static void afterAuth(Object client, boolean authenticated) {
        if (authenticated) onAuthStop(client);
        else setPressed(client, false);
    }

    /** Only redraw an existing surface. Never start a session or send HAL commands here. */
    public static void onAcquired(Object client, int info, int vendor) {
        if (info == VENDOR && (vendor == FINGER_DOWN || vendor == FINGER_UP)) {
            setPressed(client, vendor == FINGER_DOWN);
        }
    }

    private static void setPressed(Object client, boolean pressed) {
        synchronized (LOCK) {
            if (session == null || session.client != client) return;
            if ((session.pressUntil != 0) == pressed) return;
            session.pressUntil = pressed ? now() + PRESS_LIMIT_NS : 0;
            LOCK.notifyAll();
            try {
                post(session.surface, session.size, pressed);
            } catch (Throwable failure) {
                Log.e(TAG, "indicator redraw failed", failure);
            }
        }
    }

    private IshtarFodEngine() {}

    /** Only the Goodix under-display sensor this engine was written for. */
    static boolean supported() {
        try {
            return "ishtar".equals(SystemProperties.get("ro.product.odm.device"))
                    && "goodix_fod".equals(SystemProperties.get("persist.vendor.sys.fp.vendor"))
                    && "true".equals(SystemProperties.get("ro.hardware.fp.fod"))
                    && "2.0".equals(SystemProperties.get("ro.hardware.fp.fod.touch.ctl.version"));
        } catch (Throwable failed) {
            Log.e(TAG, "device check failed", failed);
            return false;
        }
    }

    /** Enrollment client started its HAL operation. */
    public static void onEnrollStart(Object client) {
        start(client, ENROLL);
    }

    /** Enrollment HAL operation stopped by Android, including cancel. */
    public static void onEnrollStop(Object client) {
        stop(client, ENROLL, "enrollment stopped");
    }

    /** Enrollment progress; zero remaining means the enrollment completed. */
    public static void onEnrollResult(Object client, int remaining) {
        try {
            synchronized (LOCK) {
                if (session == null || session.client != client || session.mode != ENROLL) {
                    return;
                }
                if (remaining <= 0) {
                    closeLocked("enrollment complete");
                    return;
                }
                setPressed(client, false);
                long extended = now() + ENROLL_EXTEND_MS * 1000000L;
                long limit = session.started + ENROLL_LIMIT_MS * 1000000L;
                session.deadline = Math.min(Math.max(session.deadline, extended), limit);
            }
        } catch (Throwable failed) {
            Log.e(TAG, "progress failed", failed);
        }
    }

    /** Enrollment failed in the HAL or in the framework. */
    public static void onEnrollError(Object client) {
        stop(client, ENROLL, "enrollment error");
    }

    /** Keyguard or app authentication started its HAL operation. */
    public static void onAuthStart(Object client) {
        start(client, AUTH);
    }

    /** Authentication finished, failed or was cancelled. */
    public static void onAuthStop(Object client) {
        stop(client, AUTH, "authentication stopped");
    }

    /** Authentication failed in the HAL. */
    public static void onAuthError(Object client) {
        stop(client, AUTH, "authentication error");
    }

    private static void start(Object client, int mode) {
        try {
            synchronized (LOCK) {
                if (pending == null || pending.get() != client) return;
                pending = null;
                if (!supported()) {
                    return;
                }
                if (session != null && session.client == client && session.mode == mode) {
                    return;
                }
                if (session != null) {
                    closeLocked("mode change");
                }
                int[] geometry = geometry();
                if (geometry == null) {
                    Log.e(TAG, "invalid sensor geometry");
                    return;
                }
                Session opened;
                try {
                    opened = open(geometry[0], geometry[1], geometry[2]);
                } catch (Throwable failed) {
                    Log.e(TAG, "indicator unavailable", failed);
                    return;
                }
                try {
                    opened.client = client;
                    opened.mode = mode;
                    if (command(ENGINE, mode == ENROLL ? ENROLL_START : AUTH_START) != 0) {
                        throw new IllegalStateException("engine start rejected");
                    }
                    opened.engine = true;
                    if (command(POLICY, OPERATION_POLICY) != 0) {
                        throw new IllegalStateException("operation policy rejected");
                    }
                    if (command(INDICATOR, INDICATOR_READY) != 0) {
                        throw new IllegalStateException("readiness rejected");
                    }
                    opened.ready = true;
                } catch (Throwable failed) {
                    Log.e(TAG, "engine start failed", failed);
                    close(opened);
                    return;
                }
                session = opened;
                opened.started = now();
                opened.deadline = opened.started
                        + (mode == ENROLL ? ENROLL_IDLE_MS : AUTH_LIMIT_MS) * 1000000L;
                try {
                    arm();
                } catch (Throwable failed) {
                    closeLocked("watchdog unavailable");
                    throw failed;
                }
                Log.i(TAG, mode == ENROLL ? "enrollment engine active" : "authentication engine active");
            }
        } catch (Throwable failed) {
            Log.e(TAG, "unexpected start failure", failed);
        }
    }

    /**
     * Each client only reverses its own engine pair. A late stop callback
     * from the other client must never tear down a live session.
     */
    private static void stop(Object client, int mode, String reason) {
        try {
            synchronized (LOCK) {
                if (pending != null && pending.get() == client) pending = null;
                if (session != null && session.client == client && session.mode == mode) {
                    closeLocked(reason);
                }
            }
        } catch (Throwable failed) {
            Log.e(TAG, "unexpected stop failure", failed);
        }
    }

    /** Called with the lock held; the binders are local and short. */
    private static void closeLocked(String reason) {
        Session closed = session;
        session = null;
        LOCK.notifyAll();
        close(closed);
        Log.i(TAG, "engine stopped: " + reason);
    }

    private static void close(Session closed) {
        // The donor stops the engine before releasing readiness; keep that
        // order so the vendor daemon sees the same teardown it proved.
        if (closed.engine) {
            closed.engine = false;
            int value = closed.mode == ENROLL ? ENROLL_STOP : AUTH_STOP;
            if (command(ENGINE, value) != 0) {
                Log.e(TAG, "engine stop rejected");
            }
        }
        if (closed.ready) {
            closed.ready = false;
            if (command(INDICATOR, INDICATOR_RELEASE) != 0) {
                Log.e(TAG, "indicator release rejected");
            }
        }
        closed.release();
    }

    /** One daemon thread for every session; it exits with the process. */
    private static void arm() {
        if (watchdog == null) {
            Thread worker = new Thread(new IshtarFodEngine(), "ishtar-fod-engine");
            worker.setDaemon(true);
            worker.start();
            watchdog = worker;
        }
        LOCK.notifyAll();
    }

    @Override public void run() {
        while (true) {
            try {
                synchronized (LOCK) {
                    if (session == null) {
                        LOCK.wait();
                        continue;
                    }
                    sweep();
                    if (session == null) continue;
                    long wake = session.pressUntil == 0 ? session.deadline
                            : Math.min(session.deadline, session.pressUntil);
                    long remaining = wake - now();
                    // Sleep until the deadline instead of polling, so an idle
                    // system_server wakes only when a session actually needs it.
                    LOCK.wait(Math.max(1L, (remaining + 999999L) / 1000000L));
                }
            } catch (InterruptedException ignored) {
                // Process-lifetime daemon: keep watching.
            } catch (Throwable failed) {
                Log.e(TAG, "watchdog stop failed", failed);
            }
        }
    }

    /** One watchdog pass; hosts call it directly with a controlled clock. */
    static void sweep() {
        synchronized (LOCK) {
            if (session != null && now() >= session.deadline) {
                closeLocked("watchdog");
            } else if (session != null && session.pressUntil != 0 && now() >= session.pressUntil) {
                setPressed(session.client, false);
            }
        }
    }

    /** A translucent disc keeps the ridges legible on both light and dark wallpapers. */
    static void draw(Canvas canvas, int size, boolean pressed) {
        canvas.drawColor(0, PorterDuff.Mode.CLEAR);
        Paint paint = new Paint();
        paint.setAntiAlias(true);
        float radius = size / 2f;
        if (pressed) {
            // Preserve the successful V14 capture frame at the exact sensor size.
            paint.setColor(0xFFFFFFFF);
            canvas.drawCircle(radius, radius, radius - 3f, paint);
            return;
        }
        int checkpoint = canvas.save();
        try {
            canvas.scale(size / 100f, size / 100f);
            paint.setColor(0x68151B25);
            canvas.drawCircle(50, 50, 48, paint);
            paint.setStyle(Paint.Style.STROKE);
            paint.setColor(0x66FFFFFF);
            paint.setStrokeWidth(0.85f);
            canvas.drawCircle(50, 50, 47.6f, paint);
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeWidth(3.4f);
            paint.setColor(0xFFFFFFFF);
            Path lines = new Path();
            lines.moveTo(30, 24);
            lines.cubicTo(41, 15, 59, 15, 70, 24);
            lines.moveTo(21, 50);
            lines.cubicTo(22, 36, 34, 26, 50, 26);
            lines.cubicTo(66, 26, 79, 37, 79, 52);
            lines.moveTo(24, 65);
            lines.cubicTo(28, 61, 29, 56, 29, 51);
            lines.cubicTo(29, 41, 38, 34, 50, 34);
            lines.cubicTo(62, 34, 71, 42, 71, 52);
            lines.cubicTo(71, 56, 73, 60, 77, 62);
            lines.moveTo(30, 72);
            lines.cubicTo(36, 66, 37, 58, 37, 52);
            lines.cubicTo(37, 46, 42, 42, 50, 42);
            lines.cubicTo(57, 42, 63, 46, 63, 52);
            lines.cubicTo(63, 60, 66, 66, 72, 70);
            lines.moveTo(37, 78);
            lines.cubicTo(43, 71, 45, 62, 45, 55);
            lines.cubicTo(45, 49, 54, 48, 55, 55);
            lines.cubicTo(56, 64, 59, 71, 65, 77);
            lines.moveTo(46, 81);
            lines.cubicTo(48, 78, 49, 74, 50, 70);
            lines.cubicTo(52, 74, 54, 78, 56, 81);
            canvas.drawPath(lines, paint);
        } finally {
            canvas.restoreToCount(checkpoint);
        }
    }

    private static void post(Surface surface, int size, boolean pressed) {
        Canvas canvas = surface.lockCanvas(null);
        if (canvas == null) throw new IllegalStateException("indicator canvas unavailable");
        try {
            draw(canvas, size, pressed);
        } finally {
            surface.unlockCanvasAndPost(canvas);
        }
    }

    private static Session open(int size, int x, int y) throws Exception {
        SurfaceControl control = new SurfaceControl.Builder()
                .setName(SURFACE_NAME)
                .setBufferSize(size, size)
                .setFormat(FORMAT_RGBA_8888)
                .build();
        Surface surface = null;
        try {
            SurfaceControl.Transaction transaction = new SurfaceControl.Transaction();
            try {
                transaction.setLayerStack(control, LAYER_STACK);
                transaction.setLayer(control, LAYER);
                transaction.setPosition(control, x, y);
                transaction.show(control);
                transaction.apply();
            } finally {
                transaction.close();
            }
            surface = new Surface(control);
            post(surface, size, false);
            long until = now() + SURFACE_WAIT_MS * 1000000L;
            while (!surface.isValid()) {
                if (now() >= until) {
                    throw new IllegalStateException("indicator surface invalid");
                }
                Thread.sleep(20L);
            }
            return new Session(control, surface, size);
        } catch (Exception failed) {
            if (surface != null) {
                surface.release();
            }
            control.release();
            throw failed;
        }
    }

    private static int command(int code, int value) {
        try {
            IHwBinder binder = HwBinder.getService(INTERFACE, "default");
            if (binder == null) {
                throw new IllegalStateException("fingerprint extension unavailable");
            }
            HwParcel request = new HwParcel();
            HwParcel reply = new HwParcel();
            try {
                request.writeInterfaceToken(INTERFACE);
                request.writeInt32(code);
                request.writeInt32(value);
                binder.transact(TRANSACTION, request, reply, 0);
                reply.verifySuccess();
                return reply.readInt32();
            } finally {
                request.releaseTemporaryStorage();
                reply.release();
            }
        } catch (Throwable failed) {
            Log.e(TAG, "command " + code + "/" + value + " failed", failed);
            return -1;
        }
    }

    private static int[] geometry() {
        int[] size = pair(SystemProperties.get(SIZE));
        int[] position = pair(SystemProperties.get(POSITION));
        if (size == null || position == null || size[0] != size[1]
                || size[0] < MIN_SIZE || size[0] > MAX_SIZE) {
            return null;
        }
        return new int[]{size[0], position[0], position[1]};
    }

    private static int[] pair(String value) {
        if (value == null) {
            return null;
        }
        String[] parts = value.split(",");
        if (parts.length != 2) {
            return null;
        }
        try {
            int first = Integer.parseInt(parts[0].trim());
            int second = Integer.parseInt(parts[1].trim());
            return first < 0 || second < 0 ? null : new int[]{first, second};
        } catch (NumberFormatException invalid) {
            return null;
        }
    }

    private static final class Session {
        final SurfaceControl control;
        final Surface surface;
        final int size;
        long pressUntil;
        Object client;
        int mode = NONE;
        long started;
        long deadline;
        boolean engine;
        boolean ready;

        Session(SurfaceControl control, Surface surface, int size) {
            this.control = control;
            this.surface = surface;
            this.size = size;
        }

        void release() {
            try {
                surface.release();
            } catch (Throwable failed) {
                Log.e(TAG, "surface release failed", failed);
            }
            try {
                control.release();
            } catch (Throwable failed) {
                Log.e(TAG, "control release failed", failed);
            }
        }
    }
}
""");
        // ===== IshtarHooks.java =====
        units.put("IshtarHooks.java", """
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.Opcode;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction10x;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction35c;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.Instruction;
import com.android.tools.smali.dexlib2.iface.instruction.ReferenceInstruction;
import com.android.tools.smali.dexlib2.iface.reference.MethodReference;
import com.android.tools.smali.dexlib2.immutable.ImmutableClassDef;
import com.android.tools.smali.dexlib2.immutable.ImmutableMethod;
import com.android.tools.smali.dexlib2.immutable.reference.ImmutableMethodReference;
import com.android.tools.smali.dexlib2.writer.io.FileDataStore;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import java.io.File;
import java.util.*;

/**
 * Copy the ishtar enrollment callbacks and CN launcher hook, then bind the
 * ishtar optical engine to both Global fingerprint clients: enrollment and
 * authentication. Each proxy leaves the ColorOS method untouched.
 */
public final class IshtarHooks {
    static final String FACE = "Lcom/android/server/biometrics/sensors/face/aidl/AidlResponseHandler;";
    static final String EXT = "Lcom/android/server/biometrics/sensors/face/aidl/FaceAidlResponseHandlerExtImpl;";
    static final String AMS = "Lcom/android/server/am/ActivityManagerService;";
    static final String START = "startService(Landroid/app/IApplicationThread;Landroid/content/Intent;Ljava/lang/String;ZLjava/lang/String;Ljava/lang/String;I)Landroid/content/ComponentName;";
    static final String SEARCH = "tryIshtarCircleToSearch(Landroid/content/Intent;Ljava/lang/String;)Landroid/content/ComponentName;";
    static final String HANDLE = "handleIshtarEnrollFrame(Landroid/hardware/biometrics/face/EnrollmentFrame;)Z";

    // Every Global fingerprint hook is a thin proxy in front of the untouched
    // ColorOS method, so no existing branch is reimplemented or bypassed.
    static final String ENROLL = "Lcom/android/server/biometrics/sensors/fingerprint/aidl/FingerprintEnrollClient;";
    static final String ENGINE = "Lcom/android/server/IshtarFodEngine;";
    static final String SESSION = "Lcom/android/server/IshtarFodEngine$Session;";
    static final String IDENTIFIER = "Landroid/hardware/biometrics/BiometricAuthenticator$Identifier;";
    static final String HAL_START = "startHalOperation()V";
    static final String HAL_STOP = "stopHalOperation()V";
    static final String AUTH = "Lcom/android/server/biometrics/sensors/fingerprint/aidl/FingerprintAuthenticationClient;";
    static final String ENROLL_RESULT = "onEnrollResult(" + IDENTIFIER + "I)V";
    static final String FAIL = "onError(II)V";
    static final String ACQUIRED = "onAcquired(II)V";
    // Enrollment and authentication keep separate vendor engine states. Each
    // client reverses exactly the pair it started.
    static final String[] ENROLL_TARGET = {HAL_START, HAL_STOP, ENROLL_RESULT, FAIL, ACQUIRED};
    static final String[] ENROLL_KEEP = {"startHalOperation$ishtar", "stopHalOperation$ishtar",
            "onEnrollResult$ishtar", "onError$ishtar", "onAcquired$ishtar"};
    static final String[] ENROLL_PROXY = {"onEnrollStart", "onEnrollStop", "onEnrollResult",
            "onEnrollError", "onAcquired"};
    static final String[] AUTH_TARGET = {HAL_START, HAL_STOP, FAIL, "handleLifecycleAfterAuth(Z)V", ACQUIRED};
    static final String[] AUTH_KEEP = {"startHalOperation$ishtar", "stopHalOperation$ishtar",
            "onError$ishtar", "handleLifecycleAfterAuth$ishtar", "onAcquired$ishtar"};
    static final String[] AUTH_PROXY = {"onAuthStart", "onAuthStop", "onAuthError", "afterAuth", "onAcquired"};
    static final String OBJECT = "Ljava/lang/Object;";

    static String signature(Method m) {
        return m.getName()+"("+String.join("",m.getParameterTypes())+")"+m.getReturnType();
    }
    static ClassDef merge(ClassDef current, ClassDef old, Set<String> edits) {
        if (old == null || !Objects.equals(current.getSuperclass(),old.getSuperclass()))
            throw new IllegalStateException(current.getType());
        List<Field> fields = new ArrayList<>();
        current.getFields().forEach(fields::add);
        if (current.getType().equals(FACE)) {
            int before = fields.size();
            for (Field f: old.getFields()) if (f.getName().startsWith("sIshtar")) fields.add(f);
            if (fields.size() != before+4) throw new IllegalStateException("Enrollment fields");
        }
        Map<String,Method> methods = new LinkedHashMap<>();
        for (Method m: current.getMethods()) methods.put(signature(m),m);
        Set<String> seen = new HashSet<>();
        for (Method m: old.getMethods()) {
            String sig = signature(m);
            if (!edits.contains(sig)) continue;
            Method prev = methods.put(sig,m);
            if ((prev == null) != Set.of(SEARCH,HANDLE).contains(sig) ||
                (prev != null && prev.getAccessFlags() != m.getAccessFlags()))
                throw new IllegalStateException(sig);
            seen.add(sig);
        }
        if (!seen.equals(edits)) throw new IllegalStateException("Unexpected v1 methods " + seen);
        System.out.println(current.getType()+" "+seen);
        return new ImmutableClassDef(current.getType(),current.getAccessFlags(),current.getSuperclass(),
                current.getInterfaces(),current.getSourceFile(),current.getAnnotations(),fields,methods.values());
    }

    static BuilderInstruction35c call(Opcode opcode, String type, String name, List<String> params,
                                      String ret, int... registers) {
        if (registers.length > 5) throw new IllegalStateException("too many registers for " + name);
        int[] v = new int[5];
        for (int i = 0; i < registers.length; i++) v[i] = registers[i];
        return new BuilderInstruction35c(opcode, registers.length, v[0], v[1], v[2], v[3], v[4],
                new ImmutableMethodReference(type, name, params, ret));
    }

    /**
     * Keep the original body under a new name and run it first, so the HAL
     * session exists before the vendor engine is enabled or disabled.
     */
    static void hook(List<Method> out, Method m, String keep, String proxyName) {
        MethodImplementation body = m.getImplementation();
        List<String> params = new ArrayList<>();
        for (CharSequence param : m.getParameterTypes()) params.add(param.toString());
        int registers = 1 + params.size();
        if (body == null || !m.getReturnType().equals("V") || body.getRegisterCount() < registers)
            throw new IllegalStateException("fingerprint method " + signature(m));
        out.add(new ImmutableMethod(m.getDefiningClass(), keep, m.getParameters(), m.getReturnType(),
                m.getAccessFlags(), m.getAnnotations(), m.getHiddenApiRestrictions(), body));
        int[] original = new int[registers];
        for (int i = 0; i < registers; i++) original[i] = i;
        MutableMethodImplementation proxy = new MutableMethodImplementation(registers);
        if (signature(m).equals(HAL_START)) {
            proxy.addInstruction(call(Opcode.INVOKE_STATIC, ENGINE, "beforeStart", List.of(OBJECT), "V", 0));
        }
        proxy.addInstruction(call(Opcode.INVOKE_VIRTUAL, m.getDefiningClass(), keep, params,
                m.getReturnType(), original));
        boolean result = proxyName.equals("onEnrollResult") || proxyName.equals("afterAuth");
        proxy.addInstruction(call(Opcode.INVOKE_STATIC, ENGINE, proxyName, engineArgs(proxyName), "V",
                proxyName.equals("onAcquired") ? original : result ? new int[]{0, registers - 1} : new int[]{0}));
        proxy.addInstruction(new BuilderInstruction10x(Opcode.RETURN_VOID));
        out.add(new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(),
                m.getReturnType(), m.getAccessFlags(), m.getAnnotations(), m.getHiddenApiRestrictions(), proxy));
    }

    static List<String> engineArgs(String proxyName) {
        if (proxyName.equals("onAcquired")) return List.of(OBJECT, "I", "I");
        if (proxyName.equals("onEnrollResult")) return List.of(OBJECT, "I");
        if (proxyName.equals("afterAuth")) return List.of(OBJECT, "Z");
        return List.of(OBJECT);
    }

    static ClassDef patch(ClassDef current, String[] targets, String[] keeps, String[] proxies) {
        for (Method m : current.getMethods()) {
            String sig = signature(m);
            if (sig.contains("$ishtar(")) throw new IllegalStateException("already hooked " + sig);
        }
        List<Method> methods = new ArrayList<>();
        boolean[] found = new boolean[targets.length];
        for (Method m : current.getMethods()) {
            int index = Arrays.asList(targets).indexOf(signature(m));
            if (index < 0) methods.add(m);
            else {
                hook(methods, m, keeps[index], proxies[index]);
                if (found[index]) throw new IllegalStateException("duplicate " + targets[index]);
                found[index] = true;
            }
        }
        for (int i = 0; i < found.length; i++)
            if (!found[i]) throw new IllegalStateException("missing " + targets[i]);
        return new ImmutableClassDef(current.getType(), current.getAccessFlags(), current.getSuperclass(),
                current.getInterfaces(), current.getSourceFile(), current.getAnnotations(),
                current.getFields(), methods);
    }

    static String kept(String keep, String target) {
        return keep + target.substring(target.indexOf('('));
    }

    static void check(ClassDef client, String[] targets, String[] keeps, String[] proxies) {
        Map<String,Method> methods = new HashMap<>();
        for (Method m : client.getMethods()) methods.put(signature(m), m);
        for (int i = 0; i < targets.length; i++) {
            Method proxy = methods.get(targets[i]);
            Method kept = methods.get(kept(keeps[i], targets[i]));
            if (proxy == null || kept == null) throw new IllegalStateException("missing " + targets[i]);
            if (proxy.getImplementation() == null) throw new IllegalStateException("proxy body " + targets[i]);
            List<Instruction> body = new ArrayList<>();
            for (Instruction instruction : proxy.getImplementation().getInstructions()) body.add(instruction);
            if (targets[i].equals(HAL_START)) {
                Instruction prior = body.remove(0);
                if (prior.getOpcode() != Opcode.INVOKE_STATIC ||
                        !((ReferenceInstruction)prior).getReference().equals(
                            new ImmutableMethodReference(ENGINE, "beforeStart", List.of(OBJECT), "V")))
                    throw new IllegalStateException("client identity hook");
            }
            if (body.size() != 3 ||
                    proxy.getImplementation().getRegisterCount() != 1 + proxy.getParameterTypes().size())
                throw new IllegalStateException("proxy body " + targets[i]);
            if (proxy.getAccessFlags() != kept.getAccessFlags())
                throw new IllegalStateException("access flags " + targets[i]);
            if (!(body.get(0) instanceof ReferenceInstruction)
                    || !(body.get(1) instanceof ReferenceInstruction)
                    || body.get(0).getOpcode() != Opcode.INVOKE_VIRTUAL
                    || body.get(1).getOpcode() != Opcode.INVOKE_STATIC
                    || body.get(2).getOpcode() != Opcode.RETURN_VOID)
                throw new IllegalStateException("proxy instructions " + targets[i]);
            MethodReference original = (MethodReference) ((ReferenceInstruction) body.get(0)).getReference();
            MethodReference engine = (MethodReference) ((ReferenceInstruction) body.get(1)).getReference();
            if (!engine.getDefiningClass().equals(ENGINE) || !engine.getName().equals(proxies[i]))
                throw new IllegalStateException("proxy engine call " + targets[i]);
            if (!engine.getParameterTypes().equals(engineArgs(proxies[i])) ||
                    !engine.getReturnType().equals("V")) throw new IllegalStateException("engine signature");
            if (!original.getDefiningClass().equals(client.getType()) || !original.getName().equals(keeps[i]))
                throw new IllegalStateException("proxy original call " + targets[i]);
        }
    }

    static ClassDef single(DexFile file, String type) {
        ClassDef found = null;
        for (ClassDef c : file.getClasses()) {
            if (!c.getType().equals(type)) continue;
            if (found != null) throw new IllegalStateException("duplicate " + type);
            found = c;
        }
        return found;
    }

    public static void main(String[] args) throws Exception {
        DexFile donor = DexFileFactory.loadDexFile(new File(args[0]),null);
        DexFile prior = DexFileFactory.loadDexFile(new File(args[1]),null);
        String component = args[3];
        String region = args[4];
        boolean enrollment = component.equals("services") && (region.equals("gl") || region.equals("cn-v19"));
        String engineDex = args.length > 5 ? args[5] : "";
        Map<String,Set<String>> edits = new HashMap<>();
        if (component.equals("oplus-services")) edits.put(EXT,Set.of("onAcquired(II)Z"));
        else if (!region.equals("cn-v19")) {
            edits.put(FACE,Set.of(HANDLE,"onEnrollmentFrame(Landroid/hardware/biometrics/face/EnrollmentFrame;)V", "onEnrollmentProgress(II)V"));
            if (region.equals("cn")) edits.put(AMS,Set.of(START,SEARCH));
        }
        Map<String,ClassDef> old = new HashMap<>();
        for (ClassDef c: prior.getClasses()) if (edits.containsKey(c.getType())) old.put(c.getType(),c);
        List<ClassDef> engine = new ArrayList<>();
        if (enrollment) {
            if (engineDex.isEmpty()) throw new IllegalStateException("missing engine dex");
            DexFile built = DexFileFactory.loadDexFile(new File(engineDex), null);
            List<String> names = new ArrayList<>();
            for (ClassDef c : built.getClasses()) names.add(c.getType());
            if (!Set.copyOf(names).equals(Set.of(ENGINE, SESSION)) || names.size() != 2)
                throw new IllegalStateException("engine dex classes " + names);
            engine.add(single(built, ENGINE));
            engine.add(single(built, SESSION));
            for (ClassDef cls : engine) for (Method method : cls.getMethods()) {
                if (method.getImplementation() == null) continue;
                for (Instruction insn : method.getImplementation().getInstructions()) {
                    if (insn.getOpcode() == Opcode.INVOKE_CUSTOM || insn.getOpcode() == Opcode.INVOKE_CUSTOM_RANGE)
                        throw new IllegalStateException("unsupported ART bootstrap in " + signature(method));
                }
            }
            for (ClassDef c : engine) if (c == null) throw new IllegalStateException("engine class");
        } else if (!engineDex.isEmpty()) {
            throw new IllegalStateException("unexpected engine dex");
        }
        ClassDef enroll = null;
        ClassDef auth = null;
        DexPool pool = new DexPool(donor.getOpcodes());
        for (ClassDef c: donor.getClasses()) {
            String type = c.getType();
            ClassDef next = edits.containsKey(type) ? merge(c,old.get(type),edits.remove(type)) : c;
            if (enrollment && type.equals(ENROLL)) {
                next = patch(next, ENROLL_TARGET, ENROLL_KEEP, ENROLL_PROXY);
                enroll = next;
            }
            if (enrollment && type.equals(AUTH)) {
                next = patch(next, AUTH_TARGET, AUTH_KEEP, AUTH_PROXY);
                auth = next;
            }
            pool.internClass(next);
        }
        if (!edits.isEmpty() || pool.hasOverflowed()) throw new IllegalStateException("Incomplete dex");
        if (enrollment && (enroll == null || auth == null))
            throw new IllegalStateException("fingerprint clients missing");
        for (ClassDef c : engine) pool.internClass(c);
        FileDataStore store = new FileDataStore(new File(args[2]));
        try { pool.writeTo(store); } finally { store.close(); }
        DexFile result = DexFileFactory.loadDexFile(new File(args[2]),null);
        if (result.getClasses().size() != donor.getClasses().size() + engine.size())
            throw new IllegalStateException("Class count");
        if (enrollment) {
            ClassDef patchedEnroll = single(result, ENROLL);
            ClassDef patchedAuth = single(result, AUTH);
            check(patchedEnroll, ENROLL_TARGET, ENROLL_KEEP, ENROLL_PROXY);
            check(patchedAuth, AUTH_TARGET, AUTH_KEEP, AUTH_PROXY);
            Map<String,Method> methods = new HashMap<>();
            for (Method m : patchedEnroll.getMethods()) methods.put(signature(m), m);
            Method resultMethod = methods.get(ENROLL_RESULT);
            if (resultMethod == null || !resultMethod.getParameterTypes().equals(List.of(IDENTIFIER, "I")))
                throw new IllegalStateException("enrollment result signature");
        }
    }
}
""");
        // ===== IshtarMotion.java =====
        units.put("IshtarMotion.java", """
package android.hardware;

/** Three alternating linear acceleration peaks along a consistent direction. */
final class IshtarMotion {
    private float x, y, z;
    private int peaks;
    private long last, start, cooldown;
    boolean sample(long nanos, float[] v) {
        if (v == null || v.length < 3 || nanos < cooldown) return false;
        float magnitude = (float)Math.sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2]);
        if (!Float.isFinite(magnitude) || magnitude < 12f) return false;
        if (nanos - last > 330000000L || nanos - start > 720000000L) peaks = 0;
        if (peaks > 0 && (nanos - last < 65000000L || (x*v[0]+y*v[1]+z*v[2])/magnitude > -.68f))
            return false;
        if (peaks == 0) start = nanos;
        x=v[0]/magnitude; y=v[1]/magnitude; z=v[2]/magnitude;
        last = nanos;
        if (++peaks < 3) return false;
        peaks = 0;
        cooldown = nanos + 1600000000L;
        return true;
    }
}
""");
        // ===== IshtarPanel.java =====
        units.put("IshtarPanel.java", """
package com.android.server.display.color;

import android.content.Context;
import android.provider.Settings;
import android.util.Log;
import java.lang.reflect.Method;

/** Global ishtar only. Keep ColorOS's stored mode IDs and its own temperature slider. */
public final class IshtarPanel {
    private static final int STANDARD = 301;
    private static final int NATURAL = 303;
    private static final int VIVID = 307;
    private static final int MANAGED = 0;
    // ishtar QDCM: hal_srgb/hal_dcip3, smart_MC and hal_native.
    private static final int CALIBRATED = 257, SMART = 258, NATIVE = 256;
    private static final int OPLUS_WCG = 23111;
    private static volatile int routedWcg;
    // Separate from Night Display (100), automatic white balance (125),
    // accessibility (150-300) and Oplus eye comfort / RGB (400).
    private static final int PANEL_LEVEL = 124;
    private static final String KEY = "ishtar_panel_rgb";
    private static final ThreadLocal<Integer> PROFILE = new ThreadLocal<>();

    private IshtarPanel() {}

    static int androidMode(int mode) {
        // Keep Android's managed color calculations (Night Display, RBC).
        // Select the panel's actual render intent only at the manager boundary.
        return mode == VIVID || mode == STANDARD || mode == NATURAL ? MANAGED : mode;
    }
    static int composition(int mode, int original) {
        return mode == STANDARD ? 7 : mode == NATURAL || mode == VIVID ? 9 : original;
    }
    static int intent(int profile, int original) {
        return profile == STANDARD ? CALIBRATED : profile == NATURAL ? SMART : profile == VIVID ? NATIVE : original;
    }
    public static boolean setColorMode(DisplayTransformManager manager, int mode,
            float[] night, float[] dim, int originalComposition) {
        Integer selected=PROFILE.get();
        try {
            int nativeComposition=selected==null ? originalComposition : composition(selected,originalComposition);
            int renderIntent=selected==null ? mode : intent(selected,mode);
            return manager.setColorMode(renderIntent,night,dim,nativeComposition);
        } finally { PROFILE.remove(); }
    }
    public static void afterColorMode(Context context, int oplusMode) {
        handleColorMode(context,oplusMode,null);
    }
    // ColorOS can enable its proprietary render-intent table before the
    // display manager is registered. Let Xiaomi handle the gamut instead.
    // Use the donor's own Binder and parcel writer, including at startup.
    private static boolean routeWcg(Object feature,int selection) {
        if (feature==null) return false;
        if (selection<10 || selection>12) { routedWcg=0; return false; }
        try {
            Method send=feature.getClass().getDeclaredMethod("transactSurfaceFlinger",int.class,int[].class);
            send.setAccessible(true);
            send.invoke(feature,OPLUS_WCG,new int[]{selection-10,0,0});
            routedWcg=selection;
        } catch (ReflectiveOperationException | RuntimeException failure) {
            Log.w("IshtarPanel","Panel gamut routing unavailable",failure);
        }
        // Never fall through to the unsupported OPPO table for these modes.
        return true;
    }
    public static boolean handleWcg(Object feature) {
        if (feature==null) return false;
        try {
            java.lang.reflect.Field mode=feature.getClass().getDeclaredField("mCurrentColorMode");
            mode.setAccessible(true);
            int selection=mode.getInt(feature);
            // Temperature animations can notify us on every frame.
            if (selection>=10 && selection<=12 && routedWcg==selection) return true;
            return routeWcg(feature,selection);
        } catch (ReflectiveOperationException | RuntimeException failure) { return false; }
    }
    public static boolean handleColorMode(Context context, int oplusMode, Object feature) {
        int mode=oplusMode==10 ? STANDARD : oplusMode==11 ? NATURAL : oplusMode==12 ? VIVID : -1;
        if (mode<0 || context==null) return false;
        routeWcg(feature,oplusMode);
        try {
            Class<?> local=Class.forName("com.android.server.LocalServices");
            DisplayTransformManager manager=(DisplayTransformManager)local.getMethod("getService",Class.class)
                    .invoke(null,DisplayTransformManager.class);
            // The donor has already published the mode. ColorDisplayService
            // will read that value during setup if this is an early callback.
            if (manager==null) return true;
            Method read=DisplayTransformManager.class.getMethod("getColorMatrix",int.class);
            float[] night=(float[])read.invoke(manager,100),dim=(float[])read.invoke(manager,250);
            int nativeMode=configure(context,manager,mode);
            if (!setColorMode(manager,nativeMode,night,dim,-1))
                Log.w("IshtarPanel","Display manager rejected profile "+mode);
            else Log.i("IshtarPanel","Requested profile "+mode+" on gamut "+composition(mode,-1)+" intent "+intent(mode,-1));
            return true;
        } catch (ReflectiveOperationException | RuntimeException | LinkageError failure) {
            PROFILE.remove();
            Log.w("IshtarPanel","Native color mode unavailable ("+failure.getClass().getSimpleName()+")");
            return true; // Leave the published mode to the system observer.
        }
    }

    private static float[] gains(String rgb) {
        if (rgb == null || rgb.length() > 14) return null;
        String[] channels = rgb.split(",", -1);
        if (channels.length != 3) return null;
        float[] result = new float[3];
        try {
            for (int i = 0; i < 3; i++) {
                int value = Integer.parseInt(channels[i]);
                if (value < 800 || value > 1000) return null;
                result[i] = value / 1000f;
            }
        } catch (NumberFormatException invalid) {
            return null;
        }
        return result;
    }

    static float[] matrix(int mode, String rgb) {
        // Use the saved calibration as Natural. Apply small relative trims
        // *after* validation so even an 800 channel remains a valid baseline.
        // The donor cannot identify this panel and uses one CCT for all modes.
        float saturation = mode == VIVID ? 1.16f : mode == STANDARD ? .92f : 1f;
        float[] gain = gains(rgb == null ? "835,880,1000" : rgb);
        if (gain == null && saturation != 1f) gain = new float[]{1f,1f,1f};
        if (mode == STANDARD) gain[2] *= .94f;
        if (mode == VIVID) { gain[0] *= .96f; gain[1] *= .975f; }
        if (gain == null && saturation == 1f) return null;
        float[] luma = {0.2126f, 0.7152f, 0.0722f};
        float[] m = new float[16];
        for (int col = 0; col < 3; col++) {
            for (int row = 0; row < 3; row++) {
                float coefficient = (1f - saturation) * luma[col] + (row == col ? saturation : 0f);
                m[4 * col + row] = coefficient * (gain == null ? 1f : gain[row]);
            }
        }
        m[15] = 1f;
        return m;
    }

    public static int configure(Context context, DisplayTransformManager manager, int mode) {
        PROFILE.set(mode);
        String rgb = null;
        try {
            rgb = Settings.Global.getString(context.getContentResolver(), KEY);
        } catch (RuntimeException unavailable) {
            Log.w("IshtarPanel", "Panel gains unavailable", unavailable);
        }
        try {
            manager.setColorMatrix(PANEL_LEVEL, matrix(mode, rgb));
        } catch (RuntimeException failure) {
            Log.w("IshtarPanel", "Panel transform unavailable", failure);
        }
        return androidMode(mode);
    }
}
""");
        // ===== IshtarParkedApps.java =====
        units.put("IshtarParkedApps.java", """
package android.app;

import android.content.ComponentName;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.util.Log;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Supply ordinary launcher candidates to Android Auto's parked provider only.
 * The returned ResolveInfo objects come from the same caller's PackageManager.
 * Android Auto still applies its own app, vehicle and parked-state checks.
 * No component state, install source, application category or display is changed. */
public final class IshtarParkedApps {
    private static final String HOST = IshtarPhoneApps.HOST;
    static final String CAR = "android.intent.category.CAR_LAUNCHER";
    private static final String TAG = "IshtarParkedApps";
    private static final Set<ComponentName> EXTRA = Collections.synchronizedSet(new HashSet<ComponentName>());
    private IshtarParkedApps() {}
    static boolean additional(ComponentName id) { return EXTRA.contains(id); }
    static void markAdditional(ComponentName id) { EXTRA.add(id); }

    static boolean host(String pkg, String process) {
        return HOST.equals(pkg) && (HOST.equals(process) || (HOST+":projection").equals(process)
                || (HOST+":car").equals(process));
    }
    private static Application caller() {
        Application app=ActivityThread.currentApplication();
        return app!=null && host(app.getPackageName(),Application.getProcessName()) ? app : null;
    }
    private static boolean plain(Intent i) {
        return i.getData()==null && i.getType()==null && i.getSelector()==null && i.getPackage()==null;
    }
    static boolean discovery(Intent i, int flags) {
        return i!=null && (flags==0 || flags==PackageManager.GET_META_DATA)
                && Intent.ACTION_MAIN.equals(i.getAction()) && i.hasCategory(CAR)
                && i.getCategories().size()==1 && i.getComponent()==null && plain(i);
    }
    static ComponentName publicLauncher(ResolveInfo ri) {
        ActivityInfo a = ri==null ? null : ri.activityInfo;
        if (a==null || !a.enabled || !a.exported || a.permission!=null || a.applicationInfo==null
                || !a.applicationInfo.enabled || (a.applicationInfo.flags & (ApplicationInfo.FLAG_SUSPENDED
                    | ApplicationInfo.FLAG_SYSTEM | ApplicationInfo.FLAG_UPDATED_SYSTEM_APP))!=0
                || a.name==null || a.packageName==null || HOST.equals(a.packageName)) return null;
        return new ComponentName(a.packageName,a.name);
    }
    static List<ResolveInfo> launchers(PackageManager pm, List<ResolveInfo> source) {
        List<ResolveInfo> sorted=new ArrayList<>();
        for (ResolveInfo row:source) if (publicLauncher(row)!=null) sorted.add(row);
        Collections.sort(sorted,new Comparator<ResolveInfo>() {
            public int compare(ResolveInfo a,ResolveInfo b) {
                return publicLauncher(a).flattenToString().compareTo(publicLauncher(b).flattenToString());
            }
        });
        Map<String,ResolveInfo> selected=new LinkedHashMap<>();
        for (ResolveInfo row:sorted) {
            ComponentName id=publicLauncher(row);
            ResolveInfo previous=selected.get(id.getPackageName());
            if (previous==null) selected.put(id.getPackageName(),row);
            else {
                Intent preferred=pm.getLaunchIntentForPackage(id.getPackageName());
                if (preferred!=null && id.equals(preferred.getComponent())) selected.put(id.getPackageName(),row);
            }
        }
        return new ArrayList<>(selected.values());
    }
    static List<ResolveInfo> combine(List<ResolveInfo> original, List<ResolveInfo> launchers) {
        Set<String> nativePackages=new HashSet<>();
        for (ResolveInfo r:original) if (r.activityInfo!=null) nativePackages.add(r.activityInfo.packageName);
        Set<String> seen=new HashSet<>(nativePackages);
        List<ResolveInfo> out=new ArrayList<>(original);
        for (ResolveInfo r:launchers) {
            ComponentName c=publicLauncher(r);
            if (c!=null && seen.add(c.getPackageName())) { out.add(r); markAdditional(c); }
        }
        return out.size()==original.size() ? original : out;
    }
    // The typed overload invokes the original implementation and cannot call this hook.
    static List<ResolveInfo> query(PackageManager pm, String category, String pkg, int flags) {
        Intent request=new Intent(Intent.ACTION_MAIN).addCategory(category).setPackage(pkg);
        return pm.queryIntentActivities(request,PackageManager.ResolveInfoFlags.of(flags));
    }
    static List<ResolveInfo> candidates(PackageManager pm, Intent i, int flags, List<ResolveInfo> original) {
        try {
            Application app=caller();
            if (original==null || !discovery(i,flags) || app==null) return original;
            List<ResolveInfo> result=combine(original,launchers(pm,query(pm,Intent.CATEGORY_LAUNCHER,null,flags)));
            // Android Auto otherwise assumes every newly discovered component
            // is enabled. Seed only missing extra-app keys before it reads them.
            SharedPreferences preferences=app.getSharedPreferences("LAUNCHER_APP_ENABLED_DISABLED",0);
            SharedPreferences.Editor defaults=null;
            for (int index=original.size();index<result.size();index++) {
                ComponentName id=publicLauncher(result.get(index));
                if (id!=null && !preferences.contains(id.flattenToString())) {
                    if (defaults==null) defaults=preferences.edit();
                    defaults.putBoolean(id.flattenToString(),false);
                }
            }
            if (defaults!=null && !defaults.commit()) return original;
            Log.i(TAG,"Parked discovery added candidates="+(result.size()-original.size()));
            return result;
        } catch (RuntimeException | LinkageError ignored) { return original; }
    }
    // All activities answering ACTION_MAIN with no category filter (user apps
    // plus launcher aliases). publicLauncher() filters to enabled, exported,
    // permissionless, non-suspended entries and drops the host itself.
    static List<ResolveInfo> queryAll(PackageManager pm, int flags) {
        Intent request=new Intent(Intent.ACTION_MAIN);
        return pm.queryIntentActivities(request,PackageManager.ResolveInfoFlags.of(flags));
    }
    // The installed parked intent processor adds CAR_LAUNCHER to its explicit
    // target. Match the actual public intent filter for an ordinary launcher.
    // Re-query in the launch process because discovery runs in a different one.
    static String explicit(PackageManager pm, Intent i) {
        ComponentName c=i.getComponent();
        if (c==null || !plain(i) || (i.getAction()!=null && !Intent.ACTION_MAIN.equals(i.getAction()))
                || (i.getCategories()!=null && !i.getCategories().isEmpty())) return CAR;
        String pkg=c.getPackageName();
        if (!query(pm,CAR,pkg,0).isEmpty()) return CAR;
        for (ResolveInfo r:query(pm,Intent.CATEGORY_LAUNCHER,pkg,0)) {
            if (c.equals(publicLauncher(r))) {
                if (i.getAction()==null) i.setAction(Intent.ACTION_MAIN);
                return Intent.CATEGORY_LAUNCHER;
            }
        }
        return CAR;
    }
    public static String category(Intent i, String category) {
        if (!CAR.equals(category)) return category;
        try {
            if (i.getComponent()==null) return category;
            Application app=caller();
            if (app!=null) return explicit(app.getPackageManager(),i);
        } catch (RuntimeException | LinkageError ignored) { /* retain the original request */ }
        return category;
    }
}
""");
        // ===== IshtarPhoneApps.java =====
        units.put("IshtarPhoneApps.java", """
package android.app;

import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.SurfaceView;
import android.widget.FrameLayout;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.util.Log;
import android.view.View;
import android.view.ViewTreeObserver;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.*;

/** Extend only the phone settings adapter. The host owns the views, click
 * handlers, order and persistence. No change to car app discovery. */
final class IshtarPhoneApps implements Runnable, ViewTreeObserver.OnGlobalLayoutListener {
    static final String HOST = "com.google.android.projection.gearhead";
    static final String SCREEN = HOST + ".companion.settings.LauncherAppSettingsActivity";
    private static final String ICON = "com.google.android.apps.auto.components.graphics.icon.GhIcon";
    private static final String TAG = "IshtarPhoneApps";
    private final Activity activity;
    private final View root;
    private final Object adapter;
    private final List<List<Object>> lists;
    private Object generation;
    private boolean posted;
    private boolean stopped;

    static boolean matches(String pkg,String name) {
        return HOST.equals(pkg) && SCREEN.equals(name);
    }
    static void attach(Activity a) {
        if ("com.android.settings".equals(a.getPackageName())) {
            try {
                View root=a.getWindow().getDecorView();
                if ("com.oplus.settings.feature.face.FaceEnrollNewActivity".equals(a.getClass().getName()))
                    FacePreview.attach(a,root);
                FindEntry hook=new FindEntry(a,root);
                root.getViewTreeObserver().addOnGlobalLayoutListener(hook);
                hook.onGlobalLayout();
            } catch (RuntimeException | LinkageError unavailable) { Log.w(TAG,"Find entry visibility unavailable"); }
            return;
        }
        if (!SCREEN.equals(a.getClass().getName())) return;
        try {
            if (!matches(a.getPackageName(),a.getClass().getName())) return;
            IshtarPhoneApps hook=new IshtarPhoneApps(a);
            hook.root.getViewTreeObserver().addOnGlobalLayoutListener(hook);
            hook.onGlobalLayout();
        } catch (Exception | LinkageError e) { unavailable(e); }
    }
    // Both Settings donors create a new SurfaceView inside the same square
    // FrameLayout on retry. Only change the child; leave the HAL buffer alone.
    static final class FacePreview implements ViewTreeObserver.OnGlobalLayoutListener {
        final Activity owner;
        final FrameLayout preview;
        final View mask,progress,failed;
        final GradientDrawable guide=new GradientDrawable();
        SurfaceView current;
        boolean showing;
        private static View part(Activity a,String name) {
            int id=a.getResources().getIdentifier(name,"id",a.getPackageName());
            return id==0?null:a.findViewById(id);
        }
        static void attach(Activity a,View root) {
            View box=part(a,"camera_preview_layout"),mask=part(a,"preview_mask_view");
            View progress=part(a,"enrolling_progress_circle"),failed=part(a,"enroll_failed_tip");
            if (!(box instanceof FrameLayout) || mask==null || progress==null || failed==null ||
                    !"com.oplus.settings.feature.face.MaskTranslationView".equals(mask.getClass().getName())) return;
            FacePreview hook=new FacePreview(a,(FrameLayout)box,mask,progress,failed);
            root.getViewTreeObserver().addOnGlobalLayoutListener(hook);
        }
        FacePreview(Activity a,FrameLayout preview,View mask,View progress,View failed) {
            this.owner=a;this.preview=preview;this.mask=mask;this.progress=progress;this.failed=failed;
            guide.setShape(GradientDrawable.OVAL);
            guide.setColor(0);
            guide.setStroke(Math.max(2,Math.round(3*mask.getResources().getDisplayMetrics().density)),0xff39c986);
        }
        private void visible(boolean enable) {
            if (enable==showing) return;
            if (enable) mask.getOverlay().add(guide); else mask.getOverlay().remove(guide);
            showing=enable;
        }
        public void onGlobalLayout() {
            if (owner.isFinishing() || owner.isDestroyed()) {
                visible(false);
                ViewTreeObserver observer=owner.getWindow().getDecorView().getViewTreeObserver();
                if (observer.isAlive()) observer.removeOnGlobalLayoutListener(this);
                return;
            }
            update(preview.isShown() && mask.isShown());
        }
        void update(boolean active) {
            int side=preview.getWidth();
            View child=preview.getChildCount()==1?preview.getChildAt(0):null;
            if (!active || side<=0 || preview.getHeight()!=side || mask.getWidth()!=side || mask.getHeight()!=side
                    || !(child instanceof SurfaceView) || !(child.getLayoutParams() instanceof FrameLayout.LayoutParams)) {
                visible(false);current=null;return;
            }
            SurfaceView camera=(SurfaceView)child;
            FrameLayout.LayoutParams lp=(FrameLayout.LayoutParams)camera.getLayoutParams();
            // The measured ishtar stream is portrait 720 x 960. Center-crop
            // equally top and bottom. The parent clips the square surface hole.
            int height=Math.round(side*4f/3f);
            if (lp.width!=side || lp.height!=height || lp.gravity!=Gravity.CENTER) {
                lp.width=side;lp.height=height;lp.gravity=Gravity.CENTER;
                camera.setLayoutParams(lp);
            }
            boolean align=progress.getVisibility()!=View.VISIBLE && failed.getVisibility()!=View.VISIBLE;
            if (align && (camera!=current || !showing)) {
                try { mask.getClass().getMethod("animatePreviewRectToRound").invoke(mask); }
                catch (ReflectiveOperationException | RuntimeException | LinkageError ignored) { /* guide still works */ }
            }
            current=camera;
            int inset=Math.max(1,side/80);
            guide.setBounds(inset,inset,side-inset,side-inset);
            visible(align);
        }
    }
    static boolean hideFindScreen(Object screen) throws ReflectiveOperationException {
        if (screen==null) return false;
        Object entry=screen.getClass().getMethod("findPreference",CharSequence.class).invoke(screen,"key_find_my_phone");
        if (entry==null || !Boolean.TRUE.equals(entry.getClass().getMethod("isVisible").invoke(entry))) return false;
        entry.getClass().getMethod("setVisible",boolean.class).invoke(entry,false);
        return true;
    }
    // Hide only the OEM Settings row. Keep Google Find Hub, account/restore
    // controls, package components and any existing anti-theft state intact.
    private static final class FindEntry implements ViewTreeObserver.OnGlobalLayoutListener {
        private final Activity activity;private final View root;
        FindEntry(Activity activity,View root){this.activity=activity;this.root=root;}
        private static Object call(Object object,String name) {
            try {return object.getClass().getMethod(name).invoke(object);}
            catch(ReflectiveOperationException | RuntimeException | LinkageError absent){return null;}
        }
        private static void fragments(Object manager,Set<Object> seen,int depth) {
            if(manager==null || depth>8 || !seen.add(manager)) return;
            Object list=call(manager,"getFragments");
            if(!(list instanceof List))return;
            for(Object fragment:(List<?>)list) {
                if(fragment==null)continue;
                try {hideFindScreen(call(fragment,"getPreferenceScreen"));}
                catch(ReflectiveOperationException | RuntimeException | LinkageError ignored){}
                fragments(call(fragment,"getChildFragmentManager"),seen,depth+1);
            }
        }
        public void onGlobalLayout() {
            if(activity.isFinishing() || activity.isDestroyed()) {
                if(root.getViewTreeObserver().isAlive())root.getViewTreeObserver().removeOnGlobalLayoutListener(this);
                return;
            }
            Set<Object> seen=Collections.newSetFromMap(new IdentityHashMap<Object,Boolean>());
            fragments(call(activity,"getSupportFragmentManager"),seen,0);
            fragments(call(activity,"getFragmentManager"),seen,0);
        }
    }
    private static void unavailable(Throwable e) {
        Log.w(TAG,"Using stock launcher settings ("+e.getClass().getSimpleName()+")");
    }
    private static void check(boolean value) {
        if (!value) throw new IllegalStateException("Unexpected launcher adapter");
    }
    private static boolean instance(Field f) {
        return Modifier.isPublic(f.getModifiers()) && !Modifier.isStatic(f.getModifiers());
    }
    static Field adapterField(Class<?> screen) {
        Field found=null;
        for (Field f:screen.getDeclaredFields()) {
            if (!instance(f) || f.getType().isPrimitive() || View.class.isAssignableFrom(f.getType())) continue;
            int count=0;
            boolean owner=false;
            for (Field local:f.getType().getDeclaredFields()) if (instance(local)) {
                if (local.getType()==List.class) count++;
                if (local.getType()==screen) owner=true;
            }
            if (count==3 && owner) { check(found==null); found=f; }
        }
        check(found!=null);
        return found;
    }
    private IshtarPhoneApps(Activity a) throws Exception {
        activity=a;
        root=a.getWindow().getDecorView();
        adapter=adapterField(a.getClass()).get(a);
        lists=lists(adapter);
    }
    @SuppressWarnings("unchecked")
    static List<List<Object>> lists(Object adapter) throws Exception {
        List<List<Object>> result=new ArrayList<>();
        for (Field f:adapter.getClass().getDeclaredFields()) if (instance(f) && f.getType()==List.class) {
            Object list=f.get(adapter);
            check(list!=null && list.getClass()==ArrayList.class);
            result.add((List<Object>)list);
        }
        check(result.size()==3);
        return result;
    }
    // Each native refresh replaces the sort header. A toggle or drag keeps it.
    static List<Object> displayed(List<List<Object>> lists) {
        List<Object> result=lists.get(0);
        for (List<Object> list:lists) if (list.size()>result.size()) result=list;
        return result;
    }
    public void onGlobalLayout() {
        if (posted || stopped) return;
        List<Object> all=displayed(lists);
        if (!all.isEmpty() && generation!=all.get(0)) posted=root.post(this);
    }
    public void run() {
        posted=false;
        if (stopped || activity.isFinishing() || activity.isDestroyed()) return;
        try {
            List<Object> all=displayed(lists);
            if (all.isEmpty() || generation==all.get(0)) return;
            generation=all.get(0);
            Map<String,?> toggles=activity.getSharedPreferences("LAUNCHER_APP_ENABLED_DISABLED",0).getAll();
            boolean custom=activity.getSharedPreferences("CUSTOMIZATION_ENABLED_DISABLED",0).getBoolean("CUSTOMIZATION_STATUS_KEY",false);
            Map<String,?> order=custom ? activity.getSharedPreferences("LAUNCHER_APP_POSITIONS",0).getAll() : null;
            int count=merge(adapter,lists,entries(activity.getPackageManager()),toggles,order);
            Log.i(TAG,"Refreshed native settings, additional components="+count);
        } catch (Exception | LinkageError e) {
            stopped=true;
            ViewTreeObserver tree=root.getViewTreeObserver();
            if (tree.isAlive()) tree.removeOnGlobalLayoutListener(this);
            unavailable(e);
        }
    }
    static Map<ComponentName,String> entries(PackageManager pm) {
        Map<ComponentName,String> result=new LinkedHashMap<>();
        Intent query=new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        for (ResolveInfo r:IshtarParkedApps.launchers(pm,pm.queryIntentActivities(query,0))) {
            ComponentName id=IshtarParkedApps.publicLauncher(r);
            CharSequence name=null;
            try { name=r.activityInfo.applicationInfo.loadLabel(pm); } catch (RuntimeException removed) { /* use package */ }
            if (name==null || name.length()==0) name=id.getPackageName();
            result.put(id,name.toString());
        }
        return result;
    }
    // Match the installed app by type signatures so simple obfuscation changes
    // do not require repackaging the framework. Reject an ambiguous layout.
    static final class Model {
        final Constructor<?> item, key;
        final Object other;
        final Field identity;
        final Method read, icon;
        final Class<?> base;
        static Constructor<?> find(Class<?> type) {
            if (!Comparable.class.isAssignableFrom(type)) return null;
            for (Constructor<?> ctor:type.getConstructors()) {
                Class<?>[] p=ctor.getParameterTypes();
                if (p.length==4 && ICON.equals(p[1].getName()) && p[2]==String.class && p[3]==int.class) return ctor;
            }
            return null;
        }
        Model(Constructor<?> ctor) throws Exception {
            check(ctor!=null);
            item=ctor;
            base=item.getDeclaringClass().getSuperclass();
            Class<?> id=item.getParameterTypes()[0], picture=item.getParameterTypes()[1];
            Field field=null;
            for (Field f:base.getDeclaredFields()) if (instance(f) && f.getType()==id) { check(field==null); field=f; }
            check(field!=null && Modifier.isAbstract(base.getModifiers()));
            identity=field;
            read=method(id,ComponentName.class,false);
            icon=method(picture,picture,true,ComponentName.class);
            Constructor<?> keyMaker=null;
            for (Constructor<?> c:id.getConstructors()) {
                Class<?>[] p=c.getParameterTypes();
                if (p.length==5 && p[0]==ComponentName.class && p[1].isEnum() && p[2]==boolean.class &&
                        p[3]==boolean.class && p[4]==boolean.class) { check(keyMaker==null); keyMaker=c; }
            }
            check(keyMaker!=null);
            key=keyMaker;
            Object value=null;
            for (Object e:key.getParameterTypes()[1].getEnumConstants()) if ("OTHER".equals(((Enum<?>)e).name())) value=e;
            check(value!=null); other=value;
        }
        ComponentName component(Object o) throws Exception {
            return (ComponentName)read.invoke(identity.get(o));
        }
        Object make(ComponentName id,String name) throws Exception {
            Object app=key.newInstance(id,other,true,false,false); // parked-only settings record
            Object value=item.newInstance(app,icon.invoke(null,id),name,-1);
            check(id.equals(component(value)));
            return value;
        }
    }
    static Method method(Class<?> type,Class<?> result,boolean statik,Class<?>... args) {
        Method hit=null;
        for (Method m:type.getDeclaredMethods()) {
            if (Modifier.isPublic(m.getModifiers()) && Modifier.isStatic(m.getModifiers())==statik &&
                m.getReturnType()==result && Arrays.equals(args,m.getParameterTypes())) { check(hit==null); hit=m; }
        }
        check(hit!=null); return hit;
    }
    private static boolean same(List<Object> all,int index,List<Object> items) {
        if (index<0 || index+items.size()>all.size()) return false;
        for (int i=0;i<items.size();i++) if (all.get(index+i)!=items.get(i)) return false;
        return true;
    }
    static int merge(Object adapter,List<List<Object>> lists,Map<ComponentName,String> apps,
                     Map<String,?> toggles,Map<String,?> order) throws Exception {
        List<Object> all=displayed(lists), enabled=null, hidden=null;
        Constructor<?> item=null;
        for (Object obj:all) {
            item=Model.find(obj.getClass());
            if (item!=null) break;
        }
        // This build may momentarily have only built-in shortcuts.
        if (item==null && "ycw".equals(adapter.getClass().getName()))
            item=Model.find(adapter.getClass().getClassLoader().loadClass("ntv"));
        Model model=new Model(item);
        int start=0;
        while (start<all.size() && !model.base.isInstance(all.get(start))) start++;
        check(start==1 || start==2);
        for (List<Object> list:lists) if (list!=all) {
            if (!list.isEmpty() && same(all,start,list)) { check(enabled==null); enabled=list; }
            else { check(hidden==null); hidden=list; }
        }
        check(enabled!=null && hidden!=null);
        int split=start+enabled.size();
        check(hidden.isEmpty() ? split==all.size() : split+1+hidden.size()==all.size() && same(all,split+1,hidden));
        Class<?> parent=adapter.getClass().getSuperclass();
        Method notify=method(parent,void.class,false);
        check(Modifier.isFinal(notify.getModifiers()) && Modifier.isAbstract(parent.getModifiers()));
        method(parent,int.class,false);
        Object divider=hidden.isEmpty()?null:all.get(split);
        Set<ComponentName> known=new HashSet<>();
        Set<String> nativeApps=new HashSet<>(), selected=new HashSet<>();
        Map<ComponentName,Object> previousExtras=new HashMap<>();
        List<Object> on=new ArrayList<>(), off=new ArrayList<>();
        for (List<Object> group:Arrays.asList(enabled,hidden)) for (Object obj:group) {
            ComponentName id=model.component(obj);
            if (IshtarParkedApps.additional(id)) { previousExtras.put(id,obj); continue; }
            if (!known.add(id)) continue;
            (group==enabled?on:off).add(obj);
            if (obj.getClass()==item.getDeclaringClass() && !HOST.equals(id.getPackageName())) nativeApps.add(id.getPackageName());
        }
        int added=0;
        for (Map.Entry<ComponentName,String> app:apps.entrySet()) {
            ComponentName id=app.getKey();
            if (known.contains(id) || nativeApps.contains(id.getPackageName()) || !selected.add(id.getPackageName())) continue;
            Object row=previousExtras.get(id);
            if (row==null) { row=model.make(id,app.getValue()); added++; }
            IshtarParkedApps.markAdditional(id);
            (Boolean.TRUE.equals(toggles.get(id.flattenToString()))?on:off).add(row);
        }
        if (!off.isEmpty() && divider==null) {
            for (Field f:adapter.getClass().getDeclaredFields()) if (instance(f) && Modifier.isFinal(f.getType().getModifiers()) &&
                    !f.getType().isPrimitive() && f.getType().getDeclaredFields().length==0 && f.getType().getDeclaredMethods().length==0) {
                Object value=f.get(adapter);
                if (value!=null && !all.contains(value)) { check(divider==null); divider=value; }
            }
            check(divider!=null);
        }
        sort(on,model,order);
        sort(off,model,null);
        List<Object> next=new ArrayList<>(all.subList(0,start));
        next.addAll(on);
        if (!off.isEmpty()) { next.add(divider); next.addAll(off); }
        if (all.equals(next) && enabled.equals(on) && hidden.equals(off)) return 0;
        List<Object> oldAll=new ArrayList<>(all),oldOn=new ArrayList<>(enabled),oldOff=new ArrayList<>(hidden);
        try {
            replace(enabled,on); replace(hidden,off); replace(all,next);
            notify.invoke(adapter);
        } catch (Exception | LinkageError failure) {
            replace(enabled,oldOn); replace(hidden,oldOff); replace(all,oldAll);
            throw failure;
        }
        return added;
    }
    static void replace(List<Object> dest,List<Object> src) { dest.clear(); dest.addAll(src); }
    @SuppressWarnings({"rawtypes","unchecked"})
    private static void sort(List<Object> rows,Model model,Map<String,?> order) throws Exception {
        final Map<Object,Integer> rank=new IdentityHashMap<>();
        for (Object row:rows) {
            ComponentName id=model.component(row);
            Object value=order==null?null:order.get(id.flattenToString());
            int n=value instanceof Integer ? (Integer)value : Integer.MAX_VALUE;
            if (order==null && HOST.equals(id.getPackageName()) && id.getClassName().endsWith(".OEMExitService")) n=-2;
            rank.put(row,n);
        }
        Collections.sort(rows,new Comparator<Object>() {
            public int compare(Object a,Object b) {
                int v=Integer.compare(rank.get(a),rank.get(b));
                return v==0 ? ((Comparable)a).compareTo(b) : v;
            }
        });
    }
}
""");
        // ===== IshtarDex.java =====
        units.put("IshtarDex.java", """
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.Opcode;
import com.android.tools.smali.dexlib2.builder.*;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import com.android.tools.smali.dexlib2.writer.io.MemoryDataStore;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;

import java.io.File;
import java.nio.file.*;
import java.util.*;
import static com.android.tools.smali.dexlib2.Opcode.*;

/** Checked, Global-only edits to the .300 jars after the enrollment merge. */
public final class IshtarDex {
    static final String PHONE = "Lcom/android/internal/telephony/";
    static final String SS = "Landroid/telephony/SignalStrength;";
    static final String SERVER = "Lcom/android/server/";
    static final String CLIENT = SERVER+"IshtarCharge;";
    static final String BATTERY_SERVICE = SERVER+"OplusBatteryService;";
    static final String ADDITIONAL = BATTERY_SERVICE+"->sendAdditionalIntentLocked()V";
    static final String FEATURE = SERVER+"OplusBatteryServiceFeature;";
    static final String EXT = SERVER+"BatteryServiceExtImpl;";
    static final String HEALTH = "Landroid/hardware/health/HealthInfo;";
    static final String SMS = PHONE+"SmsBroadcastUndelivered;->initialize(Landroid/content/Context;"
            +PHONE+"gsm/GsmInboundSmsHandler;"+PHONE+"cdma/CdmaInboundSmsHandler;"
            +"Lcom/android/internal/hidden_from_bootclasspath/com/android/internal/telephony/flags/FeatureFlags;)V";
    static final String LEVEL = PHONE+"SignalStrengthController;->updateSignalStrength("+SS+")V";
    static final String SOH = FEATURE+"->getUIsohValue()I";
    static final String FAST = FEATURE+"->getFastCharge()I";
    static final String CONNECT = FEATURE+"->connectIChargerService()V";
    static final String EVENT = EXT+"->processValuesForOplusLocked(ZI"+HEALTH+")V";
    static final String REPORT = EXT+"->dumpInternalBase(Ljava/io/FileDescriptor;Ljava/io/PrintWriter;[Ljava/lang/String;)Z";
    static final String GUARD = SERVER+"BatteryServiceExtImpl$GuardElfThermalControl;->getUIsohValue()I";
    static final String ENROLL = SERVER+"biometrics/sensors/face/aidl/FaceAidlResponseHandlerExtImpl;->onAcquired(II)Z";
    // On ishtar there is no OPPO radio plug-in. The interface defaults must
    // let Android apply SIM display rules, roaming and out-of-service status.
    static final String SST = PHONE+"IOplusServiceStateTracker;->isNotNeedToUpdateSpn()Z";
    static final String NAME = PHONE+"IOplusCarrierNameOverride;->";
    static final String PLMN = NAME+"getPlmnOverride(Ljava/lang/String;Landroid/content/Context;"
            +"Landroid/telephony/ServiceState;)Ljava/lang/String;";
    static final String SPN = NAME+"getSpnOverride(Ljava/lang/String;Landroid/content/Context;"
            +"Ljava/lang/String;)Ljava/lang/String;";
    static final Set<String> RADIO = Set.of(SMS, LEVEL, SST, PLMN, SPN);
    static final Set<String> BATTERY = Set.of(SOH, FAST, CONNECT, EVENT, REPORT, ADDITIONAL);
    static void require(boolean ok, String message) {
        if (!ok) throw new IllegalStateException(message);
    }

    static void shape(MutableMethodImplementation code, int regs, int count) {
        require(code.getRegisterCount()==regs && code.getInstructions().size()==count,
                "layout: "+code.getRegisterCount()+" registers, "+code.getInstructions().size()+" instructions");
    }

    static BuilderInstruction at(MutableMethodImplementation code, int index, Opcode op, String name) {
        BuilderInstruction ins = code.getInstructions().get(index);
        require(ins.getOpcode()==op, "opcode at "+index+" is "+ins.getOpcode());
        if (name!=null)
            require(ins instanceof ReferenceInstruction ref && ref.getReference().toString().contains(name),
                    "reference at "+index+" expected "+name);
        return ins;
    }

    static ImmutableMethodReference helper(String name, String ret, String... params) {
        return new ImmutableMethodReference(CLIENT, name, List.of(params), ret);
    }

    static BuilderInstruction35c call(String name, String ret) {
        return new BuilderInstruction35c(INVOKE_STATIC,0,0,0,0,0,0,helper(name,ret));
    }

    static void notifySite(MutableMethodImplementation code, boolean patched) {
        shape(code,5,patched ? 187 : 185);
        at(code,0,NEW_INSTANCE,"Landroid/content/Intent;");
        var action = (ReferenceInstruction)at(code,1,CONST_STRING,"ADDITIONAL_BATTERY_CHANGED");
        var key = (ReferenceInstruction)at(code,50,CONST_STRING_JUMBO,"notifycode");
        var read = (TwoRegisterInstruction)at(code,51,IGET,BATTERY_SERVICE+"->mBatteryNotifyCode:I");
        require(action.getReference().toString().equals("android.intent.action.ADDITIONAL_BATTERY_CHANGED")
                && key.getReference().toString().equals("notifycode")
                && ((OneRegisterInstruction)key).getRegisterA()==1
                && read.getRegisterA()==2 && read.getRegisterB()==4, "additional battery event source");
        if (patched) {
            var call = (FiveRegisterInstruction)at(code,52,INVOKE_STATIC,CLIENT+"->additionalNotifyFlags(I)I");
            var result = (OneRegisterInstruction)at(code,53,MOVE_RESULT,null);
            require(call.getRegisterCount()==1 && call.getRegisterC()==2 && result.getRegisterA()==2,
                    "notification flags call");
        }
        int putAt = patched ? 54 : 52;
        var put = (FiveRegisterInstruction)at(code,putAt,INVOKE_VIRTUAL,
                "Landroid/content/Intent;->putExtra(Ljava/lang/String;I)Landroid/content/Intent;");
        require(put.getRegisterCount()==3 && put.getRegisterC()==0 && put.getRegisterD()==1
                && put.getRegisterE()==2, "additional battery notifycode extra");
        at(code,putAt+1,CONST_STRING_JUMBO,"is_support_speed_charge");
    }

    static Method edit(Method m) {
        var code = new MutableMethodImplementation(m.getImplementation());
        switch (m.toString()) {
        case SMS -> {
            shape(code,9,42);
            var def = (OneRegisterInstruction)at(code,9,SGET_OBJECT,"IOplusSmsBroadcastUndelivered;->DEFAULT:");
            at(code,18,INVOKE_STATIC,"OplusTelephonyFactory;->getFeatureFromCache(");
            var result = (OneRegisterInstruction)at(code,19,MOVE_RESULT_OBJECT,null);
            var nullCheck = (BuilderInstruction21t)at(code,20,IF_EQZ,null);
            at(code,32,SGET_OBJECT,"SmsBroadcastUndelivered;->instance:");
            require(def.getRegisterA()==3 && result.getRegisterA()==1 && nullCheck.getRegisterA()==1 &&
                    nullCheck.getTarget().getLocation().getIndex()==32, "SMS branch");
            require(((NarrowLiteralInstruction)at(code,37,CONST_4,null)).getNarrowLiteral()==6, "SMS start event");
            at(code,38,INVOKE_VIRTUAL,"StateMachine;->sendMessage(I)V");
            at(code,40,INVOKE_VIRTUAL,"StateMachine;->sendMessage(I)V");
            // DEFAULT has no dispatcher. Both null and DEFAULT must start
            // Android's raw-table scan and send EVENT_START_ACCEPTING_SMS.
            code.addInstruction(21,new BuilderInstruction22t(IF_EQ,1,3,nullCheck.getTarget()));
        }
        case SST -> {
            shape(code,1,2);
            var flag = (BuilderInstruction11n)at(code,0,CONST_4,null);
            var ret = (OneRegisterInstruction)at(code,1,RETURN,null);
            require(flag.getRegisterA()==0 && flag.getNarrowLiteral()==1 && ret.getRegisterA()==0,
                    "unexpected carrier suppression flag");
            code.replaceInstruction(0,new BuilderInstruction11n(CONST_4,0,0));
        }
        case PLMN, SPN -> {
            shape(code,4,2);
            var value = (BuilderInstruction11n)at(code,0,CONST_4,null);
            var ret = (OneRegisterInstruction)at(code,1,RETURN_OBJECT,null);
            require(value.getRegisterA()==0 && value.getNarrowLiteral()==0 && ret.getRegisterA()==0
                    && (m.getAccessFlags() & 8)==0, "unexpected default carrier override");
            // v0 is this, v1 holds Android's first parameter, including null.
            code.replaceInstruction(0,new BuilderInstruction12x(MOVE_OBJECT,0,1));
        }
        case LEVEL -> {
            shape(code,4,33);
            var update = (FiveRegisterInstruction)at(code,10,INVOKE_VIRTUAL,
                    SS+"->updateLevel(Landroid/os/PersistableBundle;Landroid/telephony/ServiceState;)V");
            require(update.getRegisterC()==0, "radio sample register");
            at(code,11,GOTO,null);
            at(code,31,INVOKE_VIRTUAL,"->notifySignalStrength()V");
            // Match the OEM primary-level path with no minimum signal floor.
            // Android's carrier configuration has already updated this sample.
            code.addInstruction(11,new BuilderInstruction35c(INVOKE_VIRTUAL,1,0,0,0,0,0,
                    new ImmutableMethodReference(SS,"getLevel",List.of(),"I")));
            code.addInstruction(12,new BuilderInstruction11x(MOVE_RESULT,1));
            code.addInstruction(13,new BuilderInstruction35c(INVOKE_VIRTUAL,3,0,1,1,0,0,
                    new ImmutableMethodReference(SS,"setOEMLevel",List.of("I","I"),"V")));
        }
        case SOH, FAST -> {
            shape(code,6,38);
            at(code,0,INVOKE_DIRECT,"->ensureConnect()Z");
            at(code,10,INVOKE_INTERFACE,"ICharger;->"+m.getName()+"()I");
            code = new MutableMethodImplementation(2);
            code.addInstruction(call(m.toString().equals(SOH) ? "health" : "fastCharge","I"));
            code.addInstruction(new BuilderInstruction11x(MOVE_RESULT,0));
            code.addInstruction(new BuilderInstruction11x(RETURN,0));
        }
        case CONNECT -> {
            shape(code,8,49);
            at(code,0,CONST_STRING_JUMBO,"vendor.oplus.hardware.charger.ICharger/default");
            at(code,5,INVOKE_STATIC,"ServiceManager;->getService(");
            at(code,48,RETURN_VOID,null);
            var end = code.newLabelForIndex(48);
            code.addInstruction(0,call("hasOplusCharger","Z"));
            code.addInstruction(1,new BuilderInstruction11x(MOVE_RESULT,0));
            code.addInstruction(2,new BuilderInstruction21t(IF_EQZ,0,end));
        }
        case EVENT -> {
            shape(code,21,84);
            var plug = (TwoRegisterInstruction)at(code,1,MOVE_FROM16,null);
            var health = (TwoRegisterInstruction)at(code,2,MOVE_OBJECT_FROM16,null);
            require(plug.getRegisterA()==2 && plug.getRegisterB()==19 &&
                    health.getRegisterA()==15 && health.getRegisterB()==20, "HealthInfo parameters");
            at(code,3,IF_NEZ,null);
            at(code,9,IGET_WIDE,"HealthInfo;->batteryChargeTimeToFullNowSeconds:J");
            at(code,10,INVOKE_VIRTUAL,"->getBroadcastDataFromHal(J)V");
            at(code,71,IGET,"HealthInfo;->batteryStatus:I");
            // v3 is dead until the original iget-wide and v15 passed the null check.
            code.addInstruction(9,new BuilderInstruction22c(IGET,3,15,
                    new ImmutableFieldReference(HEALTH,"batteryStatus","I")));
            code.addInstruction(10,new BuilderInstruction35c(INVOKE_STATIC,2,2,3,0,0,0,
                    helper("onHealth","V","I","I")));
        }
        case ADDITIONAL -> {
            notifySite(code,false);
            // Only v2 at the additional Intent.putExtra. Never write back
            // to the service field, HAL, UI broadcast or BATTERY_CHANGED.
            code.addInstruction(52,new BuilderInstruction35c(INVOKE_STATIC,1,2,0,0,0,0,
                    helper("additionalNotifyFlags","I","I")));
            code.addInstruction(53,new BuilderInstruction11x(MOVE_RESULT,2));
            notifySite(code,true);
        }
        case REPORT -> {
            shape(code,7,47);
            var pw = (FiveRegisterInstruction)at(code,44,INVOKE_VIRTUAL,"PrintWriter;->println(");
            require(pw.getRegisterC()==5, "battery report writer");
            code.addInstruction(45,new BuilderInstruction35c(INVOKE_STATIC,1,5,0,0,0,0,
                    helper("dump","V","Ljava/io/PrintWriter;")));
        }
        default -> throw new IllegalStateException(m.toString());
        }
        return new ImmutableMethod(m.getDefiningClass(),m.getName(),m.getParameters(),m.getReturnType(),
                m.getAccessFlags(),m.getAnnotations(),m.getHiddenApiRestrictions(),code);
    }

    static Map<String,Method> find(DexFile file, Set<String> wanted) {
        var found = new TreeMap<String,Method>();
        for (ClassDef c:file.getClasses()) {
            if (wanted.stream().noneMatch(key -> key.startsWith(c.getType()+"->"))) continue;
            for (Method m:c.getMethods()) if (wanted.contains(m.toString()))
                require(found.put(m.toString(),m)==null, "duplicate "+m);
        }
        return found;
    }

    static void permission(Map<String,Method> methods) {
        var code = new MutableMethodImplementation(methods.get(GUARD).getImplementation());
        shape(code,4,15);
        at(code,3,CONST_STRING,"com.oplus.permission.safe.READ_COMMON");
        at(code,5,INVOKE_VIRTUAL,"->enforceCallingOrSelfPermission(");
        at(code,12,INVOKE_INTERFACE,"->getUIsohValue()I");
        require(methods.get(ENROLL).getImplementation()!=null,"enrollment callback");
    }

    static byte[] encode(DexFile file, Map<String,Method> edits, ClassDef extra, boolean undo) throws Exception {
        DexPool pool = new DexPool(file.getOpcodes());
        Set<String> todo = new HashSet<>(edits.keySet());
        int helpers = 0;
        for (ClassDef c:file.getClasses()) {
            if (c.getType().equals(CLIENT)) {helpers++; continue;}
            if (edits.keySet().stream().noneMatch(key -> key.startsWith(c.getType()+"->"))) {
                pool.internClass(c);
                continue;
            }
            List<Method> next = new ArrayList<>();
            for (Method m:c.getMethods()) {
                String id = m.toString();
                next.add(todo.remove(id) ? edits.get(id) : m);
            }
            List<Field> fields = new ArrayList<>();
            c.getFields().forEach(fields::add);
            pool.internClass(new ImmutableClassDef(c.getType(),c.getAccessFlags(),c.getSuperclass(),
                    c.getInterfaces(),c.getSourceFile(),c.getAnnotations(),fields,next));
        }
        require(todo.isEmpty() && helpers==(undo && extra!=null ? 1 : 0), "unresolved edits "+todo+" helpers="+helpers);
        if (extra!=null) pool.internClass(extra);
        require(!pool.hasOverflowed(), "dex reference overflow");
        MemoryDataStore store = new MemoryDataStore();
        try { pool.writeTo(store); return store.getData(); } finally { store.close(); }
    }

    // The hidden-API stream is indexed by class and by encoded member order.
    static void compareOrder(DexFile before, DexFile after) {
        var out = after.getClasses().iterator();
        for (ClassDef c:before.getClasses()) {
            ClassDef d = out.next();
            require(c.getType().equals(d.getType()), "class order "+c);
            sameOrder(c.getStaticFields(),d.getStaticFields());
            sameOrder(c.getInstanceFields(),d.getInstanceFields());
            sameOrder(c.getDirectMethods(),d.getDirectMethods());
            sameOrder(c.getVirtualMethods(),d.getVirtualMethods());
        }
        require(!out.hasNext(),"extra classes");
    }

    static void sameOrder(Iterable<?> a, Iterable<?> b) {
        var out = b.iterator();
        for (Object item:a) require(item.toString().equals(out.next().toString()),"member order "+item);
        require(!out.hasNext(),"extra members");
    }

    public static void main(String[] args) throws Exception {
        boolean phone = "telephony-common".equals(args[0]);
        require(phone || "oplus-services".equals(args[0]),"unknown component");
        var required = phone ? RADIO : BATTERY;
        DexFile source = DexFileFactory.loadDexFile(new File(args[1]),null);
        Map<String,Method> originals = find(source, required);
        Map<String,Method> edits = new TreeMap<>();
        List<String> errors = new ArrayList<>();
        ClassDef client = null;
        if (!phone) {
            var extras = DexFileFactory.loadDexFile(new File(args[3]),null).getClasses();
            require(extras.size()==1, "only the MiCharge client may be added");
            client = extras.iterator().next();
            require(client.getType().equals(CLIENT), "client type");
            try { permission(find(source,Set.of(GUARD,ENROLL))); }
            catch (RuntimeException e) { errors.add("permission / enrollment: "+e); }
        }
        for (String id:required) {
            try {
                require(originals.containsKey(id),"missing");
                edits.put(id,edit(originals.get(id)));
            } catch (RuntimeException e) { errors.add(id+": "+e); }
        }
        require(errors.isEmpty(),String.join("\\n",errors));
        byte[] output = encode(source, edits, client, false);
        Files.write(Path.of(args[2]),output,StandardOpenOption.CREATE_NEW);
        DexFile result = DexFileFactory.loadDexFile(new File(args[2]),null);
        if (phone) compareOrder(source,result);
        else {
            var checked = find(result,Set.of(GUARD,ENROLL,ADDITIONAL));
            permission(checked);
            notifySite(new MutableMethodImplementation(checked.get(ADDITIONAL).getImplementation()),true);
        }
        require(result.getClasses().size()==source.getClasses().size()+(phone ? 0 : 1),"class count");
        // Undo exactly our edits in the decoded output. Everything else must
        // match a canonical re-encoding of the pinned input, including methods,
        // fields, attributes, catch ranges, debug info and hidden API flags.
        // Compare with the same client on both sides. Its string references
        // can promote const-string to const-string/jumbo in either assembly.
        // Equal pools make that encoding change deterministic and testable.
        byte[] before = encode(source, Map.of(), client, false);
        byte[] restored = encode(result, originals, client, true);
        require(Arrays.equals(before,restored),"round-trip found unrelated dex changes");
        System.out.println(args[0]+": verified "+edits.size()+" edits and "+source.getClasses().size()+" original classes");
    }
}
""");
        // ===== IshtarScreen.java =====
        units.put("IshtarScreen.java", """
package com.android.server;

import android.app.ActivityThread;
import android.app.Application;
import android.content.Context;
import android.graphics.Point;
import android.hardware.display.DisplayManager;
import android.provider.Settings;
import android.util.Log;
import android.view.Display;

public final class IshtarScreen {
    private static final String RESOLUTION = "oplus_customize_screen_resolution_adjust";
    private static boolean ready;
    private IshtarScreen() {}

    public static synchronized void seed(Context context) {
        if (ready || context == null) return;
        try {
            if (Settings.Secure.getString(context.getContentResolver(), RESOLUTION) != null ||
                    Settings.Secure.putInt(context.getContentResolver(), RESOLUTION, 3)) ready = true;
        } catch (RuntimeException unavailable) { Log.w("IshtarScreen", "Resolution setting unavailable"); }
    }
    public static int[] geometry(int s, int x, int y, int width, int height) {
        // Round the centre first to keep an odd-sized FHD circle centred.
        if (width != 1080 || height != 2400) return new int[]{s,x,y};
        int size = Math.round(s * .75f);
        return new int[]{size, Math.round((x+s*.5f)*.75f - size*.5f), Math.round((y+s*.5f)*.75f - size*.5f)};
    }
    public static int[] indicator(int s, int x, int y) {
        try {
            Application app = ActivityThread.currentApplication();
            if (app != null) {
                Display d = app.getSystemService(DisplayManager.class).getDisplay(Display.DEFAULT_DISPLAY);
                Point size = new Point();
                d.getRealSize(size);
                return geometry(s,x,y,Math.min(size.x,size.y),Math.max(size.x,size.y));
            }
        } catch (RuntimeException unavailable) { Log.w("IshtarScreen", "Using native geometry"); }
        return new int[]{s,x,y};
    }
}
""");
        // ===== IshtarSensors.java =====
        units.put("IshtarSensors.java", """
package android.hardware;

import android.app.Application;
import android.os.Handler;
import android.util.Log;
import java.util.IdentityHashMap;

/** Adapters for verified ColorOS consumers on the ishtar sensor HAL. */
public final class IshtarSensors {
    private static final String TAG = "IshtarSensors";
    private static final String AOD = "com.oplus.systemui.aod.sensor.backlight.OplusAODLightController";
    private static final String POWER = "com.android.server.power.OplusPowerManagerHelper";
    private static final String TRACKER = "com.android.server.display.feature.stat.OplusEventTracker$EventSensorManager";
    private static final int UNAVAILABLE = -2;
    private static final String LIGHT = "android.sensor.light";
    private static final String BACK = "xiaomi.sensor.back_lux";
    private static final String FRONT_CCT = "xiaomi.sensor.front_cct";
    private static final String BACK_CCT = "xiaomi.sensor.back_cct";
    private static final IdentityHashMap<SensorEventListener, Subscription> ACTIVE = new IdentityHashMap<>();
    private IshtarSensors() {}

    private interface Subscription { void close(); }

    private static boolean caller(String name) {
        for (StackTraceElement frame : Thread.currentThread().getStackTrace())
            if (name.equals(frame.getClassName())) return true;
        return false;
    }

    private static boolean aodRequest(int type) {
        return type == 33171032 && (caller(AOD) || caller(POWER));
    }

    // This changes requests only in the named OPPO consumers. Xiaomi native
    // clients and every other application retain the hardware's original IDs.
    static boolean requestedWake(int type, boolean wake) {
        return aodRequest(type) || wake;
    }

    static int requestedType(int type) {
        if (type < 65536) return type;
        String process = Application.getProcessName();
        for (StackTraceElement frame : Thread.currentThread().getStackTrace()) {
            int selected = scopedType(type, frame.getClassName(), process);
            if (selected != type) return selected;
        }
        return type;
    }

    private static boolean process(String actual, String wanted) {
        return wanted.equals(actual) || (actual != null && actual.startsWith(wanted + ":"));
    }

    // Return no sensor for verified OPPO contracts whose IDs name unrelated
    // Xiaomi hardware. A missing sensor follows each consumer's existing
    // fallback; the hardware list and native Xiaomi requests stay intact.
    static int scopedType(int type, String owner, String process) {
        if (type == 65611 && "com.oplus.systemui.sensor.OplusCommonSensorExImpl".equals(owner))
            return 22; // Android tilt detector, already used by this consumer's fallback.
        if (type == 33171032 && (AOD.equals(owner) || POWER.equals(owner))) return Sensor.TYPE_LIGHT;
        if (type == 33171099 && TRACKER.equals(owner)) return Sensor.TYPE_LIGHT;
        if (type == 33171034 && (
                "com.oplus.sceneservice.health.provider.HealthDataProvider".equals(owner) ||
                "com.oplus.advice.health.provider.HealthDataProvider".equals(owner) ||
                "com.pantanal.aiflow.datamanager.bizprocessor.health.data.h".equals(owner) ||
                process(process, "com.coloros.assistantscreen") && "F2.N0".equals(owner) ||
                process(process, "com.oplus.healthservice") && "e.b".equals(owner) ||
                process(process, "com.oplus.keyguard.personality.clocks") && "pr0".equals(owner))) return UNAVAILABLE;
        if (type == 33171037 && "com.oplus.scene.SceneService".equals(owner)) return UNAVAILABLE;
        if (type == 33171038 && (
                owner.startsWith("com.android.server.wm.OplusFoldingAngleManager$") ||
                "com.android.server.oplus.input.exinputservice.globalgesture.OplusIgnoreFoldTouch".equals(owner) ||
                owner.startsWith("com.oplus.fold.FoldStateTracker$") ||
                owner.startsWith("com.oplus.hardware.OplusFoldingAngleSarManager$") ||
                process(process, "com.android.wallpaper.livepicker") && "d1.a".equals(owner))) return UNAVAILABLE;
        if (type == 33171056 && "com.oplus.gesture.util.GestureUtil".equals(owner)) return UNAVAILABLE;
        if (type == 33171058 && process(process, "com.oplus.exsystemservice")
                && ("u9.a".equals(owner) || "w8.h".equals(owner))) return UNAVAILABLE;
        if (type == 33171094 && "com.android.server.lights.controlsignal.BackSideDownMonitor".equals(owner)) return UNAVAILABLE;
        return type;
    }

    private static Sensor find(SensorManager manager, int type, String name, boolean wake, int mode) {
        if (manager == null) return null;
        for (Sensor sensor : manager.getSensorList(type))
            if (name.equals(sensor.getStringType()) && sensor.isWakeUpSensor() == wake
                    && sensor.getReportingMode() == mode) return sensor;
        return null;
    }

    private static boolean isAod(SensorEventListener listener) {
        if (listener == null) return false;
        String name = listener.getClass().getName();
        return (AOD + "$aodLuxSensorEventListener$1").equals(name) || (POWER + "$5").equals(name);
    }

    static boolean register(SensorManager manager, SensorEventListener listener, Sensor sensor, int rate) {
        if (sensor != null && LIGHT.equals(sensor.getStringType()) && isAod(listener))
            return registerLight(manager, listener, sensor, null, true);
        return IshtarShake.register(manager, listener, sensor, rate);
    }

    /** Called only by ColorOS SensorDelegate's existing registration path. */
    public static boolean registerLux(SensorManager manager, SensorEventListener listener,
                                      Sensor sensor, int rate, Handler handler) {
        if (sensor == null || !LIGHT.equals(sensor.getStringType()))
            return manager.registerListener(listener, sensor, rate, handler);
        return registerLight(manager, listener, sensor, handler, false);
    }

    private static boolean registerLight(SensorManager manager, SensorEventListener listener,
                                          Sensor sensor, Handler handler, boolean aod) {
        if (listener == null) return false;
        synchronized (ACTIVE) {
            if (ACTIVE.containsKey(listener)) return true;
            LightSubscription wrapper = new LightSubscription(manager, listener, sensor, aod);
            if (!manager.registerListener(wrapper, sensor, 200000, handler)) return false;
            Sensor rear = find(manager, 33171055, BACK, sensor.isWakeUpSensor(), Sensor.REPORTING_MODE_ON_CHANGE);
            if (rear != null) manager.registerListener(wrapper, rear, 200000, handler);
            ACTIVE.put(listener, wrapper);
            return true;
        }
    }

    // The original unregister path still removes ordinary registrations,
    // including the color adapter's proximity/orientation subscriptions.
    static SensorEventListener remove(SensorEventListener listener) {
        Subscription old;
        synchronized (ACTIVE) { old = ACTIVE.remove(listener); }
        if (old != null) old.close();
        return IshtarShake.remove(listener);
    }

    public static boolean validLux(float value) {
        return !Float.isNaN(value) && !Float.isInfinite(value) && value >= 0f && value <= 300000f;
    }

    public static float combineLux(float front, float rear) {
        if (!validLux(front)) return validLux(rear) ? rear : Float.NaN;
        return validLux(rear) ? Math.max(front, rear) : front;
    }

    public static int aodState(float lux, int previous) {
        if (!validLux(lux)) return previous;
        if (previous < 0) return lux >= 20f ? 1 : 0;
        if (lux >= 20f) return 1;
        if (lux <= 10f) return 0;
        return previous;
    }

    public static boolean validCct(float kelvin) {
        return !Float.isNaN(kelvin) && !Float.isInfinite(kelvin) && kelvin >= 1500f && kelvin <= 15000f;
    }

    /** Normalize only the local dispatch in OplusColorAmbientAdapter. */
    public static int colorType(Sensor sensor) {
        if (sensor != null && FRONT_CCT.equals(sensor.getStringType())) return 33171001;
        return sensor == null ? -1 : sensor.getType();
    }

    /** The Xiaomi CCT payload has kelvin at index 0. OPPO expects kelvin at
     * index 0, lux at 9 and optional confidence at 10. No chromaticity or IR
     * values are invented. The caller disables OPPO's unavailable LUT path. */
    public static boolean registerColor(SensorManager manager, SensorEventListener listener, int type, int rate) {
        if (type != 33171001) {
            Sensor sensor = manager.getDefaultSensor(type);
            return sensor != null && manager.registerListener(listener, sensor, rate);
        }
        synchronized (ACTIVE) {
            if (ACTIVE.containsKey(listener)) return true;
            Sensor front = find(manager, 33171088, FRONT_CCT, false, Sensor.REPORTING_MODE_ON_CHANGE);
            Sensor light = find(manager, Sensor.TYPE_LIGHT, LIGHT, false, Sensor.REPORTING_MODE_ON_CHANGE);
            if (front == null || light == null) return false;
            ColorSubscription wrapper = new ColorSubscription(manager, listener, front);
            if (!manager.registerListener(wrapper, light, 200000, (Handler)null)) return false;
            if (!manager.registerListener(wrapper, front, 200000, (Handler)null)) { wrapper.close(); return false; }
            for (Sensor extra : new Sensor[]{
                    find(manager, 33171055, BACK, false, Sensor.REPORTING_MODE_ON_CHANGE),
                    find(manager, 33171058, BACK_CCT, false, Sensor.REPORTING_MODE_ON_CHANGE)})
                if (extra != null) manager.registerListener(wrapper, extra, 200000, (Handler)null);
            ACTIVE.put(listener, wrapper);
            return true;
        }
    }

    private static final class ColorSubscription implements SensorEventListener, Subscription {
        private final SensorManager manager;
        private final SensorEventListener target;
        private final Sensor sensor;
        private float frontLux = Float.NaN, backLux = Float.NaN, frontCct = Float.NaN, backCct = Float.NaN;
        private final long[] timestamps = {-1, -1, -1, -1};
        private volatile boolean closed;
        ColorSubscription(SensorManager manager, SensorEventListener target, Sensor sensor) {
            this.manager = manager; this.target = target; this.sensor = sensor;
        }
        public void onAccuracyChanged(Sensor sensor, int accuracy) {}
        public void onSensorChanged(SensorEvent event) {
            if (closed || event.values.length == 0) return;
            String name = event.sensor.getStringType();
            int channel = LIGHT.equals(name) ? 0 : BACK.equals(name) ? 1 : FRONT_CCT.equals(name) ? 2 : BACK_CCT.equals(name) ? 3 : -1;
            if (channel < 0 || event.timestamp <= timestamps[channel]) return;
            float value = event.values[0];
            if (channel < 2 ? !validLux(value) : !validCct(value)) return;
            timestamps[channel] = event.timestamp;
            if (channel == 0) frontLux = value;
            else if (channel == 1) backLux = value;
            else if (channel == 2) frontCct = value;
            else backCct = value;
            boolean frontValid = validLux(frontLux) && validCct(frontCct);
            boolean backValid = validLux(backLux) && validCct(backCct);
            if (!frontValid && !backValid) return;
            boolean useRear = backValid && (!frontValid || backLux > frontLux * 1.2f + 1f);
            float[] values = new float[11];
            values[0] = useRear ? backCct : frontCct;
            values[9] = useRear ? backLux : frontLux;
            values[10] = -1f;
            target.onSensorChanged(new SensorEvent(sensor, event.accuracy, event.timestamp, values));
        }
        public void close() { closed = true; manager.unregisterListener(this); }
    }

    private static final class LightSubscription implements SensorEventListener, Subscription {
        private final SensorManager manager;
        private final SensorEventListener target;
        private final Sensor frontSensor;
        private final boolean aod;
        private float front = Float.NaN, rear = Float.NaN;
        private long frontTime = -1, rearTime = -1;
        private int state = -1;
        private volatile boolean closed;
        LightSubscription(SensorManager manager, SensorEventListener target, Sensor front, boolean aod) {
            this.manager = manager; this.target = target; this.frontSensor = front; this.aod = aod;
        }
        public void onAccuracyChanged(Sensor sensor, int accuracy) {}
        public void onSensorChanged(SensorEvent event) {
            if (closed || event.values.length == 0 || !validLux(event.values[0])) return;
            String name = event.sensor.getStringType();
            if (LIGHT.equals(name)) {
                if (event.timestamp <= frontTime) return;
                frontTime = event.timestamp; front = event.values[0];
            } else if (BACK.equals(name)) {
                if (event.timestamp <= rearTime) return;
                rearTime = event.timestamp; rear = event.values[0];
            } else return;
            float lux = combineLux(front, rear);
            float[] values = event.values.clone();
            if (aod) {
                int next = aodState(lux, state);
                if (next == state) return;
                state = next; values[0] = next;
            } else values[0] = lux;
            target.onSensorChanged(new SensorEvent(frontSensor, event.accuracy,
                    Math.max(frontTime, rearTime), values));
        }
        public void close() { closed = true; manager.unregisterListener(this); }
    }

    /** HANS expects values[3] == 3 for still. Android's public detectors are
     * one-shot sensors and must use TriggerEventListener with rearming. */
    public static boolean registerStationary(SensorManager manager, SensorEventListener listener) {
        if (manager == null || listener == null) return false;
        synchronized (ACTIVE) {
            if (ACTIVE.containsKey(listener)) return true;
            Sensor still = find(manager, Sensor.TYPE_STATIONARY_DETECT,
                    "android.sensor.stationary_detect", true, Sensor.REPORTING_MODE_ONE_SHOT);
            Sensor moving = find(manager, Sensor.TYPE_MOTION_DETECT,
                    "android.sensor.motion_detect", true, Sensor.REPORTING_MODE_ONE_SHOT);
            if (still == null || moving == null) return false;
            StationarySubscription wrapper = new StationarySubscription(manager, listener, still, moving);
            if (!manager.requestTriggerSensor(wrapper, still)) return false;
            ACTIVE.put(listener, wrapper);
            return true;
        }
    }

    private static final class StationarySubscription extends TriggerEventListener implements Subscription {
        private final SensorManager manager;
        private final SensorEventListener target;
        private final Sensor still, moving;
        private boolean waitingForStill = true;
        private volatile boolean closed;
        StationarySubscription(SensorManager manager, SensorEventListener target, Sensor still, Sensor moving) {
            this.manager = manager; this.target = target; this.still = still; this.moving = moving;
        }
        public synchronized void onTrigger(TriggerEvent event) {
            if (closed || event.sensor.getType() != (waitingForStill ? still : moving).getType()) return;
            boolean stationary = waitingForStill;
            waitingForStill = !waitingForStill;
            Sensor next = waitingForStill ? still : moving;
            boolean armed = manager.requestTriggerSensor(this, next);
            target.onSensorChanged(new SensorEvent(event.sensor, 0, event.timestamp,
                    new float[]{0f, 0f, 0f, stationary && armed ? 3f : 0f}));
            if (!armed) {
                closed = true;
                synchronized (ACTIVE) { ACTIVE.remove(target); }
                Log.w(TAG, "Stationary detector rearm failed, remaining active");
            }
        }
        public synchronized void close() {
            closed = true;
            manager.cancelTriggerSensor(this, still);
            manager.cancelTriggerSensor(this, moving);
        }
    }
}
""");
        // ===== IshtarShake.java =====
        units.put("IshtarShake.java", """
package android.hardware;

import android.app.Application;
import android.os.Handler;
import java.util.IdentityHashMap;

/** OplusGestureUI has no wake-up chop sensor on ishtar. Its own service still
 * decides when to subscribe, which action to take and whether the UI allows it. */
final class IshtarShake implements SensorEventListener {
    private static final int CHOP = 33171085;
    private static final class Active {
        static final IdentityHashMap<SensorEventListener, IshtarShake> listeners = new IdentityHashMap<>();
    }
    private final SensorEventListener target;
    private final IshtarMotion motion = new IshtarMotion();
    private volatile boolean closed;

    private IshtarShake(SensorEventListener target) { this.target = target; }

    private static boolean gesture() {
        String name = Application.getProcessName();
        return "com.oplus.gesture".equals(name) || "com.oplus.gesture.ui".equals(name);
    }

    // Called only on the original null return path. Never use the rear light sensor.
    static Sensor missing(SensorManager manager, int type, boolean wake) {
        if (type != CHOP || !wake || !gesture()) return null;
        return manager.getDefaultSensor(Sensor.TYPE_LINEAR_ACCELERATION, false);
    }
    private static boolean isTarget(SensorEventListener listener) {
        return listener != null && "ya.w".equals(listener.getClass().getName()) && gesture();
    }
    static boolean register(SensorManager manager, SensorEventListener listener, Sensor sensor, int rate) {
        if (sensor == null || sensor.getType() != Sensor.TYPE_LINEAR_ACCELERATION || !isTarget(listener))
            return manager.registerListener(listener, sensor, rate, (Handler)null);
        synchronized (Active.listeners) {
            if (Active.listeners.containsKey(listener)) return true;
            IshtarShake wrapper = new IshtarShake(listener);
            if (!manager.registerListener(wrapper, sensor, 20000, (Handler)null)) return false;
            Active.listeners.put(listener, wrapper);
            return true;
        }
    }
    static SensorEventListener remove(SensorEventListener listener) {
        if (!isTarget(listener)) return listener;
        synchronized (Active.listeners) {
            IshtarShake old = Active.listeners.remove(listener);
            if (old == null) return listener;
            old.closed = true;
            return old;
        }
    }
    public void onAccuracyChanged(Sensor sensor, int accuracy) {}
    public void onSensorChanged(SensorEvent event) {
        if (!closed && motion.sample(event.timestamp, event.values)) {
            target.onSensorChanged(new SensorEvent(event.sensor, event.accuracy, event.timestamp, new float[]{1f}));
        }
    }
}
""");
        // ===== CompatibilityHooks.java =====
        units.put("CompatibilityHooks.java", """
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction11x;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.immutable.ImmutableMethod;
import com.android.tools.smali.dexlib2.writer.io.MemoryDataStore;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import java.io.File;
import java.nio.file.*;
import java.util.*;
import static com.android.tools.smali.dexlib2.Opcode.*;

public final class CompatibilityHooks {
    static final String ACT = "Landroid/app/Activity;";
    static final String MAN = "Landroid/hardware/SensorManager;";
    static final String LIS = "Landroid/hardware/SensorEventListener;";
    static final String SEN = "Landroid/hardware/Sensor;";
    static final String UI = "Landroid/app/IshtarPhoneApps;";
    static final String PARK = "Landroid/app/IshtarParkedApps;";
    static final String AU = "Landroid/app/IshtarAutoUnlock;";
    static final String INTENT = "Landroid/content/Intent;";
    static final String STR = "Ljava/lang/String;";
    static final String PM = "Landroid/content/pm/PackageManager;";
    static final String LIST = "Ljava/util/List;";
    static final String APM = "Landroid/app/ApplicationPackageManager;";
    static final String GETAPPINFO = APM+"->getApplicationInfo("+STR+"I)Landroid/content/pm/ApplicationInfo;";
    static final String AI = "Landroid/content/pm/ApplicationInfo;";
    static final String QUERY = APM+"->queryIntentActivities("+INTENT+"I)"+LIST;
    static final String CATEGORY = INTENT+"->addCategory("+STR+")"+INTENT;
    static final String MOT = "Landroid/hardware/IshtarShake;";
    static final String CREATE = ACT+"->onPostCreate(Landroid/os/Bundle;)V";
    static final String GET = MAN+"->getDefaultSensor(IZ)"+SEN;
    static final String REG = MAN+"->registerListener("+LIS+SEN+"I)Z";
    static final String REMOVE = MAN+"->unregisterListener("+LIS+")V";
    static void check(boolean ok, String what) { if (!ok) throw new IllegalStateException(what); }
    static Method edit(Method m) {
        var b = new MutableMethodImplementation(m.getImplementation());
        var code = b.getInstructions();
        int n = code.size(), reg = b.getRegisterCount();
        String k = m.toString();
        check(b.getTryBlocks().isEmpty(), k);
        if (k.equals(CREATE)) {
            check(reg==5 && code.get(n-1).getOpcode()==RETURN_VOID,k);
            b.addInstruction(n-1, IshtarHooks.call(INVOKE_STATIC,UI,"attach",List.of(ACT),"V",3));
            b.addInstruction(n, IshtarHooks.call(INVOKE_STATIC,AU,"attach",List.of(ACT),"V",3));
        } else if (k.equals(GETAPPINFO)) {
            // getApplicationInfo(String,int) forwards to the ApplicationInfoFlags
            // overload; the result reaches register 0 via move-result-object.
            check(reg==5 && n==6 && code.get(4).getOpcode()==MOVE_RESULT_OBJECT &&
                    ((OneRegisterInstruction)code.get(4)).getRegisterA()==0 &&
                    code.get(5).getOpcode()==RETURN_OBJECT &&
                    ((OneRegisterInstruction)code.get(5)).getRegisterA()==0 &&
                    ((ReferenceInstruction)code.get(3)).getReference().toString().equals(
                        APM+"->getApplicationInfo("+STR+"Landroid/content/pm/PackageManager$ApplicationInfoFlags;)Landroid/content/pm/ApplicationInfo;"),k);
            // Downgrade the category so the gearhead process treats every app as
            // eligible; returns the same instance, so register 0 is rewritten.
            b.addInstruction(5, IshtarHooks.call(INVOKE_STATIC,AU,"downgradeCategory",List.of(AI),AI,0));
            b.addInstruction(6, new BuilderInstruction11x(MOVE_RESULT_OBJECT,0));
        } else if (k.equals(QUERY)) {
            check(reg==5 && n==6 && code.get(3).getOpcode()==INVOKE_VIRTUAL &&
                    ((ReferenceInstruction)code.get(3)).getReference().toString().equals(APM+"->queryIntentActivities("+INTENT+"Landroid/content/pm/PackageManager$ResolveInfoFlags;)"+LIST) &&
                    code.get(4).getOpcode()==MOVE_RESULT_OBJECT && code.get(5).getOpcode()==RETURN_OBJECT &&
                    ((OneRegisterInstruction)code.get(5)).getRegisterA()==0,k);
            b.addInstruction(5, IshtarHooks.call(INVOKE_STATIC,PARK,"candidates",List.of(PM,INTENT,"I",LIST),LIST,2,3,4,0));
            b.addInstruction(6, new BuilderInstruction11x(MOVE_RESULT_OBJECT,0));
        } else if (k.equals(CATEGORY)) {
            check(reg==4 && n==10 && code.get(0).getOpcode()==IGET_OBJECT &&
                    ((ReferenceInstruction)code.get(0)).getReference().toString().equals(INTENT+"->mCategories:Landroid/util/ArraySet;") &&
                    code.get(6).getOpcode()==INVOKE_VIRTUAL && ((ReferenceInstruction)code.get(6)).getReference().toString().equals(STR+"->intern()"+STR),k);
            b.addInstruction(0, IshtarHooks.call(INVOKE_STATIC,PARK,"category",List.of(INTENT,STR),STR,2,3));
            b.addInstruction(1, new BuilderInstruction11x(MOVE_RESULT_OBJECT,3));
        } else if (k.equals(GET)) {
            check(reg==7 && code.get(n-2).getOpcode()==CONST_4 && ((NarrowLiteralInstruction)code.get(n-2)).getNarrowLiteral()==0 &&
                    code.get(n-1).getOpcode()==RETURN_OBJECT && ((OneRegisterInstruction)code.get(n-1)).getRegisterA()==1,k);
            b.replaceInstruction(n-2,IshtarHooks.call(INVOKE_STATIC,MOT,"missing",List.of(MAN,"I","Z"),SEN,4,5,6));
            b.addInstruction(n-1,new BuilderInstruction11x(MOVE_RESULT_OBJECT,1));
        } else if (k.equals(REG)) {
            check(reg==5 && n==4 && code.get(1).getOpcode()==INVOKE_VIRTUAL &&
                    ((ReferenceInstruction)code.get(1)).getReference().toString().equals(MAN+"->registerListener("+LIS+SEN+"ILandroid/os/Handler;)Z"),k);
            b.replaceInstruction(1, IshtarHooks.call(INVOKE_STATIC,MOT,"register",List.of(MAN,LIS,SEN,"I"),"Z",1,2,3,4));
        } else if (k.equals(REMOVE)) {
            check(reg==3 && code.get(0).getOpcode()==IF_NEZ,k);
            b.addInstruction(0, IshtarHooks.call(INVOKE_STATIC,MOT,"remove",List.of(LIS),LIS,2));
            b.addInstruction(1, new BuilderInstruction11x(MOVE_RESULT_OBJECT,2));
        } else throw new IllegalArgumentException(k);
        return new ImmutableMethod(m.getDefiningClass(),m.getName(),m.getParameters(),m.getReturnType(),
                m.getAccessFlags(),m.getAnnotations(),m.getHiddenApiRestrictions(),b);
    }
    static DexFile read(String s) throws Exception { return DexFileFactory.loadDexFile(new File(s),null); }
    static void boot(String[] args) throws Exception {
        var src = read(args[1]);
        var ids = args[0].equals("activity") ? Set.of(CREATE,QUERY,CATEGORY,GETAPPINFO) : Set.of(GET,REG,REMOVE);
        var original = IshtarDex.find(src, ids);
        check(original.keySet().equals(ids),"Missing methods");
        var edits = new TreeMap<String,Method>();
        original.forEach((id,m)->edits.put(id,edit(m)));
        Files.write(Path.of(args[2]),IshtarDex.encode(src,edits,null,false));
        var out=read(args[2]);
        IshtarDex.compareOrder(src,out);
        check(Arrays.equals(IshtarDex.encode(src,Map.of(),null,false),IshtarDex.encode(out,original,null,true)),"Unrelated DEX change");
        for (var row:IshtarDex.find(out,ids).entrySet()) {
            String key=row.getKey();
            Set<String> expected=new HashSet<>();
            if (key.equals(CREATE)) { expected.add(UI); expected.add(AU); }
            else if (key.equals(GETAPPINFO)) expected.add(AU);
            else if (Set.of(QUERY,CATEGORY).contains(key)) expected.add(PARK);
            else expected.add(MOT);
            Set<String> seen=new HashSet<>();
            for (Instruction ins:row.getValue().getImplementation().getInstructions())
                if (ins.getOpcode()==INVOKE_STATIC) {
                    String ref=((ReferenceInstruction)ins).getReference().toString();
                    for (String e:expected) if (ref.startsWith(e)) seen.add(e);
                }
            check(seen.equals(expected),"Call count "+key+" saw "+seen);
        }
        System.out.println("Checked "+ids.size()+" methods and "+src.getClasses().size()+" original classes");
    }
    static void services(String[] args) throws Exception {
        var src=read(args[1]); var extra=read(args[3]);
        String root="Lcom/android/server/";
        var replace=args[0].equals("fod") ? Set.of(root+"IshtarFodEngine;",root+"IshtarFodEngine$Session;") : Set.of(root+"display/color/IshtarPanel;");
        String add=root+"IshtarScreen;";
        DexPool pool=new DexPool(src.getOpcodes());
        Set<String> found=new HashSet<>();
        for (ClassDef cls:src.getClasses()) {
            check(!cls.getType().equals(add),"Duplicate screen class");
            if (replace.contains(cls.getType())) found.add(cls.getType()); else pool.internClass(cls);
        }
        check(found.equals(replace),"Original classes");
        for (ClassDef cls:extra.getClasses()) {
            if (found.remove(cls.getType()) || (args[0].equals("panel") && cls.getType().equals(add))) pool.internClass(cls);
        }
        check(found.isEmpty() && !pool.hasOverflowed(),"Service merge");
        var buf=new MemoryDataStore(); pool.writeTo(buf); Files.write(Path.of(args[2]),buf.getData()); buf.close();
        var target=read(args[2]);
        check(target.getClasses().size()==src.getClasses().size()+(args[0].equals("panel")?1:0),"Service class count");
    }
    public static void main(String[] args) throws Exception {
        if (args[0].equals("activity") || args[0].equals("sensors")) boot(args); else services(args);
    }
}
""");
        // ===== AppHooks.java =====
        units.put("AppHooks.java", """
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.ReferenceInstruction;
import com.android.tools.smali.dexlib2.iface.instruction.TwoRegisterInstruction;
import com.android.tools.smali.dexlib2.iface.instruction.OneRegisterInstruction;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.immutable.reference.ImmutableFieldReference;
import com.android.tools.smali.dexlib2.immutable.ImmutableMethod;
import java.io.File;
import java.nio.file.*;
import java.util.*;
import static com.android.tools.smali.dexlib2.Opcode.*;

public final class AppHooks {
    static final String APP="Landroid/app/Application;";
    static final String CONTEXT="Landroid/content/Context;";
    static final String METHOD=APP+"->attach("+CONTEXT+")V";
    static void require(boolean value,String msg) { if (!value) throw new IllegalStateException(msg); }
    static final String FIX="Landroid/app/IshtarAppFixes;";
    static final String INFO="Landroid/content/pm/ApplicationInfo;";
    static final String STRING="Ljava/lang/String;";
    static boolean ref(com.android.tools.smali.dexlib2.iface.instruction.Instruction code,String value) {
        return code instanceof ReferenceInstruction && ((ReferenceInstruction)code).getReference().toString().equals(value);
    }
    static void local(String mode,String input,String output) throws Exception {
        DexFile src=DexFileFactory.loadDexFile(new File(input),null);
        String thread="Landroid/app/ActivityThread;",data="Landroid/app/ActivityThread$AppBindData;";
        String pm="Landroid/app/ApplicationPackageManager;",instrumentation="Landroid/app/Instrumentation;";
        String props="Landroid/os/SystemProperties;",resources="Landroid/content/res/Resources;";
        String handler="Lcom/android/server/biometrics/sensors/face/aidl/AidlResponseHandler;";
        String window="Landroid/view/Window;",attrs="Landroid/view/WindowManager$LayoutParams;";
        Set<String> wanted=mode.equals("photos") ? Set.of(
            thread+"->handleBindApplication("+data+")V",
            instrumentation+"->newApplication(Ljava/lang/ClassLoader;"+STRING+CONTEXT+")"+APP,
            pm+"->hasSystemFeature("+STRING+")Z",pm+"->hasSystemFeature("+STRING+"I)Z")
            : mode.equals("labels") ? Set.of(resources+"->getString(I[Ljava/lang/Object;)"+STRING)
            : mode.equals("face") ? Set.of(handler+"->handleIshtarEnrollFrame(Landroid/hardware/biometrics/face/EnrollmentFrame;)Z")
            : mode.equals("window") ? Set.of(window+"->dispatchWindowAttributesChanged("+attrs+")V")
            : Set.of(props+"->get("+STRING+")"+STRING,props+"->get("+STRING+STRING+")"+STRING);
        var originals=IshtarDex.find(src,wanted);
        require(originals.size()==wanted.size(),"Complete local application hook targets");
        Map<String,Method> edits=new TreeMap<>();
        for (var entry:originals.entrySet()) {
            Method method=entry.getValue();var b=new MutableMethodImplementation(method.getImplementation());
            var code=b.getInstructions();String owner=method.getDefiningClass();
            if (owner.equals(handler)) {
                String frame="Landroid/hardware/biometrics/face/BaseFrame;";
                require(b.getRegisterCount()==13 && code.size()==76 && b.getTryBlocks().isEmpty()
                    && ref(code.get(10),frame+"->vendorCode:I") && ((TwoRegisterInstruction)code.get(10)).getRegisterA()==2
                    && ref(code.get(33),handler+"->onEnrollmentProgress(II)V") && code.get(34).getOpcode()==RETURN
                    && code.get(35).getOpcode()==CONST_16 && ref(code.get(48),handler+"->sIshtarHelpCount:I")
                    && code.get(70).getOpcode()==ADD_INT_LIT8 && ref(code.get(72),frame+"->acquiredInfo:B")
                    && code.get(75).getOpcode()==RETURN && ((OneRegisterInstruction)code.get(75)).getRegisterA()==10,
                    "Ishtar vendor enrollment hint path");
                // Keep the original branch target, reset, KEEP, help budget,
                // timing and progress paths; replace only the old code filter.
                b.replaceInstruction(35,IshtarHooks.call(INVOKE_STATIC,FIX,"enrollHelp",List.of("I"),"I",2));
                b.replaceInstruction(36,new BuilderInstruction11x(MOVE_RESULT,2));
                b.replaceInstruction(37,new BuilderInstruction21t(IF_EQZ,2,b.newLabelForIndex(75)));
                for (int i=47;i>=38;i--) b.removeInstruction(i);
            } else if (owner.equals(window)) {
                require(b.getRegisterCount()==3 && code.size()==5 && b.getTryBlocks().isEmpty()
                    && ref(code.get(3),"Landroid/view/Window$Callback;->onWindowAttributesChanged("+attrs+")V"),
                    "Application window attribute dispatch");
                b.addInstruction(0,IshtarHooks.call(INVOKE_STATIC,FIX,"screenshotOption",List.of(window,attrs),"V",1,2));
            } else if (owner.equals(thread)) {
                require(b.getRegisterCount()==32 && code.get(0).getOpcode()==MOVE_OBJECT_FROM16
                    && code.get(1).getOpcode()==MOVE_OBJECT_FROM16
                    && ((TwoRegisterInstruction)code.get(1)).getRegisterA()==9
                    && ((TwoRegisterInstruction)code.get(1)).getRegisterB()==31
                    && ref(code.get(2),thread+"->mDdmSyncStageUpdater:Landroid/os/DdmSyncStageUpdater;"),"Early bind shape");
                b.addInstruction(2,new BuilderInstruction22c(IGET_OBJECT,0,9,new ImmutableFieldReference(data,"appInfo",INFO)));
                b.addInstruction(3,new BuilderInstruction22c(IGET_OBJECT,2,9,new ImmutableFieldReference(data,"processName",STRING)));
                b.addInstruction(4,IshtarHooks.call(INVOKE_STATIC,FIX,"beforeBind",List.of(INFO,STRING),"V",0,2));
            } else if (owner.equals(instrumentation)) {
                require(b.getRegisterCount()==5 && code.size()==8 && b.getTryBlocks().isEmpty()
                    && ref(code.get(4),"Landroid/app/AppComponentFactory;->instantiateApplication(Ljava/lang/ClassLoader;"+STRING+")"+APP),"Application factory shape");
                b.addInstruction(0,IshtarHooks.call(INVOKE_STATIC,FIX,"beforePhotos",List.of(CONTEXT),"V",4));
            } else if (owner.equals(pm)) {
                boolean versioned=method.getParameters().size()==2;
                require(b.getRegisterCount()==(versioned?7:3) && code.size()==(versioned?33:4)
                    && b.getTryBlocks().isEmpty() && (versioned
                    ? ref(code.get(0),"Lcom/android/internal/pm/RoSystemFeatures;->maybeHasFeature("+STRING+"I)Ljava/lang/Boolean;")
                    : ref(code.get(1),pm+"->hasSystemFeature("+STRING+"I)Z")),"Feature overload shape");
                var fallback=b.newLabelForIndex(0);
                b.addInstruction(0,IshtarHooks.call(INVOKE_STATIC,FIX,"photoFeature",List.of(STRING),"I",versioned?5:2));
                b.addInstruction(1,new BuilderInstruction11x(MOVE_RESULT,0));
                b.addInstruction(2,new BuilderInstruction21t(IF_LTZ,0,fallback));
                b.addInstruction(3,new BuilderInstruction11x(RETURN,0));
            } else if(owner.equals(resources)) {
                require(b.getRegisterCount()==6&&code.size()==13&&b.getTryBlocks().isEmpty()
                    &&ref(code.get(10),STRING+"->format(Ljava/util/Locale;"+STRING+"[Ljava/lang/Object;)"+STRING)
                    &&code.get(11).getOpcode()==MOVE_RESULT_OBJECT&&((OneRegisterInstruction)code.get(11)).getRegisterA()==1
                    &&code.get(12).getOpcode()==RETURN_OBJECT&&((OneRegisterInstruction)code.get(12)).getRegisterA()==1,
                    "Native localized resource formatter shape");
                b.addInstruction(12,IshtarHooks.call(INVOKE_STATIC,"Landroid/os/IshtarCharger;","label",List.of(resources,"I",STRING),STRING,3,4,1));
                b.addInstruction(13,new BuilderInstruction11x(MOVE_RESULT_OBJECT,1));
            } else {
                require(owner.equals(props) && code.size()==3 && b.getTryBlocks().isEmpty()
                    && b.getRegisterCount()==method.getParameters().size()+1
                    && ref(code.get(0),props+"->native_get("+STRING+(method.getParameters().size()==2?STRING:"")+")"+STRING),"String property overload shape");
                var fallback=b.newLabelForIndex(0);
                b.addInstruction(0,IshtarHooks.call(INVOKE_STATIC,FIX,"cloudProperty",List.of(STRING),STRING,1));
                b.addInstruction(1,new BuilderInstruction11x(MOVE_RESULT_OBJECT,0));
                b.addInstruction(2,new BuilderInstruction21t(IF_EQZ,0,fallback));
                b.addInstruction(3,new BuilderInstruction11x(RETURN_OBJECT,0));
            }
            edits.put(entry.getKey(),new ImmutableMethod(method.getDefiningClass(),method.getName(),method.getParameters(),
                method.getReturnType(),method.getAccessFlags(),method.getAnnotations(),method.getHiddenApiRestrictions(),b));
        }
        Files.write(Path.of(output),SensorHooks.encode(src,edits));
        DexFile out=DexFileFactory.loadDexFile(new File(output),null);IshtarDex.compareOrder(src,out);
        byte[] originalBytes=mode.equals("properties") ? IshtarDex.encode(src,Map.of(),null,false) : SensorHooks.encode(src,Map.of(),true);
        byte[] reversedBytes=mode.equals("properties") ? IshtarDex.encode(out,originals,null,false) : SensorHooks.encode(out,originals,true);
        require(Arrays.equals(originalBytes,reversedBytes),
            "Unrelated early application or feature/property mutation");
        System.out.println("Verified "+wanted.size()+" local hooks, inverse comparison and all original ordering: "+mode);
    }
    public static void main(String[] args) throws Exception {
        if (args.length==3 && Set.of("photos","properties","labels","face","window").contains(args[0])) {
            local(args[0],args[1],args[2]);return;
        }
        DexFile src=DexFileFactory.loadDexFile(new File(args[0]),null);
        var original=IshtarDex.find(src,Set.of(METHOD));
        require(original.size()==1,"Application attach missing");
        Method m=original.get(METHOD);
        var b=new MutableMethodImplementation(m.getImplementation());
        var code=b.getInstructions();
        require(b.getRegisterCount()==3 && code.size()==5 && b.getTryBlocks().isEmpty(),"Application attach shape");
        require(code.get(2).getOpcode()==INVOKE_VIRTUAL && ((ReferenceInstruction)code.get(2)).getReference().toString().equals(APP+"->attachBaseContext("+CONTEXT+")V"),"Application attach target");
        b.addInstruction(0,IshtarHooks.call(INVOKE_STATIC,"Landroid/app/IshtarAppFixes;","before",List.of(CONTEXT),"V",2));
        Method changed=new ImmutableMethod(m.getDefiningClass(),m.getName(),m.getParameters(),m.getReturnType(),m.getAccessFlags(),m.getAnnotations(),m.getHiddenApiRestrictions(),b);
        Files.write(Path.of(args[1]),IshtarDex.encode(src,Map.of(METHOD,changed),null,false));
        DexFile out=DexFileFactory.loadDexFile(new File(args[1]),null);
        IshtarDex.compareOrder(src,out);
        require(Arrays.equals(IshtarDex.encode(src,Map.of(),null,false),IshtarDex.encode(out,original,null,true)),"Unrelated framework mutation");
        System.out.println("Verified one application initialization hook and all original class and member ordering");
    }
}
""");
        // ===== SensorHooks.java =====
        units.put("SensorHooks.java", """
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.BuilderOffsetInstruction;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;
import com.android.tools.smali.dexlib2.immutable.ImmutableMethod;
import com.android.tools.smali.dexlib2.immutable.ImmutableClassDef;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import com.android.tools.smali.dexlib2.writer.io.MemoryDataStore;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import java.io.File;
import java.nio.file.*;
import java.util.*;
import static com.android.tools.smali.dexlib2.Opcode.*;

/** Narrow DEX edits with a complete reverse comparison of untouched methods. */
public final class SensorHooks {
    static final String BRIDGE = "Landroid/hardware/IshtarSensors;";
    static final String MAN = "Landroid/hardware/SensorManager;";
    static final String LISTENER = "Landroid/hardware/SensorEventListener;";
    static final String SENSOR = "Landroid/hardware/Sensor;";
    static final String HANDLER = "Landroid/os/Handler;";
    static final String CTX = "Landroid/content/Context;";
    static final String HANS = "Lcom/android/server/hans/device/DeviceMonitor;";
    static final String DELEGATE = "Lcom/android/server/display/feature/ambience/events/delegate/SensorDelegate;";
    static final String COLOR = "Lcom/android/server/display/color/control/OplusColorAmbientAdapter;";
    static final String CONFIG = "Lcom/android/server/display/config/device/OplusDisplayDeviceConfig;";
    static void need(boolean ok, String message) { if (!ok) throw new IllegalStateException(message); }
    static ImmutableMethod method(Method m, MutableMethodImplementation body) {
        return new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(), m.getReturnType(),
                m.getAccessFlags(), m.getAnnotations(), m.getHiddenApiRestrictions(), body);
    }
    static byte[] encode(DexFile file, Map<String,Method> edits) throws Exception {
        return encode(file, edits, false);
    }
    static Method canonical(Method m) {
        if (m.getImplementation()==null) return m;
        var b=new MutableMethodImplementation(m.getImplementation());
        var code=b.getInstructions(); boolean changed=false;
        for (int i=0;i<code.size();i++) {
            Instruction ins=code.get(i);
            if (ins.getOpcode()==CONST_STRING) {
                b.replaceInstruction(i,new BuilderInstruction31c(CONST_STRING_JUMBO,
                        ((OneRegisterInstruction)ins).getRegisterA(),
                        (StringReference)((ReferenceInstruction)ins).getReference()));
                changed=true;
            } else if (ins.getOpcode()==GOTO || ins.getOpcode()==GOTO_16) {
                b.replaceInstruction(i,new BuilderInstruction30t(GOTO_32,((BuilderOffsetInstruction)ins).getTarget()));
                changed=true;
            }
        }
        return changed ? method(m,b) : m;
    }
    static byte[] encode(DexFile file, Map<String,Method> edits, boolean canonical) throws Exception {
        DexPool pool = new DexPool(file.getOpcodes());
        Set<String> pending = new HashSet<>(edits.keySet());
        for (ClassDef c : file.getClasses()) {
            if (!canonical && edits.keySet().stream().noneMatch(key -> key.startsWith(c.getType()+"->"))) {
                pool.internClass(c);
                continue;
            }
            List<Method> methods = new ArrayList<>();
            for (Method m : c.getMethods()) {
                Method selected=pending.remove(m.toString()) ? edits.get(m.toString()) : m;
                methods.add(canonical ? canonical(selected) : selected);
            }
            List<Field> fields = new ArrayList<>();
            c.getFields().forEach(fields::add);
            pool.internClass(new ImmutableClassDef(c.getType(), c.getAccessFlags(), c.getSuperclass(),
                    c.getInterfaces(), c.getSourceFile(), c.getAnnotations(), fields, methods));
        }
        need(pending.isEmpty() && !pool.hasOverflowed(), "Complete edits within DEX limits");
        MemoryDataStore store = new MemoryDataStore();
        try { pool.writeTo(store); return store.getData(); } finally { store.close(); }
    }
    static boolean ref(Instruction i, String text) {
        return i instanceof ReferenceInstruction && ((ReferenceInstruction)i).getReference().toString().equals(text);
    }
    static Method boot(Method m) {
        MutableMethodImplementation b = new MutableMethodImplementation(m.getImplementation());
        var code = b.getInstructions(); String name = m.getName(); int hits = 0;
        if (name.equals("getDefaultSensor")) {
            need(b.getRegisterCount() == 7 && code.get(0).getOpcode() == INVOKE_VIRTUAL
                    && ref(code.get(0), MAN + "->getSensorList(I)Ljava/util/List;"), "Sensor selection shape");
            b.addInstruction(0, IshtarHooks.call(INVOKE_STATIC, BRIDGE, "requestedWake", List.of("I","Z"), "Z", 5,6));
            b.addInstruction(1, new BuilderInstruction11x(MOVE_RESULT,6));
            b.addInstruction(2, IshtarHooks.call(INVOKE_STATIC, BRIDGE, "requestedType", List.of("I"), "I", 5));
            b.addInstruction(3, new BuilderInstruction11x(MOVE_RESULT,5));
            hits++;
        } else {
            String target = "Landroid/hardware/IshtarShake;->" + (name.equals("registerListener") ? "register(" + MAN+LISTENER+SENSOR+"I)Z" : "remove("+LISTENER+")"+LISTENER);
            for (int i=0;i<code.size();i++) if (ref(code.get(i),target)) {
                need(code.get(i).getOpcode() == INVOKE_STATIC, "Original sensor hook");
                if (name.equals("registerListener")) b.replaceInstruction(i,IshtarHooks.call(INVOKE_STATIC,BRIDGE,"register",List.of(MAN,LISTENER,SENSOR,"I"),"Z",1,2,3,4));
                else b.replaceInstruction(i,IshtarHooks.call(INVOKE_STATIC,BRIDGE,"remove",List.of(LISTENER),LISTENER,2));
                hits++;
            }
        }
        need(hits==1,"One sensor hook per method "+m);
        return method(m,b);
    }
    static Method server(Method m) {
        String owner=m.getDefiningClass(), name=m.getName();
        var b=new MutableMethodImplementation(m.getImplementation()); var code=b.getInstructions(); int hits=0;
        if (owner.equals(HANS)) {
            need(name.equals("registerStationarySensor") && b.getTryBlocks().isEmpty(),"HANS method");
            b=new MutableMethodImplementation(3);
            b.addInstruction(new BuilderInstruction22c(IGET_OBJECT,0,2,new ImmutableFieldReference(HANS,"mContext",CTX)));
            b.addInstruction(new BuilderInstruction21c(CONST_STRING,1,new ImmutableStringReference("sensor")));
            b.addInstruction(IshtarHooks.call(INVOKE_VIRTUAL,CTX,"getSystemService",List.of("Ljava/lang/String;"),"Ljava/lang/Object;",0,1));
            b.addInstruction(new BuilderInstruction11x(MOVE_RESULT_OBJECT,0));
            b.addInstruction(new BuilderInstruction21c(CHECK_CAST,0,new ImmutableTypeReference(MAN)));
            b.addInstruction(new BuilderInstruction22c(IGET_OBJECT,1,2,new ImmutableFieldReference(HANS,"mSensorEvent",LISTENER)));
            b.addInstruction(IshtarHooks.call(INVOKE_STATIC,BRIDGE,"registerStationary",List.of(MAN,LISTENER),"Z",0,1));
            b.addInstruction(new BuilderInstruction11x(MOVE_RESULT,0));
            b.addInstruction(new BuilderInstruction22c(IPUT_BOOLEAN,0,2,new ImmutableFieldReference(HANS,"mUserStillRegisterRst","Z")));
            b.addInstruction(new BuilderInstruction10x(RETURN_VOID)); hits=1;
        } else if (owner.equals(DELEGATE)) {
            for (int i=0;i<code.size();i++) if (ref(code.get(i),MAN+"->registerListener("+LISTENER+SENSOR+"I"+HANDLER+")Z")) {
                need(code.get(i).getOpcode()==INVOKE_VIRTUAL && b.getRegisterCount()==8,"Light delegate shape");
                b.replaceInstruction(i,IshtarHooks.call(INVOKE_STATIC,BRIDGE,"registerLux",List.of(MAN,LISTENER,SENSOR,"I",HANDLER),"Z",1,6,0,2,3));hits++;
            }
        } else if (owner.equals(COLOR) && name.equals("registerSensorIfAvailable")) {
            need(b.getRegisterCount()==7 && b.getTryBlocks().isEmpty(),"Color registration shape");
            b=new MutableMethodImplementation(5);
            b.addInstruction(new BuilderInstruction22c(IGET_OBJECT,0,1,new ImmutableFieldReference(COLOR,"mSensorEvent",LISTENER)));
            b.addInstruction(IshtarHooks.call(INVOKE_STATIC,BRIDGE,"registerColor",List.of(MAN,LISTENER,"I","I"),"Z",2,0,3,4));
            b.addInstruction(new BuilderInstruction10x(RETURN_VOID));hits=1;
        } else if (owner.equals(COLOR) && name.equals("handleSensorChange")) {
            for (int i=0;i<code.size();i++) if (ref(code.get(i),SENSOR+"->getType()I")) {
                need(code.get(i).getOpcode()==INVOKE_VIRTUAL,"CCT dispatch shape");
                b.replaceInstruction(i,IshtarHooks.call(INVOKE_STATIC,BRIDGE,"colorType",List.of(SENSOR),"I",0));hits++;
            }
        } else if (owner.equals(COLOR) && name.equals("<init>")) {
            for (int i=code.size()-1;i>=0;i--) if (code.get(i).getOpcode()==IPUT_BOOLEAN &&
                    (ref(code.get(i),COLOR+"->mIsSupportTrueToneDualSensor:Z") || ref(code.get(i),COLOR+"->mIsSupportLut:Z"))) {
                need(code.get(i).getOpcode()==IPUT_BOOLEAN && ((TwoRegisterInstruction)code.get(i)).getRegisterA()==1,"CCT capability shape");
                // The bridge fuses both Xiaomi sensors. OPPO LUT coordinates are unavailable.
                b.addInstruction(i,new BuilderInstruction11n(CONST_4,1,0));hits++;
            }
            need(hits==2,"CCT capability count"); hits=1;
        } else if (owner.equals(CONFIG) && name.equals("init")) {
            // The donor assembles its fallback path with String.concat. Patch
            // the verified field assignment instead of searching for a literal
            // full path which is absent from the original DEX.
            for (int i=code.size()-1;i>=0;i--)
                if (code.get(i).getOpcode()==IPUT_OBJECT && ref(code.get(i),
                        CONFIG+"->mDefaultDisplayBrightnessConfigFileName:Ljava/lang/String;")) {
                    int r=((TwoRegisterInstruction)code.get(i)).getRegisterA();
                    b.addInstruction(i,new BuilderInstruction31c(CONST_STRING_JUMBO,r,
                            new ImmutableStringReference("/my_product/vendor/etc/display_brightness_config_ishtar.xml")));
                    hits++;
                }
        }
        need(hits==1,"Expected one scoped edit "+m+" got "+hits);
        return method(m,b);
    }
    public static void main(String[] args) throws Exception {
        var src=DexFileFactory.loadDexFile(new File(args[1]),null);
        Map<String,Method> old=new TreeMap<>(), edits=new TreeMap<>();
        boolean boot=args[0].equals("boot");
        for (ClassDef c:src.getClasses()) for (Method m:c.getMethods()) {
            if (m.getImplementation()==null) continue;
            String owner=m.getDefiningClass(), name=m.getName(), key=m.toString();
            boolean match=boot ? owner.equals(MAN) && (key.endsWith("->getDefaultSensor(IZ)"+SENSOR) || key.endsWith("->registerListener("+LISTENER+SENSOR+"I)Z") || key.endsWith("->unregisterListener("+LISTENER+")V"))
                : owner.equals(HANS) && name.equals("registerStationarySensor")
                    || owner.equals(DELEGATE) && name.equals("registerSensorForType")
                    || owner.equals(COLOR) && Set.of("<init>","registerSensorIfAvailable","handleSensorChange").contains(name)
                    || owner.equals(CONFIG) && name.equals("init");
            if (match) { old.put(key,m); edits.put(key,boot?boot(m):server(m)); }
        }
        need(edits.size()==(boot?3:6),"Expected scoped method set, got "+edits.keySet());
        Files.write(Path.of(args[2]),encode(src,edits));
        var out=DexFileFactory.loadDexFile(new File(args[2]),null);
        IshtarDex.compareOrder(src,out);
        // Added references can promote unrelated const-string instructions
        // across the 16-bit pool boundary. Compare canonical encodings so
        // this width change cannot hide or falsely report a semantic edit.
        byte[] expected=encode(src,Map.of(),true), reversed=encode(out,old,true);
        if (!Arrays.equals(expected,reversed)) {
            Files.write(Path.of(args[2]+".expected.dex"),expected);
            Files.write(Path.of(args[2]+".reversed.dex"),reversed);
        }
        need(Arrays.equals(expected,reversed),"Unrelated DEX mutation");
        System.out.println("Verified "+edits.size()+" scoped sensor methods and every original class/member order");
    }
}
""");
        // ===== PanelHooks.java =====
        units.put("PanelHooks.java", """
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.Opcode;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction10x;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction11x;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction21t;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction22c;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.MethodReference;
import com.android.tools.smali.dexlib2.immutable.ImmutableClassDef;
import com.android.tools.smali.dexlib2.immutable.ImmutableMethod;
import com.android.tools.smali.dexlib2.immutable.ImmutableDexFile;
import com.android.tools.smali.dexlib2.immutable.reference.ImmutableFieldReference;
import java.nio.file.Files;
import java.nio.file.Path;
import com.android.tools.smali.dexlib2.writer.io.FileDataStore;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import java.io.File;
import java.util.*;

/** Patch just the Global services classes2.dex, after its Context and manager are available. */
public final class PanelHooks {
    static final String COLOR = "Lcom/android/server/display/color/";
    static final String SERVICE = COLOR + "ColorDisplayService;";
    static final String PANEL = COLOR + "IshtarPanel;";
    static final String MANAGER = COLOR + "DisplayTransformManager;";
    static final String TARGET = "onDisplayColorModeChanged(I)V";
    static final List<String> TYPES = List.of("Landroid/content/Context;", MANAGER, "I");
    static DexFile replacing(DexFile source,Map<String,ClassDef> replacements) {
        List<ClassDef> classes=new ArrayList<>();
        for (ClassDef type:source.getClasses()) classes.add(replacements.getOrDefault(type.getType(),type));
        return new ImmutableDexFile(source.getOpcodes(),classes);
    }
    static void compareClasses(DexFile source,DexFile restored) throws Exception {
        Map<String,ClassDef> untouched=new TreeMap<>();
        for (ClassDef type:restored.getClasses()) untouched.put(type.getType(),type);
        if (untouched.size()!=source.getClasses().size())
            throw new IllegalStateException("Unrelated display class mutation");
        // Equal local pools normalize jumbo indexes without skipping a member.
        for (ClassDef type:source.getClasses()) {
            ClassDef after=untouched.remove(type.getType());
            if (after==null || !Arrays.equals(
                    SensorHooks.encode(new ImmutableDexFile(source.getOpcodes(),List.of(type)),Map.of(),true),
                    SensorHooks.encode(new ImmutableDexFile(source.getOpcodes(),List.of(after)),Map.of(),true)))
                throw new IllegalStateException("Unrelated display class/member mutation "+type.getType());
        }
        if (!untouched.isEmpty()) throw new IllegalStateException("Unexpected display classes");
    }
    static void helpers(String input,String helper,String output) throws Exception {
        DexFile source=DexFileFactory.loadDexFile(new File(input),null);
        DexFile compiled=DexFileFactory.loadDexFile(new File(helper),null);
        Set<String> wanted=Set.of(PANEL,"Lcom/android/server/IshtarScreen;");
        Map<String,ClassDef> old=new TreeMap<>(),next=new TreeMap<>();
        for (ClassDef type:source.getClasses()) if (wanted.contains(type.getType())) old.put(type.getType(),type);
        for (ClassDef type:compiled.getClasses()) if (wanted.contains(type.getType())) next.put(type.getType(),type);
        if (!old.keySet().equals(wanted) || !next.keySet().equals(wanted))
            throw new IllegalStateException("Complete display helper set");
        Files.write(Path.of(output),SensorHooks.encode(replacing(source,next),Map.of()));
        DexFile out=DexFileFactory.loadDexFile(new File(output),null);
        var order=out.getClasses().iterator();
        for (ClassDef type:source.getClasses()) {
            if (!order.hasNext() || !type.getType().equals(order.next().getType()))
                throw new IllegalStateException("Display class table ordering changed");
        }
        if (order.hasNext()) throw new IllegalStateException("Extra display class table entries");
        compareClasses(source,replacing(out,old));
        System.out.println("Verified replacement of two display helpers and retained every unrelated class/member");
    }
    static void route(String kind, String input, String output) throws Exception {
        DexFile donor=DexFileFactory.loadDexFile(new File(input),null);
        String feature=COLOR+"feature/OplusFeatureColorMode;";
        String target=kind.equals("gamut") ? SERVICE+"->"+TARGET : feature+"->updateColorMode1(I)V";
        String wcg=feature+"->applyWcgData(III)V";
        Set<String> wanted=kind.equals("gamut") ? Set.of(target) : Set.of(target,wcg);
        Map<String,Method> old=IshtarDex.find(donor,wanted);
        if (!old.keySet().equals(wanted)) throw new IllegalStateException("Missing native profile endpoints");
        Method m=old.get(target);
        MutableMethodImplementation body=new MutableMethodImplementation(m.getImplementation());
        var code=body.getInstructions();int count=0;
        if (kind.equals("gamut")) {
            for (int i=0;i<code.size();i++) {
                Instruction ins=code.get(i);
                if (!(ins instanceof ReferenceInstruction) || !((ReferenceInstruction)ins).getReference().toString()
                        .equals(MANAGER+"->setColorMode(I[F[FI)Z")) continue;
                if (ins.getOpcode()!=Opcode.INVOKE_VIRTUAL || !(ins instanceof FiveRegisterInstruction))
                    throw new IllegalStateException("Native gamut call shape");
                FiveRegisterInstruction call=(FiveRegisterInstruction)ins;
                if (call.getRegisterCount()!=5) throw new IllegalStateException("Native gamut argument count");
                body.replaceInstruction(i,IshtarHooks.call(Opcode.INVOKE_STATIC,PANEL,"setColorMode",
                    List.of(MANAGER,"I","[F","[F","I"),"Z",call.getRegisterC(),call.getRegisterD(),
                    call.getRegisterE(),call.getRegisterF(),call.getRegisterG()));count++;
            }
        } else {
            int last=code.size()-1;
            if (body.getRegisterCount()!=8 || !body.getTryBlocks().isEmpty() || last!=70
                    || code.get(last).getOpcode()!=Opcode.RETURN_VOID || code.get(last-1).getOpcode()!=Opcode.IPUT
                    || !((ReferenceInstruction)code.get(last-1)).getReference().toString().equals(feature+"->mCurrentColorMode:I")
                    || ((TwoRegisterInstruction)code.get(last-1)).getRegisterA()!=7
                    || ((TwoRegisterInstruction)code.get(last-1)).getRegisterB()!=6)
                throw new IllegalStateException("Oplus native profile endpoint shape");
            // Keep setColorModeExt: it publishes the per-user display_color_mode
            // that ColorDisplayService reads on later display changes.
            if (code.get(36).getOpcode()!=Opcode.INVOKE_INTERFACE
                    || !((ReferenceInstruction)code.get(36)).getReference().toString()
                        .equals(COLOR+"IColorDisplayServiceExt;->setColorModeExt(I)V")
                    || ((FiveRegisterInstruction)code.get(36)).getRegisterC()!=3
                    || ((FiveRegisterInstruction)code.get(36)).getRegisterD()!=2
                    || code.get(37).getOpcode()!=Opcode.IGET_BOOLEAN
                    || !((ReferenceInstruction)code.get(37)).getReference().toString()
                        .equals(COLOR+"feature/OplusFeatureColorMode$QcomColorModeConfig;->mHasSeed:Z"))
                throw new IllegalStateException("Expected per-user color mode publication before seed");
            body.addInstruction(last,new BuilderInstruction22c(Opcode.IGET_OBJECT,0,6,
                new ImmutableFieldReference(feature,"mContext","Landroid/content/Context;")));
            body.addInstruction(last+1,IshtarHooks.call(Opcode.INVOKE_STATIC,PANEL,"afterColorMode",
                List.of("Landroid/content/Context;","I"),"V",0,7));
            body=managed(body,feature,false);count=1;
        }
        if (count!=1) throw new IllegalStateException("Expected one native profile edit");
        Method changed=new ImmutableMethod(m.getDefiningClass(),m.getName(),m.getParameters(),m.getReturnType(),
            m.getAccessFlags(),m.getAnnotations(),m.getHiddenApiRestrictions(),body);
        Map<String,Method> edits=new TreeMap<>();edits.put(target,changed);
        if (!kind.equals("gamut")) {
            Method wm=old.get(wcg);
            var wb=new MutableMethodImplementation(wm.getImplementation());
            int calls=0;
            for (Instruction ins:wb.getInstructions())
                if (ins instanceof ReferenceInstruction && ((ReferenceInstruction)ins).getReference().toString()
                        .equals(feature+"->transactSurfaceFlinger(I[I)V")) calls++;
            if (calls!=1 || !wb.getTryBlocks().isEmpty() || wb.getRegisterCount()!=5)
                throw new IllegalStateException("Native WCG observer endpoint shape");
            edits.put(wcg,new ImmutableMethod(wm.getDefiningClass(),wm.getName(),wm.getParameters(),wm.getReturnType(),
                wm.getAccessFlags(),wm.getAnnotations(),wm.getHiddenApiRestrictions(),managed(wb,feature,true)));
        }
        Files.write(Path.of(output),SensorHooks.encode(donor,edits));
        DexFile out=DexFileFactory.loadDexFile(new File(output),null);
        IshtarDex.compareOrder(donor,out);
        compareClasses(donor,new com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile(
            donor.getOpcodes(),SensorHooks.encode(out,old)));
        System.out.println("Verified native color endpoint, inverse comparison and all member ordering: "+kind);
    }
    static MutableMethodImplementation managed(MutableMethodImplementation body,String feature,boolean wcg) {
        int self=body.getRegisterCount()-(wcg?4:2);
        if (self<(wcg?1:2) || self>14) throw new IllegalStateException("Xiaomi profile bridge registers");
        // v0 holds the donor config after publication. v5 is free until
        // redefined by the original WCG branch; keep fallback registers intact.
        int i=wcg?0:37, temp=wcg?0:5;
        var original=body.newLabelForIndex(i);
        if (wcg) {
            // The observer has only v0 free. Leave this and all three
            // proprietary transaction arguments intact on the fallback path.
            body.addInstruction(i++,IshtarHooks.call(Opcode.INVOKE_STATIC,PANEL,"handleWcg",
                List.of("Ljava/lang/Object;"),"Z",self));
        } else {
            body.addInstruction(i++,new BuilderInstruction22c(Opcode.IGET_OBJECT,temp,self,
                new ImmutableFieldReference(feature,"mContext","Landroid/content/Context;")));
            body.addInstruction(i++,IshtarHooks.call(Opcode.INVOKE_STATIC,PANEL,"handleColorMode",
                List.of("Landroid/content/Context;","I","Ljava/lang/Object;"),"Z",temp,self+1,self));
        }
        body.addInstruction(i++,new BuilderInstruction11x(Opcode.MOVE_RESULT,temp));
        body.addInstruction(i++,new BuilderInstruction21t(Opcode.IF_EQZ,temp,original));
        if (!wcg) body.addInstruction(i++,new BuilderInstruction22c(Opcode.IPUT,self+1,self,
            new ImmutableFieldReference(feature,"mCurrentColorMode","I")));
        body.addInstruction(i,new BuilderInstruction10x(Opcode.RETURN_VOID));
        return body;
    }

    static Method patch(Method m) {
        MutableMethodImplementation body = new MutableMethodImplementation(m.getImplementation());
        var code = body.getInstructions();
        // Pinned .300 donor. v0 is the DisplayTransformManager, v2 the Context, v5 the mode.
        int index = 0;
        while (index < code.size() && code.get(index).getLocation().getCodeAddress() < 0x21) index++;
        if (body.getRegisterCount() != 6 || index < 5 || index >= code.size() ||
                code.get(index).getLocation().getCodeAddress() != 0x21 ||
                code.get(index-4).getOpcode() != Opcode.CHECK_CAST ||
                ((OneRegisterInstruction)code.get(index-4)).getRegisterA() != 0 ||
                !((ReferenceInstruction)code.get(index-4)).getReference().toString().equals(MANAGER) ||
                !((ReferenceInstruction)code.get(index-2)).getReference().toString().equals(
                        SERVICE+"->getContext()Landroid/content/Context;") ||
                code.get(index-1).getOpcode() != Opcode.MOVE_RESULT_OBJECT ||
                ((OneRegisterInstruction)code.get(index-1)).getRegisterA() != 2)
            throw new IllegalStateException("Unexpected color service registers");
        body.addInstruction(index, IshtarHooks.call(Opcode.INVOKE_STATIC, PANEL, "configure", TYPES, "I", 2, 0, 5));
        body.addInstruction(index+1, new BuilderInstruction11x(Opcode.MOVE_RESULT, 5));
        return new ImmutableMethod(SERVICE, m.getName(), m.getParameters(), "V", m.getAccessFlags(),
                m.getAnnotations(), m.getHiddenApiRestrictions(), body);
    }

    public static void main(String[] args) throws Exception {
        if (args.length==4 && args[0].equals("helpers")) {
            helpers(args[1],args[2],args[3]);return;
        }
        if (args.length==3 && (args[0].equals("gamut") || args[0].equals("refresh"))) {
            route(args[0],args[1],args[2]);return;
        }
        DexFile donor = DexFileFactory.loadDexFile(new File(args[0]), null);
        DexFile helper = DexFileFactory.loadDexFile(new File(args[1]), null);
        ClassDef panel = IshtarHooks.single(helper, PANEL);
        if (panel == null || helper.getClasses().size() != 1 || IshtarHooks.single(donor, PANEL) != null)
            throw new IllegalStateException("Panel classes");
        DexPool pool = new DexPool(donor.getOpcodes());
        int count = 0;
        for (ClassDef cls : donor.getClasses()) {
            if (!cls.getType().equals(SERVICE)) { pool.internClass(cls); continue; }
            List<Method> methods = new ArrayList<>();
            for (Method m : cls.getMethods()) {
                if (IshtarHooks.signature(m).equals(TARGET)) { m = patch(m); count++; }
                methods.add(m);
            }
            pool.internClass(new ImmutableClassDef(SERVICE, cls.getAccessFlags(), cls.getSuperclass(),
                    cls.getInterfaces(), cls.getSourceFile(), cls.getAnnotations(), cls.getFields(), methods));
        }
        pool.internClass(panel);
        if (count != 1 || pool.hasOverflowed()) throw new IllegalStateException("Missing or oversized panel patch");
        FileDataStore store = new FileDataStore(new File(args[2]));
        try { pool.writeTo(store); } finally { store.close(); }
        DexFile rebuilt = DexFileFactory.loadDexFile(new File(args[2]), null);
        if (rebuilt.getClasses().size() != donor.getClasses().size()+1 || IshtarHooks.single(rebuilt, PANEL) == null)
            throw new IllegalStateException("Rebuilt classes");
        int hooks = 0;
        for (Method m : IshtarHooks.single(rebuilt, SERVICE).getMethods()) {
            if (!IshtarHooks.signature(m).equals(TARGET)) continue;
            List<Instruction> code = new ArrayList<>();
            m.getImplementation().getInstructions().forEach(code::add);
            for (int i=0; i<code.size(); i++) {
                Instruction x = code.get(i);
                if (x.getOpcode()!=Opcode.INVOKE_STATIC) continue;
                MethodReference ref = (MethodReference)((ReferenceInstruction)x).getReference();
                if (!ref.getDefiningClass().equals(PANEL)) continue;
                FiveRegisterInstruction call = (FiveRegisterInstruction)x;
                if (!ref.getName().equals("configure") || !ref.getParameterTypes().equals(TYPES) ||
                        !ref.getReturnType().equals("I") || call.getRegisterC()!=2 || call.getRegisterD()!=0 ||
                        call.getRegisterE()!=5 || code.get(i+1).getOpcode()!=Opcode.MOVE_RESULT ||
                        ((OneRegisterInstruction)code.get(i+1)).getRegisterA()!=5)
                    throw new IllegalStateException("Invalid panel call");
                hooks++;
            }
        }
        if (hooks != 1) throw new IllegalStateException("Panel hook count");
        System.out.println("Verified ishtar color service mapping");
    }
}
""");
        // ===== TouchHooks.java =====
        units.put("TouchHooks.java", """
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import java.io.File;
import java.nio.file.*;
import java.util.*;
import static com.android.tools.smali.dexlib2.Opcode.*;

public final class TouchHooks {
    static final String OWNER="Lcom/android/server/wm/ColorTouchNodeManagerService;";
    static final String FIX="Lcom/android/server/IshtarTouch;";
    static final String STRING="Ljava/lang/String;";
    static void need(boolean value,String why){if(!value)throw new IllegalStateException(why);}
    static void helpers(String input,String helper,String output)throws Exception {
        DexFile source=DexFileFactory.loadDexFile(new File(input),null),compiled=DexFileFactory.loadDexFile(new File(helper),null);
        List<ClassDef> classes=new ArrayList<>(source.getClasses());Set<String> added=new TreeSet<>();
        for(ClassDef c:compiled.getClasses()){
            need(c.getType().equals(FIX)||c.getType().startsWith(FIX.substring(0,FIX.length()-1)+"$")
                ||c.getType().equals("Lcom/android/server/IshtarReverse;")||c.getType().startsWith("Lcom/android/server/IshtarReverse$"),"Only touch and reverse helpers merged");
            need(IshtarHooks.single(source,c.getType())==null && added.add(c.getType()),"Fresh touch helper");classes.add(c);
        }
        need(added.contains(FIX)&&added.contains("Lcom/android/server/IshtarReverse;")&&added.size()>=6,"Complete native hardware helper set");
        Files.write(Path.of(output),SensorHooks.encode(new ImmutableDexFile(source.getOpcodes(),classes),Map.of()));
        DexFile after=DexFileFactory.loadDexFile(new File(output),null);List<ClassDef> restored=new ArrayList<>();
        for(ClassDef c:after.getClasses())if(!added.contains(c.getType()))restored.add(c);
        PanelHooks.compareClasses(source,new ImmutableDexFile(after.getOpcodes(),restored));
        System.out.println("Verified touch helper merge and every original member");
    }
    public static void main(String[] args)throws Exception {
        if(args[0].equals("helpers")){helpers(args[1],args[2],args[3]);return;}
        DexFile source=DexFileFactory.loadDexFile(new File(args[1]),null);
        String write=OWNER+"->lambda$writeNodeFileByDevice$1("+STRING+"I"+STRING+"I)V";
        String support=OWNER+"->isTouchNodeSupport(II)Z";
        String read=OWNER+"->readNodeFile(I)"+STRING;
        String byDevice=OWNER+"->readNodeFileByDevice(II)"+STRING;
        String gameOwner="Lcom/android/server/app/GameManagerServiceExtImpl;";
        String game=gameOwner+"->compatSetGameMode(Z"+STRING+")V";
        Set<String> targets=args[0].equals("game")?Set.of(game):Set.of(write,support,read,byDevice);
        Map<String,Method> old=IshtarDex.find(source,targets),edits=new TreeMap<>();
        need(old.keySet().equals(targets),"Complete native touch endpoints");
        for(var e:old.entrySet()){
            Method m=e.getValue();var body=new MutableMethodImplementation(m.getImplementation());
            int count=body.getRegisterCount(),i=0;var fallback=body.newLabelForIndex(0);
            if(e.getKey().equals(game)){
                need(count==9,"Game lifecycle registers");
                var first=body.getInstructions().get(0);
                String context=gameOwner+"->mContext:Landroid/content/Context;";
                need(first.getOpcode()==IGET_OBJECT&&first instanceof ReferenceInstruction
                    &&((ReferenceInstruction)first).getReference().toString().equals(context)
                    &&((TwoRegisterInstruction)first).getRegisterA()==0
                    &&((TwoRegisterInstruction)first).getRegisterB()==6,"Existing game context guard");
                body.addInstruction(i++,new BuilderInstruction22c(IGET_OBJECT,0,6,
                    new ImmutableFieldReference(gameOwner,"mContext","Landroid/content/Context;")));
                body.addInstruction(i++,new BuilderInstruction21t(IF_EQZ,0,fallback));
                body.addInstruction(i,IshtarHooks.call(INVOKE_STATIC,FIX,"game",List.of("Z"),"V",7));
            }else if(e.getKey().equals(write)){
                need(count==11,"Queued touch writer registers");
                body.addInstruction(i++,IshtarHooks.call(INVOKE_STATIC,FIX,"write",List.of("I","I",STRING),"I",10,8,7));
                body.addInstruction(i++,new BuilderInstruction11x(MOVE_RESULT,0));
                body.addInstruction(i++,new BuilderInstruction21t(IF_LTZ,0,fallback));
                body.addInstruction(i,new BuilderInstruction10x(RETURN_VOID));
            }else if(e.getKey().equals(support)){
                need(count==8,"Touch support registers");
                body.addInstruction(i++,IshtarHooks.call(INVOKE_STATIC,FIX,"support",List.of("I","I"),"I",6,7));
                body.addInstruction(i++,new BuilderInstruction11x(MOVE_RESULT,0));
                body.addInstruction(i++,new BuilderInstruction21t(IF_LTZ,0,fallback));
                body.addInstruction(i,new BuilderInstruction11x(RETURN,0));
            }else{
                boolean main=e.getKey().equals(read);need(count==(main?7:9),"Touch read registers");
                if(main)body.addInstruction(i++,new BuilderInstruction22c(IGET,0,5,new ImmutableFieldReference(OWNER,"mDefaultDId","I")));
                body.addInstruction(i++,IshtarHooks.call(INVOKE_STATIC,FIX,"read",List.of("I","I"),STRING,main?0:7,main?6:8));
                body.addInstruction(i++,new BuilderInstruction11x(MOVE_RESULT_OBJECT,0));
                body.addInstruction(i++,new BuilderInstruction21t(IF_EQZ,0,fallback));
                body.addInstruction(i,new BuilderInstruction11x(RETURN_OBJECT,0));
            }
            edits.put(e.getKey(),new ImmutableMethod(m.getDefiningClass(),m.getName(),m.getParameters(),m.getReturnType(),
                m.getAccessFlags(),m.getAnnotations(),m.getHiddenApiRestrictions(),body));
        }
        Files.write(Path.of(args[2]),SensorHooks.encode(source,edits));
        DexFile after=DexFileFactory.loadDexFile(new File(args[2]),null);IshtarDex.compareOrder(source,after);
        PanelHooks.compareClasses(source,new com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile(
            source.getOpcodes(),SensorHooks.encode(after,old)));
        System.out.println("Verified native touch routing ("+args[0]+"); original Binder permissions, queue, proximity and classified game lifecycle retained");
    }
}
""");
        // ===== ReverseHooks.java =====
        units.put("ReverseHooks.java", """
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.immutable.*;
import java.io.File;
import java.nio.file.*;
import java.util.*;
import static com.android.tools.smali.dexlib2.Opcode.*;

public final class ReverseHooks {
    public static void main(String[] args)throws Exception{
        String owner="Lcom/android/server/OplusBatteryServiceFeature;",helper="Lcom/android/server/IshtarReverse;";
        String string="Ljava/lang/String;";
        String get=owner+"->getWirelessTXEnable()"+string,set=owner+"->setWirelessTXEnable("+string+")V";
        String limit=owner+"->setChgConfig(I"+string+"I)I";
        String config=owner+"->getChgConfig(I"+string+"I)"+string;
        DexFile before=DexFileFactory.loadDexFile(new File(args[0]),null);
        var old=IshtarDex.find(before,Set.of(get,set,limit,config));Map<String,Method> edits=new TreeMap<>();
        if(old.size()!=4)throw new IllegalStateException("Native charge endpoints");
        for(var entry:old.entrySet()){
            Method m=entry.getValue();var body=new MutableMethodImplementation(m.getImplementation());
            boolean protection=entry.getKey().equals(limit),spec=entry.getKey().equals(config);
            var code=body.getInstructions();var first=code.get(spec?1:0);
            if(spec&&(!(code.get(0) instanceof ReferenceInstruction)
                    ||!((ReferenceInstruction)code.get(0)).getReference().toString().equals("-1")
                    ||!(code.get(0) instanceof OneRegisterInstruction)
                    ||((OneRegisterInstruction)code.get(0)).getRegisterA()!=0))
                throw new IllegalStateException("Pinned charging specification fallback");
            if(body.getRegisterCount()!=(protection||spec?9:6)||!(first instanceof ReferenceInstruction)
                ||first.getOpcode()!=INVOKE_DIRECT
                ||!((ReferenceInstruction)first).getReference().toString().equals(owner+"->ensureConnect()Z"))
                throw new IllegalStateException("Pinned native charge entry shape");
            var fallback=body.newLabelForIndex(0);boolean read=entry.getKey().equals(get);
            if(spec){
                body.addInstruction(0,IshtarHooks.call(INVOKE_STATIC,"Landroid/os/IshtarCharger;","getConfig",List.of("I",string,"I"),string,6,7,8));
                body.addInstruction(1,new BuilderInstruction11x(MOVE_RESULT_OBJECT,0));
                body.addInstruction(2,new BuilderInstruction21t(IF_EQZ,0,fallback));
                body.addInstruction(3,new BuilderInstruction11x(RETURN_OBJECT,0));
            }else if(protection){
                body.addInstruction(0,IshtarHooks.call(INVOKE_STATIC,helper,"setConfig",List.of("I",string,"I"),"I",6,7,8));
                body.addInstruction(1,new BuilderInstruction11x(MOVE_RESULT,0));
                body.addInstruction(2,new BuilderInstruction31i(CONST,1,Integer.MIN_VALUE));
                body.addInstruction(3,new BuilderInstruction22t(IF_EQ,0,1,fallback));
                body.addInstruction(4,new BuilderInstruction11x(RETURN,0));
            }else{
                body.addInstruction(0,IshtarHooks.call(INVOKE_STATIC,helper,read?"get":"set",
                    read?List.of():List.of(string),read?string:"Z",read?new int[]{}:new int[]{5}));
                body.addInstruction(1,new BuilderInstruction11x(read?MOVE_RESULT_OBJECT:MOVE_RESULT,0));
                body.addInstruction(2,new BuilderInstruction21t(IF_EQZ,0,fallback));
                body.addInstruction(3,read?new BuilderInstruction11x(RETURN_OBJECT,0):new BuilderInstruction10x(RETURN_VOID));
            }
            edits.put(entry.getKey(),new ImmutableMethod(m.getDefiningClass(),m.getName(),m.getParameters(),m.getReturnType(),
                m.getAccessFlags(),m.getAnnotations(),m.getHiddenApiRestrictions(),body));
        }
        Files.write(Path.of(args[1]),SensorHooks.encode(before,edits));
        DexFile after=DexFileFactory.loadDexFile(new File(args[1]),null);IshtarDex.compareOrder(before,after);
        PanelHooks.compareClasses(before,new com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile(
            before.getOpcodes(),SensorHooks.encode(after,old)));
        System.out.println("Verified reverse-charge, protection and read-only specifications; original battery policy and Binder permissions retained");
    }
}
""");
        // ===== HapticHooks.java =====
        units.put("HapticHooks.java", """
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import java.io.File;
import java.nio.file.*;
import java.util.*;
import static com.android.tools.smali.dexlib2.Opcode.*;

/** Three scoped native-service edits with complete inverse comparison. */
public final class HapticHooks {
    static final String ROOT="Lcom/android/server/vibrator/";
    static final String SETTINGS=ROOT+"VibrationSettings;";
    static final String SCALER=ROOT+"VibrationScaler;";
    static final String FIX="Landroid/app/IshtarHaptics;";
    static final String CONTEXT="Landroid/content/Context;";
    static final String STRING="Ljava/lang/String;";
    static final String EFFECT="Landroid/os/VibrationEffect;";
    static boolean ref(Instruction ins,String target) {
        return ins instanceof ReferenceInstruction && ((ReferenceInstruction)ins).getReference().toString().equals(target);
    }
    static void need(boolean value,String why) { if (!value) throw new IllegalStateException(why); }
    public static void main(String[] args)throws Exception {
        boolean service="services".equals(args[0]);
        String load=SETTINGS+"->loadSystemSetting("+STRING+"II)I";
        String init=SETTINGS+"-><init>("+CONTEXT+"Landroid/os/Handler;Landroid/os/vibrator/VibrationConfig;Landroid/util/SparseArray;)V";
        String scale=SCALER+"->getScaleFactor(IZ)F";
        String provider=ROOT+"OplusHapticFeedbackVibrationProvider;->getOverrideVibrationForHapticFeedback(I)"+EFFECT;
        Set<String> targets=service?Set.of(load,init,scale):Set.of(provider);
        DexFile before=DexFileFactory.loadDexFile(new File(args[1]),null);
        Map<String,Method> original=IshtarDex.find(before,targets),edits=new TreeMap<>();
        need(original.keySet().equals(targets),"Complete native vibration targets");
        for (var entry:original.entrySet()) {
            Method method=entry.getValue();var body=new MutableMethodImplementation(method.getImplementation());
            var code=body.getInstructions();String key=entry.getKey();
            if (key.equals(load)) {
                need(body.getRegisterCount()==5 && code.size()==6 && body.getTryBlocks().isEmpty()
                    && ref(code.get(0),SETTINGS+"->mContext:"+CONTEXT)
                    && ref(code.get(3),"Landroid/provider/Settings$System;->getIntForUser(Landroid/content/ContentResolver;"+STRING+"II)I")
                    && code.get(5).getOpcode()==RETURN,"Native intensity reader shape");
                body.addInstruction(5,new BuilderInstruction22c(IGET_OBJECT,1,1,new ImmutableFieldReference(SETTINGS,"mContext",CONTEXT)));
                body.addInstruction(6,IshtarHooks.call(INVOKE_STATIC,FIX,"intensity",List.of(CONTEXT,STRING,"I","I"),"I",1,2,0,4));
                body.addInstruction(7,new BuilderInstruction11x(MOVE_RESULT,0));
            } else if (key.equals(init)) {
                need(body.getRegisterCount()==7 && code.size()==42 && body.getTryBlocks().isEmpty()
                    && ref(code.get(40),SETTINGS+"->update()V") && code.get(41).getOpcode()==RETURN_VOID,"Native vibration constructor shape");
                body.addInstruction(41,IshtarHooks.call(INVOKE_STATIC,FIX,"observeServer",List.of("Ljava/lang/Object;"),"V",2));
                body.addInstruction(42,IshtarHooks.call(INVOKE_STATIC,"Landroid/app/IshtarTethering;","attach",List.of(CONTEXT),"V",3));
            } else if (key.equals(scale)) {
                need(body.getRegisterCount()==6 && code.size()==30 && body.getTryBlocks().isEmpty()
                    && ref(code.get(1),SETTINGS+"->getCurrentIntensity(I)I"),"Native amplitude scaling shape");
                int count=0;
                for (int i=code.size()-1;i>=0;i--) if(code.get(i).getOpcode()==RETURN) {
                    int result=((OneRegisterInstruction)code.get(i)).getRegisterA();
                    body.addInstruction(i,IshtarHooks.call(INVOKE_STATIC,FIX,"scale",List.of("F","I","Z","I"),"F",result,4,5,0));
                    body.addInstruction(i+1,new BuilderInstruction11x(MOVE_RESULT,result));count++;
                }
                need(count==3,"All three amplitude return paths");
            } else {
                need(body.getRegisterCount()==9 && body.getTryBlocks().isEmpty()
                    && code.get(0).getOpcode()==CONST_4 && code.get(7).getOpcode()==SPARSE_SWITCH,"OEM feedback provider shape");
                var fallback=body.newLabelForIndex(0);
                body.addInstruction(0,IshtarHooks.call(INVOKE_STATIC,FIX,"feedback",List.of("I"),EFFECT,8));
                body.addInstruction(1,new BuilderInstruction11x(MOVE_RESULT_OBJECT,0));
                body.addInstruction(2,new BuilderInstruction21t(IF_EQZ,0,fallback));
                body.addInstruction(3,new BuilderInstruction11x(RETURN_OBJECT,0));
            }
            edits.put(key,new ImmutableMethod(method.getDefiningClass(),method.getName(),method.getParameters(),
                method.getReturnType(),method.getAccessFlags(),method.getAnnotations(),method.getHiddenApiRestrictions(),body));
        }
        Files.write(Path.of(args[2]),SensorHooks.encode(before,edits));
        DexFile after=DexFileFactory.loadDexFile(new File(args[2]),null);
        IshtarDex.compareOrder(before,after);
        PanelHooks.compareClasses(before,new com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile(
            before.getOpcodes(),SensorHooks.encode(after,original)));
        System.out.println("Verified "+targets.size()+" vibration methods, every native policy and inverse comparison");
    }
}
""");
        // ===== SensorCallAudit.java =====
        units.put("SensorCallAudit.java", """
import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;
import com.android.tools.smali.dexlib2.iface.value.IntEncodedValue;
import java.io.*;
import java.util.*;
import java.util.zip.*;

/** Read-only inventory of sensor requests and selected DEX methods. */
public final class SensorCallAudit {
    static String text(Instruction i) {
        StringBuilder s=new StringBuilder(i.getOpcode().name());
        if (i instanceof FiveRegisterInstruction) {
            FiveRegisterInstruction r=(FiveRegisterInstruction)i;
            int[] a={r.getRegisterC(),r.getRegisterD(),r.getRegisterE(),r.getRegisterF(),r.getRegisterG()};
            for(int n=0;n<r.getRegisterCount();n++)s.append(" v").append(a[n]);
        } else if(i instanceof RegisterRangeInstruction) {
            RegisterRangeInstruction r=(RegisterRangeInstruction)i;
            s.append(" v").append(r.getStartRegister()).append(" count=").append(r.getRegisterCount());
        } else {
            if(i instanceof OneRegisterInstruction)s.append(" v").append(((OneRegisterInstruction)i).getRegisterA());
            if(i instanceof TwoRegisterInstruction)s.append(" v").append(((TwoRegisterInstruction)i).getRegisterB());
            if(i instanceof ThreeRegisterInstruction)s.append(" v").append(((ThreeRegisterInstruction)i).getRegisterC());
        }
        if(i instanceof NarrowLiteralInstruction)s.append(" #").append(((NarrowLiteralInstruction)i).getNarrowLiteral());
        if(i instanceof ReferenceInstruction)s.append(" ").append(((ReferenceInstruction)i).getReference());
        if(i instanceof OffsetInstruction)s.append(" offset=").append(((OffsetInstruction)i).getCodeOffset());
        return s.toString();
    }
    public static void main(String[] args)throws Exception {
        String filter=System.getProperty("dump","");
        for(String file:args)try(ZipFile z=new ZipFile(file)) {
            Enumeration<? extends ZipEntry> entries=z.entries();
            while(entries.hasMoreElements()) {
                ZipEntry entry=entries.nextElement();
                if(!entry.getName().matches("classes[0-9]*[.]dex"))continue;
                DexFile dex;
                try(InputStream in=new BufferedInputStream(z.getInputStream(entry))){dex=DexBackedDexFile.fromInputStream(null,in);}
                Map<String,Integer> fields=new HashMap<>();
                for(ClassDef c:dex.getClasses())for(Field f:c.getFields()) {
                    if(f.getInitialValue() instanceof IntEncodedValue) {
                        int v=((IntEncodedValue)f.getInitialValue()).getValue();fields.put(f.toString(),v);
                        if(v>=65536 && v<40000000 && (f.getName().contains("SENSOR") || (v>=33171000 && v<33172000)))
                            System.out.println("FIELD|"+file+"|"+f+"|"+v);
                    }
                }
                for(ClassDef c:dex.getClasses())for(Method m:c.getMethods()) {
                    if(m.getImplementation()==null)continue;
                    boolean dump=!filter.isEmpty() && m.toString().contains(filter);
                    if(dump)System.out.println("METHOD|"+file+"|"+entry.getName()+"|"+m+"|registers="+m.getImplementation().getRegisterCount());
                    Map<Integer,Integer> values=new HashMap<>();
                    ArrayDeque<String> recent=new ArrayDeque<>();int address=0;
                    for(Instruction ins:m.getImplementation().getInstructions()) {
                        String line=address+" "+text(ins);
                        if(dump)System.out.println(line);
                        String op=ins.getOpcode().name();
                        if(op.startsWith("CONST") && ins instanceof NarrowLiteralInstruction && ins instanceof OneRegisterInstruction)
                            values.put(((OneRegisterInstruction)ins).getRegisterA(),((NarrowLiteralInstruction)ins).getNarrowLiteral());
                        else if(op.startsWith("MOVE") && !op.startsWith("MOVE_RESULT") && ins instanceof TwoRegisterInstruction) {
                            TwoRegisterInstruction r=(TwoRegisterInstruction)ins;values.put(r.getRegisterA(),values.get(r.getRegisterB()));
                        } else if(op.startsWith("SGET") && ins instanceof ReferenceInstruction && ins instanceof OneRegisterInstruction)
                            values.put(((OneRegisterInstruction)ins).getRegisterA(),fields.get(((ReferenceInstruction)ins).getReference().toString()));
                        else if(ins.getOpcode().setsRegister() && ins instanceof OneRegisterInstruction)
                            values.remove(((OneRegisterInstruction)ins).getRegisterA());
                        if(ins instanceof ReferenceInstruction) {
                            Reference ref=((ReferenceInstruction)ins).getReference();
                            if(ref instanceof MethodReference) {
                                MethodReference target=(MethodReference)ref;
                                if(target.getDefiningClass().contains("SensorManager") && Set.of("getDefaultSensor","getSensorList","getDynamicSensorList").contains(target.getName())) {
                                    int arg=-1;
                                    if(ins instanceof FiveRegisterInstruction)arg=((FiveRegisterInstruction)ins).getRegisterD();
                                    if(ins instanceof RegisterRangeInstruction)arg=((RegisterRangeInstruction)ins).getStartRegister()+1;
                                    System.out.println("CALL|"+file+"|"+m+"|"+target+"|type="+values.get(arg)+"|"+String.join(" ~~ ",recent)+" ~~ "+line);
                                }
                            }
                        }
                        recent.add(line);if(recent.size()>9)recent.remove();address+=ins.getCodeUnits();
                    }
                }
            }
        }
    }
}
""");
        // ===== IshtarHookAudit.java =====
        units.put("IshtarHookAudit.java", """
import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;
import java.io.*;
import java.util.*;
import java.util.zip.*;

/** Read-only declaration, access, invocation and retained-original audit. */
public final class IshtarHookAudit {
    static final Map<String,ClassDef> classes = new TreeMap<>();
    static final List<ClassDef> definitions = new ArrayList<>();
    static final Map<String,Method> methods = new TreeMap<>();
    static final Map<String,Field> fields = new TreeMap<>();
    static final Set<String> roots = Set.of("IshtarAppFixes", "IshtarHaptics", "IshtarCharger", "IshtarTethering", "IshtarTouch", "IshtarReverse", "IshtarAutoUnlock", "IshtarCharge",
        "IshtarFodEngine", "IshtarMotion", "IshtarPanel", "IshtarParkedApps",
        "IshtarPhoneApps", "IshtarScreen", "IshtarSensors", "IshtarShake");
    static void need(boolean value, String why) { if (!value) throw new IllegalStateException(why); }
    static boolean helper(String type) { return type.contains("/Ishtar"); }
    static String pkg(String type) { return type.substring(0,type.lastIndexOf('/')); }
    static String signature(MethodReference m) {
        StringBuilder b = new StringBuilder(m.getName()).append('(');
        for (CharSequence p:m.getParameterTypes()) b.append(p);
        return b.append(')').append(m.getReturnType()).toString();
    }
    static void visible(String caller, String owner, int flags) {
        need((flags & 1)!=0 || caller.equals(owner) || ((flags & 2)==0 && pkg(caller).equals(pkg(owner))),
             "Inaccessible helper member: "+caller+" -> "+owner);
    }
    static void type(String type) {
        while (type.startsWith("[")) type=type.substring(1);
        if (helper(type)) need(classes.containsKey(type), "Missing helper type "+type);
    }
    interface Visitor { void visit(DexFile dex, String entry) throws Exception; }
    static void visit(String file, Visitor visitor) throws Exception {
        try (ZipFile z=new ZipFile(file)) {
            for (ZipEntry entry:Collections.list(z.entries())) {
                if (!entry.getName().matches("classes[0-9]*[.]dex")) continue;
                try (InputStream in=new BufferedInputStream(z.getInputStream(entry))) {
                    visitor.visit(DexBackedDexFile.fromInputStream(null,in),file+":"+entry.getName());
                }
            }
        }
    }
    static void ir(String apk) throws Exception {
        Set<String> found=new TreeSet<>();
        visit(apk,(dex,entry)->{
            for (ClassDef c:dex.getClasses()) for (Method m:c.getMethods()) {
                if (m.getImplementation()==null) continue;
                for (Instruction i:m.getImplementation().getInstructions()) if (i instanceof ReferenceInstruction) {
                    Reference r=((ReferenceInstruction)i).getReference();
                    if (r instanceof MethodReference) {
                        MethodReference ref=(MethodReference)r;
                        if (ref.getDefiningClass().equals("Landroid/hardware/ConsumerIrManager;")) {
                            found.add(signature(ref)); System.out.println("IR|"+m+"|"+ref);
                        }
                    }
                }
            }
        });
        need(found.containsAll(Set.of("hasIrEmitter()Z", "transmit(I[I)V")), "IR app API path missing");
        System.out.println("PASS|IR uses standard Android emitter and transmit APIs");
    }
    public static void main(String[] args) throws Exception {
        if (args.length==2 && args[0].equals("--ir")) { ir(args[1]); return; }
        for (String file:args) visit(file,(dex,entry)->{
            for (ClassDef c:dex.getClasses()) {
                definitions.add(c);
                ClassDef prior=classes.putIfAbsent(c.getType(),c);
                need(prior==null || !helper(c.getType()),"Duplicate helper class "+c.getType());
                if (prior!=null) System.out.println("SHADOWED|"+entry+"|"+c.getType());
                if (prior==null) {
                    for (Method m:c.getMethods()) need(methods.put(m.toString(),m)==null,"Duplicate method "+m);
                    for (Field f:c.getFields()) need(fields.put(f.toString(),f)==null,"Duplicate field "+f);
                }
                if (helper(c.getType())) System.out.println("CLASS|"+entry+"|"+c.getType());
            }
        });
        Set<String> actual=new TreeSet<>();
        int edges=0, originals=0;
        Map<String,Integer> calls=new HashMap<>();
        for (ClassDef c:definitions) {
            if (helper(c.getType())) {
                String name=c.getType().substring(c.getType().lastIndexOf('/')+1,c.getType().length()-1);
                if (!name.contains("$")) actual.add(name);
            }
            for (Method m:c.getMethods()) {
                type(m.getReturnType()); for(CharSequence p:m.getParameterTypes()) type(p.toString());
                if (m.getName().endsWith("$ishtar")) {
                    String base=signature(m).replace("$ishtar(","(");
                    need(methods.containsKey(c.getType()+"->"+base),"Missing wrapper for "+m);
                    need(m.getImplementation()!=null,"Missing retained implementation "+m);
                    System.out.println("ORIGINAL|"+m); originals++;
                }
                if (m.getImplementation()==null) continue;
                for (Instruction i:m.getImplementation().getInstructions()) {
                    if (!(i instanceof ReferenceInstruction)) continue;
                    Reference r=((ReferenceInstruction)i).getReference();
                    if (r instanceof TypeReference) type(((TypeReference)r).getType());
                    if (r instanceof MethodReference) {
                        MethodReference ref=(MethodReference)r;
                        if (!helper(ref.getDefiningClass()) && !ref.getName().endsWith("$ishtar")) continue;
                        Method target=methods.get(ref.toString());
                        need(target!=null,"Unresolved helper/original "+m+" -> "+ref);
                        visible(c.getType(),ref.getDefiningClass(),classes.get(ref.getDefiningClass()).getAccessFlags());
                        visible(c.getType(),ref.getDefiningClass(),target.getAccessFlags());
                        boolean statik=i.getOpcode().name().startsWith("INVOKE_STATIC");
                        need(statik==((target.getAccessFlags() & 8)!=0),"Static invocation mismatch "+ref);
                        int words=statik ? 0 : 1;
                        for (CharSequence p:ref.getParameterTypes()) words+=(p.toString().equals("J")||p.toString().equals("D"))?2:1;
                        int count=i instanceof FiveRegisterInstruction ? ((FiveRegisterInstruction)i).getRegisterCount()
                            : i instanceof RegisterRangeInstruction ? ((RegisterRangeInstruction)i).getRegisterCount() : -1;
                        need(count==words,"Invocation word count "+m+" -> "+ref);
                        calls.merge(ref.toString(),1,Integer::sum);
                        System.out.println("CALL|"+m+"|"+ref); edges++;
                    } else if (r instanceof FieldReference) {
                        FieldReference ref=(FieldReference)r;
                        if (!helper(ref.getDefiningClass())) continue;
                        Field target=fields.get(ref.toString());
                        need(target!=null,"Unresolved helper field "+ref);
                        visible(c.getType(),ref.getDefiningClass(),classes.get(ref.getDefiningClass()).getAccessFlags());
                        visible(c.getType(),ref.getDefiningClass(),target.getAccessFlags());
                        boolean statik=i.getOpcode().name().startsWith("SGET") || i.getOpcode().name().startsWith("SPUT");
                        need(statik==((target.getAccessFlags() & 8)!=0),"Static field mismatch "+ref);
                        System.out.println("FIELD|"+m+"|"+ref); edges++;
                    }
                }
            }
        }
        need(actual.equals(roots),"Runtime helper set differs: "+actual);
        need(originals==10,"Expected all ten retained fingerprint originals");
        for (Method m:methods.values()) if (m.getName().endsWith("$ishtar"))
            need(calls.getOrDefault(m.toString(),0)==1,"Retained original must have one wrapper caller: "+m);
        need(edges>80,"Incomplete hook graph");
        System.out.println("PASS|"+classes.size()+" classes|"+actual.size()+" helpers|"+edges+" references|"+originals+" originals");
    }
}
""");
        return units;
    }

    public static void main(String[] args) throws Exception {
        Map<String, String> units = sources();
        if (args.length == 1 && args[0].equals("--dump")) {
            for (var unit : units.entrySet()) {
                System.out.println(unit.getKey() + "\t" + Base64.getEncoder().encodeToString(
                        unit.getValue().getBytes(StandardCharsets.UTF_8)));
            }
        } else if (args.length == 2 && args[0].equals("--export")) {
            Path destination = Path.of(args[1]);
            Files.createDirectory(destination);
            for (var unit : units.entrySet()) {
                Files.writeString(destination.resolve(unit.getKey()), unit.getValue(), StandardCharsets.UTF_8);
            }
            System.out.println("Exported " + units.size() + " compilation units to " + destination);
        } else {
            throw new IllegalArgumentException("Use --dump or --export NEW_DIRECTORY");
        }
    }
}
