import android.content.Context;
import android.hardware.ConsumerIrManager;
import android.os.Looper;
import dalvik.system.PathClassLoader;

/** Resolve the real CN client and inspect the IR service without transmitting. */
public final class IRRuntimeCheck {
    public static void main(String[] args) throws Exception {
        Looper.prepareMainLooper();
        Class<?> shared=Class.forName("com.android.internal.os.ApplicationSharedMemory");
        shared.getMethod("setInstance",shared).invoke(null,shared.getMethod("create").invoke(null));
        Class<?> activity=Class.forName("android.app.ActivityThread");
        Object thread=activity.getMethod("systemMain").invoke(null);
        Context context=(Context)activity.getMethod("getSystemContext").invoke(thread);
        if (!context.getPackageManager().hasSystemFeature("android.hardware.consumerir"))
            throw new AssertionError("Missing consumer IR feature");
        ConsumerIrManager ir=(ConsumerIrManager)context.getSystemService(Context.CONSUMER_IR_SERVICE);
        if (ir==null || !ir.hasIrEmitter()) throw new AssertionError("IR HAL does not report an emitter");
        ConsumerIrManager.class.getMethod("transmit",int.class,int[].class);
        ClassLoader client=new PathClassLoader(args[0],IRRuntimeCheck.class.getClassLoader());
        for (String name:new String[]{"com.oplus.consumerIRApp.navigation.IrApplication",
                "com.oplus.consumerIRApp.navigation.HomeActivity",
                "com.oplus.consumerIRApp.sdkSeal.KuKongAbility"}) {
            Class<?> type=Class.forName(name,false,client);
            System.out.println("IR resolved "+name+" methods="+type.getDeclaredMethods().length);
        }
        Class.forName("com.oplus.consumerIRApp.sdkSeal.KuKongAbility",false,client)
            .getDeclaredMethod("a0",int.class,int[].class);
        System.out.println("PASS CN IR client resolution, consumer_ir service and Xiaomi emitter; no IR transmission");
        System.exit(0);
    }
}
