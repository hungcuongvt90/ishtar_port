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
            float[] gain = {.925f, .955f, 1f};
            for (int row = 0; row < 3; row++) {
                close(m[row] + m[row + 4] + m[row + 8], gain[row]);
                close(m[row + 12], 0);
                close(m[4 * row + 3], 0);
            }
            close(m[15], 1);
            close(m[0] / gain[0] - m[1] / gain[1], mode == 307 ? 1.1f : mode == 303 ? 1.04f : 1f);
        }
        for (String bad : new String[]{null,"","0,0,0","925,955,1001","800,800,799","1,2,3,4","abc,955,1000","925,955,"}) {
            if (IshtarPanel.matrix(301, bad) != null) throw new AssertionError(bad);
            float[] m = IshtarPanel.matrix(307, bad);
            close(m[0] + m[4] + m[8], 1);
        }
        System.out.println("All color mode mappings, RGB bounds, neutral values and saturation passed");
    }
}
