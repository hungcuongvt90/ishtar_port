package android.app;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.os.Looper;
import java.util.*;

/** Isolated app_process checks. Uses public package metadata and synthetic rows.
 * Does not launch applications, create a car session or change app state. */
public final class ParkedAppsCheck {
    static void check(boolean ok, String message) { if (!ok) throw new AssertionError(message); }
    static ResolveInfo row(String pkg, String name) {
        ResolveInfo r=new ResolveInfo();
        r.activityInfo=new ActivityInfo();
        r.activityInfo.packageName=pkg; r.activityInfo.name=name;
        r.activityInfo.enabled=true; r.activityInfo.exported=true;
        r.activityInfo.applicationInfo=new ApplicationInfo();
        r.activityInfo.applicationInfo.packageName=pkg;
        r.activityInfo.applicationInfo.enabled=true;
        return r;
    }
    static Intent discovery() {
        return new Intent(Intent.ACTION_MAIN).addCategory(IshtarParkedApps.CAR);
    }
    static void synthetic() {
        String host=IshtarPhoneApps.HOST;
        check(IshtarParkedApps.host(host,host),"main host");
        check(IshtarParkedApps.host(host,host+":projection"),"projection host");
        check(IshtarParkedApps.host(host,host+":car"),"car host");
        check(!IshtarParkedApps.host("other",host),"other package");
        check(!IshtarParkedApps.host(host,host+":provider"),"other process");
        check(!IshtarParkedApps.host(host,host+".other"),"process prefix");
        check(!IshtarParkedApps.host(null,null),"null host");
        check(IshtarParkedApps.discovery(discovery(),0),"ordinary discovery");
        check(IshtarParkedApps.discovery(discovery(),PackageManager.GET_META_DATA),"metadata discovery");
        check(!IshtarParkedApps.discovery(discovery(),PackageManager.MATCH_DISABLED_COMPONENTS),"disabled discovery");
        check(!IshtarParkedApps.discovery(discovery(),PackageManager.MATCH_UNINSTALLED_PACKAGES),"uninstalled discovery");
        check(!IshtarParkedApps.discovery(null,0),"null intent");
        check(!IshtarParkedApps.discovery(discovery().setAction(Intent.ACTION_VIEW),0),"other action");
        check(!IshtarParkedApps.discovery(discovery().setPackage("test.app"),0),"package query");
        check(!IshtarParkedApps.discovery(discovery().setComponent(new ComponentName("test.app","test.app.Main")),0),"explicit query");
        check(!IshtarParkedApps.discovery(discovery().setData(Uri.parse("https://example.invalid")),0),"data intent");
        check(!IshtarParkedApps.discovery(discovery().setType("text/plain"),0),"typed intent");
        Intent selected=discovery();
        selected.setSelector(new Intent(Intent.ACTION_MAIN));
        check(!IshtarParkedApps.discovery(selected,0),"selector intent");
        check(!IshtarParkedApps.discovery(discovery().addCategory(Intent.CATEGORY_DEFAULT),0),"extra category");
        ResolveInfo nativeRow=row("test.native","test.native.Car");
        ResolveInfo first=row("test.plain","test.plain.First");
        ResolveInfo alias=row("test.plain","test.plain.Second");
        List<ResolveInfo> original=Collections.singletonList(nativeRow);
        List<ResolveInfo> combined=IshtarParkedApps.combine(original,Arrays.asList(
                row("test.native","test.native.Main"),first,first,alias));
        check(combined.size()==2 && combined.get(0)==nativeRow && combined.get(1)==first,"native preservation and one row per package");
        check(IshtarParkedApps.additional(new ComponentName("test.plain","test.plain.First")),"added candidate provenance");
        check(original.size()==1 && original.get(0)==nativeRow,"input preservation");
        check(IshtarParkedApps.combine(original,Collections.<ResolveInfo>emptyList())==original,"no change identity");
        ResolveInfo invalid=row("test.invalid","test.invalid.Main");
        invalid.activityInfo.enabled=false;
        check(IshtarParkedApps.publicLauncher(invalid)==null,"disabled activity");
        invalid.activityInfo.enabled=true; invalid.activityInfo.exported=false;
        check(IshtarParkedApps.publicLauncher(invalid)==null,"private activity");
        invalid.activityInfo.exported=true; invalid.activityInfo.permission="test.permission";
        check(IshtarParkedApps.publicLauncher(invalid)==null,"permission required");
        invalid.activityInfo.permission=null; invalid.activityInfo.applicationInfo.enabled=false;
        check(IshtarParkedApps.publicLauncher(invalid)==null,"disabled application");
        invalid.activityInfo.applicationInfo.enabled=true; invalid.activityInfo.applicationInfo.flags=ApplicationInfo.FLAG_SUSPENDED;
        check(IshtarParkedApps.publicLauncher(invalid)==null,"suspended application");
        invalid.activityInfo.applicationInfo.flags=ApplicationInfo.FLAG_SYSTEM;
        check(IshtarParkedApps.publicLauncher(invalid)==null,"system application");
        invalid.activityInfo.applicationInfo.flags=ApplicationInfo.FLAG_UPDATED_SYSTEM_APP;
        check(IshtarParkedApps.publicLauncher(invalid)==null,"updated system application");
        check(IshtarParkedApps.publicLauncher(null)==null,"null row");
        check(IshtarParkedApps.publicLauncher(new ResolveInfo())==null,"service row");
        check(IshtarParkedApps.publicLauncher(row(host,host+".Settings"))==null,"exclude projection host");
        System.out.println("PASS parked candidate intent scope, host scope, aliases, native rows and inaccessible activities");
    }
    static void installed(Context context) throws Exception {
        PackageManager pm=context.getPackageManager();
        List<ResolveInfo> nativeRows=IshtarParkedApps.query(pm,IshtarParkedApps.CAR,null,0);
        List<ResolveInfo> launchers=IshtarParkedApps.query(pm,Intent.CATEGORY_LAUNCHER,null,0);
        List<ResolveInfo> result=IshtarParkedApps.combine(nativeRows,IshtarParkedApps.launchers(pm,launchers));
        check(!launchers.isEmpty() && result.size()>=nativeRows.size(),"installed candidates");
        check(IshtarParkedApps.candidates(pm,discovery(),0,nativeRows)==nativeRows,"other caller unchanged");
        ComponentName youtube=null;
        for (ResolveInfo r:launchers) if ("com.google.android.youtube".equals(r.activityInfo.packageName))
            youtube=IshtarParkedApps.publicLauncher(r);
        ComponentName carAlias=new ComponentName("com.google.android.youtube","com.google.android.apps.youtube.app.watchwhile.CarLauncherActivity");
        int before=youtube==null ? -1 : pm.getComponentEnabledSetting(carAlias);
        if (youtube!=null && IshtarParkedApps.query(pm,IshtarParkedApps.CAR,youtube.getPackageName(),0).isEmpty()) {
            Intent launch=new Intent().setComponent(youtube);
            check(Intent.CATEGORY_LAUNCHER.equals(IshtarParkedApps.explicit(pm,launch)),"YouTube explicit category");
            check(Intent.ACTION_MAIN.equals(launch.getAction()) && youtube.equals(launch.getComponent()) && launch.getCategories()==null,"explicit intent contents");
            Intent data=new Intent(Intent.ACTION_VIEW,Uri.parse("https://example.invalid")).setComponent(youtube);
            check(IshtarParkedApps.CAR.equals(IshtarParkedApps.explicit(pm,data)),"keep deep links");
            check(Intent.ACTION_VIEW.equals(data.getAction()),"deep link unchanged");
        }
        Intent otherHost=new Intent().setComponent(youtube);
        check(IshtarParkedApps.CAR.equals(IshtarParkedApps.category(otherHost,IshtarParkedApps.CAR)),"category caller scope");
        check(otherHost.getAction()==null,"other caller unchanged intent");
        if (youtube!=null) check(before==pm.getComponentEnabledSetting(carAlias),"component state preserved");
        System.out.println("PASS installed launcher metadata and host scope; eligible YouTube launcher="+(youtube!=null));
        System.out.println("Parked candidates="+result.size()+" native="+nativeRows.size()+" phone launchers="+launchers.size());
    }
    public static void main(String[] args) throws Exception {
        try {
            Looper.prepareMainLooper();
            Class<?> mem=Class.forName("com.android.internal.os.ApplicationSharedMemory");
            mem.getMethod("setInstance",mem).invoke(null,mem.getMethod("create").invoke(null));
            Class<?> thread=Class.forName("android.app.ActivityThread");
            Object instance=thread.getMethod("systemMain").invoke(null);
            Context context=(Context)thread.getMethod("getSystemContext").invoke(instance);
            synthetic();
            installed(context.createPackageContext("com.android.shell",0));
        } catch (Throwable e) { e.printStackTrace(); System.exit(1); }
    }
}
