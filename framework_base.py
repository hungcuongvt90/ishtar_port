"""Rebuild ishtar telephony and battery integration from the two independently pinned .300 donors."""
import hashlib
import io
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zipfile
import zlib

from checks import Checks, require
from java_sources import source_path

SRC = Path(__file__).resolve().parent
TELEPHONY = 'telephony-common'
BATTERY = 'oplus-services'
PREFIX = '/system/framework/'
BASE = {
    TELEPHONY: ('b3642edac27a0f265e270e1e49f3bcd9abceb39bd3d6b5da1cc5eefd495bdb91',
                '4b823f5ed92471cc69f04dd4cf203d7672aece52142bb0c06dd54a6b7e1a55e4'),
    BATTERY: ('57be8a3cecccb663bc5459745a3d3d3ad7bb9c400af19b0a5ec46208705fcc05',
              '55e3842d1643eb8fcebacf2e51f7c7fa8a85d7f5f93589f57bcb2ac2a96987ad')
}
SERVICES = '9c112ac80237851dac18298af0b7159c823251eff00c6509772caf5f47c2802f'
D8 = 'a26ee56252adcff6752c379ae255a0ad538ebec60189e078ec6855487107637d'
RESULT = {
    TELEPHONY: ('11df48f87f668435db90f0333f2d72310c60352fbd8c268e1cf91609851028b7',
                '5d3a59a8debd41c4b27fc7e992f100503abf1e3932406e374f47b67790130799'),
    BATTERY: ('29721cb1a725d649e0977296cd0b55af5bdb530c9dbc6b81baba4e28b7d6b033',
              '5227a56d84d8752ba097dadef17e6173ffb17209bbb51e8296170e467a88a00c'),
}
TELEPHONY_META = PREFIX + TELEPHONY + '.jar.fsv_meta'
ART_SET = '700b43df806fb2a4eab6841ea8a177dba3172134fe6cbf894ba952722ea58e0f'
TELEPHONY_META_SHA = '1661d84cef02f09d08eab6b302c5a32ee9a8640f23dbdd5f43125d7a14fb0ba4'
CN_BASE = {
    TELEPHONY: ('83fc8308365be88fcbb24fd2a2353e6428e46653eb298d8f74adbcb342da3362',
                'a8cd002d55df3300ed77e5b78a495825cc07d665c85676ca1be05a1d55408d80'),
    BATTERY: ('ffc7acc72330314f6ad888d71d31d31054af07830a5e5ec8a4b279667e71d6b1',
              'fa19523984e7f90d349e6218fea77cd37c5f2c5347ea948663ec7fdafd862de5'),
}
CN_RESULT = {
    TELEPHONY: ('b4e5e3bb34d54d1121c6e2ae73164a57d7de31e480dec3be10859b7107d11985',
                '6fc9d357663be771de0309864294f3fec3365ea6823da63bb9e82670cef3b428'),
    BATTERY: ('f594e3b14e8816db56eafc6ad654b2d6e2033bcfac07609a8df8ccb08e33c293',
              '485fed76eaae3abcd51e1ed51b6d8a54cf7ffe6894ec48b03419672db68d5269'),
}
INPUTS = {'gl': BASE, 'cn': CN_BASE}
OUTPUTS = {'gl': RESULT, 'cn': CN_RESULT}
ENROLLMENT = {'gl': SERVICES, 'cn': 'd526cfadef1d326595bffcac0f2dacb0fbb698b7f2c1eed161b34cb512bd2692'}
# CN also ships arm and oplus/arm64 components, including links to shared VDEX files.
BOOT_IMAGES = {
    'gl': (192, ART_SET, TELEPHONY_META_SHA),
    'cn': (480, '062c60b10d72b6dc467ff467b5dd150eb6ab17511dab1fadef60fa4a3d2e21b3',
           '609101e7cf2226b34ddf09bdc8055cf9d85c41472af638c4eef9277e8fa0c586'),
}
PROFILES = {
    'gl': 'aff07798f9d32ed7bec0b315f935654a9d0f66133e43f4771ecebee17abbc4ad',
    'cn': '57d4ea5fd4153995281fde97fa66b9ed1506b27042054a1e0f3dc1a4979a228c',
}
VENDOR = {
    '/bin/hw/vendor.xiaomi.hardware.micharge@1.0-service':
        '5912ac4759c86dfd10feff72a51b4f9401bff9212a950be5631ae6192feb2d7a',
    '/etc/vintf/manifest/vendor.xiaomi.hardware.micharge@1.0.xml':
        '6917fc87232c03ee17949ac056807c8debbc9fc7e232275b512ff60e0f5a34d2',
    '/etc/init/vendor.xiaomi.hardware.micharge@1.0-service.rc':
        '0c0d2ad781ec0c02e94a4002dd5947c0b79f570249f3188bbe3c6b1676aa4a61',
    '/lib64/hw/vendor.xiaomi.hardware.micharge@1.0-impl.so':
        'edb362cc3d265f707ddcb0f33f645268fa6334aa823a3c84fe8a6339857c72ec',
    '/lib64/vendor.xiaomi.hardware.micharge@1.0.so':
        '3cc229eb60fe9525bb29dfd3b4e386c233e87cafa3c6eb85ab2210d2d52ff019',
}
# Signatures of non-SDK framework APIs for javac only. D8 accepts exactly one
# class file, and the merge independently checks the helper class descriptor.
API = {
    'ServiceManager': 'public final class ServiceManager { public static native boolean isDeclared(String s); }',
    'HwBinder': '''public abstract class HwBinder {
        public static native IHwBinder getService(String iface, String name, boolean retry) throws Exception;
    }''',
    'IHwBinder': '''public interface IHwBinder {
        void transact(int code, HwParcel request, HwParcel reply, int flags) throws Exception;
    }''',
    'HwParcel': '''public final class HwParcel {
        public native void writeInterfaceToken(String iface);
        public native void verifySuccess();
        public native String readString();
        public native void releaseTemporaryStorage();
        public native void release();
    }''',
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*args):
    call = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if call.returncode:
        raise ValueError(str(args[0]) + ': ' + call.stdout[-4000:])
    if call.stdout.strip():
        print(call.stdout.strip(), flush=True)


