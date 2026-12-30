/** Resolve rebuilt sensor consumers on ART without starting any service. */
public final class SensorFrameworkCheck {
    private static Class<?> load(String name, String method) throws Exception {
        Class<?> cls = Class.forName(name, false, SensorFrameworkCheck.class.getClassLoader());
        boolean found = false;
        for (java.lang.reflect.Method candidate : cls.getDeclaredMethods())
            if (method.equals(candidate.getName())) found = true;
        if (!found) throw new AssertionError(name + " missing " + method);
        System.out.println("RESOLVED " + name + " " + method);
        return cls;
    }
    public static void main(String[] args) throws Exception {
        load("com.android.server.hans.device.DeviceMonitor", "registerStationarySensor");
        load("com.android.server.display.feature.ambience.events.delegate.SensorDelegate", "registerSensorForType");
        load("com.android.server.display.color.control.OplusColorAmbientAdapter", "registerSensorIfAvailable");
        load("com.android.server.display.config.device.OplusDisplayDeviceConfig", "init");
        System.out.println("PASS ART resolution of rebuilt sensor and brightness consumers");
    }
}
