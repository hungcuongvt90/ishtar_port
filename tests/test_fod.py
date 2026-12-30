"""Host checks for the Global fingerprint engine and its hooks. No device is used."""
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

SRC = Path(__file__).resolve().parent.parent

# Recording stand-ins for the exact surface the engine uses. A signature that
# drifts from the build stubs in framework.STUBS fails compilation here.
API = {
    'android/os/SystemProperties.java': '''package android.os;
import java.util.HashMap;
public class SystemProperties {
    public static final HashMap<String,String> values = new HashMap<>();
    public static String get(String key) {
        if (key == null) throw new NullPointerException("key");
        return values.get(key);
    }
}
''',
    'android/os/IHwBinder.java': '''package android.os;
public interface IHwBinder {
    void transact(int code, HwParcel request, HwParcel reply, int flags) throws Exception;
}
''',
    'android/os/HwParcel.java': '''package android.os;
public class HwParcel {
    public int code;
    public int value;
    public int reply;
    private int writes;
    public void writeInterfaceToken(String iface) {}
    public void writeInt32(int written) {
        if (writes++ == 0) code = written; else value = written;
    }
    public int readInt32() { return reply; }
    public void verifySuccess() {}
    public void releaseTemporaryStorage() {}
    public void release() {}
}
''',
    'android/os/HwBinder.java': '''package android.os;
import java.util.ArrayList;
import java.util.List;
public class HwBinder {
    public static final List<String> commands = new ArrayList<>();
    public static final List<String> reject = new ArrayList<>();
    public static boolean denied;
    public static IHwBinder getService(String iface, String name) throws Exception {
        if (!"vendor.xiaomi.hardware.fingerprintextension@1.0::IXiaomiFingerprint".equals(iface)
                || !"default".equals(name)) throw new AssertionError(iface + " " + name);
        if (denied) throw new SecurityException("denied");
        return new IHwBinder() {
            public void transact(int code, HwParcel request, HwParcel reply, int flags) {
                String key = request.code + "/" + request.value;
                commands.add(key);
                reply.reply = reject.contains(key) ? 1 : 0;
            }
        };
    }
}
''',
    'android/util/Log.java': '''package android.util;
import java.util.ArrayList;
import java.util.List;
public final class Log {
    public static final List<String> lines = new ArrayList<>();
    public static int i(String tag, String message) { lines.add("i " + tag + " " + message); return 0; }
    public static int e(String tag, String message) { lines.add("e " + tag + " " + message); return 0; }
    public static int e(String tag, String message, Throwable error) {
        lines.add("e " + tag + " " + message); return 0;
    }
}
''',
    'android/view/SurfaceControl.java': '''package android.view;
public class SurfaceControl {
    public static int created;
    public static int released;
    public static String name;
    public static int width;
    public static int height;
    public static int format;
    public static float x;
    public static float y;
    public void release() { released++; }
    public static class Builder {
        private String surfaceName;
        private int bufferWidth;
        private int bufferHeight;
        public Builder setName(String value) { surfaceName = value; return this; }
        public Builder setBufferSize(int w, int h) { bufferWidth = w; bufferHeight = h; return this; }
        public Builder setFormat(int value) { format = value; return this; }
        public SurfaceControl build() {
            created++;
            name = surfaceName;
            width = bufferWidth;
            height = bufferHeight;
            return new SurfaceControl();
        }
    }
    public static class Transaction implements AutoCloseable {
        public Transaction setLayerStack(SurfaceControl control, int stack) { return this; }
        public Transaction setLayer(SurfaceControl control, int layer) { return this; }
        public Transaction setPosition(SurfaceControl control, float px, float py) {
            x = px; y = py; return this;
        }
        public Transaction show(SurfaceControl control) { return this; }
        public void apply() {}
        public void close() {}
    }
}
''',
    'android/view/Surface.java': '''package android.view;
import android.graphics.Canvas;
import android.graphics.Rect;
public class Surface {
    public static int released;
    public static boolean valid = true;
    public static int icons, scans;
    public static boolean failDraw;
    public Surface(SurfaceControl control) {}
    public Canvas lockCanvas(Rect dirty) {
        if (failDraw) throw new RuntimeException("redraw");
        return new Canvas();
    }
    public void unlockCanvasAndPost(Canvas canvas) {
        if (!canvas.cleared || canvas.saved || canvas.icon == canvas.scan) throw new AssertionError();
        if (canvas.icon) icons++; else scans++;
    }
    public boolean isValid() { return valid; }
    public void release() { released++; }
}
''',
    'android/graphics/Canvas.java': '''package android.graphics;
public class Canvas {
    public boolean cleared, icon, scan, saved;
    public void drawColor(int color, PorterDuff.Mode mode) { cleared = color == 0 && mode == PorterDuff.Mode.CLEAR; }
    public void drawCircle(float cx, float cy, float radius, Paint paint) {
        if (paint.color == -1 && cx == 123 && cy == 123 && radius == 120) scan = true;
    }
    public int save() { saved = true; return 1; }
    public void restoreToCount(int count) { saved = false; }
    public void scale(float x, float y) { if (x != y || x != 2.46f) throw new AssertionError(); }
    public void drawPath(Path p, Paint paint) { icon = p.curves >= 10 && paint.color == -1 && saved; }
}
''',
    'android/graphics/Path.java': '''package android.graphics;
public class Path {
    public int curves;
    public void moveTo(float x, float y) {}
    public void cubicTo(float a, float b, float c, float d, float x, float y) { curves++; }
}
''',
    'android/graphics/Paint.java': '''package android.graphics;
public class Paint {
    public Paint() {}
    public int color;
    public enum Cap { ROUND }
    public enum Style { STROKE }
    public void setStrokeCap(Cap value) {}
    public void setStyle(Style value) {}
    public void setStrokeWidth(float width) {}
    public void setColor(int color) { this.color = color; }
    public void setAntiAlias(boolean flag) {}
}
''',
    'android/graphics/PorterDuff.java': '''package android.graphics;
public class PorterDuff {
    public enum Mode { CLEAR }
}
''',
    'android/graphics/Rect.java': '''package android.graphics;
public class Rect {}
''',
}

