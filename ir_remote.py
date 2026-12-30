"""Carry the unmodified, Oplus-signed CN IR Remote and its ARM64 libraries."""
from pathlib import Path
from dataclasses import replace
import json
import os
import re
import stat
import subprocess
import sys
import zipfile
from checks import require
from framework import classpath
from images import Image
from framework_base import sdk, sha
from superimg import Original
from update import digest

SRC = Path(__file__).resolve().parent
DONOR = 'ColorOS_17_China_PMA110_GMS_for_ishtar_v1.0.zip'
DONOR_SHA = '5de36ed21fd5039b854d3a39e50156abca7bf55ad71bd803327bf5f4cbe03b84'
APK_SHA = '9b8fd63d76a9c1afee048f50809f171ebc208156849db476ba66c8fdc78694a5'
CERT = 'c9305ee38a28e5ee0e469b7f66164af4dc680d6141b8f56a090e6de25578b651'
PACKAGE = 'com.oplus.consumerIRApp'
VERSION = 170000035
ORIGIN = '/my_product/del-app/ConsumerIRApp'
DEST = '/my_product/app/ConsumerIRApp'
LIBRARIES = {'libimage_processing_util_jni.so', 'libimagepipeline.so', 'libkksdk.so', 'libluajava.so'}
PUBLIC = {'libandroid.so','libc.so','libdl.so','liblog.so','libm.so','libz.so',
          'libjnigraphics.so','libGLESv2.so','libEGL.so','libstdc++.so'}


def prepare(root, work):
    folder=work/'remote';folder.mkdir()
    donor=SRC.parent/DONOR
    require(digest(donor)==DONOR_SHA,'Expected original CN ishtar donor')
    tree=Original(donor).image('system')
    data=tree[ORIGIN+'/ConsumerIRApp.apk'].read()
    require(sha(data)==APK_SHA,'Expected CN IR Remote 17.0.35 (also verified in PMA120 .300)')
    apk=folder/'ConsumerIRApp.apk';apk.write_bytes(data)
    cert=subprocess.check_output([sdk()/'apksigner','verify','--min-sdk-version','37',
        '--max-sdk-version','37','--print-certs',apk],text=True)
    require('certificate SHA-256 digest: '+CERT in cert,'Original Oplus APK signature')
    badge=subprocess.check_output([sdk()/'aapt2','dump','badging',apk],text=True)
    manifest=subprocess.check_output([sdk()/'aapt2','dump','xmltree',apk,'--file','AndroidManifest.xml'],text=True)
    require(badge.startswith("package: name='%s' versionCode='%d'"%(PACKAGE,VERSION)), 'IR package identity')
    require("name='android.permission.TRANSMIT_IR'" in badge and "launchable-activity:" in badge,'IR permission and launcher entry')
    require("uses-library:'" not in badge, 'No required shared Java libraries')
    require('sharedUserId' not in manifest,'Standalone app UID')
    (folder/'badging.txt').write_text(badge);(folder/'manifest.txt').write_text(manifest)
    (folder/'signer.txt').write_text(cert)
    readelf=next((sdk().parents[1]/'ndk').glob('29.0.14206865/toolchains/llvm/prebuilt/*/bin/llvm-readelf'))
    libs=folder/'lib/arm64';libs.mkdir(parents=True)
    needed={}
    with zipfile.ZipFile(apk) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())), 'Unique intact APK')
        paths={n for n in z.namelist() if n.startswith('lib/')}
        require(paths=={'lib/arm64-v8a/'+n for n in LIBRARIES}, 'Exact ARM64 library set')
        require('assets/kkoffline16.db' in z.namelist(), 'Bundled offline remote database')
        for name in sorted(LIBRARIES):
            local=libs/name;local.write_bytes(z.read('lib/arm64-v8a/'+name))
            info=subprocess.check_output([readelf,'--file-header','--dynamic',local],text=True)
            require('AArch64' in info and 'ELF64' in info,'ARM64 ELF '+name)
            dependencies=re.findall(r'\(NEEDED\).*?\[([^]]+)\]',info)
            require(set(dependencies)<=PUBLIC|LIBRARIES,'Unresolved/private native dependency '+name+': '+str(dependencies))
            needed[name]=dependencies
            (folder/(name+'.elf.txt')).write_text(info)
    # Inspect actual DEX calls, rather than relying on package names or strings.
    ir=subprocess.check_output(['java','-cp',str(work/'build')+os.pathsep+classpath(),
        'IshtarHookAudit','--ir',apk],text=True)
    require(ir.splitlines()[-1].startswith('PASS|IR'),'IR call path')
    (folder/'ir-api.tsv').write_text(ir)
    paths=[p for p in folder.rglob('*') if p.is_file()]
    receipt={'package':PACKAGE,'version_code':VERSION,'apk_sha256':APK_SHA,'certificate':CERT,
             'source':DONOR,'source_sha256':DONOR_SHA,'native_needed':needed,
             'files':{str(p.relative_to(folder)):digest(p) for p in sorted(paths)}}
    (folder/'verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    print('Verified CN IR Remote signature, ARM64 dependencies, offline database and Android IR calls',flush=True)


def assets(tree, folder):
    receipt=json.loads((folder/'verified.json').read_text())
    require(receipt['package']==PACKAGE and receipt['apk_sha256']==APK_SHA,'IR receipt identity')
    require(all(digest(folder/p)==pin for p,pin in receipt['files'].items()),'IR asset changed since audit')
    require(DEST not in tree,'Keep every existing system application')
    directory=tree['/my_product/app']
    require(stat.S_ISDIR(directory.mode),'System app parent')
    file=next(n for p,n in tree.items() if p.startswith('/my_product/app/') and p.endswith('.apk'))
    # Native libraries accompany a preinstalled extractNativeLibs=true APK.
    output={DEST:replace(directory,nid=-19000)}
    for idx,path in enumerate(sorted([folder/'ConsumerIRApp.apk',*(folder/'lib/arm64').glob('*.so')])):
        relative=path.relative_to(folder).as_posix()
        target=DEST+'/'+relative
        output[target]=replace(file,nid=-19100-idx,mode=stat.S_IFREG|0o644).changed(path.read_bytes())
    for idx,suffix in enumerate(('/lib','/lib/arm64')):
        output[DEST+suffix]=replace(directory,nid=-19200-idx)
    for path,node in output.items():
        require(path not in tree,'Refusing to overwrite existing file '+path)
        require(node.uid==0 and node.gid==0 and node.attrs.get('security.selinux')==b'u:object_r:system_file:s0', 'IR system metadata '+path)
    return output


if __name__=='__main__': prepare(*map(Path,sys.argv[1:]))
