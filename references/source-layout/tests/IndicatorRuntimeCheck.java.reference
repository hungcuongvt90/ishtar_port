package com.android.server;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import java.io.FileOutputStream;

/** Off-screen Android raster test. No HAL or window calls. */
public final class IndicatorRuntimeCheck {
    public static void main(String[] args) throws Exception {
        Bitmap b = Bitmap.createBitmap(246, 246, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(b);
        for (int i = 0; i < 3; i++) {
            boolean pressed = i == 1;
            IshtarFodEngine.draw(canvas, 246, pressed);
            int white = 0;
            for (int y=0; y<246; y++) for (int x=0; x<246; x++) {
                if (b.getPixel(x,y) == 0xffffffff) white++;
            }
            if (b.getPixel(0,0) != 0 || (pressed ? white < 44000 || white > 46000 : white < 3000 || white > 14500))
                throw new AssertionError("white area " + white);
            try (FileOutputStream out = new FileOutputStream(args[0] + "/frame" + i + ".png")) {
                if (!b.compress(Bitmap.CompressFormat.PNG, 100, out)) throw new AssertionError("PNG");
            }
            System.out.println("Frame " + i + ", opaque white pixels " + white);
        }
    }
}
