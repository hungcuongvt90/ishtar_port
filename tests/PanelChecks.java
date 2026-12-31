package com.android.server.display.color;

/** Runs on the host and in an isolated Android process. */
public final class PanelChecks {
    private static void close(float a, float b) {
        if (Math.abs(a - b) > 1e-5 || !Float.isFinite(a)) throw new AssertionError(a + " != " + b);
    }
    public static void main(String[] args) {
        for (int mode = -1; mode <= 512; mode++) {
            int mapped = mode == 307 || mode == 301 || mode == 303 ? 0 : mode;
            if (IshtarPanel.androidMode(mode) != mapped) throw new AssertionError(mode);
            float[] m = IshtarPanel.matrix(mode, "925,955,1000");
            float[] gain = mode==307 ? new float[]{.888f,.931125f,1f}
                : new float[]{.925f, .955f, mode==301 ? .94f : 1f};
            for (int row = 0; row < 3; row++) {
                close(m[row] + m[row + 4] + m[row + 8], gain[row]);
                close(m[row + 12], 0);
                close(m[4 * row + 3], 0);
            }
            close(m[15], 1);
            close(m[0] / gain[0] - m[1] / gain[1], mode == 307 ? 1.16f : mode == 301 ? .92f : 1f);
            int intent=mode==301?257:mode==303?258:mode==307?256:mode;
            if(IshtarPanel.intent(mode, mode)!=intent)throw new AssertionError("render intent "+mode);
        }
        for (String bad : new String[]{"","0,0,0","925,955,1001","800,800,799","1,2,3,4","abc,955,1000","925,955,"}) {
            if (IshtarPanel.matrix(303, bad) != null) throw new AssertionError(bad);
        }
        // One mixed midtone well below clipping: red/blue contrast should rise
        // with each step. Check effective output, not just matrix inequality.
        float previous=0;
        for (int mode:new int[]{301,303,307}) {
            float[] m=IshtarPanel.matrix(mode,"820,865,1000");
            float red=m[0]*.65f+m[4]*.40f+m[8]*.20f;
            float blue=m[2]*.65f+m[6]*.40f+m[10]*.20f;
            if(red-blue<=previous+.012f)throw new AssertionError("indistinct midtone "+mode);
            previous=red-blue;
        }
        System.out.println("All color mode mappings, RGB bounds, neutral values and saturation passed");
    }
}
