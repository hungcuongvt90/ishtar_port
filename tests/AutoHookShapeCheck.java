import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PermissionInfo;
import android.os.Looper;
import dalvik.system.PathClassLoader;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.io.File;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.json.JSONObject;
import org.json.JSONArray;

/** Parse the bundled split package and inspect classes without changing app state. */
public final class AutoHookShapeCheck {
    static void check(boolean value,String reason){if(!value)throw new AssertionError(reason);}
    static Set<String> strings(JSONArray rows)throws Exception {
        Set<String> out=new HashSet<>();
        for(int i=0;i<rows.length();i++)out.add(rows.getString(i));
        return out;
    }
    public static void main(String[] args)throws Exception {
        Looper.prepareMainLooper();
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> activity=Class.forName("android.app.ActivityThread");
        Object thread=activity.getMethod("systemMain").invoke(null);
        Context context=(Context)activity.getMethod("getSystemContext").invoke(thread);
        File directory=new File(args[0]);
        Class<?> input=Class.forName("android.content.pm.parsing.result.ParseInput");
        Class<?> parseType=Class.forName("android.content.pm.parsing.result.ParseTypeImpl");
        Object parserInput=parseType.getMethod("forParsingWithoutPlatformCompat").invoke(null);
        Object result=Class.forName("android.content.pm.parsing.ApkLiteParseUtils")
            .getMethod("parsePackageLite",input,File.class,int.class).invoke(null,parserInput,directory,0);
        check(!(Boolean)parseType.getMethod("isError").invoke(result),
            "Android Auto cluster parse: "+parseType.getMethod("getErrorMessage").invoke(result));
        Object lite=parseType.getMethod("getResult").invoke(result);
        Class<?> shape=lite.getClass();
        check("com.google.android.projection.gearhead".equals(shape.getMethod("getPackageName").invoke(lite)),"Bundled package name");
        check(((Long)shape.getMethod("getLongVersionCode").invoke(lite))==182664664L,"Bundled package version");
        Set<String> splits=new HashSet<>(Arrays.asList((String[])shape.getMethod("getSplitNames").invoke(lite)));
        check(splits.equals(new HashSet<>(Arrays.asList("config.arm64_v8a","config.en","config.xxxhdpi"))),"Complete split package");
        Class<?> legacy=Class.forName("android.content.pm.PackageParser");
        Object parsed=legacy.getMethod("parsePackage",File.class,int.class).invoke(legacy.getConstructor().newInstance(),directory,0);
        ApplicationInfo info=(ApplicationInfo)parsed.getClass().getField("applicationInfo").get(parsed);
        check(info.targetSdkVersion==37 && ((String[])parsed.getClass().getField("splitCodePaths").get(parsed)).length==3,
            "Parsed target and split sources");
        check("com.google.android.projection.gearhead:projection".equals(info.processName),"Projection process");
        JSONObject policy=new JSONObject(new String(Files.readAllBytes(new File(directory,"permissions.json").toPath()),"UTF-8"));
        Set<String> allowed=strings(policy.getJSONArray("existing_allowlist"));
        allowed.addAll(strings(policy.getJSONArray("additional_allowlist")));
        @SuppressWarnings("unchecked") List<String> requested=(List<String>)parsed.getClass().getField("requestedPermissions").get(parsed);
        for(String name:requested) {
            PermissionInfo permission;
            try {permission=context.getPackageManager().getPermissionInfo(name,0);}
            catch(android.content.pm.PackageManager.NameNotFoundException absent){continue;}
            if("android".equals(permission.packageName) && (permission.protectionLevel&0x10)!=0)
                check(allowed.contains(name),"Missing privileged permission "+name);
        }
        PathClassLoader loader=new PathClassLoader(new File(directory,"AndroidAutoStub.apk").getPath(),AutoHookShapeCheck.class.getClassLoader());
        Class<?> model=Class.forName("mlh",false,loader),state=Class.forName("mlb",false,loader);
        check(state.isEnum(),"Parking state must be an enum");
        Method current=model.getMethod("b");
        check(Modifier.isStatic(current.getModifiers())&&current.getReturnType()==model,"Singleton lookup signature");
        Field source=model.getDeclaredField("b");
        check(!Modifier.isStatic(source.getModifiers()),"Observable source field");
        Method publish=source.getType().getMethod("m",Object.class);
        check(publish.getReturnType()==void.class&&!Modifier.isStatic(publish.getModifiers()),"Observable setter signature");
        System.out.println("PASS bundled Android Auto 18.2.664664: full cluster parse, all splits, permission policy and hook signatures; app state untouched");
        System.exit(0);
    }
}
