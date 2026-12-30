import android.content.pm.ApplicationInfo;
import java.io.*;
import java.lang.reflect.*;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;
import org.json.JSONObject;

public final class PhotosClusterCheck {
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    static String sha(byte[] data)throws Exception {StringBuilder out=new StringBuilder();for(byte v:MessageDigest.getInstance("SHA-256").digest(data))out.append(String.format(java.util.Locale.ROOT,"%02x",v&255));return out.toString();}
    public static void main(String[] args)throws Exception {
        File folder=new File(args[0]);
        Class<?> input=Class.forName("android.content.pm.parsing.result.ParseInput"),type=Class.forName("android.content.pm.parsing.result.ParseTypeImpl");
        Object result=Class.forName("android.content.pm.parsing.ApkLiteParseUtils").getMethod("parsePackageLite",input,File.class,int.class)
            .invoke(null,type.getMethod("forParsingWithoutPlatformCompat").invoke(null),folder,0);
        check(!(Boolean)type.getMethod("isError").invoke(result),"Photos cluster: "+type.getMethod("getErrorMessage").invoke(result));
        Object lite=type.getMethod("getResult").invoke(result);Class<?> shape=lite.getClass();
        check(shape.getMethod("getPackageName").invoke(lite).equals("com.google.android.apps.photos"),"Photos identity");
        check(((Long)shape.getMethod("getLongVersionCode").invoke(lite))==52841733L,"Photos version");
        Set<String> splits=new HashSet<>(Arrays.asList((String[])shape.getMethod("getSplitNames").invoke(lite)));
        check(splits.equals(new HashSet<>(Arrays.asList("config.arm64_v8a","config.en","config.xxxhdpi"))),"required Photos splits");
        Class<?> parser=Class.forName("android.content.pm.PackageParser");
        Object parsed=parser.getMethod("parsePackage",File.class,int.class).invoke(parser.getConstructor().newInstance(),folder,0);
        ApplicationInfo info=(ApplicationInfo)parsed.getClass().getField("applicationInfo").get(parsed);
        check(info.targetSdkVersion==37&&(info.flags&0x10000000)!=0,"Photos extractNativeLibs manifest");
        JSONObject receipt=new JSONObject(new String(Files.readAllBytes(new File(folder,"verified.json").toPath()),"UTF-8"));
        JSONObject natives=receipt.getJSONObject("native");Set<String> actual=new HashSet<>();
        try(ZipFile zip=new ZipFile(new File(folder,"split_config.arm64_v8a.apk"))) {
            Enumeration<? extends ZipEntry> entries=zip.entries();
            while(entries.hasMoreElements()) {ZipEntry entry=entries.nextElement();if(!entry.getName().startsWith("lib/")||!entry.getName().endsWith(".so"))continue;
                String name=new File(entry.getName()).getName();byte[] data=Files.readAllBytes(new File(folder,"lib/arm64/"+name).toPath());
                check(entry.getSize()==data.length&&sha(data).equals(natives.getString(name)),"extracted native "+name);
                check(data[0]==127&&data[1]=='E'&&data[2]=='L'&&data[3]=='F'&&data[4]==2&&(data[18]&255)==183,"native ABI "+name);actual.add(name);
            }
        }
        check(actual.size()==10&&actual.size()==natives.length(),"ten extracted Photos libraries");
        System.out.println("PASS actual Photos package parser, required splits, extractNativeLibs and all ten preinstalled ARM64 libraries");
        System.exit(0);
    }
}
