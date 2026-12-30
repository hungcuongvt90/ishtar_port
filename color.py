"""Rebase the ishtar hardware adaptations onto actual OPPO 17.0.2.300 payloads."""
import hashlib
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from camera_check import CAMERA_APK, CAMERA_DIR, CAMERA_SHA256
from images import Image, pack
from checks import Checks, require
from oplus_clients import AUDIO, INPUT, VIDEO, PERF, clients, sha

BASE = {'cn': 'ColorOS_17_China_PMA110_GMS_for_ishtar_v1.0.zip',
        'gl': 'ColorOS_17_Global_CPH2841_for_ishtar_v1.0.zip'}
MODEL = {'cn': 'PMA120', 'gl': 'CPH2841'}
CAMERA_SOURCE = '/priv-app/MiuiCamera/MiuiCamera.apk'
CAMERA_XML = '/system/etc/permissions/privapp-permissions-xiaomi-camera.xml'
CAMERA_JNI = ('libcamera_algoup_jni.xiaomi.so', 'libcamera_mianode_jni.xiaomi.so')
FOLD = 'my_bigball my_carrier my_engineering my_heytap my_manifest my_product my_region my_stock'.split()
GMS = '''app/GoogleCalendarSyncAdapter app/GoogleLocationHistory app/LatinImeGoogle
app/SpeechServicesByGoogle app/TrichromeLibrary64 app/WebViewGoogle64
priv-app/AndroidAutoStub priv-app/GoogleOdad priv-app/GooglePartnerSetup
priv-app/GoogleRestore priv-app/GoogleVelvet_CTS priv-app/Phonesky
priv-app/PlayAutoInstallConfig non_overlay/priv-app/GoogleFeedback'''.split()


def under(path, roots):
    return any(path == root or path.startswith(root + '/') for root in roots)


def overlay(tree, src, roots, prefix=''):
    for name, node in src.items():
        if under(name, roots):
            tree[prefix + name] = node


def props(data, updates, remove=()):
    new = []
    todo = dict(updates)
    for line in data.decode().splitlines():
        key = line.split('=', 1)[0]
        if key in remove:
            continue
        if key in updates:
            if key not in todo:
                continue
            line = key + '=' + todo.pop(key)
        new.append(line)
    return ('\n'.join(new + [k + '=' + v for k, v in todo.items()]) + '\n').encode()


def change(tree, key, fn):
    tree[key] = tree[key].changed(fn(tree[key].read()))


CN_GMS_DROP = ['/my_product/' + k for k in (
            'etc/permissions/oplus.feature.control_cn_gms.xml', 'etc/permissions/oplus_google_cn_gms_features.xml',
            'etc/config/sys_gms_download_app_whitelist.xml', 'overlay/GmsConfigOverlayCommonCN',
            'overlay/GmsConfigOverlayNoSafetyCenter', 'etc/satellite_config.xml', 'etc/satellite_core_config.xml')]

# These two variants share the seven startup edits but use distinct signed APKs.
EXT_INIT = {
    'horae': '7708124d6b869d1feba3dee12c0b0fa3feb2fa048f451f28906bdacf3ee56bc1',
    'midasd': '3c5584d2ab7d4b5ece3c7430e0bf9a5f5f639208670e81ab5b9756c70bc12bf3',
    'minidump_raise_to_olc': '5db2a4fe4d64d16749aa4e66f48b3512353b22c3cccf8e08b8621e4d77c1a5ea',
    'vold_raise_to_olc': '6721b7934b7ad52bb630acb850551eda8b8653d552ebdafec8f43d4517b99b90',
    'init.oplus.rootdir': 'aaf57349d79137ecbcd08327e5a4b377df8890054934dbcceb6f5725daec5c34',
    'init.oplus.debug': 'ff40291fc2737c1c0c0290ebd5b87895d73703b5db49f8984607baa800a28edc',
    'debuglog_common': '9890be3e176c7ca31dd0626668179f8fb116e41a2422aee01c2f8704c983880f',
}
EXT_APKS = {
    'gl': ('e27e988f8017fe25b7492f3fe20b89db4d8331bd0d89b3cb31602fe721a4f6cd',
           '3fb9c9d5b0f58a0725b5082af17389f0ab7cd4277ecc9f8b32ce7cecee435af2'),
    'cn': ('84095e49f9bb9baa001497d3ea8b0e5d0b13116e12c85c7e9fb700d6171ee0e5',
           'a4c69837005dc90347ac3f6b0fbd6184ee7d070bdfb28027e7ebc6c736f52408'),
}


