"""Preinstall the exact Android Auto split package captured from the user's phone."""
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree as ET
import json
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from checks import require
from images import Image
from framework_base import sdk, sha
from update import digest
from framework_ports import BASE_SYSTEM

SRC = Path(__file__).resolve().parent
SOURCE = SRC/'assets/android-auto-18.2.664664'
PACKAGE = 'com.google.android.projection.gearhead'
VERSION = 182664664
VERSION_NAME = '18.2.664664-release'
CERT = '1ca8dcc0bed3cbd872d2cb791200c0292ca9975768a82d676b8b424fb65b5295'
APKS = {
    'base.apk': '2d6503c1a2bdac1ff30252061ee9e0676cc321d8ebcb9539ef7052f67733eb00',
    'split_config.arm64_v8a.apk': '77e85d221533169946585cbaaa96486c350e7e0f3260f7d9b4ffc635ba88581f',
    'split_config.en.apk': 'e17ca8b853ee79ff054e1ae15c8765aac2e358522412009b1f830c2d66e1f4b5',
    'split_config.xxxhdpi.apk': 'b0642fb18b8487b8578f3a711eae479fcd3c174c5389d5ad0cdc4893a18daef1',
}
DEST = '/my_product/priv-app/AndroidAutoStub'
BASE = DEST+'/AndroidAutoStub.apk'
BACKUP = BASE+'.reference'
STUB_SHA = '8cd34781445d122621f1ecc75eb92e71c519cb73a40585c46107543f7ca85345'
PRIV = '/my_product/etc/permissions/privapp-permissions-ishtar-android-auto.xml'
ADDITIONAL = {'android.permission.GET_ROLE_HOLDERS'}
PRIV_XML = ('''<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.google.android.projection.gearhead">
        <permission name="android.permission.GET_ROLE_HOLDERS"/>
    </privapp-permissions>
</permissions>
''').encode()


def manifest(apk):
    return subprocess.check_output([sdk()/'aapt2','dump','xmltree',apk,'--file','AndroidManifest.xml'],text=True)


def permission_levels(text):
    output={}
    for block in re.split(r'\n(?=      E: )',text):
        if not block.startswith('      E: permission '):continue
        name=re.search(r':name\([^)]*\)="([^"]+)"',block)
        level=re.search(r':protectionLevel\([^)]*\)=(\S+)',block)
        if name:output[name[1]]=int(level[1],0) if level else 0
    require(bool(output),'Platform permission declarations')
    return output


def allowlist(tree):
    output=set()
    for path,node in tree.items():
        if not path.startswith('/my_product/etc/permissions/') or not path.endswith('.xml'):continue
        data=node.read()
        if PACKAGE.encode() not in data:continue
        doc=ET.fromstring(data)
        for row in doc.findall("privapp-permissions[@package='%s']"%PACKAGE):
            output.update(r.attrib['name'] for r in row.findall('permission'))
    return output


