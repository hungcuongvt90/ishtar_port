package com.android.server.display.color;

import android.content.Context;
import android.os.Looper;
import java.lang.reflect.*;
import java.util.*;

/** Captures manager calls in the disposable VM without changing SurfaceFlinger. */
public final class PanelRoutingCheck {
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    static final class Capture extends DisplayTransformManager {
        float[] night=new float[16],dim=new float[16],seenNight,seenDim,panel;
        int mode,gamut,calls;boolean fail;
        public float[] getColorMatrix(int level){return level==100?night:level==250?dim:null;}
        public void setColorMatrix(int level,float[] value){check(level==124,"only panel matrix written");panel=value;}
        public boolean setColorMode(int value,float[] n,float[] d,int nativeGamut){
            mode=value;seenNight=n;seenDim=d;gamut=nativeGamut;calls++;
            if(fail)throw new IllegalStateException("expected");return false;
        }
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
        local.getMethod("addService",Class.class,Object.class).invoke(null,DisplayTransformManager.class,manager);
        Field ready=Class.forName("com.android.server.IshtarScreen").getDeclaredField("ready");ready.setAccessible(true);ready.setBoolean(null,true);
        Field field=IshtarPanel.class.getDeclaredField("PROFILE");field.setAccessible(true);
        ThreadLocal<Integer> profile=(ThreadLocal<Integer>)field.get(null);
        String rgb=null;
        try { rgb=android.provider.Settings.Global.getString(context.getContentResolver(),"ishtar_panel_rgb"); }
        catch(RuntimeException unavailable) { System.out.println("Panel settings unavailable: "+unavailable.getClass().getSimpleName()); }
        for(int i=0;i<3;i++) {
            IshtarPanel.afterColorMode(context,10+i);
            check(manager.mode==0&&manager.gamut==(i==0?7:9),"native profile selection "+i);
            check(manager.seenNight==manager.night&&manager.seenDim==manager.dim,"night and RBC matrix identity preserved");
            // The shell VM may not read Settings as system_server. Natural
            // correctly clears the transform when no gains are available.
            int mode=i==0?301:i==1?303:307;
            check(Arrays.equals(manager.panel,IshtarPanel.matrix(mode,rgb)),"exact panel transform "+i);
            check(profile.get()==null,"panel thread scope cleared "+i);
        }
        int calls=manager.calls;IshtarPanel.afterColorMode(context,99);
        check(manager.calls==calls,"unknown UI profile untouched");
        check(!IshtarPanel.handleWcg(null)&&!IshtarPanel.handleWcg(new Object()),"unknown WCG owner deferred");
        check(!IshtarPanel.handleColorMode(null,10)&&!IshtarPanel.handleWcg(new Feature(context,99)),"unknown WCG mode deferred");
        check(IshtarPanel.handleWcg(new Feature(context,12))&&manager.mode==0&&manager.gamut==9,"native WCG observer reapplies selected profile");
        check(!IshtarPanel.setColorMode(manager,2,null,null,13)&&manager.gamut==13,"unknown native composition and return value preserved");
        profile.set(307);manager.fail=true;
        try{IshtarPanel.setColorMode(manager,3,manager.night,manager.dim,13);throw new AssertionError("exception missing");}
        catch(IllegalStateException expected){check(profile.get()==null,"scope cleared after manager failure");}
        manager.fail=false;IshtarPanel.setColorMode(manager,0,null,null,17);check(manager.gamut==17,"no stale profile after failure");
        System.out.println("PASS native sRGB/P3 profile routing, original night/RBC arrays, unknown modes and exception cleanup; compositor untouched");
        System.exit(0);
    }
}