def verify_ext(tree, region):
    checks = Checks()
    files = {'/etc/init/'+name+'.rc': value for name, value in EXT_INIT.items()}
    files['/app/Battery/Battery.apk'], files['/priv-app/Telecom/Telecom.apk'] = EXT_APKS[region]
    for k, value in files.items():
        checks.run(k, lambda: require(sha(tree[k].read()) == value, 'Unexpected file '+k))
    checks.run('activity controls', properties, tree, {'/etc/build.prop': {
        'persist.sys.horae.enable': '0', 'persist.sys.midasd.enable': '0', 'persist.sys.oplusdebug.tpcatcher': '0'}})
    checks.finish()


def extras(tree, old, cn):
    roots = ['/apex/com.android.vndk.v%d.apex' % v for v in range(31, 35)]
    roots += ['/bin/storage.tracing.services', '/etc/init/storage_tracing.rc']
    if cn:
        roots += ['/etc/permissions/oplus-feature-systemui-listen-state-from-playstore.xml']
    overlay(tree, old, roots)
    change(tree, '/etc/build.prop', lambda b: props(b, {
        'log.tag.DeviceStatisticsService': 'WARN', 'persist.sys.oplusdebug.tpcatcher': '0',
        'persist.sys.horae.enable': '0', 'persist.sys.midasd.enable': '0',
        'persist.sys.oplus.bt.cache_hcilog_mode': '0',
        'persist.sys.oplus.bt.cache_hcilog_allow_all_devices': '0'}))
    for rc in ['horae', 'midasd', 'minidump_raise_to_olc', 'vold_raise_to_olc']:
        change(tree, '/etc/init/' + rc + '.rc', lambda b: re.sub(
            rb'(?m)^([ \t]*)start (horae|midasd|ostats_bds|minidumpraise2olc|voldraise2olc)\s*$',
            rb'\1# disabled for ishtar: start \2', b))
    change(tree, '/etc/init/init.oplus.rootdir.rc', lambda b: b.replace(
        b'\non property:persist.oplus.zygote_c.enable=true &&',
        b'\non property:sys.boot_completed=1 && property:persist.oplus.zygote_c.enable=true &&'))
    for name, service in [('init.oplus.debug', 'readdump'), ('debuglog_common', 'criticallog')]:
        change(tree, '/etc/init/' + name + '.rc', lambda b: re.sub(
            rb'(?m)^(service ' + service.encode() + rb' [^\n]+)$', rb'\1\n    disabled', b))
    overlay(tree, old, ['/oplus/sys_multi_app_config.xml'])
    region = 'cn' if cn else 'gl'
    checks = Checks()
    regional_clients(tree, 'system_ext', region, batch=checks)
    checks.run('apps and startup', verify_ext, tree, region)
    if not cn:
        for k in ['/bin/mosey_server', '/etc/init/mosey.rc', '/etc/vintf/manifest/manifest_mosey.xml',
                  '/lib64/libmosey_daemon_ffi.so', '/priv-app/MoseyApp/MoseyApp/MoseyApp.apk']:
            checks.run(k, require, k in tree, k)
    checks.finish()


def product(tree, old, cn):
    overlay(tree, old, ['/etc/device_features', '/etc/permissions/privapp-permissions-ishtar-camera.xml',
                        '/framework/ishtar-camera'])
    if cn:
        overlay(tree, old, ['/etc/sysconfig/google-staged-installer-whitelist.xml', '/etc/sysconfig/google.xml'])
    change(tree, '/etc/build.prop', lambda b: props(b, {'ro.vendor.build.security_patch':'2026-11-01',
                                                       'ro.product.locale':'en-VN'},
                                                     ['ro.vulkan.layers.oem']))
    for name in list(tree):
        if under(name, ['/lib/vulkan', '/lib64/vulkan']):
            del tree[name]
    if not any(k.startswith('/apex/com.google.android.gmssystem.') for k in tree):
        raise ValueError('Missing Google Play services APEX')


