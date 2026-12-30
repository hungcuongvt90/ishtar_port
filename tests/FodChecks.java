package com.android.server;

import android.os.HwBinder;
import android.os.SystemProperties;
import android.view.Surface;
import android.view.SurfaceControl;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Objects;
import java.util.function.LongSupplier;

/** Host-only checks for the optical engine. No Android service is reachable here. */
final class FodChecks {
    private static final Object CLIENT = new Object();
    private static void startEnroll() {
        IshtarFodEngine.beforeStart(CLIENT);
        IshtarFodEngine.onEnrollStart(CLIENT);
    }
    private static void startAuth() {
        IshtarFodEngine.beforeStart(CLIENT);
        IshtarFodEngine.onAuthStart(CLIENT);
    }
    private static void checkLifecycle() {
        reset();
        settings();
        IshtarFodEngine.beforeStart(CLIENT);
        IshtarFodEngine.onEnrollError(CLIENT);
        IshtarFodEngine.onEnrollStart(CLIENT);
        IshtarFodEngine.beforeStart(CLIENT);
        IshtarFodEngine.onAuthError(CLIENT);
        IshtarFodEngine.onAuthStart(CLIENT);
        expect();
        startAuth();
        IshtarFodEngine.afterAuth(CLIENT, false);
        IshtarFodEngine.afterAuth(new Object(), true);
        expect("4/3", "7/0", "1/1");
        IshtarFodEngine.afterAuth(CLIENT, true);
        expect("4/3", "7/0", "1/1", "4/4", "1/0");
        equal(Surface.released, 1);
    }
    private static long clock = 1_000_000_000L;
    private static final LongSupplier TIME = () -> clock;

    private static void equal(Object a, Object b) {
        if (!Objects.equals(a, b)) throw new AssertionError(a + " != " + b);
    }

    private static List<String> commands() {
        return new ArrayList<>(HwBinder.commands);
    }

    private static void expect(String... values) {
        equal(commands(), Arrays.asList(values));
    }

    private static void reset() {
        // Close any session a previous check deliberately left behind before
        // clearing the recording counters.
        IshtarFodEngine.onEnrollStop(CLIENT);
        IshtarFodEngine.onAuthStop(CLIENT);
        HwBinder.commands.clear();
        HwBinder.reject.clear();
        HwBinder.denied = false;
        SurfaceControl.created = 0;
        SurfaceControl.released = 0;
        Surface.released = 0;
        Surface.valid = true;
        Surface.icons = Surface.scans = 0;
        Surface.failDraw = false;
        SystemProperties.values.clear();
        SystemProperties.values.put("ro.product.odm.device", "ishtar");
        SystemProperties.values.put("persist.vendor.sys.fp.vendor", "goodix_fod");
        SystemProperties.values.put("ro.hardware.fp.fod", "true");
        SystemProperties.values.put("ro.hardware.fp.fod.touch.ctl.version", "2.0");
        SystemProperties.values.put("persist.vendor.sys.fp.fod.location.X_Y", "597,2418");
        SystemProperties.values.put("persist.vendor.sys.fp.fod.size.width_height", "246,246");
        clock = 1_000_000_000L;
    }

    private static int count(String value) {
        int total = 0;
        for (String command : HwBinder.commands) if (command.equals(value)) total++;
        return total;
    }

    private static void settings() {
        IshtarFodEngine.nano = TIME;
    }

