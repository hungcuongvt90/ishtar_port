"""Audit and preinstall the user's original Photos APKs and required ARM64 libraries."""
from dataclasses import replace
from pathlib import Path
import json
import re
import shutil
import stat
import struct
import subprocess
import sys
import zipfile

from checks import require
from framework_base import sdk, sha
from update import digest
from android_auto import manifest

SRC=Path(__file__).resolve().parent
SOURCE=SRC/'assets/google-photos-8.4.0.1038368332'
PACKAGE='com.google.android.apps.photos'
VERSION=52841733
VERSION_NAME='8.4.0.1038368332'
CERT='5aad2bee6db95d17e05a08d7d1e64c10a1511879154483916b6ae6c7fd9cb0c6'
APKS={
 'base.apk':'c376f7dc0e5ea35f97eddf50d2a605f7fc3eb8ad2f36bf14c0c42517329ebbe5',
 'split_config.arm64_v8a.apk':'d2e3a54cd89d1fab897b255614c2b4074318161bcaafa5dabf590b0ad73a4b0d',
 'split_config.en.apk':'ad29de364ba7afe948d010e51e66b8787589131de182721ad8f30a75e5adec89',
 'split_config.xxxhdpi.apk':'ed294cb6979498583ed917e9a439840ee0ebb44cd889f9a41c4dec7d77eb190b'}
DEST='/my_product/app/GooglePhotos'
BASE=DEST+'/GooglePhotos.apk'
NOTICE='/system/etc/licenses/PixelMask-MIT.txt'


def prepare(work):
    folder=work/'photos';folder.mkdir()
    libs=folder/'lib/arm64';libs.mkdir(parents=True)
    require({path.name for path in SOURCE.glob('*.apk')}==set(APKS),'Exact captured Photos split set')
    native={}
    for name,pin in APKS.items():
        source=SOURCE/name;require(digest(source)==pin,'Captured Photos '+name)
        apk=folder/name;shutil.copyfile(source,apk)
        signer=subprocess.check_output([sdk()/'apksigner','verify','--min-sdk-version','37',
            '--max-sdk-version','37','--print-certs',apk],text=True)
        require('V3.1 Signer: (minSdkVersion=33, maxSdkVersion=2147483647) certificate SHA-256 digest: '+CERT in signer,
                'Original current Photos signer '+name)
        badge=subprocess.check_output([sdk()/'aapt2','dump','badging',apk],text=True)
        require(badge.startswith("package: name='%s' versionCode='%d'"%(PACKAGE,VERSION)),'Photos package/version '+name)
        xml=manifest(apk)
        if name=='base.apk':
            require("versionName='%s'"%VERSION_NAME in badge,'Photos version name')
            require(':extractNativeLibs(0x010104ea)=true' in xml,'Extracted Photos native libraries')
            require(':requiredSplitTypes(0x0101064e)="base__abi,base__density"' in xml,'Required Photos ABI/density splits')
            require('sharedUserId' not in xml,'Photos keeps its own application UID')
        else:require("split='%s'"%name.removeprefix('split_').removesuffix('.apk') in badge,'Photos split identity '+name)
        subprocess.run([sdk()/'zipalign','-c','-P','16','4',apk],check=True)
        with zipfile.ZipFile(apk) as archive:
            require(archive.testzip() is None and len(archive.namelist())==len(set(archive.namelist())),'Intact Photos APK '+name)
            paths=[value for value in archive.namelist() if value.startswith('lib/') and value.endswith('.so')]
            require((name=='split_config.arm64_v8a.apk' and len(paths)==10) or not paths,'Photos ARM64 library placement')
            for path in paths:
                require(path.startswith('lib/arm64-v8a/') and '/' not in path.removeprefix('lib/arm64-v8a/'), 'Photos ARM64 library path')
                data=archive.read(path)
                require(data[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',data,18)[0]==183,'Photos AArch64 ELF')
                local=libs/Path(path).name;local.write_bytes(data);native[local.name]=sha(data)
        (folder/(name+'.signer.txt')).write_text(signer)
        (folder/(name+'.manifest.txt')).write_text(xml)
    require(len(native)==10,'All ten Photos native libraries extracted for read-only preinstall')
    (folder/'PixelMask-MIT.txt').write_bytes((SRC/'licenses/PixelMask-MIT.txt').read_bytes())
    receipt={'package':PACKAGE,'version_code':VERSION,'version_name':VERSION_NAME,'certificate':CERT,
        'apks':APKS,'native':native,'extract_native_libs':True,'preinstall_is_privileged':False,
        'origin':'User-authorized connected phone, with matching phone hashes before and after capture',
        'files':{str(path.relative_to(folder)):digest(path) for path in sorted(folder.rglob('*')) if path.is_file()}}
    (folder/'verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    print('Verified original Google Photos signatures, all four APKs and ten extracted ARM64 libraries',flush=True)


def assets(tree,folder):
    receipt=json.loads((folder/'verified.json').read_text())
    require(receipt['package']==PACKAGE and receipt['apks']==APKS and receipt['certificate']==CERT,'Photos audit receipt identity')
    require(all(digest(folder/path)==pin for path,pin in receipt['files'].items()),'Photos assets changed since audit')
    require(DEST not in tree and NOTICE not in tree,'Unused Photos and license paths')
    directory=tree['/my_product/app']
    file=next(node for path,node in tree.items() if path.startswith('/my_product/app/') and path.endswith('.apk'))
    result={};index=0
    def add(path,node,data=None,mode=None):
        nonlocal index
        require(path not in tree and path not in result,'Refusing Photos overwrite '+path)
        result[path]=replace(node,nid=-20500-index,mode=mode or node.mode);index+=1
        if data is not None:result[path]=result[path].changed(data)
    for suffix in ('','/lib','/lib/arm64'):add(DEST+suffix,directory)
    for name in APKS:add(BASE if name=='base.apk' else DEST+'/'+name,file,(folder/name).read_bytes(),stat.S_IFREG|0o644)
    for name in receipt['native']:add(DEST+'/lib/arm64/'+name,file,(folder/'lib/arm64'/name).read_bytes(),stat.S_IFREG|0o644)
    if '/system/etc/licenses' not in tree:add('/system/etc/licenses',tree['/system/etc'])
    add(NOTICE,file,(folder/'PixelMask-MIT.txt').read_bytes(),stat.S_IFREG|0o644)
    for path,node in result.items():
        require(node.uid==0 and node.gid==0 and node.attrs.get('security.selinux')==b'u:object_r:system_file:s0','Photos metadata '+path)
    return result


def verify_tree(tree,folder):
    receipt=json.loads((folder/'verified.json').read_text())
    expected={BASE}|{DEST+'/'+name for name in APKS if name!='base.apk'}
    require({path for path in tree if path.startswith(DEST+'/') and path.endswith('.apk')}==expected,'One Photos base and exact split set')
    for name,pin in APKS.items():require(sha(tree[BASE if name=='base.apk' else DEST+'/'+name].read())==pin,'Packaged Photos '+name)
    require({Path(path).name for path in tree if path.startswith(DEST+'/lib/arm64/')}==set(receipt['native']),'Exact preinstalled Photos native set')
    for name,pin in receipt['native'].items():require(sha(tree[DEST+'/lib/arm64/'+name].read())==pin,'Packaged Photos native '+name)
    require(tree[NOTICE].read()==(SRC/'licenses/PixelMask-MIT.txt').read_bytes(),'Packaged MIT notice')


if __name__=='__main__':prepare(Path(sys.argv[1]))