def build(region, stage, part):
    # Offsets are discovered from the LP metadata of the read-only base.
    from superimg import Original
    base = Original(Path(BASE[region]))
    old = base.image(part)
    tree = Image(stage / region / (part + '.img'))
    if part == 'system_ext':
        extras(tree, old, region == 'cn')
    elif part == 'product':
        product(tree, old, region == 'cn')
    elif part == 'system':
        system(tree, old, stage, region)
    else:
        raise ValueError(part)
    out = stage / region / 'packed' / (part + '.img')
    out.parent.mkdir(exist_ok=True)
    print('Packing', region, part, len(tree), sum(n.size for n in tree.values()), flush=True)
    pack(tree, out, 'lz4hc,9')
    print('Verified', out, out.stat().st_size, flush=True)


def install_camera(tree, old, donor):
    # Use the ishtar system path and file labels, with the original, signed
    # HyperOS APK. Never copy product dex sidecars or stage a data APK.
    apk = donor[CAMERA_SOURCE].read()
    if hashlib.sha256(apk).hexdigest() != CAMERA_SHA256:
        raise ValueError('Expected ishtar OS4.0.2.0 camera 6.7.000710.0')
    # Both ColorOS builds export the five-argument lockImageFromBuffer.
    # The OS4 JNI libraries require a sixth bool. Keep the compatible ishtar
    # pair, which exports the same MiCamAlgoInterfaceJNI and MiaNodeJNI methods.
    for suffix in ('', '/lib', '/lib/arm64', *('/lib/arm64/' + lib for lib in CAMERA_JNI)):
        tree[CAMERA_DIR + suffix] = old[CAMERA_DIR + suffix]
    tree[CAMERA_APK] = old[CAMERA_APK].changed(apk)

    # Only the twelve privileges requested by this APK and marked privileged
    # by both target frameworks. Leave runtime grants to Android.
    config = ET.fromstring(old[CAMERA_XML].read())
    group, = config.findall("privapp-permissions[@package='com.android.camera']")
    ET.SubElement(group, 'permission', name='android.permission.START_TASKS_FROM_RECENTS')
    ET.indent(config)
    tree[CAMERA_XML] = old[CAMERA_XML].changed(ET.tostring(config, encoding='utf-8', xml_declaration=True) + b'\n')



RUNTIME_APEX = '/system/apex/com.android.runtime.apex'
RUNTIME_ARM64 = 'f92cbc75018c8620dff83afc47288aa3391f0cbbb1b6578279cd51156dd257d0'
RUNTIME_MULTI = '5c7d1adb40140de4c24e975e19c9c9e6a191a7b817333c5586d7a5c294502e63'
REGION_FEATURES = '/my_region/etc/extension/com.oplus.app-features.xml'
REGION_KEYS = {
    '/system/build.prop': {'ro.product.locale': 'en-VN'},
    '/my_manifest/build.prop': {'ro.product.device': 'ishtar', 'ro.product.odm.device': 'ishtar',
                                'ro.product.model': 'Xiaomi 13 Ultra', 'ro.oplus.pipeline_key': 'VN'},
    '/my_product/build.prop': {'ro.product.locale': 'en-VN', 'persist.sys.oplus.region': 'VN'},
    '/my_region/build.prop': {'ro.product.locale': 'en-VN', 'ro.oplus.pipeline.region': 'VN',
                              'ro.vendor.oplus.regionmark': 'VN'},
}
SETUP_FEATURES = {'com.oplus.bootreg.default_language': ('ms_MY', 'en_VN'),
                  'com.android.launcher.REGION_NAME': ('MY', 'VN')}
BRIDGE_RC = '/system/etc/init/ishtar-global.rc'
EARLY = '/system/etc/ishtar-compat/ishtar-early.sh'
RUNTIME_SH = '/system/etc/ishtar-compat/ishtar-runtime.sh'



