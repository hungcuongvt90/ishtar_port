package android.app;

import android.content.Context;
import android.hardware.*;
import android.os.*;
import java.util.*;

/** Read-only short sensor sample in a disposable ADB shell process. */
public final class SensorRuntimeCheck {
    public static void main(String[] args) {
        try {
            Looper.prepareMainLooper();
            Class<?> mem=Class.forName("com.android.internal.os.ApplicationSharedMemory");
            mem.getMethod("setInstance",mem).invoke(null,mem.getMethod("create").invoke(null));
            Class<?> at=Class.forName("android.app.ActivityThread");
            Object thread=at.getMethod("systemMain").invoke(null);
            Context base=(Context)at.getMethod("getSystemContext").invoke(thread);
            Context context=base.createPackageContext("com.android.shell",0);
            SensorManager manager=(SensorManager)context.getSystemService(Context.SENSOR_SERVICE);
            Handler handler=new Handler(Looper.getMainLooper());
            Set<String> types=new HashSet<>(Arrays.asList("android.sensor.light","android.sensor.proximity",
                    "xiaomi.sensor.back_lux","xiaomi.sensor.front_cct","xiaomi.sensor.back_cct","xiaomi.sensor.dual_cct",
                    "xiaomi.sensor.ambientlight.factory","xiaomi.sensor.back_lux_strm",
                    "xiaomi.sensor.ambientlight.raw"));
            Map<String,Long> last=new HashMap<>();
            SensorEventListener listener=new SensorEventListener() {
                public void onAccuracyChanged(Sensor sensor,int accuracy) {}
                public void onSensorChanged(SensorEvent event) {
                    String key=event.sensor.getStringType();
                    long now=SystemClock.elapsedRealtime();
                    if(now-last.getOrDefault(key,0L)<500)return;
                    last.put(key,now);
                    System.out.println("EVENT|"+now+"|"+key+"|"+Arrays.toString(event.values)+"|timestamp="+event.timestamp);
                }
            };
            for(Sensor sensor:manager.getSensorList(Sensor.TYPE_ALL)) {
                System.out.println("SENSOR|"+sensor.getType()+"|"+sensor.getStringType()+"|"+sensor.getName()+"|wake="+sensor.isWakeUpSensor()+"|mode="+sensor.getReportingMode());
                if(types.contains(sensor.getStringType()) && !sensor.isWakeUpSensor()) {
                    boolean ok=manager.registerListener(listener,sensor,200000,handler);
                    System.out.println("REGISTER|"+sensor.getStringType()+"|"+ok);
                }
            }
            handler.postDelayed(new Runnable() {
                public void run() {
                    manager.unregisterListener(listener);
                    System.out.println("COMPLETE|unregistered");
                    System.exit(0);
                }
            },args.length==0?30000:Math.min(300000,Math.max(1000,Integer.parseInt(args[0]))));
            Looper.loop();
        } catch(Throwable e){e.printStackTrace();System.exit(1);}
    }
}