from java_sources import source_path, source_text
FOD = 'IshtarFodEngine.java'
HOOKS = 'IshtarHooks.java'


class FodEngineTests(TestCase):
    def test_commands_are_limited_to_the_donor_allow_list(self):
        text = source_text(FOD)
        declared = {'TRANSACTION': 1, 'INDICATOR': 1, 'ENGINE': 4, 'POLICY': 7,
                    'INDICATOR_RELEASE': 0, 'INDICATOR_READY': 1,
                    'ENROLL_START': 1, 'ENROLL_STOP': 2, 'AUTH_START': 3, 'AUTH_STOP': 4,
                    'OPERATION_POLICY': 0}
        for name, value in declared.items():
            self.assertIn('private static final int %s = %d;' % (name, value), text)
        # Five call sites; every one names an allow-listed code and no literal.
        calls = re.findall(r'command\((ENGINE|INDICATOR|POLICY|TRANSACTION), ([^)]+)\)', text)
        self.assertEqual(len(calls), 5)
        for code, value in calls:
            self.assertNotRegex(value, r'[0-9]')
        self.assertEqual(text.count('.transact('), 1)
        self.assertIn('getService(INTERFACE, "default")', text)

    def test_hooks_cover_both_clients_and_keep_originals(self):
        text = source_text(HOOKS)
        for symbol in ('FingerprintEnrollClient;', 'FingerprintAuthenticationClient;',
                       'startHalOperation()V', 'stopHalOperation()V', 'onEnrollResult(',
                       'onError(II)V', '$ishtar'):
            self.assertIn(symbol, text)
        self.assertEqual(text.count('"startHalOperation$ishtar"'), 2)
        self.assertEqual(text.count('"stopHalOperation$ishtar"'), 2)
        self.assertIn('AUTH_PROXY = {"onAuthStart", "onAuthStop", "onAuthError", "afterAuth", "onAcquired"}', text)
        self.assertIn('check(patchedAuth, AUTH_TARGET, AUTH_KEEP, AUTH_PROXY)', text)
        self.assertIn('proxy engine call', text)
        original = text.index('proxy.addInstruction(call(Opcode.INVOKE_VIRTUAL')
        engine = text.index('proxy.addInstruction(call(Opcode.INVOKE_STATIC, ENGINE, proxyName')
        self.assertIn('handleLifecycleAfterAuth(Z)V', text)
        self.assertIn('Opcode.INVOKE_CUSTOM', text)
        self.assertNotIn('System::nanoTime', source_text(FOD))
        self.assertNotIn('IshtarFodEngine::watch', source_text(FOD))
        self.assertLess(original, engine, 'HAL method must run before the vendor engine')

    def test_engine_lifecycle(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            files = []
            for name, body in API.items():
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(body)
                files.append(path)
            subprocess.run(['javac', '--release', '8', '-Xlint:-options', '-g:none', '-d', folder,
                            *files, source_path(FOD, folder), source_path('FodChecks.java', folder)], check=True)
            subprocess.run(['java', '-cp', folder, 'com.android.server.FodChecks'], check=True,
                           stdout=subprocess.DEVNULL)