CN_RUNTIME = '2f5c77f914c825417e797a449b8eff7063c622e79f3dc162434767c586ee5298'
CN_REGION_KEYS = {
    '/system/build.prop': {'ro.product.locale': 'en-VN'},
    '/my_manifest/build.prop': {'ro.product.device': 'ishtar', 'ro.product.odm.device': 'ishtar',
                                'ro.product.model': 'Xiaomi 13 Ultra'},
    '/my_product/build.prop': {'ro.product.locale': 'en-VN'},
    '/my_region/build.prop': {'ro.product.locale': 'en-VN'},
}
REGIONAL = {'gl': REGION_KEYS, 'cn': CN_REGION_KEYS}
CN_SERVICES = {
    '/my_region/build.prop': {'ro.oplus.pipeline.region': 'CN', 'ro.vendor.oplus.regionmark': 'CN',
                              'ro.oplus.image.my_region.type': 'CN_all'},
    '/my_manifest/build.prop': {'ro.oplus.pipeline_key': 'ALLNET', 'ro.oplus.image.my_region.type': 'CN_all'},
    '/my_carrier/build.prop': {'ro.oplus.pipeline.carrier': 'ALLNET'},
    '/my_product/build.prop': {'persist.sys.oplus.region': 'CN'},
}
REGION_XML = {
    'gl': ('da949944c5e068693872da12bee972baee63b65307090ac8cc6b0f06584efee0',
           '030e6aad308f3925751ae8dffea562f98bec547968526214d6c3df1d373fe992'),
    'cn': ('90b6d35ad7217d98d9609eb9a62f7b0c2ec1bd38220c578e6d7d597a4149fadb',
           'c4cb041d814c0e1e605556ed9ef20cdd141ac15b0f81d83edd3485172b06a96c'),
}
BOOTREG = '/my_stock/priv-app/OplusBootReg/OplusBootReg.apk'
BOOTREG_SHA = {'gl': 'b250888493edc71e4393c3792869267a7fdbbc23224a335df64411f387dff68d',
               'cn': '8561f4a13eb14bf0841c195c33098e0a9db096e982ff41d24b2b9ff8aba5139e'}
# Input scripts are identical in the two ishtar bases. Only the early-init
# media settings and the poweroffm64 override survive in the active bridge.
LEGACY = {
    BRIDGE_RC: 'b8986a3accdf4aa9a4434b72b7a2adf3be22683860f83ad634da32fed6209d32',
    EARLY: '710b58758e50114aba19fcc59c2a15b046975488d3b734466a4223bcc7124ffb',
    RUNTIME_SH: 'ee75e279789943ee927cf9bb24b9dafee83580066d7740fac5a269c741d6172e',
}
CN_WORKERS = {
    '/system/etc/init/ishtar-cn-gms.rc': 'de74490bb8f5675be4efa7c78eb8d9e5bc3b069f0e4451ba7c093b20a64d4e44',
    '/system/etc/ishtar-compat/ishtar-cn-gms.sh': 'c77fbc485d1ad481c773243b3e279ce3cd91322eca9dc350597baba24b5dd7af',
    '/system/bin/ishtar-cts': '2fd0e7a447025715975abad84171c409a96927e6d50bffe17e2677053545d4d3',
}
# The cleaned bridge must retain the post-fs-data trigger.  Without it the
# compatibility service stays disabled and the optical fingerprint setup never
# runs on ishtar.
BRIDGE_SHA = '6ca2ca1023e21a7041f2c4374943660381aa72c547d962dfe93a665c76febdcf'


def clean_rc(data):
    require(data.count(b'write /sys/fs/selinux/enforce 0') == 1, 'Unexpected SELinux startup')
    head, tail = data.split(b'service ishtar-early ', 1)
    head = b''.join(line for line in head.splitlines(True)
                    if b'Permissive SELinux' not in line and b'/sys/fs/selinux/enforce' not in line)
    override = tail[tail.index(b'# Avoid normal-boot launch'):tail.index(b'on post-fs-data')]
    require(tail.count(b'seclabel u:r:su:s0') == 9 and tail.count(b'restart_period 5') == 7
            and b'service poweroffm64 ' in override, 'Unexpected compatibility service set')
    result = (head + override.rstrip() + b'\n\n'
              b'on post-fs-data\n'
              b'    setprop persist.sys.block.fingerprint false\n')
    require(sha(result) == BRIDGE_SHA, 'Unexpected media bridge')
    return result


def native_display(data):
    lines = data.splitlines()
    for k in (b'ro.sf.lcd_density', b'ro.boot.lcd_density'):
        require([l for l in lines if l.startswith(k+b'=')] == [k+b'=640'], 'Expected native ' + k.decode())
    for k in (b'qemu.sf.lcd_density', b'persist.sys.display.density'):
        require([l for l in lines if l.startswith(k+b'=')] == [k+b'=640'], 'Unexpected override ' + k.decode())
    return props(data, {}, ('qemu.sf.lcd_density', 'persist.sys.display.density'))


