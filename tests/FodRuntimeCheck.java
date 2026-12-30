// Run with app_process in a short-lived shell VM. No sensor or UI operation.
import java.lang.reflect.*;
public class FodRuntimeCheck {
    public static void main(String[] args) throws Exception {
        Class<?> engine = Class.forName("com.android.server.IshtarFodEngine");
        Field lock = engine.getDeclaredField("LOCK");
        lock.setAccessible(true);
        Method arm = engine.getDeclaredMethod("arm");
        arm.setAccessible(true);
        Method now = engine.getDeclaredMethod("now");
        now.setAccessible(true);
        now.invoke(null);
        synchronized (lock.get(null)) { arm.invoke(null); }
        Field worker = engine.getDeclaredField("watchdog");
        worker.setAccessible(true);
        if (!((Thread)worker.get(null)).isAlive()) throw new AssertionError("watchdog");
        System.out.println("ART class initialization, clock and watchdog passed");
    }
}
