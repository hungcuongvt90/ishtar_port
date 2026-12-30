"""Check the published package, including the files inside its stored super image."""
import hashlib
import io
import json
import re
import stat
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from color import (BASE, MODEL, CAMERA_APK, CAMERA_DIR, CAMERA_JNI, CAMERA_SHA256,
                   CAMERA_SOURCE, CAMERA_XML, RUNTIME_APEX, RUNTIME_MULTI, CN_RUNTIME, REGIONAL,
                   REGION_FEATURES, REGION_XML, BOOTREG, BOOTREG_SHA, CN_SERVICES, CN_WORKERS,
                   CN_GMS_DROP, GMS, properties, regional_clients, under, verify_ext)
from hardware import MANIFEST, SERVICE, check_audio_paths, verify_ports, ZYGOTE
from checks import Checks
from oplus_clients import sha
from hyper import EXTRAS, NAMES as GOOGLE_APPS
from images import Image
from package import NAMES, REC, ROOT, audit
from superimg import Original, SUPER
from update import digest


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def verify_camera(system, product, old, donor):
    app = system[CAMERA_APK]
    require(app.mode == stat.S_IFREG | 0o644 and (app.uid, app.gid) == (0, 0)
            and app.attrs.get('security.selinux', b'').rstrip(b'\0') == b'u:object_r:system_file:s0',
            'Xiaomi camera system file metadata')
    for node in (donor[CAMERA_SOURCE], app):
        require(hashlib.sha256(node.read()).hexdigest() == CAMERA_SHA256, 'Xiaomi camera APK digest')
    expected = {CAMERA_DIR, CAMERA_APK, CAMERA_DIR+'/lib', CAMERA_DIR+'/lib/arm64'}
    for lib in CAMERA_JNI:
        path = CAMERA_DIR+'/lib/arm64/'+lib
        expected.add(path)
        require(system[path].read() == old[path].read(), 'Camera JNI '+lib)
    require({k for k in system if k.startswith(CAMERA_DIR+'/') or k == CAMERA_DIR} == expected,
            'Unexpected camera sidecars')
    require(CAMERA_SOURCE not in product, 'Duplicate MiuiCamera')
    features = '/etc/device_features/ishtar.xml'
    require(product[features].read() == donor[features].read(), 'ishtar device features')
    for path in ('/system/priv-app/IshtarCameraRouting/IshtarCameraRouting.apk',
                 '/system/etc/ishtar-compat/camera-defaults-system.dex',
                 '/system/etc/init/cameraserver.rc', '/system/lib64/libishtar_mivi_streams.so'):
        require(system[path].read() == old[path].read(), 'Camera compatibility '+path)
    query = "privapp-permissions[@package='com.android.camera']"
    source, = ET.fromstring(donor['/etc/permissions/privapp-permissions-product.xml'].read()).findall(query)
    installed, = ET.fromstring(system[CAMERA_XML].read()).findall(query)
    grants = {p.attrib['name'] for p in source.findall('permission')}
    grants -= {'mediatek.permission.ACCESS_APU_SYS', 'android.permission.READ_PHONE_STATE'}
    require(len(installed) == 12 and {p.attrib['name'] for p in installed.findall('permission')} == grants,
            'Camera privileged permission list')


def verify_defaults(system, region):
    checks = Checks()
    checks.run('regional properties', properties, system, REGIONAL[region])
    if region == 'cn':
        checks.run('CN services', properties, system, CN_SERVICES)
        # Includes the native CN endpoints, ALLNET and CN_all. These hashes
        # cover more than the three visible service region properties.
        for path, expected in (
                ('/my_region/build.prop', '88c57eb2b3df95a75845d600a7f1a6c98be51ea6f0010113df5abc84fbb33b6b'),
                ('/my_manifest/build.prop', 'd82308264366c76735f38b40485e072a5d43717cd531f3d6ed3362171a7aea77')):
            checks.run(path, lambda: require(sha(system[path].read()) == expected, 'Changed CN configuration'))
    else:
        checks.run('VN product', require, '/my_product/cust/VN/build.prop' in system, 'Vietnam product configuration')
    checks.run('BootReg', lambda: require(sha(system[BOOTREG].read()) == BOOTREG_SHA[region], 'BootReg APK'))

    def xml():
        data = system[REGION_FEATURES].read()
        require(sha(data) == REGION_XML[region][1], 'Regional feature file')
        root = ET.fromstring(data)
        for k, v in [('com.oplus.bootreg.default_language', 'en_VN'),
                     ('com.android.launcher.REGION_NAME', {'gl':'VN', 'cn':'CN'}[region])]:
            rows = root.findall(f".//app_feature[@name='{k}']")
            require([item.get('args') for item in rows] == ['String:'+v], 'Setup feature '+k)
    checks.run('Setup language and launcher', xml)
    checks.finish()


