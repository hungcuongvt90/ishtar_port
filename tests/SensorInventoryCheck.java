package android.hardware;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;

/** Short read-only inventory and registration audit in a disposable shell process. */
public final class SensorInventoryCheck {
    public static void main(String[] args) {
        try {
            Looper.prepareMainLooper();
            Class<?> memory = Class.forName("com.android.internal.os.ApplicationSharedMemory");
            memory.getMethod("setInstance", memory).invoke(null, memory.getMethod("create").invoke(null));
            Class<?> at = Class.forName("android.app.ActivityThread");
            Object thread = at.getMethod("systemMain").invoke(null);
            Context base = (Context)at.getMethod("getSystemContext").invoke(thread);
            Context context = base.createPackageContext("com.android.shell", 0);
            final SensorManager manager = (SensorManager)context.getSystemService(Context.SENSOR_SERVICE);
            final List<Sensor> sensors = manager.getSensorList(Sensor.TYPE_ALL);
            final Map<Sensor, JSONObject> rows = new IdentityHashMap<>();
            final Map<Sensor, Integer> counts = new IdentityHashMap<>();
            final SensorEventListener listener = new SensorEventListener() {
                public void onAccuracyChanged(Sensor sensor, int accuracy) {}
                public void onSensorChanged(SensorEvent event) {
                    counts.put(event.sensor, counts.containsKey(event.sensor) ? counts.get(event.sensor) + 1 : 1);
                }
            };
            final TriggerEventListener trigger = new TriggerEventListener() {
                public void onTrigger(TriggerEvent event) { counts.put(event.sensor, 1); }
            };
            Handler handler = new Handler(Looper.getMainLooper());
            for (Sensor sensor : sensors) {
                JSONObject row = new JSONObject();
                row.put("type", sensor.getType());
                row.put("string_type", sensor.getStringType());
                row.put("name", sensor.getName());
                row.put("wakeup", sensor.isWakeUpSensor());
                row.put("mode", sensor.getReportingMode());
                rows.put(sensor, row);
                if ("android.sensor.dynamic_sensor_meta".equals(sensor.getStringType())) {
                    row.put("registration", "metadata");
                    continue;
                }
                try {
                    boolean ok = sensor.getReportingMode() == Sensor.REPORTING_MODE_ONE_SHOT
                            ? manager.requestTriggerSensor(trigger, sensor)
                            : manager.registerListener(listener, sensor, 200000, handler);
                    row.put("registration", ok);
                } catch (RuntimeException error) {
                    row.put("registration", false);
                    row.put("error", error.toString());
                }
            }
            handler.postDelayed(new Runnable() { public void run() {
                try {
                    manager.unregisterListener(listener);
                    for (Sensor sensor : sensors)
                        if (sensor.getReportingMode() == Sensor.REPORTING_MODE_ONE_SHOT)
                            manager.cancelTriggerSensor(trigger, sensor);
                    JSONArray inventory = new JSONArray();
                    for (Sensor sensor : sensors) {
                        JSONObject row = rows.get(sensor);
                        row.put("events", counts.containsKey(sensor) ? counts.get(sensor) : 0);
                        inventory.put(row);
                    }
                    if (manager.getSensorList(Sensor.TYPE_ALL).size() != sensors.size())
                        throw new AssertionError("Sensor inventory changed during probe");
                    System.out.println("INVENTORY|" + inventory.toString());
                    System.out.println("PASS complete sensor inventory, registration attempts and cleanup");
                    System.exit(0);
                } catch (Throwable error) { error.printStackTrace(); System.exit(1); }
            }}, 10000);
            Looper.loop();
        } catch (Throwable error) { error.printStackTrace(); System.exit(1); }
    }
}
