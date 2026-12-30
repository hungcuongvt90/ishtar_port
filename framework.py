"""Reuse the existing enrollment UI, fingerprint helpers and CN launcher integration."""
import io
import os
import subprocess
import zipfile
from pathlib import Path
from images import Image
from color import BASE
from superimg import Original
from checks import Checks, require
from java_sources import source_path

_SERVICES = '210f1d2cf7e585d3235a7cd3a4db917c7288d6b4932a5f0171122d2da5d64810'
SOURCE = {
    'gl': {'services': _SERVICES, 'oplus-services': '4c6074b77a040b08e5d4cd30028c14db2d5cd37fd0fd731681e630dafe313389'},
    'cn': {'services': _SERVICES, 'oplus-services': '71d191692d32ac4d59b1813fa93f6d776c94028a3b37018db78e3bf8e0549f6b'},
}


# Only the non-SDK surface the enrollment engine needs, declared exactly as
# framework.jar declares it. Public graphics APIs come from the platform SDK.
# Only the engine and panel classes are merged into the runtime DEX files.
STUBS = {
    'android/os/SystemProperties.java': """package android.os;
public class SystemProperties {
    public static String get(String key) { return null; }
}
""",
    'android/os/HwBinder.java': """package android.os;
public class HwBinder {
    public static IHwBinder getService(String iface, String name) throws Exception { return null; }
}
""",
    'android/os/IHwBinder.java': """package android.os;
public interface IHwBinder {
    void transact(int code, HwParcel request, HwParcel reply, int flags) throws Exception;
}
""",
    'android/os/HwParcel.java': """package android.os;
public class HwParcel {
    public HwParcel() {}
    public void writeInterfaceToken(String iface) {}
    public void writeInt32(int value) {}
    public int readInt32() { return 0; }
    public void verifySuccess() {}
    public void releaseTemporaryStorage() {}
    public void release() {}
}
""",
    'android/util/Log.java': """package android.util;
public final class Log {
    public static int i(String tag, String message) { return 0; }
    public static int e(String tag, String message) { return 0; }
    public static int e(String tag, String message, Throwable error) { return 0; }
}
""",
    'android/view/SurfaceControl.java': """package android.view;
public class SurfaceControl {
    public void release() {}
    public static class Builder {
        public Builder setName(String name) { return this; }
        public Builder setBufferSize(int width, int height) { return this; }
        public Builder setFormat(int format) { return this; }
        public SurfaceControl build() { return null; }
    }
    public static class Transaction implements AutoCloseable {
        public Transaction() {}
        public Transaction setLayerStack(SurfaceControl control, int stack) { return this; }
        public Transaction setLayer(SurfaceControl control, int layer) { return this; }
        public Transaction setPosition(SurfaceControl control, float x, float y) { return this; }
        public Transaction show(SurfaceControl control) { return this; }
        public void apply() {}
        public void close() {}
    }
}
""",
    'android/view/Surface.java': """package android.view;
import android.graphics.Canvas;
import android.graphics.Rect;
public class Surface {
    public Surface(SurfaceControl control) {}
    public Canvas lockCanvas(Rect dirty) { return null; }
    public void unlockCanvasAndPost(Canvas canvas) {}
    public boolean isValid() { return true; }
    public void release() {}
}
""",

}


def android_jar():
    from framework_base import sdk
    return sdk().parents[1]/'platforms/android-37.0/android.jar'


def panel(work, cp, source):
    from framework_base import sdk, sha, check_dex
    require(sha(source) == '888df0c1bcf3fa6d07d4d5d56ac54f726d862293e21980b94276f0d397ab517c',
            'Unexpected color service source')
    root = work/'panel'
    root.mkdir(exist_ok=True)
    stub = root/'DisplayTransformManager.java'
    stub.write_text('package com.android.server.display.color; public class DisplayTransformManager {'
                    'public void setColorMatrix(int level, float[] matrix) {} public boolean setColorMode(int mode,float[] night,float[] dim,int gamut) {return true;} }')
    subprocess.run(['javac','--release','8','-Xlint:-options','-g:none','-cp',android_jar(),
                    '-d',root,stub,source_path('IshtarPanel.java', root)],check=True)
    subprocess.run([sdk()/'d8','--release','--min-api','28','--no-desugaring','--output',root,
                    root/'com/android/server/display/color/IshtarPanel.class'],check=True)
    before = root/'before.dex'
    after = root/'after.dex'
    before.write_bytes(source)
    after.unlink(missing_ok=True)
    subprocess.run(['java','-Xmx1700m','-cp',str(work)+os.pathsep+cp,'PanelHooks',
                    before,root/'classes.dex',after],check=True)
    data = after.read_bytes()
    check_dex(data)
    subprocess.run([sdk()/'dexdump','-c',after],check=True)
    return data


