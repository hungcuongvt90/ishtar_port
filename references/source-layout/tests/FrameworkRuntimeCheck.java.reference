/** Verify ART can resolve the rebuilt service and both complete client method tables.
 * No service, sensor, constructor or UI operation is invoked.
 */
public final class FrameworkRuntimeCheck {
    private static Class<?> load(String name) throws Exception {
        Class<?> cls = Class.forName("com.android.server."+name, false, FrameworkRuntimeCheck.class.getClassLoader());
        System.out.println(name + " resolved " + cls.getDeclaredMethods().length + " methods");
        return cls;
    }
    public static void main(String[] args) throws Exception {
        load("display.color.ColorDisplayService").getDeclaredMethod("onDisplayColorModeChanged", int.class);
        Class<?> manager = load("display.color.DisplayTransformManager");
        manager.getDeclaredMethod("setColorMatrix", int.class, float[].class);
        load("display.color.IshtarPanel").getDeclaredMethod("configure", android.content.Context.class, manager, int.class);
        load("IshtarFodEngine").getDeclaredMethod("onAcquired", Object.class, int.class, int.class);
        for (String client : new String[]{"FingerprintAuthenticationClient", "FingerprintEnrollClient"}) {
            Class<?> c = load("biometrics.sensors.fingerprint.aidl." + client);
            c.getDeclaredMethod("onAcquired", int.class, int.class);
            c.getDeclaredMethod("onAcquired$ishtar", int.class, int.class);
        }
        System.out.println("ART service and client methods resolved");
    }
}
