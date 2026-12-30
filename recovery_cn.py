"""Publish the concrete CN image set in the audited Global Skyward ZIP layout."""
from pathlib import Path
import hashlib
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
from recovery_verified import TARGETS
from recovery_framework import patch_image
from recovery_layout import replace_stored
from recovery_ports import check_probe, installer as global_installer, V18, LENGTH
from sign_cn import capacities
from ir_remote import ORIGIN, APK_SHA, LIBRARIES
from sensor_config import CONFIG, CURVE
import recovery_pack as rp
import android_auto as auto

TITLE=b'ColorOS17_PMA120_17.0.2.300_CN_GMS_R8_RECOVERY_SKYWARD_V19 for Xiaomi 13 Ultra (ishtar)'


def installer(archive,manifest,length):
    script=global_installer(archive,manifest,length).rstrip(b' ')
    script=script.replace(b'ColorOS 17 Global ishtar V19',b'ColorOS 17 CN GMS ishtar V19')
    script=script.replace(b'ishtar-v19.',b'ishtar-cn-v19.')
    require(b'CN GMS ishtar V19' in script and b'Global ishtar' not in script and len(script)<=rp.RESERVE,'CN installer identity')
    subprocess.run(['sh','-n'],input=script,check=True)
    return script.ljust(rp.RESERVE,b' ')


def check_build(work):
    check_probe(work)
    receipt=json.loads((work/'system-verified.json').read_text())
    require(set(receipt['images'])=={n+'_a' for n in TARGETS} and receipt['avb_flags']==0,'CN signed image set')
    for name,pin in receipt['images'].items():
        require(digest(work/'signed'/(name[:-2]+'.img'))==pin,'CN signed image changed '+name)
    require(digest(work/'gms-verified.json')==receipt['gms_receipt_sha256'],'CN GMS integration receipt')
    tree=Image(work/'signed/system.img')
    pins=json.loads((work/'build/verified.json').read_text())
    for name,pin in pins.items():
        require(hashlib.sha256(tree['/system/framework/'+name+'.jar'].read()).hexdigest()==pin,'CN packaged '+name)
    auto.verify_tree(tree,work/'android-auto')
    require(hashlib.sha256(tree[ORIGIN+'/ConsumerIRApp.apk'].read()).hexdigest()==APK_SHA,'CN retained IR APK')
    for name in LIBRARIES:
        require(tree[ORIGIN+'/lib/arm64/'+name].read()==(work/'remote/lib/arm64'/name).read_bytes(),'CN IR library '+name)
    for path in (CONFIG,CURVE):require(tree[path].read()==(work/'config'/Path(path).name).read_bytes(),'CN brightness configuration')
    return receipt


def build(template,work,output):
    for path in (output,output.with_suffix('.zip.sha256')):
        if os.path.lexists(path):raise FileExistsError(path)
    sizes=capacities(template);receipt=check_build(work);hashes=receipt['images']
    with zipfile.ZipFile(template) as archive:
        old=rp.read_manifest(archive.read('manifest'))
        for name in ('helper','bootctl'):
            require(archive.read(name)==(work/name).read_bytes(),'Audited recovery tool '+name)
        rows=['title='+TITLE.decode()]
        for name,(offset,length,pin) in old.items():rows.append(f'{name}={offset},{length},{hashes.get(name,pin)}')
        manifest=('\n'.join(rows)+'\n').encode().ljust(4096,b' ')
        require(len(manifest)==4096,'CN manifest reserve')
        script=installer(archive,manifest,LENGTH)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='.cn-v19-') as folder:
        temp=Path(folder)/output.name
        if sys.platform=='darwin':subprocess.run(['cp','-c',template,temp],check=True)
        else:shutil.copyfile(template,temp)
        require(not temp.samefile(template),'Independent CN archive')
        for name,pin in hashes.items():
            source=work/'signed'/(name[:-2]+'.img')
            require(source.stat().st_size==old[name][1]==sizes[name[:-2]],'CN fixed image length '+name)
            patch_image(temp,'images/'+name+'.img',source,pin)
        replace_stored(temp,{'manifest':manifest,rp.INSTALLER:script})
        require(temp.stat().st_size==LENGTH,'Same Skyward ZIP layout')
        rp.audit(temp,True,require_full_physical=True)
        with zipfile.ZipFile(temp) as archive:
            require(archive.read('manifest')==manifest and archive.read(rp.INSTALLER)==installer(archive,manifest,LENGTH),'CN installer readback')
            require(rp.read_manifest(manifest)=={n:(o,s,hashes.get(n,p)) for n,(o,s,p) in old.items()},'All fourteen CN manifest digests')
        pin=digest(temp);os.link(temp,output)
        with output.with_suffix('.zip.sha256').open('x') as stream:print(pin,'',output.name,file=stream)
    (work/'release-verified.json').write_text(json.dumps({'file':str(output),'sha256':pin,'size':LENGTH,
        'images':hashes,'installed':False,'cn_boot_tested':False,'vehicle_connection_tested':False},indent=2)+'\n')
    print('CN V19 Skyward ZIP verified '+str(output)+' '+pin,flush=True)


if __name__=='__main__':build(*map(Path,sys.argv[1:]))
