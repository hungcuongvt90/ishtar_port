package com.android.server;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import java.io.FileOutputStream;

public final class IndicatorLayoutCheck {
    public static void main(String[] args) throws Exception {
        for (int size:new int[]{185,246}) {
            Bitmap bitmap=Bitmap.createBitmap(size,size,Bitmap.Config.ARGB_8888);
            Canvas canvas=new Canvas(bitmap);
            for(int frame=0;frame<3;frame++) {
                boolean pressed=frame==1;
                IshtarFodEngine.draw(canvas,size,pressed);
                int white=0;
                for(int y=0;y<size;y++) for(int x=0;x<size;x++) if(bitmap.getPixel(x,y)==0xffffffff) white++;
                float ratio=(float)white/(size*size);
                if(bitmap.getPixel(0,0)!=0 || (pressed?ratio<.70f || ratio>.76f:ratio<.04f || ratio>.24f))
                    throw new AssertionError("Unexpected white fraction "+ratio);
                try (FileOutputStream out=new FileOutputStream(args[0]+"/frame"+size+"-"+frame+".png")) {
                    if(!bitmap.compress(Bitmap.CompressFormat.PNG,100,out)) throw new AssertionError("PNG");
                }
                System.out.println(size+" px frame "+frame+", opaque white pixels "+white);
            }
        }
    }
}