def verify_runtime(system, old, vendor, region):
    runtime = system[RUNTIME_APEX].read()
    require(sha(runtime) == {'gl': RUNTIME_MULTI, 'cn': CN_RUNTIME}[region]
            and runtime == old[RUNTIME_APEX].read(), 'Signed dual-ABI runtime APEX')
    require(system['/system/bin/linker'].read() == b'/apex/com.android.runtime/bin/linker', 'ARM32 linker')
    omx = '/bin/hw/android.hardware.media.omx@1.0-service'
    require(vendor[omx].read().startswith(b'\x7fELF\x01') and
            b'/system/bin/linker\0' in vendor[omx].read(), 'Xiaomi ARM32 OMX service')
    require(b'service vendor.media.omx /vendor'+omx.encode() in
            vendor['/etc/init/android.hardware.media.omx@1.0-service.rc'].read(), 'Xiaomi OMX init')
    props = vendor['/build.prop'].read().splitlines()
    require([l for l in props if l.startswith(b'ro.zygote=')] == [b'ro.zygote='+ZYGOTE[region]], 'Vendor Zygote')
    require([l for l in props if l.startswith(b'ro.adb.secure=')] == [b'ro.adb.secure=1'], 'Vendor ADB')
    require(system['/system/bin/app_process64'].read().startswith(b'\x7fELF\x02'), '64-bit app process')
    if region == 'cn':
        require(sha(vendor['/build.prop'].read()) == '3ee5dd79476ed59c7e2f9cf60a8d0e4660824f9e9c5e836be9bc7fe302110937',
                'CN vendor properties must remain unchanged')
        require(system['/system/bin/app_process32'].read().startswith(b'\x7fELF\x01') and
                b'service zygote_secondary /system/bin/app_process32' in
                system['/system/etc/init/hw/init.zygote64_32.rc'].read(), 'CN 32-bit app process')
        require(b'ro.system.product.cpu.abilist32=armeabi-v7a,armeabi' in
                system['/system/build.prop'].read().splitlines(), 'CN 32-bit application ABI list')


def verify_startup(tree):
    unwanted = []
    for path in tree:
        if not path.endswith('.rc'):
            continue
        for raw in tree[path].read().splitlines():
            line = raw.strip()
            if line.startswith(b'#'):
                continue
            if (re.search(rb'^(?:start|restart|service|enable)\s+ishtar-', line)
                    or re.search(rb'^(?:write\s+/sys/fs/selinux/enforce|setenforce)\s+0\b', line)
                    or b'/system/etc/ishtar-compat/' in line or b'/system/bin/ishtar-cts' in line
                    or re.search(rb'\b(?:wm\s+density|display_density_forced)\b', line)):
                unwanted.append((path, line))
    require(not unwanted, 'Unexpected startup commands '+str(unwanted))


