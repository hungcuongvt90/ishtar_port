package android.app;

import android.content.*;
import android.content.pm.*;
import android.os.*;
import dalvik.system.PathClassLoader;
import java.io.*;
import java.lang.reflect.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.*;

/** Actual signed CN client classes; synthetic app files, no account or network operation. */
public final class CloudRestoreCheck {
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    static SharedPreferences prefs(File file)throws Exception {
        Constructor<?> c=Class.forName("android.app.SharedPreferencesImpl").getDeclaredConstructor(File.class,int.class);
        c.setAccessible(true);return (SharedPreferences)c.newInstance(file,0);
    }
    static void write(File file,String value)throws Exception {
        check(file.getParentFile().isDirectory()||file.getParentFile().mkdirs(),"fixture parent");
        Files.write(file.toPath(),value.getBytes(StandardCharsets.UTF_8));
    }
    static String read(File file)throws Exception {return new String(Files.readAllBytes(file.toPath()),StandardCharsets.UTF_8);}
    static void migration(File root)throws Exception {
        File files=new File(root,"migration/files"),cache=new File(files,"module_configs/full/unLogin.json");
        File choice=new File(files,"backup_config/back_opt_config.json"),other=new File(files,"module_configs/drive/unLogin.json");
        File db=new File(files.getParentFile(),"databases/restore.db");
        write(cache,"original server rules");write(choice,"user choices");write(other,"drive rules");write(db,"restore jobs");
        SharedPreferences state=prefs(new File(files.getParentFile(),"compat.xml"));
        state.edit().putString("sentinel","preserve").commit();
        check(IshtarAppFixes.migrateCloudConfig(files,state),"configuration refresh scheduled");
        check(!cache.exists()&&read(new File(files,"module_configs/full.ishtar-v20-reference/unLogin.json")).equals("original server rules"),"old rules retained byte for byte");
        check(read(choice).equals("user choices")&&read(other).equals("drive rules")&&read(db).equals("restore jobs"),"choices, other modules and restore jobs preserved");
        write(cache,"new CN rules");
        check(!IshtarAppFixes.migrateCloudConfig(files,state)&&read(cache).equals("new CN rules"),"migration only once");
        check(state.getString("sentinel","").equals("preserve"),"unrelated preferences preserved");
        SharedPreferences retry=prefs(new File(files.getParentFile(),"retry.xml"));
        check(!IshtarAppFixes.migrateCloudConfig(files,retry)&&read(cache).equals("new CN rules"),"existing reference never overwritten");
        File linkRoot=new File(root,"symlink/files"),outside=new File(root,"other-files");
        check(linkRoot.mkdirs()&&outside.mkdirs(),"symlink fixture");
        Files.createSymbolicLink(new File(linkRoot,"module_configs").toPath(),outside.toPath());
        write(new File(outside,"full/unLogin.json"),"outside");
        check(!IshtarAppFixes.migrateCloudConfig(linkRoot,prefs(new File(root,"symlink.xml"))),"linked cache rejected");
        System.out.println("PASS CN rule-cache migration: original files retained, user selections/jobs untouched, one-time refresh and collision/symlink rejection");
    }
    public static void main(String[] args)throws Exception {
        Looper.prepareMainLooper();
        StrictMode.setThreadPolicy(new StrictMode.ThreadPolicy.Builder().detectNetwork().penaltyDeathOnNetwork().build());
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> at=Class.forName("android.app.ActivityThread");Object thread=at.getMethod("systemMain").invoke(null);
        Context shell=((Context)at.getMethod("getSystemContext").invoke(thread)).createPackageContext("com.android.shell",0);
        File root=new File(args[0],"cloud-restore-check");check(root.mkdirs(),"fresh Cloud fixture");
        migration(root);
        Context resources=shell.createPackageContext(IshtarAppFixes.CLOUD,0);
        ApplicationInfo info=new ApplicationInfo(resources.getApplicationInfo());info.uid=android.os.Process.myUid();
        Class<?> data=Class.forName("android.app.ActivityThread$AppBindData");
        Constructor<?> make=data.getDeclaredConstructor();make.setAccessible(true);Object bound=make.newInstance();
        for(String key:new String[]{"appInfo","processName"}) {
            Field field=data.getDeclaredField(key);field.setAccessible(true);field.set(bound,key.equals("appInfo")?info:IshtarAppFixes.CLOUD);
        }
        Field binding=at.getDeclaredField("mBoundApplication");binding.setAccessible(true);binding.set(thread,bound);
        ClassLoader loader=new PathClassLoader(info.sourceDir,CloudRestoreCheck.class.getClassLoader());
        Map<String,SharedPreferences> prefs=new HashMap<>();
        Context context=new ContextWrapper(resources) {
            public Context getApplicationContext(){return this;}
            public String getPackageName(){return IshtarAppFixes.CLOUD;}
            public ApplicationInfo getApplicationInfo(){return info;}
            public ClassLoader getClassLoader(){return loader;}
            public File getFilesDir(){return new File(root,"client/files");}
            public ContentResolver getContentResolver(){throw new AssertionError("Cloud test must not use live providers");}
            public SharedPreferences getSharedPreferences(String name,int mode){
                try {
                    if(!prefs.containsKey(name))prefs.put(name,prefs(new File(root,name+".xml")));
                    return prefs.get(name);
                }catch(Exception e){throw new IllegalStateException(e);}
            }
        };
        IshtarAppFixes.beforeBind(info,IshtarAppFixes.CLOUD);
        check("CN".equals(IshtarAppFixes.cloudProperty("ro.oplus.pipeline.region")),"exact bundled CN client");
        loader.loadClass("th.a").getMethod("c",Context.class).invoke(null,context);
        check("CN".equals(loader.loadClass("wh.b").getMethod("k",Context.class).invoke(null,context)),"real Cloud device-region API");
        check("CN".equals(loader.loadClass("wh.b").getMethod("v").invoke(null)),"real Cloud user-region API");
        check("CN".equals(loader.loadClass("wh.c").getMethod("f").invoke(null)),"real CN client configuration region");
        Object utils=loader.loadClass("wo.a").getField("a").get(null);
        Object config=utils.getClass().getMethod("a").invoke(utils);
        List<?> opts=(List<?>)config.getClass().getMethod("getOpts").invoke(config);
        Class<?> module=loader.loadClass("com.heytap.cloud.server.config.module.backup.bean.category.ModuleObj");
        Object area=loader.loadClass("vc.a").getConstructor().newInstance();
        Method supported=area.getClass().getMethod("a",module);
        int modules=0,domestic=0;Set<String> names=new HashSet<>();
        for(Object opt:opts)for(Object value:(List<?>)opt.getClass().getMethod("getModuleList").invoke(opt)) {
            String name=(String)module.getMethod("getModuleId").invoke(value);names.add(name);
            int region=(Integer)module.getMethod("getSupportRegion").invoke(value);
            check(Boolean.TRUE.equals(supported.invoke(area,value)),"bundled CN restore category "+name);
            modules++;if(region==2)domestic++;
        }
        check(modules>10&&domestic>=3&&names.contains("full_third_apps")&&names.contains("full_sys_app_layout"),"original CN restore modules present");
        PackageManager pm=shell.getPackageManager();Set<Integer> pluginIds=new HashSet<>();Set<String> services=new HashSet<>();
        for(String action:new String[]{"com.coloros.br.service","com.heytap.br.service","com.oplus.br.service"})
            for(ResolveInfo row:pm.queryIntentServices(new Intent(action),PackageManager.GET_META_DATA)) {
                ServiceInfo service=row.serviceInfo;
                if(service==null || service.metaData==null || !service.enabled || !service.applicationInfo.enabled
                        || !service.exported || service.permission==null
                        || pm.checkPermission(service.permission,IshtarAppFixes.CLOUD)!=PackageManager.PERMISSION_GRANTED)continue;
                pluginIds.add(service.metaData.getInt("uniqueID",0));
                services.add(service.packageName+"/"+service.name);
            }
        for(int id:new int[]{1,2,4,272,288,352,384,592,790,1040,1430,1590})
            check(pluginIds.contains(id),"enabled, exported restore plugin with existing Cloud permission "+id);
        System.out.println("PASS existing restore services and native Cloud access: "+services.size()+" services, "+pluginIds.size()+" IDs; contacts, messages, calls, launcher, settings, Wi-Fi, clock, blocklist, files and wallpaper");
        Class<?> gson=loader.loadClass("com.google.gson.Gson");Object parser=gson.getConstructor().newInstance();
        for(int region=1;region<=3;region++) {
            String json="{\"name\":\"fixture\",\"supportArea\":"+region+"}";
            Object value=gson.getMethod("fromJson",String.class,Class.class).invoke(parser,json,module);
            check(((Boolean)supported.invoke(area,value))==(region!=3),"native area eligibility retained "+region);
        }
        SharedPreferences visibility=context.getSharedPreferences("com.heytap.cloudfeature_status",0);
        visibility.edit().putBoolean("key_home_backup",true).putString("sentinel","preserve").commit();
        IshtarAppFixes.cloudUi(context);
        check(Boolean.FALSE.equals(loader.loadClass("qj.a").getMethod("a",Context.class,String.class).invoke(null,context,"key_home_find_device")),"native Find My visibility gate");
        check(visibility.getBoolean("key_home_backup",false)&&visibility.getString("sentinel","").equals("preserve"),"backup visibility and unrelated settings preserved");
        for(String name:new String[]{"com.cloud.base.commonsdk.backup.restore.DeviceRestoreSelectionPageActivity","com.heytap.cloud.backup.activity.BackupPackageListActivity","com.oplus.backup.sdk.component.BRPluginService","com.oplus.brengine.core.j"})Class.forName(name,false,loader);
        System.out.println("PASS actual CN Cloud APIs and fallback configuration: "+opts.size()+" groups, "+modules+" modules, native region checks, restore entry points and independent Find My visibility");
        System.exit(0);
    }
}
