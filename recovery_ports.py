"""Retain V18's installer and all fourteen partitions except system and its descriptor."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from checks import require
from images import Image
from update import digest
import recovery_pack as rp
from recovery_layout import replace_stored
from recovery_verified import TARGETS
from recovery_framework import patch_image
from recovery_sensors import installer as previous,LENGTH
from framework_ports import source_pins,PINS,BASE_SYSTEM
from ir_remote import DEST,APK_SHA,LIBRARIES
from system_ports import VBMETA
import android_auto

V18='6b923d86e1d64fb30776b402b939df8e8ef168f7ca6f87e9f223586d06ac73ea'
OLD={'system_a':BASE_SYSTEM,'vbmeta_system_a':VBMETA}
PROBE_PATHS={'build/'+name+'.jar' for name in PINS}
PROBE_PATHS.update({'build/hooks.tsv','build/verified.json','build/source-sha256.json',
    'probe/classes.dex','probe/boot/classes.dex','probe/boot.jar','probe/run.sh','probe/inventory.json',
    'remote/ConsumerIRApp.apk','remote/verified.json','remote/ir-api.tsv'})
PROBE_PATHS.update('remote/lib/arm64/'+name for name in LIBRARIES)
PROBE_PATHS.update('android-auto/'+name for name in android_auto.APKS)
PROBE_PATHS.update({'android-auto/verified.json','android-auto/permissions.json','android-auto/permissions.xml',
    'android-auto/AndroidAutoStub.apk.reference'})


def installer(z,manifest,length):
    script=previous(z,manifest,length).replace(b'V18',b'V19').replace(b'ishtar-v18.',b'ishtar-v19.')
    require(len(script)==rp.RESERVE and b'V19 verified' in script and b'ishtar-v19.' in script,'V19 installer')
    subprocess.run(['sh','-n'],input=script,check=True)
    return script


def check_probe(work):
    receipt=json.loads((work/'probe-verified.json').read_text())
    require(set(receipt)==PROBE_PATHS and all(digest(work/p)==pin for p,pin in receipt.items()),
            'Build differs from successful V19 Android probe')
    require(json.loads((work/'build/source-sha256.json').read_text())==source_pins(),
            'Source differs from tested V19 source')


def check_build(work,root):
    check_probe(work)
    receipt=json.loads((work/'system-verified.json').read_text())
    require(receipt['base_system']==BASE_SYSTEM and receipt['all_contents_and_attributes_verified']
            and receipt['removed']==[],'All V18 files retained and verified')
    for part,pin in receipt['images'].items():
        require(digest(work/'signed'/(part[:-2]+'.img'))==pin,'System image changed since verification')
    tree=Image(work/'signed/system.img')
    require(len(tree)==receipt['nodes'],'Verified tree node count')
    pins=json.loads((work/'build/verified.json').read_text())
    require(set(pins)==set(PINS),'Framework set')
    for name,pin in pins.items():
        require(__import__('hashlib').sha256(tree['/system/framework/'+name+'.jar'].read()).hexdigest()
                ==pin==digest(work/'build'/(name+'.jar')),'Packaged '+name)
    require(__import__('hashlib').sha256(tree[DEST+'/ConsumerIRApp.apk'].read()).hexdigest()==APK_SHA,'Packaged signed IR client')
    android_auto.verify_tree(tree,work/'android-auto')


def build(source,work,output,root):
    side=output.with_suffix('.zip.sha256')
    for path in (output,side):
        if os.path.lexists(path):raise FileExistsError(path)
    require(source.stat().st_size==LENGTH and digest(source)==V18,'Expected verified Global V18')
    check_build(work,root)
    hashes=json.loads((work/'system-verified.json').read_text())['images']
    require(set(hashes)==set(OLD),'Only system and vbmeta_system may change')
    with zipfile.ZipFile(source) as archive:
        old=archive.read('manifest');rows=rp.read_manifest(old)
        require(list(rows)==['helper']+[name+'_a' for name in TARGETS],'Target set')
        require(archive.read(rp.INSTALLER)==previous(archive,old,LENGTH),'V18 installer identity')
        require(all(archive.read(n)==(work/n).read_bytes() for n in ('helper','bootctl')),'Recovery tools unchanged')
        manifest=old.replace(b'SKYWARD_V18 ',b'SKYWARD_V19 ')
        for key,value in hashes.items():
            require(rows[key][2]==OLD[key] and value!=OLD[key],key)
            manifest=manifest.replace(OLD[key].encode(),value.encode())
        require(rp.read_manifest(manifest)=={k:(o,n,hashes.get(k,h)) for k,(o,n,h) in rows.items()},'Only intended image digests changed')
        script=installer(archive,manifest,LENGTH)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='.v19-') as directory:
        temp=Path(directory)/output.name
        if sys.platform=='darwin':subprocess.run(['cp','-c',source,temp],check=True)
        else:shutil.copyfile(source,temp)
        require(not temp.samefile(source),'Independent archive')
        for key,value in hashes.items():
            patch_image(temp,'images/'+key+'.img',work/'signed'/(key[:-2]+'.img'),value)
        replace_stored(temp,{'manifest':manifest,rp.INSTALLER:script})
        require(temp.stat().st_size==LENGTH,'Fixed archive size')
        rp.audit(temp,True,require_full_physical=True)
        with zipfile.ZipFile(temp) as archive:
            require(archive.read('manifest')==manifest and archive.read(rp.INSTALLER)==installer(archive,manifest,LENGTH),'Installer readback')
            require(all(archive.read(n)==(work/n).read_bytes() for n in ('helper','bootctl')),'Recovery tools readback')
        pin=digest(temp);os.link(temp,output)
        with side.open('x') as stream:print(pin,'',output,file=stream)
        (work/'release-verified.json').write_text(json.dumps({'file':str(output),'size':LENGTH,
            'sha256':pin,'images':hashes,'installed':False},indent=2)+'\n')
        print('V19 verified all fourteen images, archive offsets, hashes and recovery installer '+pin,flush=True)


if __name__=='__main__':build(*map(Path,sys.argv[1:]))