def prepare(root,work,tree=None):
    folder=work/'android-auto';folder.mkdir()
    require({p.name for p in SOURCE.glob('*.apk')}==set(APKS),'Complete captured Android Auto split set')
    base_manifest=None
    for name,pin in APKS.items():
        source=SOURCE/name
        require(digest(source)==pin,'Captured Android Auto '+name)
        apk=folder/name;shutil.copyfile(source,apk)
        signer=subprocess.check_output([sdk()/'apksigner','verify','--min-sdk-version','37',
            '--max-sdk-version','37','--print-certs',apk],text=True)
        require('certificate SHA-256 digest: '+CERT in signer,'Android Auto split signer '+name)
        badge=subprocess.check_output([sdk()/'aapt2','dump','badging',apk],text=True)
        require(badge.startswith("package: name='%s' versionCode='%d'"%(PACKAGE,VERSION)), 'Android Auto identity '+name)
        xml=manifest(apk)
        if name=='base.apk':
            require("versionName='%s'"%VERSION_NAME in badge,'Android Auto version name')
            require(':sharedUserId(0x0101000b)="'+PACKAGE+'"' in xml,'Retain Android Auto shared UID')
            require(':extractNativeLibs(0x010104ea)=false' in xml,'Uncompressed native library loading')
            require(':requiredSplitTypes(0x0101064e)="base__abi,base__density"' in xml,'Required ABI and density splits')
            base_manifest=xml
        else:
            split=name.removeprefix('split_').removesuffix('.apk')
            require("split='%s'"%split in badge,'Android Auto split name '+name)
        subprocess.run([sdk()/'zipalign','-c','-P','16','4',apk],check=True)
        with zipfile.ZipFile(apk) as archive:
            require(archive.testzip() is None and len(archive.namelist())==len(set(archive.namelist())), 'Intact Android Auto '+name)
            native=[n for n in archive.namelist() if n.startswith('lib/') and n.endswith('.so')]
            if name=='split_config.arm64_v8a.apk':
                require(len(native)==11 and all(n.startswith('lib/arm64-v8a/') and
                    archive.getinfo(n).compress_type==zipfile.ZIP_STORED for n in native),'Complete uncompressed ARM64 libraries')
            else:require(not native,'No unexpected Android Auto native libraries')
        (folder/(name+'.signer.txt')).write_text(signer)
        (folder/(name+'.manifest.txt')).write_text(xml)
    if tree is None:
        baseline=root/'v18-final/signed/system.img'
        require(digest(baseline)==BASE_SYSTEM,'Expected verified V18 system')
        tree=Image(baseline)
    stub=tree[BASE].read()
    require(sha(stub)==STUB_SHA,'Original Android Auto stub retained')
    (folder/'AndroidAutoStub.apk.reference').write_bytes(stub)
    original_signer=subprocess.check_output([sdk()/'apksigner','verify','--min-sdk-version','37',
        '--max-sdk-version','37','--print-certs',folder/'AndroidAutoStub.apk.reference'],text=True)
    require('certificate SHA-256 digest: '+CERT in original_signer,'Same Android Auto active signer as original system stub')
    require(':sharedUserId(0x0101000b)="'+PACKAGE+'"' in manifest(folder/'AndroidAutoStub.apk.reference'),
        'Same shared UID as original system stub')
    (folder/'original-stub.signer.txt').write_text(original_signer)
    (folder/'permissions.xml').write_bytes(PRIV_XML)
    platform=folder/'framework-res.apk'
    platform.write_bytes(tree['/system/framework/framework-res.apk'].read())
    levels=permission_levels(manifest(platform));platform.unlink()
    requested=set()
    for block in re.split(r'\n(?=      E: )',base_manifest):
        if block.startswith('      E: uses-permission'):
            name=re.search(r':name\([^)]*\)="([^"]+)"',block)
            if name:requested.add(name[1])
    privileged={p for p in requested if levels.get(p,0)&0x10}
    existing=allowlist(tree)
    require(privileged-existing==ADDITIONAL,'Review any changed Android Auto privileged permission requirements')
    audit={'requested':sorted(requested),'platform_privileged':sorted(privileged),
        'existing_allowlist':sorted(existing),'additional_allowlist':sorted(ADDITIONAL)}
    (folder/'permissions.json').write_text(json.dumps(audit,sort_keys=True,indent=2)+'\n')
    files={p.name:digest(p) for p in sorted(folder.iterdir()) if p.is_file()}
    receipt={'package':PACKAGE,'version_code':VERSION,'version_name':VERSION_NAME,'certificate':CERT,
        'origin':'User-provided connected phone; captured before and after matching device hashes',
        'apks':APKS,'original_stub_sha256':STUB_SHA,'files':files}
    (folder/'verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    print('Verified Android Auto '+VERSION_NAME+', all four signed splits, native alignment and privileged allowlist',flush=True)


def assets(tree,folder):
    receipt=json.loads((folder/'verified.json').read_text())
    require(receipt['package']==PACKAGE and receipt['apks']==APKS and receipt['certificate']==CERT,'Android Auto receipt identity')
    require(all(digest(folder/p)==pin for p,pin in receipt['files'].items()),'Android Auto asset changed since audit')
    require(sha(tree[BASE].read())==STUB_SHA and BACKUP not in tree and PRIV not in tree,'Original stub and unused backup paths')
    template=tree[BASE]
    output={BASE:template.changed((folder/'base.apk').read_bytes()),
        BACKUP:replace(template,nid=-19300).changed(template.read())}
    for idx,name in enumerate(APKS):
        if name!='base.apk':
            output[DEST+'/'+name]=replace(template,nid=-19301-idx).changed((folder/name).read_bytes())
    permissions=next(n for p,n in tree.items() if p.startswith('/my_product/etc/permissions/') and p.endswith('.xml'))
    output[PRIV]=replace(permissions,nid=-19400,mode=stat.S_IFREG|0o644).changed(PRIV_XML)
    require(output[BACKUP].read()==tree[BASE].read(),'Byte-identical stub reference')
    for path,node in output.items():
        require(path==BASE or path not in tree,'Unexpected Android Auto overwrite '+path)
        require(node.uid==0 and node.gid==0 and node.attrs.get('security.selinux')==b'u:object_r:system_file:s0',
            'Android Auto system metadata '+path)
    return output


def verify_tree(tree,folder):
    for name,pin in APKS.items():
        path=BASE if name=='base.apk' else DEST+'/'+name
        require(sha(tree[path].read())==pin,'Packaged Android Auto '+name)
    require(sha(tree[BACKUP].read())==STUB_SHA,'Packaged original stub reference')
    require(tree[PRIV].read()==PRIV_XML,'Packaged Android Auto permission allowlist')
    require({p for p in tree if p.startswith(DEST+'/') and p.endswith('.apk')}
            =={BASE}|{DEST+'/'+n for n in APKS if n!='base.apk'},'One base APK with exact split set')


if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
