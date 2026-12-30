package com.android.server.display.color;

import com.android.server.IshtarScreen;
import java.util.Arrays;

public final class PanelProfileChecks {
    static void close(float a, float b) {
        if (Math.abs(a-b)>1e-5f || !Float.isFinite(a)) throw new AssertionError(a+" != "+b);
    }
    static void check(int mode,String rgb,float[] gains,float saturation) {
        float[] m=IshtarPanel.matrix(mode,rgb);
        for (int row=0;row<3;row++) {
            close(m[row]+m[row+4]+m[row+8],gains[row]);
            close(m[row+12],0);close(m[4*row+3],0);
        }
        close(m[15],1);
        close(m[0]/gains[0]-m[1]/gains[1],saturation);
    }
    public static void main(String[] args) {
        for (int mode=-1;mode<=512;mode++) {
            int mapped=mode==307 || mode==301 || mode==303?0:mode;
            if (IshtarPanel.androidMode(mode)!=mapped) throw new AssertionError(mode);
            float saturation=mode==307?1.22f:mode==303?1f:mode==301?1.04f:1f;
            float[] baseline=new float[]{.925f,.955f,1f};
            check(mode,"925,955,1000",baseline,saturation);
            check(mode,"905,960,980",new float[]{.905f,.960f,.980f},saturation);
        }
        for(String bad:new String[]{null,"","-1,0,1","925,955,1001","800,800,799","809,809,809,0","800,abc,900","925,955,"}) {
            float[] fallback=bad==null?new float[]{.835f,.880f,1f}:new float[]{1,1,1};
            check(301,bad,fallback,1.04f);
            check(307,bad,fallback,1.22f);
        }
        if(!Arrays.equals(IshtarScreen.geometry(246,597,2418,1440,3200),new int[]{246,597,2418}) ||
           !Arrays.equals(IshtarScreen.geometry(246,597,2418,1080,2400),new int[]{185,448,1813}) ||
           !Arrays.equals(IshtarScreen.geometry(246,597,2418,1080,2160),new int[]{246,597,2418})) throw new AssertionError("geometry");
        System.out.println("All V16 panel transforms, bounds, manual RGB, QHD and FHD geometry passed");
    }
}