def engine(work):
    from framework_base import D8, sdk, sha
    tools = sdk()
    require(sha((tools/'lib/d8.jar').read_bytes()) == D8, 'Unexpected Android D8 revision')
    root = work/'fod'
    classes = root/'classes'
    classes.mkdir(parents=True, exist_ok=True)
    sources = []
    for name, body in STUBS.items():
        path = root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        sources.append(str(path))
    sources.append(str(source_path('IshtarFodEngine.java', root)))
    subprocess.run(['javac','--release','8','-Xlint:-options','-g:none','-cp',android_jar(),'-d',str(classes),*sources],check=True)
    built = sorted((classes/'com/android/server').glob('*.class'))
    require([p.name for p in built] == ['IshtarFodEngine$Session.class','IshtarFodEngine.class'],
            'Unexpected enrollment engine classes')
    out = root/'dex'
    out.mkdir(exist_ok=True)
    subprocess.run([str(tools/'d8'),'--release','--min-api','28','--no-desugaring','--output',str(out),
                    *map(str,built)],check=True)
    return out/'classes.dex'


def classpath():
    sdk = Path(os.environ.get('ANDROID_SDK_ROOT') or os.environ['ANDROID_HOME'])
    jars = sdk/'cmdline-tools/latest/lib/external'
    return os.pathsep.join(str(next(jars.rglob(pattern))) for pattern in
                           ['smali-dexlib2-*.jar','guava-*-jre.jar'])


def prepare(stage, region):
    new = Image(stage/region/'system.img')
    old = Original(BASE[region]).image('system')
    tmp = stage/region/'framework'
    tmp.mkdir(exist_ok=True)
    cp = classpath()
    subprocess.run(['javac','-cp',cp,'-d',tmp,source_path('IshtarHooks.java', tmp),
                    source_path('PanelHooks.java', tmp)],check=True)
    def merge(name):
        from framework_base import ENROLLMENT, INPUTS, sha
        path = '/system/framework/' + name + '.jar'
        data = new[path].read()
        require(sha(data) == SOURCE[region][name], 'Unexpected '+region+' framework donor '+name)
        for label, raw in [('old',old[path].read()),('new',data)]:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                (tmp/(name+'.'+label+'.dex')).write_bytes(z.read('classes.dex'))
        target = tmp/(name+'.dex')
        target.unlink(missing_ok=True)
        extra = [str(engine_dex)] if engine_dex is not None and name == 'services' else []
        subprocess.run(['java','-Xmx1700m','-cp',str(tmp)+os.pathsep+cp,'IshtarHooks',tmp/(name+'.new.dex'),
                        tmp/(name+'.old.dex'),target,name,region,*extra],check=True)
        with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(tmp/(name+'.jar'),'w') as out:
            for info in src.infolist():
                if info.filename.upper().endswith(('.RSA','.DSA','.SF','.EC')):
                    raise ValueError('Signed JAR requires release keys')
                payload = target.read_bytes() if info.filename == 'classes.dex' else src.read(info)
                if extra and info.filename == 'classes2.dex':
                    payload = panel(tmp, cp, payload)
                out.writestr(info,payload)
        with zipfile.ZipFile(tmp/(name+'.jar')) as z:
            if z.testzip() or z.read('classes.dex')[:8] != (tmp/(name+'.new.dex')).read_bytes()[:8]:
                raise ValueError('Rebuilt dex verification failed')
        expected = ENROLLMENT[region] if name == 'services' else INPUTS[region][name][0]
        require(sha((tmp/(name+'.jar')).read_bytes()) == expected, 'Unrecognized merge output '+name+' '+sha((tmp/(name+'.jar')).read_bytes()))

    checks = Checks()
    # The engine is Global-only. CN keeps its pinned services.jar byte for byte.
    engine_dex = checks.run('compile FOD engine', engine, tmp) if region == 'gl' else None
    for name in ('services','oplus-services'):
        needs = ('compile FOD engine',) if region == 'gl' and name == 'services' else ()
        checks.run(name, merge, name, needs=needs)
    checks.finish()


if __name__ == '__main__':
    import sys
    prepare(Path(sys.argv[2]),sys.argv[1])