def regional_clients(tree, part, region, verify=False, batch=None):
    checks = batch if batch is not None else Checks()
    require(region in REGIONAL, 'Unknown ColorOS region')
    if part == 'system_ext':
        clients(tree, (INPUT, AUDIO), checks, region, verify)
    elif part == 'system':
        clients(tree, (VIDEO, PERF), checks, region, verify)
        legacy_files = {**LEGACY, **CN_WORKERS} if region == 'cn' else LEGACY

        def legacy(key):
            if verify:
                if key == BRIDGE_RC:
                    require(sha(tree[key].read()) == BRIDGE_SHA, 'Unexpected init services')
                else:
                    require(key not in tree, 'Incompatible startup worker')
                return
            data = tree[key].read()
            require(sha(data) == legacy_files[key], 'Unrecognized compatibility script ' + key)
            if key == BRIDGE_RC:
                tree[key] = tree[key].changed(clean_rc(data))
            else:
                del tree[key]

        for key in legacy_files:
            checks.run(key, legacy, key)

        def density():
            key = '/system/build.prop'
            if verify:
                lines = tree[key].read().splitlines()
                for prop in (b'ro.sf.lcd_density=', b'ro.boot.lcd_density='):
                    require([l for l in lines if l.startswith(prop)] == [prop+b'640'], 'Native density')
                require(not any(l.startswith((b'qemu.sf.lcd_density=', b'persist.sys.display.density='))
                                for l in lines), 'Forced display density')
            else:
                change(tree, key, native_display)
        checks.run('native display density', density)
    else:
        raise ValueError(part)
    if batch is None:
        checks.finish()


def setup_language(xml, region):
    # BootReg uses an underscore-separated locale before the SIM is ready.
    root = ET.fromstring(xml)
    if region == 'cn':
        feature = 'com.oplus.bootreg.default_language'
        launcher = root.findall(".//app_feature[@name='com.android.launcher.REGION_NAME']")
        require(root.tag == 'extend_features' and xml.count(b'</extend_features>') == 1
                and [n.get('args') for n in launcher] == ['String:CN']
                and len(root.findall(".//app_feature[@name='com.android.launcher.CN_VERSION']")) == 1
                and not root.findall(f".//app_feature[@name='{feature}']"), 'Unexpected CN setup configuration')
        setting = b'\t<app_feature name="com.oplus.bootreg.default_language" args="String:en_VN"/>\n'
        return xml.replace(b'</extend_features>', setting + b'</extend_features>')
    require(region == 'gl', 'Unknown ColorOS region')
    for feature, (source, dest) in SETUP_FEATURES.items():
        item, = root.findall(f".//app_feature[@name='{feature}']")
        field = f'name="{feature}" args="String:{source}"'.encode()
        if item.get('args') != 'String:' + source or xml.count(field) != 1:
            raise ValueError('Unexpected regional feature ' + feature)
        xml = xml.replace(field, f'name="{feature}" args="String:{dest}"'.encode())
    return xml


def region_xml(data, region):
    before, after = REGION_XML[region]
    require(sha(data) == before, 'Unexpected regional setup input')
    result = setup_language(data, region)
    require(sha(result) == after, 'Unexpected regional setup output')
    return result


def runtime_apex(tree, old, region):
    source, runtime = tree[RUNTIME_APEX], old[RUNTIME_APEX]
    # Xiaomi's ARM32 OMX service needs the original interpreter. Only the
    # Global donor needs the OPlus-signed dual-ABI runtime from its port.
    if region == 'gl':
        require(sha(source.read()) == RUNTIME_ARM64 and sha(runtime.read()) == RUNTIME_MULTI,
                'Unexpected Global runtime APEX')
        tree[RUNTIME_APEX] = source.changed(runtime.read())
    else:
        require(region == 'cn' and sha(source.read()) == CN_RUNTIME and runtime.read() == source.read(),
                'Unexpected CN dual-ABI runtime APEX')
    require(tree['/system/bin/linker'].read() == b'/apex/com.android.runtime/bin/linker',
            'Unexpected ARM32 interpreter link')


def properties(tree, mapping):
    checks = Checks()
    for path, keys in mapping.items():
        def check(k, value):
            lines = tree[path].read().decode().splitlines()
            require([l for l in lines if l.startswith(k+'=')] == [k+'='+value], 'Expected '+k+'='+value)
        for key, value in keys.items():
            checks.run(path+' '+key, check, key, value)
    checks.finish()