def sdk():
    return Path(os.environ.get('ANDROID_SDK_ROOT') or os.environ['ANDROID_HOME'])/'build-tools/37.0.0'


def compile_client(work):
    require(sha((sdk()/'lib/d8.jar').read_bytes()) == D8, 'Unexpected Android D8 revision')
    paths = []
    for name, signature in API.items():
        path = work/(name+'.java')
        path.write_text('package android.os;\n' + signature + '\n')
        paths.append(path)
    run('javac', '--release', '8', '-Xlint:-options', '-g:none', '-d', work, *paths, source_path('IshtarCharge.java', work))
    run(sdk()/'d8', '--release', '--min-api', '28', '--no-desugaring', '--output', work,
        work/'com/android/server/IshtarCharge.class')
    return work/'classes.dex'


def u32(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def check_dex(data):
    require(data[:8] == b'dex\n039\0' and len(data) == u32(data, 32), 'Unexpected dex format or size')
    require(data[12:32] == hashlib.sha1(data[32:]).digest() and
            u32(data, 8) == zlib.adler32(data[12:]), 'Invalid dex header checksum')


def hidden(data):
    # Android 17 encodes extra per-member flags in map item 0xf000.
    table = u32(data, 52)
    locations = [u32(data, p+8) for p in range(table+4, table+4+12*u32(data, table), 12)
                 if u32(data, p) == 0xf000]
    if not locations:
        return None
    offset, = locations
    size = u32(data, offset)
    require(offset + size <= len(data), 'Malformed hidden API section')
    return offset, data[offset:offset+size]


def preserve_flags(before, after):
    # dexlib2 3.0.9 drops bit 0x20 on this boot-classpath jar. Only restore
    # flags after the Java verifier has checked the ordered class/member list.
    check_dex(before)
    check_dex(after)
    _, old = hidden(before)
    new_offset, new = hidden(after)
    start = 4 + 4*u32(before, 96)
    require(u32(after, 96) == u32(before, 96) == 3868 and len(old) == len(new) == 61679
            and old[:start] == new[:start], 'Hidden API layout')
    require(all(a == b or (a, b) in ((48, 16), (32, 0)) for a, b in zip(old[start:], new[start:])),
            'Unexpected hidden API flag change')
    data = bytearray(after)
    data[new_offset:new_offset+len(old)] = old
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into('<I', data, 8, zlib.adler32(data[12:]))
    check_dex(data)
    require(hidden(data)[1] == old, 'Hidden API preservation')
    return bytes(data)


def archive(raw, dex):
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as original, zipfile.ZipFile(buffer, 'w') as target:
        names = original.namelist()
        require(len(set(names)) == len(names) and 'classes.dex' in names, 'Invalid archive members')
        require(original.read('META-INF/MANIFEST.MF') == b'Manifest-Version: 1.0\nCreated-By: soong_zip\n\n',
                'Unexpected JAR manifest')
        for item in original.infolist():
            require(not item.filename.upper().endswith(('.RSA','.SF','.EC','.DSA')), 'Signed jar')
            payload = dex if item.filename == 'classes.dex' else original.read(item)
            target.writestr(item, payload)
    return buffer.getvalue()


def rebuild(name, raw, work, cp, region):
    jar, prior = INPUTS[region][name]
    require(sha(raw) == jar, 'Unsupported input jar: ' + name)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        before = z.read('classes.dex')
    require(sha(before) == prior, 'Unexpected primary dex: ' + name)
    check_dex(before)
    original = work/(name+'.in.dex')
    original.write_bytes(before)
    output = work/(name+'.out.dex')
    run('java', '-Xmx1900m', '-cp', str(work)+os.pathsep+cp, 'IshtarDex', name, original, output,
        work/'classes.dex')
    data = output.read_bytes()
    if name == TELEPHONY:
        data = preserve_flags(before, data)
        output.write_bytes(data)
    else:
        require(hidden(before) is None and hidden(data) is None, 'Unexpected battery hidden API flags')
    check_dex(data)
    run(sdk()/'dexdump', '-c', output)
    unaligned = work/(name+'.unaligned.jar')
    unaligned.write_bytes(archive(raw, data))
    final = work/(name+'.jar')
    run(sdk()/'zipalign', '4', unaligned, final)
    run(sdk()/'zipalign', '-c', '4', final)
    with zipfile.ZipFile(io.BytesIO(raw)) as original_zip, zipfile.ZipFile(final) as rebuilt:
        require(rebuilt.namelist() == original_zip.namelist(), 'JAR contents')
        for entry in original_zip.namelist():
            require(rebuilt.read(entry) == (data if entry == 'classes.dex' else original_zip.read(entry)),
                    'Mismatched JAR entry ' + entry)
    result = final.read_bytes()
    print(name, 'jar', sha(result), 'dex', sha(data), flush=True)
    verify_jar(name, result, region)
    return result


def boot_artifacts(tree):
    # The 23-component primary ART image and its mainline extension were
    # compiled as a unit with the previous boot class path. Leave boot-image
    # profiles and odsign intact for normal on-device compilation.
    pattern = re.compile(PREFIX + r'(?:[^/]+/)*boot(?:-[^/]+)?\.(?:art|oat|vdex)(?:\.fsv_meta)?')
    return sorted(k for k in tree if pattern.fullmatch(k))


def precompiled(tree, region):
    count, expected, meta = BOOT_IMAGES[region]
    paths = boot_artifacts(tree)
    signature = sha(b''.join(k.encode()+b'\0'+hashlib.sha256(tree[k].read()).digest() for k in paths))
    require(len(paths) == count and signature == expected, 'Unexpected boot class path image set')
    require(sha(tree[TELEPHONY_META].read()) == meta, 'Telephony JAR metadata')
    return paths + [TELEPHONY_META]


def verify_jar(name, result, region):
    jar_hash, dex_hash = OUTPUTS[region][name]
    require(sha(result) == jar_hash, 'Unexpected rebuilt ' + name + '.jar')
    with zipfile.ZipFile(io.BytesIO(result)) as archive_file:
        primary = archive_file.read('classes.dex')
        require(sha(primary) == dex_hash and archive_file.testzip() is None, 'Archive contents ' + name)
        check_dex(primary)
        if name == TELEPHONY:
            require(hidden(primary) is not None, 'Missing API flags')
            require(b'setOEMLevel\0' in primary and b'getLevel\0' in primary, 'Signal levels')
            for method in (b'isNotNeedToUpdateSpn', b'getSpnOverride', b'getPlmnOverride'):
                require(method + b'\0' in primary, 'Carrier display method ' + method.decode())
        else:
            require(b'additionalNotifyFlags\0' in primary and b'notifycode\0' in primary and
                    b'android.intent.action.ADDITIONAL_BATTERY_CHANGED\0' in primary,
                    'Additional battery notification flags')
            require(b'Lcom/android/server/IshtarCharge;\0' in primary and
                    b'com.oplus.permission.safe.READ_COMMON\0' in primary and
                    b'vendor.xiaomi.hardware.micharge@1.0::IMiCharge\0' in primary, 'MiCharge integration')


def verify_vendor(vendor):
    checks = Checks()
    for k, expected in VENDOR.items():
        checks.run(k, lambda: require(sha(vendor[k].read()) == expected, 'MiCharge HAL identity'))
    checks.finish()


def unchanged(tree, region):
    fixed = {
        PREFIX+'services.jar': ENROLLMENT[region],
        '/system/etc/boot-image.prof': PROFILES[region],
        '/system/etc/boot-image.bprof': 'ee06e9bc67cfb209c8d63eaa3628f66054b2f382d8867bda5469eaafeabb4133',
        '/system/etc/init/odsign.rc': '2a7ef75ab7843ce81e8bc3da09dddd627f29f80a529ccb3af4896d2a40e4a156',
    }
    checks = Checks()
    for name, expected in fixed.items():
        checks.run(name, lambda: require(sha(tree[name].read()) == expected, 'Unexpected runtime input ' + name))
    checks.finish()


def apply_system(tree, folder, region):
    from framework import classpath
    from ishtar_display import declarations, REGION_PINS
    checks = Checks()
    stage = dict(tree)
    declarations(stage, region, batch=checks)
    checks.run('services enrollment and runtime profiles', unchanged, tree, region)
    stale = checks.run('old ART and fs-verity metadata', precompiled, tree, region)
    changed = {}
    with tempfile.TemporaryDirectory(prefix='r5-dex-', dir=folder) as td:
        work = Path(td)
        cp = checks.run('dexlib', classpath)
        checks.run('compile editor', run, 'javac', '-cp', cp, '-d', work, source_path('IshtarDex.java', work),
                   needs=('dexlib',))
        checks.run('compile MiCharge', compile_client, work)
        for name in INPUTS[region]:
            key = PREFIX+name+'.jar'
            raw = checks.run('donor '+name, lambda: tree[key].read())
            deps = ('donor '+name, 'compile editor') + (('compile MiCharge',) if name == BATTERY else ())
            changed[key] = checks.run(name, rebuild, name, raw, work, cp, region, needs=deps)
    checks.finish()
    # Keep the input image and the R4 enrollment merge untouched on a failure.
    for key in stale:
        del stage[key]
    for key, raw in changed.items():
        stage[key] = stage[key].changed(raw)
    target = folder/'r5-framework'
    target.mkdir(exist_ok=True)
    for key, raw in changed.items():
        (target/Path(key).name).write_bytes(raw)
    verify_system(stage, folder, region)
    for key in stale:
        del tree[key]
    for key in (*REGION_PINS[region], *changed):
        tree[key] = stage[key]


def verify_system(tree, folder, region, batch=None):
    from ishtar_display import declarations
    checks = batch if batch is not None else Checks()
    declarations(tree, region, True, checks)
    checks.run('services and runtime inputs', unchanged, tree, region)
    checks.run('old telephony cache', lambda: require(not boot_artifacts(tree) and TELEPHONY_META not in tree,
                                                      'Stale precompiled boot classes or JAR metadata'))
    for name in OUTPUTS[region]:
        def check(n):
            path = n+'.jar'
            data = tree[PREFIX+path].read()
            verify_jar(n, data, region)
            require(data == (folder/'r5-framework'/path).read_bytes(), 'Staged copy '+n)
            require(not any(k.startswith(PREFIX+path+'.') or
                            (k.startswith(PREFIX+'oat/') and Path(k).name.startswith(n+'.')) for k in tree),
                    'Stale sidecar '+n)
        checks.run(region+' '+name, check, name)
    if batch is None:
        checks.finish()
