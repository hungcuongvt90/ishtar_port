import android.content.res.*;
import android.graphics.*;
import android.graphics.drawable.Drawable;
import android.util.DisplayMetrics;
import java.io.*;
import java.lang.reflect.*;

/** Resolve the enforced IDMAP with the original target APK; no system overlay is installed. */
public final class PermissionOverlayCheck {
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    public static void main(String[] args)throws Exception {
        // app_process does not receive ActivityThread's normal shared font map.
        Typeface.class.getMethod("loadPreinstalledSystemFontMap").invoke(null);
        Class<?> local=Class.forName("com.android.internal.content.om.OverlayManagerImpl");
        Method create=local.getDeclaredMethod("createIdmapFile",String.class,String.class,String.class,String.class,
            boolean.class,boolean.class,boolean.class,boolean.class,boolean.class,boolean.class);
        create.setAccessible(true);
        // Run libidmap2 against our copied files with the actual installation
        // partition's system policy; no live overlay is registered or enabled.
        create.invoke(null,args[0],args[1],args[2],"",true,false,false,false,false,false);
        byte[] idmap=java.nio.file.Files.readAllBytes(new File(args[2]).toPath());
        check(idmap.length>32&&idmap[0]=='I'&&idmap[1]=='D'&&idmap[2]=='M'&&idmap[3]=='P',"native IDMAP header");
        Class<?> apk=Class.forName("android.content.res.ApkAssets");
        Object target=apk.getMethod("loadFromPath",String.class).invoke(null,args[0]);
        Object overlay=apk.getMethod("loadOverlayFromPath",String.class,int.class).invoke(null,args[2],0);
        Class<?> builder=Class.forName("android.content.res.AssetManager$Builder");Object make=builder.getConstructor().newInstance();
        builder.getMethod("addApkAssets",apk).invoke(make,target);builder.getMethod("addApkAssets",apk).invoke(make,overlay);
        AssetManager assets=(AssetManager)builder.getMethod("build").invoke(make);
        for(boolean night:new boolean[]{false,true}) {
            Configuration config=new Configuration();config.setToDefaults();
            config.uiMode=Configuration.UI_MODE_TYPE_NORMAL|(night?Configuration.UI_MODE_NIGHT_YES:Configuration.UI_MODE_NIGHT_NO);
            DisplayMetrics metrics=new DisplayMetrics();metrics.setToDefaults();metrics.densityDpi=160;metrics.density=1;metrics.scaledDensity=1;config.densityDpi=160;
            Resources r=new Resources(assets,metrics,config);Resources.Theme theme=r.newTheme();
            // APK application ID differs from its compiled resource namespace.
            String pkg="com.android.permissioncontroller";
            theme.applyStyle(r.getIdentifier("GrantPermissions","style",pkg),true);
            Drawable sample=null;
            for(String suffix:new String[]{"Allow","AllowAll","AllowForeground","AllowOneTime","AllowSelected","Deny","DontAllowMore","NoUpgrade"})
                for(String variant:new String[]{"","Material3","Expressive"}) {
                    int style=r.getIdentifier("PermissionGrantButton"+suffix+variant,"style",pkg);check(style!=0,"target style exists");
                    // Android's resource resolver requires sorted attribute IDs.
                    TypedArray row=theme.obtainStyledAttributes(style,new int[]{android.R.attr.textColor,android.R.attr.background,android.R.attr.minHeight});
                    check(row.getColor(0,0)==(night?0xe6ffffff:0xe6000000),"CN neutral button text "+suffix+variant);
                    check(row.getDimensionPixelSize(2,0)==48,"accessible minimum button height");
                    sample=row.getDrawable(1);check(sample!=null,"mapped local background");row.recycle();
                }
            int dialog=r.getIdentifier("PermissionGrantDialogMaterial3","style",pkg);
            TypedArray card=theme.obtainStyledAttributes(dialog,new int[]{android.R.attr.background,android.R.attr.paddingTop});
            Drawable background=card.getDrawable(0);check(background!=null&&card.getDimensionPixelSize(1,0)==16,"CN card resources");card.recycle();
            Bitmap bitmap=Bitmap.createBitmap(360,350,Bitmap.Config.ARGB_8888);Canvas canvas=new Canvas(bitmap);
            background.setBounds(0,0,360,350);background.draw(canvas);
            check(bitmap.getPixel(180,10)==(night?0xff1e1e1e:0xffffffff),"day/night surface");
            check(Color.alpha(bitmap.getPixel(0,0))==0,"rounded top corner");
            Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);paint.setTextAlign(Paint.Align.CENTER);paint.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
            paint.setColor(night?0xe6ffffff:0xe6000000);paint.setTextSize(18);
            canvas.drawText("Permission dialog style preview",180,60,paint);
            paint.setTextSize(14);canvas.drawText("Your choices and permissions are unchanged.",180,96,paint);
            for(int i=0;i<2;i++){sample.setBounds(16,140+i*64,344,188+i*64);sample.draw(canvas);paint.setTextSize(16);canvas.drawText(i==0?"Allow":"Don't allow",180,170+i*64,paint);}
            try(FileOutputStream stream=new FileOutputStream(new File(args[3],night?"permission-night.png":"permission-day.png"))){bitmap.compress(Bitmap.CompressFormat.PNG,100,stream);}bitmap.recycle();
        }
        java.nio.file.Files.write(new File(args[3],"permission-idmap.txt").toPath(),
            ("PASS native libidmap2 with enforced system policy and PermissionControllerStyles; "+idmap.length+" bytes; all 24 action styles resolved in day/night\n").getBytes("UTF-8"));
        System.out.println("PASS enforced permission IDMAP: all 24 action styles, local drawables, readable day/night colors and card render; no permission state changed");
        System.exit(0);
    }
}