def verify_cn_gms(system, product, ext, old, donor, android_auto_folder=None):
    checks = Checks()

    def group(root):
        if root == 'priv-app/AndroidAutoStub' and android_auto_folder is not None:
            from android_auto import verify_tree, BACKUP, BASE
            verify_tree(system, android_auto_folder)
            require(system[BACKUP].read() == donor[BASE.removeprefix('/my_product')].read(),
                    'Original Android Auto stub reference')
            return
        files = {k for k in donor if k.startswith('/'+root+'/') and k.endswith('.apk')}
        installed = {k.removeprefix('/my_product') for k in system
                     if k.startswith('/my_product/'+root+'/') and k.endswith('.apk')}
        require(files == installed and len(files) == 1, 'Unexpected app group '+root)
        for name in files:
            node = system['/my_product'+name]
            require(node.read() == donor[name].read() and node.metadata() == donor[name].metadata(),
                    'APK or metadata mismatch '+name)

    for root in GMS:
        checks.run(root, group, root)
    for name in ('/etc/permissions/feature_contextualsearch.xml', '/etc/permissions/permission_contextualsearch.xml',
                 '/etc/extension/feature_contextualsearch_navbarhidden.xml',
                 '/etc/extension/feature_contextualsearch_navbarhidden_reddot.xml',
                 '/etc/permissions/privapp-permissions-google-product.xml',
                 '/etc/permissions/privapp-permissions-google-system_ext.xml',
                 '/etc/permissions/split-permissions-google.xml',
                 '/overlay/OplusAiConfigOverlayCircleToSearch/OplusAiConfigOverlayCircleToSearch.apk',
                 '/overlay/GmsConfigOverlayCommonEx/GmsConfigOverlayCommonEx.apk'):
        checks.run(name, lambda: require(system['/my_product'+name].read() == donor[name].read(),
                                         'Google integration mismatch '+name))
    for path in CN_GMS_DROP:
        checks.run('excluded '+path, require, not any(under(k, [path]) for k in system), 'Conflicting CN GMS configuration')
    for path in CN_WORKERS:
        checks.run('worker '+path, require, path not in system, 'Legacy worker '+path)

    def google_config():
        path = '/my_product/etc/sysconfig/google.xml'
        data = system[path].read()
        require(data == old[path].read() and sha(data) == 'ca431f881f0fbd5793403d8592a31ff2ec41c702993ced5abf15c1aa372e1cbe',
                'Static Google configuration')
        ET.fromstring(data)
        for path in ('/etc/sysconfig/google.xml','/etc/sysconfig/google-staged-installer-whitelist.xml'):
            ET.fromstring(product[path].read())
        ET.fromstring(ext['/etc/permissions/oplus-feature-systemui-listen-state-from-playstore.xml'].read())
        gsf = '/my_product/non_overlay/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk'
        require(sha(system[gsf].read()) == '53be2abf5470ebc3da32cb8560eec4abb682451849094506455c54cca90ed06d',
                'Google Services Framework')
        for path in system:
            if '/etc/permissions/' in path and path.endswith('.xml'):
                require(b'oplus.software.disable_cn_gms"' not in system[path].read(), 'GMS disabled '+path)
    checks.run('CN Google configuration', google_config)
    checks.finish()


def verify_embedded(image, signed):
    """Check every byte of every logical image against the signed staging set."""
    checks = Checks()
    with Path(image.path).open('rb') as src:
        def part(name, offset, size):
            file = signed/(name+'.img')
            require(size == file.stat().st_size, 'Size '+name)
            src.seek(image.base+offset)
            remaining = size
            with file.open('rb') as expected:
                while remaining:
                    length = min(4 << 20, remaining)
                    block = src.read(length)
                    require(len(block) == length and block == expected.read(length),
                            f'{name} differs at block starting at {size-remaining}')
                    remaining -= length
        for key, (offset, size) in image.parts.items():
            checks.run(key, part, key, offset, size)
    checks.finish()


def verify_locale(system, product, region):
    require(region in REGIONAL, 'Unknown region')
    locale = b'en-VN'
    for tree, path in [(product, '/etc/build.prop'), (system, '/system/build.prop'),
                       (system, '/my_product/build.prop'), (system, '/my_region/build.prop')]:
        values = [line for line in tree[path].read().splitlines() if line.startswith(b'ro.product.locale=')]
        require(values == [b'ro.product.locale='+locale], 'Default locale in '+path)


