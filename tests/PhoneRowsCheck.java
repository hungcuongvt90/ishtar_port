package android.app;

import android.content.*;
import android.os.Looper;
import dalvik.system.PathClassLoader;
import java.lang.reflect.*;
import java.util.*;

/** Uses a fresh class loader and a disposable adapter from the bundled/installed APK.
 * Does not launch an activity, initialize the car client or touch app data. */
public final class PhoneRowsCheck {
    static void require(boolean ok) { if (!ok) throw new AssertionError(); }
    public static void main(String[] args) throws Exception {
        try { test(args); } catch (Throwable e) { e.printStackTrace(); System.exit(1); }
    }
    @SuppressWarnings("unchecked")
    private static void test(String[] args) throws Exception {
        Looper.prepareMainLooper();
        Class<?> mem = Class.forName("com.android.internal.os.ApplicationSharedMemory");
        mem.getMethod("setInstance",mem).invoke(null,mem.getMethod("create").invoke(null));
        android.graphics.Typeface.class.getMethod("loadPreinstalledSystemFontMap").invoke(null);
        Class<?> at=Class.forName("android.app.ActivityThread");
        Object thread=at.getMethod("systemMain").invoke(null);
        Context ctx=(Context)at.getMethod("getSystemContext").invoke(thread);
        Context shell=ctx.createPackageContext("com.android.shell",0);
        android.net.wifi.WifiManager wifi=shell.getSystemService(android.net.wifi.WifiManager.class);
        System.out.println("Wi-Fi enabled="+wifi.isWifiEnabled()+" 5GHz="+wifi.is5GHzBandSupported());
        for(String service:new String[]{"WirelessSetupSharedService","WirelessSetupSharedCarService"}) {
            ComponentName id=new ComponentName(IshtarPhoneApps.HOST,"com.google.android.apps.auto.wireless.setup.service.impl."+service);
            android.content.pm.ServiceInfo info=shell.getPackageManager().getServiceInfo(id,0);
            require(info.enabled && (info.getForegroundServiceType() & android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)!=0);
        }
        System.out.println("PASS both wireless setup services enabled with connected-device foreground type");
        Map<ComponentName,String> apps=IshtarPhoneApps.entries(shell.getPackageManager());
        int installed=apps.size();
        // Add only user-installed ordinary launcher apps, one row per package.
        Set<ComponentName> advertised=new HashSet<>();
        Set<String> packages=new HashSet<>();
        List<android.content.pm.ResolveInfo> rows=IshtarParkedApps.launchers(shell.getPackageManager(),
            shell.getPackageManager().queryIntentActivities(
                new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER),0));
        for(android.content.pm.ResolveInfo row:rows) {
            ComponentName component=IshtarParkedApps.publicLauncher(row);
            require(component!=null && packages.add(component.getPackageName()));
            require((row.activityInfo.applicationInfo.flags & (android.content.pm.ApplicationInfo.FLAG_SYSTEM
                | android.content.pm.ApplicationInfo.FLAG_UPDATED_SYSTEM_APP))==0);
            advertised.add(component);
        }
        require(advertised.equals(apps.keySet()));
        require(IshtarPhoneApps.matches(IshtarPhoneApps.HOST,IshtarPhoneApps.SCREEN));
        require(!IshtarPhoneApps.matches("other",IshtarPhoneApps.SCREEN));
        require(!IshtarPhoneApps.matches(IshtarPhoneApps.HOST,"other"));
        System.out.println("Phone launcher entries: "+installed);
        java.io.File bundled=new java.io.File(args[0],"android-auto/AndroidAutoStub.apk");
        String path=bundled.isFile()?bundled.getPath():shell.getPackageManager().getApplicationInfo(IshtarPhoneApps.HOST,0).sourceDir;
        ClassLoader lib=new PathClassLoader(path,PhoneRowsCheck.class.getClassLoader());
        Class<?> screen=lib.loadClass(IshtarPhoneApps.SCREEN);
        Class<?> type=IshtarPhoneApps.adapterField(screen).getType();
        require(type==lib.loadClass("ycw"));
        Object adapter=type.getConstructors()[0].newInstance(null,null);
        List<List<Object>> lists=IshtarPhoneApps.lists(adapter);
        List<Object> all=(List<Object>)type.getField("e").get(adapter);
        List<Object> on=(List<Object>)type.getField("f").get(adapter);
        List<Object> off=(List<Object>)type.getField("g").get(adapter);
        Object sort=lib.loadClass("ycv").getConstructor().newInstance();
        Object divider=lib.loadClass("ycu").getConstructor().newInstance();
        type.getField("k").set(adapter,divider); type.getField("l").set(adapter,sort);
        IshtarPhoneApps.Model m=new IshtarPhoneApps.Model(IshtarPhoneApps.Model.find(lib.loadClass("ntv")));
        ComponentName existing=new ComponentName("test.player","test.player.CarService");
        Object saved=m.make(existing,"Existing");
        all.add(sort); on.add(saved); all.add(saved);
        Map<String,Object> state=new HashMap<>();
        Map<String,Object> order=new HashMap<>();
        if (apps.isEmpty()) {
            // A clean installation has no additional launcher apps yet.
            require(IshtarPhoneApps.merge(adapter,lists,apps,state,order)==0);
            require(all.size()==2 && on.size()==1 && on.get(0)==saved && off.isEmpty());
            apps.put(new ComponentName("test.newapp","test.newapp.Main"),"New app");
            System.out.println("PASS empty launcher preserved; exercising additions with a synthetic app");
        }
        int total=apps.size();
        ComponentName alias1=new ComponentName("test.package","test.package.A");
        ComponentName alias2=new ComponentName("test.package","test.package.B");
        apps.put(new ComponentName("test.player","test.player.Launch"),"Existing");
        apps.put(alias1,"Settings");apps.put(alias2,"Settings");
        state.put(alias1.flattenToString(),true);
        state.put(alias2.flattenToString(),false);
        order.put(alias1.flattenToString(),0);
        int added=IshtarPhoneApps.merge(adapter,lists,apps,state,order);
        require(added==total+1 && on.size()==2 && off.size()==total && all.size()==total+4);
        require(all.get(0)==sort && on.contains(saved) && all.get(3)==divider);
        require(m.component(on.get(0)).equals(alias1));
        Method viewType=type.getMethod("d",int.class);
        Set<ComponentName> ids=new HashSet<>();
        for (int i=0;i<all.size();i++) {
            Object row=all.get(i);
            if (row==sort || row==divider) continue;
            require(Integer.valueOf(1).equals(viewType.invoke(adapter,i)));
            require(ids.add(m.component(row)));
        }
        require(ids.size()==total+2 && !ids.contains(alias2)
            && ids.containsAll(IshtarPhoneApps.entries(shell.getPackageManager()).keySet()));
        require(IshtarPhoneApps.merge(adapter,lists,apps,state,order)==0);
        state.put(alias1.flattenToString(),false);
        on.clear(); off.clear(); all.clear(); all.add(sort); on.add(saved); all.add(saved);
        apps.put(new ComponentName("test.future","test.future.Main"),"Another");
        require(IshtarPhoneApps.merge(adapter,lists,apps,state,null)==total+2);
        require(on.size()==1 && on.get(0)==saved && off.size()==total+2 && all.size()==total+5);
        List<Object> before=new ArrayList<>(all);
        Collections.swap(all,1,2);
        try { IshtarPhoneApps.merge(adapter,lists,apps,state,null);throw new AssertionError(); }
        catch (IllegalStateException expected) { Collections.swap(all,1,2);require(before.equals(all)); }
        System.out.println("PASS Android Auto native defaults, "+installed+" installed user apps, system filtering, one row per app, unchecked additions, saved states, ordering, refresh, future app and incompatible layout");
    }
}