def regional_system(tree, old, region, checks):
    checks.run('dual-ABI runtime', runtime_apex, tree, old, region)
    if region == 'cn':
        checks.run('CN service defaults', properties, tree, CN_SERVICES)
    for path, keys in REGIONAL[region].items():
        checks.run('defaults '+path, change, tree, path, lambda data: props(data, keys))
    checks.run('BootReg.apk', lambda: require(sha(tree[BOOTREG].read()) == BOOTREG_SHA[region],
                                            'Setup application changed'))
    checks.run('setup XML', change, tree, REGION_FEATURES, lambda data: region_xml(data, region))
    regional_clients(tree, 'system', region, batch=checks)


def install_framework(tree, folder, name):
    # Only discard the exact precompiled set belonging to each replaced JAR.
    # The boot-image profiles are independent inputs to on-device odsign.
    from framework_base import PREFIX
    require(name in ('services', 'oplus-services'), 'Unexpected service archive')
    jar = PREFIX + name + '.jar'
    expected = {jar + suffix for suffix in ('.fsv_meta', '.prof', '.prof.fsv_meta')}
    expected.update(PREFIX+'oat/arm64/'+name+'.'+kind+suffix
                    for kind in ('art','odex','vdex') for suffix in ('', '.fsv_meta'))
    found = {k for k in tree if k.startswith(jar+'.') or
             (k.startswith(PREFIX+'oat/') and Path(k).name.startswith(name+'.'))}
    require(found == expected, 'Unexpected service sidecars '+str(sorted(found ^ expected)))
    data = (folder/'framework'/(name+'.jar')).read_bytes()
    tree[jar] = tree[jar].changed(data)
    for k in expected:
        del tree[k]