def verify(region, stage, deep=False, output=Path('patched')):
    final=output/(NAMES[region]+'_ishtar_TEST.zip')
    if deep:
        audit(final,region)
        require(final.with_suffix('.zip.sha256').read_text().split() == [digest(final),final.name], 'ZIP checksum')
    with zipfile.ZipFile(final) as z:
        manifest = z.read('manifest.json')
        require(manifest == (stage/region/'manifest.json').read_bytes(), 'Manifest does not match staging')
        if deep:
            for key, row in json.loads(manifest)['images'].items():
                if key != 'super':
                    require(digest(stage/region/'signed'/(key.removesuffix('_a')+'.img')) == row['sha256'],
                            'Signed boot image mismatch '+key)
        require(z.read('update.py')==(ROOT/'update.py').read_bytes(),'Fastboot updater mismatch')
        if region != 'mi':
            require(z.read('camera_check.py')==(ROOT/'camera_check.py').read_bytes(),'Camera checker mismatch')
        require(z.read('ishtar.avbpubkey')==(stage/region/'signed/ishtar.avbpubkey').read_bytes(),'Public key mismatch')
        require(z.getinfo(REC).extract_version<45,'Unexpected ZIP64 updater')
        require(not any(p.lower().endswith(('.pem','.key')) for p in z.namelist()),'Private key in ZIP')
        optional={p for p in z.namelist() if p.startswith('optional/')}
        require(optional == ({'optional/'+p+'.apk' for p in EXTRAS} if region=='mi' else set()),'Optional files')
    superimg=Original(final)
    last=max(offset+n for offset,n in superimg.parts.values())
    print('Free after last logical partition',SUPER-last,'bytes',flush=True)
    product=superimg.image('product')
    gms='/apex/com.google.android.gmssystem.prodvic.apex'
    require(product[gms].read()==Image(stage/region/'product.img')[gms].read(),'Google Play services APEX')
    if region=='mi':
        donor=Image(stage/'gl/my_product.img')
        for name in GOOGLE_APPS:
            files=[k for k in product if k.endswith('/'+name+'/'+name+'.apk')]
            require(len(files)==1, name)
            file=files[0]
            donor_path=file if file in donor else '/non_overlay'+file
            require(product[file].read()==donor[donor_path].read(),name+' differs from signed APK')
        for name in ['BaiduIME','iFlytekIME','MIUIGameCenter','MIUIYoupin','MIUIDuokanReader']:
            require('/data-app/'+name+'/'+name+'.apk' in product,name+' missing')
        require('/priv-app/GooglePlayServicesUpdater/GooglePlayServicesUpdater.apk' not in product,'Original Play Store stub')
        require('/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk' in superimg.image('system_ext'),'Google Services Framework')
        ET.fromstring(product['/etc/permissions/privapp-permissions-ishtar-gms.xml'].read())
        print('Checked HyperOS GMS APKs, stock GMS APEX and retained apps',flush=True)
    else:
        system=superimg.image('system')
        old=Original(BASE[region]).image('system')
        checks = Checks()
        if deep:
            checks.run('signed logical images', verify_embedded, superimg, stage/region/'signed')
        checks.run('Xiaomi camera', lambda: verify_camera(system, product, old, Image(stage/'mi/product.img')))
        checks.run('locale', verify_locale, system, product, region)
        checks.run('donor', lambda: require(MODEL[region].encode()+b'_17.0.2.300(' in
                                           system['/my_manifest/build.prop'].read(), 'Donor release'))
        checks.run('ADB', lambda: require([l for l in system['/system/build.prop'].read().splitlines()
                                            if l.startswith(b'ro.adb.secure=')] == [b'ro.adb.secure=1'],
                                           'ADB configuration'))
        def jar_check(name):
            file='/system/framework/'+name+'.jar'
            jar=system[file].read()
            folder = 'r5-framework' if name=='oplus-services' else 'framework'
            require(jar==(stage/region/folder/(name+'.jar')).read_bytes(),file)
            with zipfile.ZipFile(io.BytesIO(jar)) as j:
                dex=j.read('classes.dex')
                if name=='services':
                    for symbol in [b'handleIshtarEnrollFrame',b'onEnrollmentFrame',b'onEnrollmentProgress']:
                        require(symbol+b'\0' in dex,symbol)
                    engine=[b'Lcom/android/server/IshtarFodEngine;', b'Lcom/android/server/IshtarFodEngine$Session;',
                            b'startHalOperation$ishtar', b'stopHalOperation$ishtar',
                            b'onEnrollResult$ishtar', b'onError$ishtar',
                            b'onEnrollStart', b'onEnrollStop', b'onEnrollError',
                            b'onAuthStart', b'onAuthStop', b'onAuthError']
                    if region=='cn':
                        require(all(v+b'\0' in dex for v in (b'tryIshtarCircleToSearch', b'startContextualSearch',
                                b'heytap.intent.action.ACTIVATE_SPEECH_ASSIST', b'com.android.launcher',
                                b'com.google.android.googlequicksearchbox.ContextualSearch')), 'CN Circle to Search')
                        require(not any(v+b'\0' in dex for v in engine), 'Global FOD engine on CN')
                    else:
                        require(b'tryIshtarCircleToSearch\0' not in dex, 'CN hook on Global')
                        require(all(v+b'\0' in dex for v in engine), 'Global FOD enrollment and authentication engine')
                else:
                    require(b'FaceAidlResponseHandlerExtImpl;' in dex,'ColorOS face enrollment extension')
            require(not any(k.startswith(file+'.') or (k.startswith('/system/framework/oat/') and
                            Path(k).name.startswith(name+'.')) for k in system), 'Stale ART sidecar')
        for name in ('services', 'oplus-services'):
            checks.run(name, jar_check, name)
        for k in old:
            if k.startswith('/system/etc/ishtar-compat/fod-') or k=='/system/etc/ishtar-compat/ishtar-fod.sh':
                checks.run(k, lambda: require(system[k].read()==old[k].read(),'Fingerprint helper '+k))
        checks.run('Play Store', lambda: require('/my_product/priv-app/Phonesky/Phonesky.apk' in system,'Play Store'))
        if region == 'gl':
            from trim_global import KEEP, excluded
            checks.run('Global app selection', require, all(k in system for k in KEEP)
                       and not any(excluded(k) for k in system), 'Global app selection changed')
        odm=checks.run('read ODM', superimg.image, 'odm')
        checks.run('Forte calibration',check_audio_paths,odm,needs=('read ODM',))
        ext=checks.run('read system_ext', superimg.image, 'system_ext')
        for path in ('/etc/init/ishtar-gl-probe.rc', '/etc/ishtar-gl-probe.sh', '/etc/ish-display.sh',
                     '/app/IshtarFrames', '/etc/LocaleApply.jar'):
            checks.run(path, lambda: require(path not in ext,'Diagnostic artifact '+path), needs=('read system_ext',))
        def policy(name):
            contents=ext['/etc/selinux/'+name].read()
            require(b'ishtar_testlog_file' not in contents and b'/metadata/ishtar-test' not in contents,
                    'Diagnostic policy in '+name)
        for name in ('system_ext_sepolicy.cil','system_ext_file_contexts'):
            checks.run(name, policy, name, needs=('read system_ext',))
        def haptics():
            hal=ET.fromstring(odm[MANIFEST].read()).find('hal')
            instance='android.hardware.vibrator.IVibrator/default'
            require(hal.findtext('name')+'.'+hal.findtext('fqname')==instance,'Vibrator manifest')
            code=odm[SERVICE].read()
            require(b'/default\0' in code and b'/vibratorfeature\0' not in code,'Vibrator service instance')
            rc='/etc/init/'+Path(SERVICE).name+'.rc'
            require(b'vibratorfeature-hal-service /odm'+SERVICE.encode() in odm[rc].read(),'Vibrator init service')
            contexts=system['/system/etc/selinux/plat_service_contexts'].read().decode().splitlines()
            require([x.split() for x in contexts if x.split() and x.split()[0]==instance]
                    == [[instance,'u:object_r:hal_vibrator_service:s0']],'Vibrator service context')
            modules=superimg.image('vendor_dlkm')['/lib/modules/modules.load'].read()
            require(b'haptics.ko' in modules,'Haptics module entry')
        checks.run('vibrator', haptics, needs=('read ODM',))
        vendor=checks.run('read vendor', superimg.image, 'vendor')
        from framework_base import verify_system, verify_vendor
        verify_system(system, stage/region, region, checks)
        checks.run('Xiaomi charge hardware', verify_vendor, vendor, needs=('read vendor',))
        checks.run('OPPO region and setup', verify_defaults, system, region)
        checks.run('runtime and OMX', verify_runtime, system, old, vendor, region, needs=('read vendor',))
        checks.run('input port associations', verify_ports, vendor, needs=('read vendor',))
        for label, tree in (('system',system),('product',product),('vendor',vendor),('system_ext',ext),('ODM',odm)):
            checks.run('startup '+label, verify_startup, tree,
                       needs=() if label in ('system','product') else ('read '+label,))
        regional_clients(system, 'system', region, True, checks)
        if ext is not None:
            regional_clients(ext, 'system_ext', region, True, checks)
            checks.run('Telecom, Battery and startup', verify_ext, ext, region)
        if region == 'cn':
            checks.run('GMS and Circle to Search', lambda: verify_cn_gms(system, product, ext, old,
                       Image(stage/'gl/my_product.img')), needs=('read system_ext',))
        else:
            for p in ('/bin/mosey_server','/etc/init/mosey.rc','/etc/vintf/manifest/manifest_mosey.xml',
                      '/lib64/libmosey_daemon_ffi.so','/priv-app/MoseyApp/MoseyApp/MoseyApp.apk'):
                checks.run(p, lambda: require(p in ext,p), needs=('read system_ext',))
        checks.finish()
        print('Checked ColorOS framework enrollment, fingerprint helpers, GMS and vibration registration',flush=True)
    print('Verified installed content in',final,flush=True)


if __name__=='__main__':
    verify(sys.argv[1],Path(sys.argv[2]),'--deep' in sys.argv[3:])
