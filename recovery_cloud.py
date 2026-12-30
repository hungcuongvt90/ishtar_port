"""Publish independently verified Global and concrete CN V20 Skyward archives."""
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
from recovery_ports import installer as previous,V18,LENGTH
from verify_cloud import check_probe
from system_cloud import GLOBAL,cloud_receipt
import recovery_pack as rp
import android_auto
import photos
import permission_overlay

V19='599ec14d4dbae435829d3e5db7688aceeeb9c2ebbb68d81c92fe2844663c614d'
TITLES={
 'gl':b'ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY_SKYWARD_V20 for Xiaomi 13 Ultra (ishtar)',
 'cn':b'ColorOS17_PMA120_17.0.2.300_CN_GMS_R8_RECOVERY_SKYWARD_V20 for Xiaomi 13 Ultra (ishtar)'}

def installer(archive,manifest,length,region='gl'):
    script=previous(archive,manifest,length).rstrip(b' ').replace(b'V19',b'V20').replace(b'ishtar-v19.',b'ishtar-v20.')
    if region=='cn':script=script.replace(b'Global ishtar V20',b'CN GMS ishtar V20').replace(b'ishtar-v20.',b'ishtar-cn-v20.')
    require(len(script)<=rp.RESERVE and b'V20 verified' in script,'V20 installer identity')
    subprocess.run(['sh','-n'],input=script,check=True);return script.ljust(rp.RESERVE,b' ')

def check_build(work,region):
    check_probe(work);receipt=json.loads((work/'system-verified.json').read_text());hashes=receipt['images']
    expected={p+'_a' for p in TARGETS} if region=='cn' else {'system_a','system_ext_a','vbmeta_system_a'}
    require(set(hashes)==expected,'Complete intended V20 image set')
    for name,pin in hashes.items():require(digest(work/'signed'/(name[:-2]+'.img'))==pin,'V20 signed image changed '+name)
    if region=='gl':
        require(receipt['base_system']==GLOBAL['system'] and receipt['removed']==[] and receipt['all_contents_and_attributes_verified'],'All V19 files retained')
        permission_overlay.verify_tree(Image(work/'signed/system_ext.img'),work/'permission-overlay')
    else:
        require(receipt['avb_flags']==0 and receipt['gms_receipt_sha256']==digest(work/'gms-verified.json'),'Concrete full CN GMS verification')
    tree=Image(work/'signed/system.img');pins=json.loads((work/'build/verified.json').read_text())
    require(json.loads((work/'cloud-compatibility.json').read_text())==cloud_receipt(tree),
            'Packaged Cloud restore client differs from the audited compatibility receipt')
    for name,pin in pins.items():
        require(hashlib.sha256(tree['/system/framework/'+name+'.jar'].read()).hexdigest()==pin==digest(work/'build'/(name+'.jar')),'V20 packaged '+name)
    android_auto.verify_tree(tree,work/'android-auto');photos.verify_tree(tree,work/'photos')
    return receipt

def build(template,work,output,region):
    for path in (output,output.with_suffix('.zip.sha256')):
        if os.path.lexists(path):raise FileExistsError(path)
    require(region in TITLES,'Explicit V20 region')
    require(template.stat().st_size==LENGTH and digest(template)==(V19 if region=='gl' else V18),'Verified region-specific Skyward template')
    receipt=check_build(work,region);hashes=receipt['images']
    with zipfile.ZipFile(template) as z:
        old=rp.read_manifest(z.read('manifest'));require(list(old)==['helper']+[n+'_a' for n in TARGETS],'Skyward targets unchanged')
        require(all(z.read(n)==(work/n).read_bytes() for n in ('helper','bootctl')),'Retained recovery tools')
        if region=='gl':
            require(old['system_a'][2]==GLOBAL['system'] and old['vbmeta_system_a'][2]==GLOBAL['vbmeta_system'],'Global V19 manifest input images')
        rows=['title='+TITLES[region].decode()]
        rows.extend(f'{n}={o},{s},{hashes.get(n,p)}' for n,(o,s,p) in old.items())
        manifest=('\n'.join(rows)+'\n').encode().ljust(4096,b' ');require(len(manifest)==4096,'V20 manifest reserve')
        script=installer(z,manifest,LENGTH,region)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='.'+region+'-v20-') as folder:
        temp=Path(folder)/output.name
        if sys.platform=='darwin':subprocess.run(['cp','-c',template,temp],check=True)
        else:shutil.copyfile(template,temp)
        require(not temp.samefile(template),'Independent V20 archive')
        for name,pin in hashes.items():
            image=work/'signed'/(name[:-2]+'.img');require(image.stat().st_size==old[name][1],'Exact ZIP image capacity '+name)
            patch_image(temp,'images/'+name+'.img',image,pin)
        replace_stored(temp,{'manifest':manifest,rp.INSTALLER:script});require(temp.stat().st_size==LENGTH,'Fixed V20 archive layout')
        rp.audit(temp,True,require_full_physical=True)
        with zipfile.ZipFile(temp) as z:
            require(z.read('manifest')==manifest and z.read(rp.INSTALLER)==installer(z,manifest,LENGTH,region),'V20 installer and manifest readback')
            require(rp.read_manifest(manifest)=={n:(o,s,hashes.get(n,p)) for n,(o,s,p) in old.items()},'Only intended image digests changed')
        pin=digest(temp);os.link(temp,output)
        with output.with_suffix('.zip.sha256').open('x') as f:print(pin,'',output.name,file=f)
    (work/'release-verified.json').write_text(json.dumps({'file':str(output),'region':region,'size':LENGTH,'sha256':pin,
        'images':hashes,'installed':False,'cn_boot_tested':False,'vehicle_connection_tested':False,
        'cloud_restore_backend_tested':False,'photos_backend_entitlement_tested':False,'find_my_activation_fixed':False},indent=2)+'\n')
    print('V20 '+region+' verified all fourteen images, hashes, offsets and Skyward installer:',output,pin,flush=True)

if __name__=='__main__':build(*map(Path,sys.argv[1:4]),sys.argv[4])
