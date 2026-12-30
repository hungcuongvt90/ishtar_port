package android.app;

import android.content.*;
import android.os.Looper;
import android.view.ContextThemeWrapper;
import dalvik.system.PathClassLoader;
import java.lang.reflect.*;

/** Real Settings preference classes in an isolated VM and an unshown screen. */
public final class SettingsUiCheck {
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    public static void main(String[] args)throws Exception {
        Looper.prepareMainLooper();
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> at=Class.forName("android.app.ActivityThread");Object thread=at.getMethod("systemMain").invoke(null);
        Context system=(Context)at.getMethod("getSystemContext").invoke(thread);
        Context settings=system.createPackageContext("com.android.settings",0);
        Context context=new ContextThemeWrapper(settings,android.R.style.Theme_Material_Light_NoActionBar);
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