def system(tree, old, stage, region):
    checks = Checks()
    cn = region == 'cn'
    for part in FOLD:
        src = Image(stage / region / (part + '.img'))
        for path, node in src.items():
            if path != '/':
                tree['/' + part + path] = node
    expected = MODEL[region].encode() + b'_17.0.2.300('
    if expected not in tree['/my_manifest/build.prop'].read():
        raise ValueError('Unexpected ColorOS build')
    # Keep the original port's optional-app selection. Use the new versions of
    # every retained app, including their matching native libs and oat files.
    for path in list(tree):
        nodes = path.split('/')
        if len(nodes) < 4 or nodes[1] not in ('my_stock', 'my_product'):
            continue
        if nodes[2] in ('app', 'priv-app', 'del-app', 'del-app-pre', 'cust_ram', 'opex'):
            if '/'.join(nodes[:4]) not in old:
                del tree[path]
    drop = ['/my_product/etc/permissions/oplus.product.features_audiox.xml',
            '/my_region/apps_extension', '/my_product/etc/aisubsystem']
    if cn:
        drop += CN_GMS_DROP
        for path in CN_GMS_DROP:
            checks.run('CN exclusion '+path, require, path in tree, 'Unexpected donor layout '+path)
    for path in list(tree):
        if under(path, drop):
            del tree[path]
    roots = ['/system/etc/ishtar-compat', '/system/etc/init/ishtar-global.rc',
             '/system/etc/init/cameraserver.rc', '/system/lib64/libishtar_mivi_streams.so',
           '/system/priv-app/IshtarCameraRouting',
             '/system/etc/sysconfig/ishtar-dsu-disable-ota.xml']
    if cn:
        roots += ['/system/etc/init/ishtar-cn-gms.rc', '/system/bin/ishtar-cts']
        global_product = Image(stage / 'gl/my_product.img')
        gms = ['/' + k for k in GMS]
        gms += ['/etc/preferred-apps', '/etc/permissions/split-permissions-google.xml',
                '/etc/permissions/privapp-permissions-google-odad.xml',
                '/etc/permissions/privapp-permissions-google-product.xml',
                '/etc/permissions/privapp-permissions-google-system_ext.xml',
                '/etc/permissions/feature_contextualsearch.xml', '/etc/permissions/permission_contextualsearch.xml',
                '/etc/permissions/feature_gemini_power_menu.xml', '/etc/permissions/com.oplus.android.feature.PAI.xml',
                '/etc/permissions/oplus.deviceowner.support.xml']
        for k in global_product:
            if k.startswith(('/overlay/Gms', '/overlay/OplusGms', '/overlay/OplusAiConfigOverlayCircleToSearch',
                             '/etc/extension/feature_contextualsearch_', '/etc/sysconfig/')) and '/my_product'+k in old:
                gms.append(k)
        for k in gms:
            checks.run('GMS source '+k, require, k in global_product, 'Missing GMS donor path '+k)
        overlay(tree, global_product, gms, '/my_product')
        roots += ['/my_product/etc/sysconfig/google.xml']
    else:
        # 32-bit native Xiaomi processes still need the compatibility libraries.
        roots += ['/system/bin/linker', '/system/lib']
    overlay(tree, old, roots)
    from trim_global import trim
    checks.run('Global app selection', trim, tree, region)
    checks.run('install Xiaomi camera', lambda: install_camera(tree, old, Image(stage / 'mi/product.img')))
    for name in ('services','oplus-services'):
        checks.run('install '+name, install_framework, tree, stage/region, name)
    display = {'ro.oplus.display.screenhole.positon': '681,0:759,141',
               'ro.oplus.display.rc.size': '141', 'persist.sys.midasd.enable': '0',
               'persist.sys.horae.enable': '0', 'ro.product.locale': 'en-VN'}
    update = {**display, 'ro.oplus.density.fhd_default': '640', 'ro.oplus.resolution.low': '1080,2400',
              'ro.oplus.resolution.high': '1440,3200', 'ro.oplus.audio.effect.type': 'dolby',
              'ro.vendor.oplus.market.name':'Xiaomi 13 Ultra'}
    if cn:
        update['ro.vendor.oplus.radio.esim.feature'] = '0'
    key = '/my_product/build.prop'
    remove = [line.split('=')[0] for line in tree[key].read().decode().splitlines()
              if 'satellite' in line.split('=')[0] or line.startswith('persist.vendor.oplus.radio.bd_chip_type=')]
    # The donor's my_product build.prop disables the optical sensor.  The
    # ishtar Global engine is present and must be allowed to initialize.
    update['persist.sys.block.fingerprint'] = 'false'
    change(tree, key, lambda b: props(b, update, remove))
    change(tree, '/my_manifest/build.prop', lambda b: props(b, {
        'ro.vendor.oplus.market.name': 'Xiaomi 13 Ultra', 'ro.vendor.build.security_patch': '2026-11-01'}))
    # Retain the ishtar display, audio and init settings without inheriting v1's
    # insecure ADB or automatic ADB-on-boot properties.
    hw = {**display, 'ro.cp_system_other_odex':'0', 'persist.sys.binary_xml':'false',
          'ro.audio.ignore_effects':'true','ro.boot.lcd_density':'640','ro.sf.lcd_density':'640',
          'qemu.sf.lcd_density':'640','persist.sys.display.density':'640',
          'persist.vendor.fingerprint.sensor_type':'optical','persist.vendor.fingerprint.optical.iconsize':'246',
          'persist.vendor.fingerprint.optical.iconlocation':'659','media.c2.hal.selection':'hidl',
          'debug.stagefright.c2inputsurface':'-1','debug.ishtar.mivi_streams':'1','fw.max_users':'30',
          'persist.sys.midas_ostats.restriction':'1','ro.oplus.aod_eyeprotect_support':'1'}
    if not cn:
        hw['ro.zygote'] = 'zygote64'
    imports = ''.join('import /' + k + '/build.prop\n' for k in FOLD if '/' + k + '/build.prop' in tree)
    change(tree, '/system/build.prop', lambda b: props(b, hw) + imports.encode())
    from framework_base import apply_system
    regional_system(tree, old, region, checks)
    checks.run('framework and display', apply_system, tree, stage/region, region)
    for k in ('/my_product/priv-app/Phonesky/Phonesky.apk', '/my_product/non_overlay/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk',
              '/system/etc/init/ishtar-global.rc', CAMERA_APK):
        checks.run('present '+k, require, k in tree, 'Required system file '+k)
    missing = sorted({k.rsplit('/', 1)[0] or '/' for k in tree if k != '/'} - tree.keys())
    checks.run('system directories', require, not missing, 'Missing parent paths '+str(missing))
    checks.finish()


if __name__ == '__main__':
    for component in sys.argv[3:] or ['product','system_ext','system']:
        build(sys.argv[1], Path(sys.argv[2]), component)