    private static void checkIndicator() {
        reset();
        settings();
        startAuth();
        equal(Surface.icons, 1);
        IshtarFodEngine.onAcquired(new Object(), 6, 22);
        IshtarFodEngine.onAcquired(CLIENT, 6, 20);
        IshtarFodEngine.onAcquired(CLIENT, 0, 22);
        equal(Surface.scans, 0);
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        equal(Surface.scans, 1);
        IshtarFodEngine.onAcquired(CLIENT, 6, 23);
        equal(Surface.icons, 2);
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        IshtarFodEngine.afterAuth(CLIENT, false);
        equal(Surface.icons, 3);
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        clock += 1_600_000_000L;
        IshtarFodEngine.sweep();
        equal(Surface.icons, 4);
        equal(Surface.scans, 3);
        Surface.failDraw = true;
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        Surface.failDraw = false;
        expect("4/3", "7/0", "1/1");
        IshtarFodEngine.afterAuth(CLIENT, true);
        IshtarFodEngine.onAcquired(CLIENT, 6, 23);
        equal(Surface.icons, 4);
        equal(Surface.released, 1);
        reset();
        startEnroll();
        IshtarFodEngine.onAcquired(CLIENT, 6, 22);
        IshtarFodEngine.onEnrollResult(CLIENT, 7);
        equal(Surface.icons, 2);
        equal(Surface.scans, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
    }

    private static void checkEnrollment() {
        reset();
        settings();
        startEnroll();
        expect("4/1", "7/0", "1/1");
        equal(SurfaceControl.created, 1);
        equal(SurfaceControl.released, 0);
        equal(SurfaceControl.name, "gxzw_anim");
        equal(SurfaceControl.width, 246);
        equal(SurfaceControl.height, 246);
        equal(SurfaceControl.x, 597f);
        equal(SurfaceControl.y, 2418f);
        IshtarFodEngine.onEnrollResult(CLIENT, 2);
        expect("4/1", "7/0", "1/1");
        IshtarFodEngine.onEnrollResult(CLIENT, 0);
        expect("4/1", "7/0", "1/1", "4/2", "1/0");
        equal(Surface.released, 1);
        equal(SurfaceControl.released, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
        IshtarFodEngine.onEnrollError(CLIENT);
        expect("4/1", "7/0", "1/1", "4/2", "1/0");
    }

    private static void checkAuthentication() {
        reset();
        settings();
        startAuth();
        expect("4/3", "7/0", "1/1");
        startAuth();
        expect("4/3", "7/0", "1/1");
        IshtarFodEngine.onAuthStop(CLIENT);
        expect("4/3", "7/0", "1/1", "4/4", "1/0");
        equal(Surface.released, 1);
        IshtarFodEngine.onAuthStop(CLIENT);
        expect("4/3", "7/0", "1/1", "4/4", "1/0");
    }

    private static void checkHandover() {
        reset();
        settings();
        startEnroll();
        startAuth();
        expect("4/1", "7/0", "1/1", "4/2", "1/0", "4/3", "7/0", "1/1");
        equal(SurfaceControl.created, 2);
        equal(Surface.released, 1);
        IshtarFodEngine.onAuthError(CLIENT);
        expect("4/1", "7/0", "1/1", "4/2", "1/0", "4/3", "7/0", "1/1", "4/4", "1/0");
    }

    private static void checkStaleStop() {
        reset();
        settings();
        startEnroll();
        // A stop callback from the other client must not close enrollment.
        IshtarFodEngine.onAuthStop(CLIENT);
        IshtarFodEngine.onAuthError(CLIENT);
        expect("4/1", "7/0", "1/1");
        equal(Surface.released, 0);
        IshtarFodEngine.onEnrollStop(CLIENT);
        expect("4/1", "7/0", "1/1", "4/2", "1/0");
        equal(Surface.released, 1);
    }

    private static void checkStartFailure() {
        reset();
        settings();
        HwBinder.reject.add("4/3");
        startAuth();
        expect("4/3");
        equal(Surface.released, 1);
        equal(SurfaceControl.released, 1);
        HwBinder.reject.clear();
        HwBinder.commands.clear();
        startAuth();
        expect("4/3", "7/0", "1/1");
        IshtarFodEngine.onAuthStop(CLIENT);
        expect("4/3", "7/0", "1/1", "4/4", "1/0");
    }

    private static void checkReadinessFailure() {
        reset();
        settings();
        HwBinder.reject.add("1/1");
        startEnroll();
        expect("4/1", "7/0", "1/1", "4/2");
        equal(Surface.released, 1);
        equal(SurfaceControl.released, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
        expect("4/1", "7/0", "1/1", "4/2");
    }

    private static void checkStopFailureStillReleases() {
        reset();
        settings();
        HwBinder.reject.add("4/2");
        startEnroll();
        IshtarFodEngine.onEnrollStop(CLIENT);
        expect("4/1", "7/0", "1/1", "4/2", "1/0");
        equal(Surface.released, 1);
        equal(SurfaceControl.released, 1);
        equal(IshtarFodEngine.supported(), true);
        startEnroll();
        expect("4/1", "7/0", "1/1", "4/2", "1/0", "4/1", "7/0", "1/1");
    }

    private static void checkUnsupportedDevice() {
        reset();
        settings();
        for (String device : new String[]{"ishtar", "ishtar"}) {
            SystemProperties.values.put("ro.product.odm.device", device);
        }
        SystemProperties.values.remove("persist.vendor.sys.fp.vendor");
        startEnroll();
        startAuth();
        expect();
        equal(SurfaceControl.created, 0);
        for (String[] pair : new String[][]{{"ro.product.odm.device", "OP627CL1"},
                {"persist.vendor.sys.fp.vendor", "other"}, {"ro.hardware.fp.fod", "false"},
                {"ro.hardware.fp.fod.touch.ctl.version", "1.0"}}) {
            reset();
            settings();
            SystemProperties.values.put(pair[0], pair[1]);
            startAuth();
            expect();
        }
    }

    private static void checkBadGeometry() {
        for (String[] pair : new String[][]{{"persist.vendor.sys.fp.fod.size.width_height", "246,248"},
                {"persist.vendor.sys.fp.fod.size.width_height", "0,0"},
                {"persist.vendor.sys.fp.fod.size.width_height", "246"},
                {"persist.vendor.sys.fp.fod.size.width_height", "-246,246"},
                {"persist.vendor.sys.fp.fod.size.width_height", "wide,tall"},
                {"persist.vendor.sys.fp.fod.location.X_Y", "597"},
                {"persist.vendor.sys.fp.fod.location.X_Y", "597,-2418"}}) {
            reset();
            settings();
            SystemProperties.values.put(pair[0], pair[1]);
            startEnroll();
            expect();
            equal(SurfaceControl.created, 0);
        }
    }

    private static void checkDeniedBinder() {
        reset();
        settings();
        HwBinder.denied = true;
        startEnroll();
        expect();
        equal(Surface.released, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
        expect();
    }

    private static void checkWatchdogs() {
        reset();
        settings();
        startEnroll();
        clock += 179_000_000_000L;
        IshtarFodEngine.sweep();
        equal(count("4/2"), 0);
        clock += 2_000_000_000L;
        IshtarFodEngine.sweep();
        equal(count("4/2"), 1);
        equal(Surface.released, 1);
        IshtarFodEngine.onEnrollStop(CLIENT);
        equal(count("4/2"), 1);

        reset();
        settings();
        startAuth();
        clock += 899_000_000_000L;
        IshtarFodEngine.sweep();
        equal(count("4/4"), 0);
        clock += 2_000_000_000L;
        IshtarFodEngine.sweep();
        equal(count("4/4"), 1);
        equal(Surface.released, 1);

        reset();
        settings();
        startEnroll();
        for (int step = 0; step < 12; step++) {
            clock += 80_000_000_000L;
            IshtarFodEngine.onEnrollResult(CLIENT, 3);
        }
        IshtarFodEngine.sweep();
        equal(count("4/2"), 1);
        equal(Surface.released, 1);
    }

    public static void main(String[] args) {
        checkLifecycle();
        checkIndicator();
        checkEnrollment();
        checkAuthentication();
        checkHandover();
        checkStaleStop();
        checkStartFailure();
        checkReadinessFailure();
        checkStopFailureStillReleases();
        checkUnsupportedDevice();
        checkBadGeometry();
        checkDeniedBinder();
        checkWatchdogs();
        for (String line : android.util.Log.lines) {
            if (line.startsWith("e engine stopped") || line.startsWith("e unexpected")) {
                throw new AssertionError("unexpected log " + line);
            }
        }
        System.out.println("fod engine checks passed " + Arrays.toString(HwBinder.commands.toArray()));
    }
}
