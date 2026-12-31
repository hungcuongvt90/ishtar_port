package com.android.server.display.color;

import android.content.Context;
import android.os.Binder;
import android.os.Looper;
import android.os.Parcel;
import java.lang.reflect.*;
import java.util.*;

/** Captures manager calls in the disposable VM without changing SurfaceFlinger. */
public final class PanelRoutingCheck {
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    static final class Capture extends DisplayTransformManager implements InvocationHandler {
        float[] night=new float[16],dim=new float[16],seenNight,seenDim,panel;
        final List<String> events=new ArrayList<>();
        int mode,gamut,calls;boolean fail,accepted=true;
        public Object invoke(Object proxy,Method method,Object[] args){
            check(method.getName().equals("setColorModeExt"),"unexpected CDS call: "+method);
            events.add("publish "+args[0]);
            return null;
        }
        public float[] getColorMatrix(int level){return level==100?night:level==250?dim:level==124?panel:null;}
        public void setColorMatrix(int level,float[] value){
            check(level==124,"only panel matrix written");events.add("matrix");panel=value;
        }
        public boolean setColorMode(int value,float[] n,float[] d,int nativeGamut){
            events.add("mode");
            mode=value;seenNight=n;seenDim=d;gamut=nativeGamut;calls++;
            if(fail)throw new IllegalStateException("expected");return accepted;
        }
    }
    static Field field(Class<?> owner,String name)throws Exception{
        Field field=owner.getDeclaredField(name);field.setAccessible(true);return field;
    }
    static Object donor(Context context,Capture capture)throws Exception{
        // Skip the real constructor: it looks up SurfaceFlinger and initializes WCG.
        Class<?> type=Class.forName("com.android.server.display.color.feature.OplusFeatureColorMode");
        Class<?> unsafe=Class.forName("jdk.internal.misc.Unsafe");
        Object feature=unsafe.getMethod("allocateInstance",Class.class).invoke(unsafe.getMethod("getUnsafe").invoke(null),type);
        field(type,"mContext").set(feature,context);
        Field cds=field(type,"mCdsExt");
        cds.set(feature,Proxy.newProxyInstance(type.getClassLoader(),new Class<?>[]{cds.getType()},capture));
        field(type,"mFlinger").set(feature,new Binder(){
            protected boolean onTransact(int code,Parcel data,Parcel reply,int flags){
                check(code==23111,"unexpected donor SurfaceFlinger transaction "+code);
                data.enforceInterface("android.ui.ISurfaceComposer");
                int mode=data.readInt();
                check(data.readInt()==0&&data.readInt()==0&&data.dataAvail()==0,"OPPO override disabled");
                capture.events.add("gamut "+mode);
                return true;
            }
        });
        return feature;
    }
    static final class Feature {
        private final Context mContext;private int mCurrentColorMode;
        Feature(Context c,int mode){mContext=c;mCurrentColorMode=mode;}
    }
    @SuppressWarnings("unchecked") public static void main(String[] args)throws Exception {
        Looper.prepareMainLooper();
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> at=Class.forName("android.app.ActivityThread");Object thread=at.getMethod("systemMain").invoke(null);
        Context context=((Context)at.getMethod("getSystemContext").invoke(thread)).createPackageContext("com.android.shell",0);
        Capture manager=new Capture();
        Class<?> local=Class.forName("com.android.server.LocalServices");
        Field ready=Class.forName("com.android.server.IshtarScreen").getDeclaredField("ready");ready.setAccessible(true);ready.setBoolean(null,true);
        Field field=IshtarPanel.class.getDeclaredField("PROFILE");field.setAccessible(true);
        ThreadLocal<Integer> profile=(ThreadLocal<Integer>)field.get(null);
        String rgb=null;
        try { rgb=android.provider.Settings.Global.getString(context.getContentResolver(),"ishtar_panel_rgb"); }
        catch(RuntimeException unavailable) { System.out.println("Panel settings unavailable: "+unavailable.getClass().getSimpleName()); }
        Object donor=donor(context,manager);
        Method update=donor.getClass().getDeclaredMethod("updateColorMode1",int.class);
        Method wcg=donor.getClass().getDeclaredMethod("applyWcgData",int.class,int.class,int.class);
        update.setAccessible(true);wcg.setAccessible(true);
        // The extension's constructor runs before the display manager is published.
        field(donor.getClass(),"mCurrentColorMode").setInt(donor,11);
        wcg.invoke(donor,23111,1,1);
        check(manager.events.equals(Arrays.asList("gamut 1")),"startup WCG: "+manager.events);
        local.getMethod("addService",Class.class,Object.class).invoke(null,DisplayTransformManager.class,manager);
        for(int i=0;i<3;i++) {
            int mode=i==0?301:i==1?303:307;
            manager.events.clear();
            update.invoke(donor,10+i);
            check(manager.events.equals(Arrays.asList("publish "+mode,"gamut "+i,"matrix","mode")),
                    "publish Android mode before panel update: "+manager.events);
            check(field(donor.getClass(),"mCurrentColorMode").getInt(donor)==10+i,"donor selection retained");
            check(manager.mode==new int[]{257,258,256}[i]&&manager.gamut==(i==0?7:9),"native profile selection "+i);
            check(manager.seenNight==manager.night&&manager.seenDim==manager.dim,"night and RBC matrix identity preserved");
            check(Arrays.equals(manager.panel,IshtarPanel.matrix(mode,rgb)),"exact panel transform "+i);
            int before=manager.calls;
            manager.events.clear();
            wcg.invoke(donor,23111,i,1);
            check(manager.events.isEmpty()&&manager.calls==before&&Arrays.equals(manager.panel,IshtarPanel.matrix(mode,rgb)),
                    "matching WCG callback preserves profile without reapplying color mode "+i);
            check(profile.get()==null,"panel thread scope cleared "+i);
        }
        int calls=manager.calls;IshtarPanel.afterColorMode(context,99);
        check(manager.calls==calls,"unknown UI profile untouched");
        check(!IshtarPanel.handleWcg(null)&&!IshtarPanel.handleWcg(new Object()),"unknown WCG owner deferred");
        check(!IshtarPanel.handleColorMode(null,10,donor)&&!IshtarPanel.handleWcg(new Feature(context,99)),"unknown WCG mode deferred");
        manager.accepted=false;
        check(!IshtarPanel.setColorMode(manager,2,null,null,13)&&manager.gamut==13,"unknown native composition and return value preserved");
        profile.set(307);manager.fail=true;
        try{IshtarPanel.setColorMode(manager,3,manager.night,manager.dim,13);throw new AssertionError("exception missing");}
        catch(IllegalStateException expected){check(profile.get()==null,"scope cleared after manager failure");}
        manager.fail=false;IshtarPanel.setColorMode(manager,0,null,null,17);check(manager.gamut==17,"no stale profile after failure");
        System.out.println("PASS donor mode publication, native sRGB/P3 routing, WCG deduplication, night/RBC arrays, unknown modes and exception cleanup; compositor untouched");
        System.exit(0);
    }
}
