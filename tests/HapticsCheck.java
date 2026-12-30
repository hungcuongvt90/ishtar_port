package android.app;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.ContentResolver;
import android.content.pm.ApplicationInfo;
import android.os.*;
import android.provider.Settings;
import android.util.SparseArray;
import dalvik.system.PathClassLoader;
import java.lang.reflect.*;
import java.util.*;

/** Real Settings controllers and vibrator service code in a disposable VM. */
public final class HapticsCheck {
    static void check(boolean value,String message) { if(!value)throw new AssertionError(message); }
    static void close(float actual,float expected) { check(Math.abs(actual-expected)<1e-5f,actual+" != "+expected); }
    static Object call(Object value,String name,Class<?>[] types,Object... args)throws Exception {
        Method method=value.getClass().getDeclaredMethod(name,types);method.setAccessible(true);return method.invoke(value,args);
    }
    static void ui(Context context)throws Exception {
        ApplicationInfo app=context.getPackageManager().getApplicationInfo("com.android.settings",0);
        ClassLoader loader=new PathClassLoader(app.sourceDir,HapticsCheck.class.getClassLoader());
        Class<?> feature=loader.loadClass("com.oplus.settings.utils.FeatureUtils");
        check(Boolean.FALSE.equals(feature.getMethod("isSupportLinearVibration").invoke(null)),"original Settings motor gate");
        Context settings=context.createPackageContext("com.android.settings",0);
        Class<?> controller=loader.loadClass("com.oplus.settings.feature.sound.controller.StepLessVibrationPreferenceController");
        Object row=controller.getConstructor(Context.class).newInstance(settings);
        check(Integer.valueOf(3).equals(controller.getMethod("getAvailabilityStatus").invoke(row)),"reproduce hidden intensity row");
        check(IshtarHaptics.enableUi(loader),"native-capable Settings UI enabled");
        check(Boolean.FALSE.equals(feature.getMethod("isSupportLinearVibration").invoke(null)),"unrelated Settings motor features retain the real capability");
        check(Integer.valueOf(0).equals(controller.getMethod("getAvailabilityStatus").invoke(row)),"actual intensity controller available");
        Class<?> touch=loader.loadClass("com.oplus.settings.feature.sound.stepless.OplusTouchVibrationController");
        check(Boolean.TRUE.equals(touch.getMethod("isPreferenceAvailable",Context.class).invoke(null,settings)),"actual ColorOS touch slider available");
        Class<?> manager=Class.forName("com.oplus.content.OplusFeatureConfigManager");
        Object nativeFeatures=manager.getMethod("getInstance").invoke(null);
        check(Boolean.FALSE.equals(manager.getMethod("hasFeature",String.class).invoke(nativeFeatures,"oplus.software.vibrator_lmvibrator")),"global LM path remains disabled");
        System.out.println("PASS actual Settings intensity and touch controllers: hidden before, available after, global ringtone feature unchanged");
    }
    static void service(Context context)throws Exception {
        String[] originals=new String[3];String[] nativeKeys={"haptic_feedback_intensity","ring_vibration_intensity","notification_vibration_intensity"};
        Class<?> config=Class.forName("android.os.vibrator.VibrationConfig");
        Object cfg=config.getConstructor(android.content.res.Resources.class).newInstance(context.getResources());
        ClassLoader services=ClassLoader.getSystemClassLoader();
        Class<?> type=Class.forName("com.android.server.vibrator.VibrationSettings",true,services);
        Constructor<?> make=type.getDeclaredConstructor(Context.class,Handler.class,config,SparseArray.class);make.setAccessible(true);
        Object server=make.newInstance(context,new Handler(Looper.getMainLooper()),cfg,new SparseArray<>());
        Class<?> scalerType=Class.forName("com.android.server.vibrator.VibrationScaler",true,services);
        Constructor<?> makeScale=scalerType.getDeclaredConstructor(config,type);makeScale.setAccessible(true);
        Object scaler=makeScale.newInstance(cfg,server);
        int[] usages={18,33,49};
        for(int i=0;i<3;i++) originals[i]=Settings.System.getString(context.getContentResolver(),IshtarHaptics.KEYS[i]);
        try {
            for(int i=0;i<3;i++) {
                float previous=0;
                for(int value=IshtarHaptics.minimum(i);value<=2400;value+=100) {
                    check(Settings.System.putInt(context.getContentResolver(),IshtarHaptics.KEYS[i],value),"temporary intensity write");
                    int intensity=IshtarHaptics.intensity(context,nativeKeys[i],2,0);
                    check(intensity>=1&&intensity<=3,"native effect strength bounds");
                    close(IshtarHaptics.scale(9f,usages[i],false,intensity),IshtarHaptics.factor(i,value));
                    call(server,"updateSettings",new Class<?>[]{int.class},0);
                    float actual=(Float)call(scaler,"getScaleFactor",new Class<?>[]{int.class,boolean.class},usages[i],false);
                    close(actual,IshtarHaptics.factor(i,value));check(actual>previous,"every slider step changes native amplitude");previous=actual;
                    check(IshtarHaptics.intensity(context,nativeKeys[i],0,0)==0,"explicit native OFF preserved");
                }
            }
            close(IshtarHaptics.scale(.77f,17,false,2),.77f);
            close(IshtarHaptics.scale(.66f,18,true,2),.66f);
            close(IshtarHaptics.scale(.55f,18,false,0),.55f);
            check(IshtarHaptics.intensity(context,"alarm_vibration_intensity",2,0)==2,"alarm intensity unchanged");
            Settings.System.putString(context.getContentResolver(),IshtarHaptics.TOUCH,"invalid");
            check(IshtarHaptics.intensity(context,nativeKeys[0],2,0)==2,"malformed OEM value uses native default");
            close(IshtarHaptics.scale(.33f,18,false,2),.33f);
            Object provider=Class.forName("com.android.server.vibrator.OplusHapticFeedbackVibrationProvider",true,services).getConstructor().newInstance();
            for(int constant=300;constant<=309;constant++) {
                Object effect=call(provider,"getOverrideVibrationForHapticFeedback",new Class<?>[]{int.class},constant);
                check(effect instanceof VibrationEffect,"OEM effect "+constant+" has a native fallback");
                check(effect.toString().contains("Step{")||effect.toString().contains("StepSegment"),"native amplitude segment "+constant);
                check(!effect.toString().contains("Oplus"),"no Oplus HAL protocol");
            }
            check(IshtarHaptics.feedback(299)==null&&IshtarHaptics.feedback(310)==null&&IshtarHaptics.feedback(1)==null,"only verified OEM constant range overridden");
            System.out.println("PASS all 13 touch and 18 ringtone/notification slider steps change actual native scaler output; OFF, alarm, external devices and malformed settings retained");
            System.out.println("PASS OEM feedback 300..309 becomes native amplitude segments through the real service provider");
        } finally {
            for(int i=0;i<3;i++) check(Settings.System.putString(context.getContentResolver(),IshtarHaptics.KEYS[i],originals[i]),"original slider value restored");
        }
    }
    public static void main(String[] args)throws Exception {
        Looper.prepareMainLooper();
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> at=Class.forName("android.app.ActivityThread");Object thread=at.getMethod("systemMain").invoke(null);
        Context system=(Context)at.getMethod("getSystemContext").invoke(thread);
        Context context=system.createPackageContext("com.android.shell",0);
        // Attribute provider access to the shell package that owns UID 2000.
        // This VM receives no Settings/system UID or additional permission.
        Class<?> data=Class.forName("android.app.ActivityThread$AppBindData");
        Constructor<?> bind=data.getDeclaredConstructor();bind.setAccessible(true);Object bound=bind.newInstance();
        Field info=data.getDeclaredField("appInfo");info.setAccessible(true);info.set(bound,context.getApplicationInfo());
        Field process=data.getDeclaredField("processName");process.setAccessible(true);process.set(bound,"com.android.shell");
        Field binding=at.getDeclaredField("mBoundApplication");binding.setAccessible(true);binding.set(thread,bound);
        Field op=context.getClass().getDeclaredField("mOpPackageName");op.setAccessible(true);op.set(context,"com.android.shell");
        Field attribution=context.getClass().getDeclaredField("mAttributionSource");attribution.setAccessible(true);
        attribution.set(context,new android.content.AttributionSource.Builder(android.os.Process.myUid()).setPackageName("com.android.shell").build());
        Application app=new Application();Method attach=Application.class.getDeclaredMethod("attach",Context.class);attach.setAccessible(true);attach.invoke(app,context);
        Field initial=at.getDeclaredField("mInitialApplication");initial.setAccessible(true);initial.set(thread,app);
        System.out.println("Haptic probe context "+context.getPackageName()+", op="+Context.class.getMethod("getOpPackageName").invoke(context)
            +", attribution="+context.getAttributionSource());
        // app_process is an external shell client, not an AMS-registered app.
        // Acquire Settings through the same permission-checked external API
        // used by Android's shell commands, retaining the actual shell UID.
        Class<?> am=Class.forName("android.app.IActivityManager");
        Object activity=Class.forName("android.app.ActivityManager").getMethod("getService").invoke(null);
        IBinder token=new Binder();
        Object holder=am.getMethod("getContentProviderExternal",String.class,int.class,IBinder.class,String.class)
            .invoke(activity,"settings",0,token,"ishtar-haptic-check");
        check(holder!=null,"external Settings provider authorized for shell");
        try{
            // Keep the authorized external provider in this VM's local resolver
            // map. Settings.NameValueCache needs acquireProvider(), which a
            // ContentResolver.wrap(ContentProviderClient) wrapper does not offer.
            Method install=at.getDeclaredMethod("installProvider",Context.class,holder.getClass(),
                android.content.pm.ProviderInfo.class,boolean.class,boolean.class,boolean.class);
            install.setAccessible(true);
            Object installed=install.invoke(thread,context,holder,holder.getClass().getField("info").get(holder),false,true,true);
            check(installed!=null,"external provider attached to the shell resolver");
            service(context);ui(context);
        }
        finally{am.getMethod("removeContentProviderExternalAsUser",String.class,IBinder.class,int.class).invoke(activity,"settings",token,0);}
        System.exit(0);
    }
}
