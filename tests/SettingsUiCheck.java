package android.app;

import android.content.*;
import android.os.Looper;
import android.view.ContextThemeWrapper;
import android.view.View;
import android.view.SurfaceView;
import android.view.WindowManager.LayoutParams;
import android.widget.FrameLayout;
import dalvik.system.PathClassLoader;
import java.lang.reflect.*;

/** Real Settings preference classes in an isolated VM and an unshown screen. */
public final class SettingsUiCheck {
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    public static class Mask extends View {
        int rounds;
        Mask(Context c){super(c);}
        public void animatePreviewRectToRound(){rounds++;}
    }
    static void preview(Context c) {
        FrameLayout box=new FrameLayout(c);
        Mask mask=new Mask(c);
        View progress=new View(c),failed=new View(c);
        progress.setVisibility(View.INVISIBLE);failed.setVisibility(View.GONE);
        IshtarPhoneApps.FacePreview hook=new IshtarPhoneApps.FacePreview(null,box,mask,progress,failed);
        for(int attempt=1;attempt<=2;attempt++) {
            box.removeAllViews();SurfaceView camera=new SurfaceView(c);box.addView(camera);
            int side=attempt==1?840:720;
            int exact=View.MeasureSpec.makeMeasureSpec(side,View.MeasureSpec.EXACTLY);
            mask.layout(0,0,side,side);box.measure(exact,exact);box.layout(0,0,side,side);
            hook.update(true);box.measure(exact,exact);box.layout(0,0,side,side);hook.update(true);
            check(camera.getWidth()==side && camera.getHeight()*3==side*4 && camera.getTop()+camera.getBottom()==side,
                  "centered 3:4 face preview including retry");
            check(hook.showing && mask.rounds==attempt && hook.guide.getBounds().centerX()==side/2,
                  "single circular guide before first progress");
            progress.setVisibility(View.VISIBLE);hook.update(true);check(!hook.showing,"native progress takes over");
            progress.setVisibility(View.INVISIBLE);failed.setVisibility(View.VISIBLE);hook.update(true);
            check(!hook.showing,"no guide on error");failed.setVisibility(View.GONE);
        }
        hook.update(false);check(!hook.showing && hook.current==null,"release hidden preview");
        System.out.println("PASS face preview aspect, centering, first guide, native handoff, error and retry");
    }
    static void screenshotOption() {
        LayoutParams attrs=new LayoutParams();String pkg="com.android.settings";
        for (String selected:new String[]{null,"com.android.settings.test",pkg,"*"}) {
            attrs.flags=LayoutParams.FLAG_SECURE | LayoutParams.FLAG_KEEP_SCREEN_ON;
            IshtarAppFixes.applyScreenshotOption(attrs,pkg,selected);
            boolean allowed=pkg.equals(selected) || "*".equals(selected);
            check(attrs.flags==(LayoutParams.FLAG_KEEP_SCREEN_ON | (allowed?0:LayoutParams.FLAG_SECURE)),
                  "opt-in screenshot scope and unrelated flags");
        }
        System.out.println("PASS screenshot option default, exact package, all apps and unrelated flags");
    }
    public static void main(String[] args)throws Exception {
        Looper.prepareMainLooper();
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> at=Class.forName("android.app.ActivityThread");Object thread=at.getMethod("systemMain").invoke(null);
        Context system=(Context)at.getMethod("getSystemContext").invoke(thread);
        Context settings=system.createPackageContext("com.android.settings",0);
        Context context=new ContextThemeWrapper(settings,android.R.style.Theme_Material_Light_NoActionBar);
        preview(context);
        screenshotOption();
        ClassLoader loader=new PathClassLoader(settings.getApplicationInfo().sourceDir,SettingsUiCheck.class.getClassLoader());
        Class<?> pref=loader.loadClass("androidx.preference.Preference");
        Class<?> group=loader.loadClass("androidx.preference.PreferenceScreen");
        Class<?> manager=loader.loadClass("androidx.preference.PreferenceManager");
        Object owner=manager.getConstructor(Context.class).newInstance(context);
        Object screen=manager.getMethod("createPreferenceScreen",Context.class).invoke(owner,context);
        String[] keys={"key_find_my_phone","backup_restore","google_find_hub","phone_anti_theft_find_device_key"};
        Object[] entries=new Object[keys.length];
        for(int i=0;i<keys.length;i++) {
            entries[i]=pref.getConstructor(Context.class).newInstance(context);
            pref.getMethod("setKey",String.class).invoke(entries[i],keys[i]);
            group.getMethod("addPreference",pref).invoke(screen,entries[i]);
        }
        check(IshtarPhoneApps.hideFindScreen(screen),"OEM row hidden");
        check(!IshtarPhoneApps.hideFindScreen(screen),"visibility idempotent");
        for(int i=0;i<entries.length;i++) {
            check(((Boolean)pref.getMethod("isVisible").invoke(entries[i]))==(i!=0),"only exact OEM row visibility changed");
            check(Boolean.TRUE.equals(pref.getMethod("isEnabled").invoke(entries[i])),"native enabled state retained");
            check(group.getMethod("findPreference",CharSequence.class).invoke(screen,keys[i])==entries[i],"preference object retained");
        }
        System.out.println("PASS actual Settings preference tree: OEM Find My hidden, Google and backup entries retained, enabled states and preference objects preserved");
        System.exit(0);
    }
}
