"""Package V18 while retaining all V17 partitions except system and its descriptor."""
from pathlib import Path
import json,os,shutil,subprocess,sys,tempfile,zipfile
from checks import require
from update import digest
from images import Image
import recovery_pack as rp
from recovery_layout import replace_stored
from recovery_verified import TARGETS
from recovery_framework import patch_image
from recovery_apps import installer as previous,LENGTH
from framework_sensors import source_pins
from system_apps import verify_timestamps
from sensor_config import CONFIG,CURVE

V17='20dc772618e6f84b1aae1748f7341661913c2a8ac19f8b447d39b6fc957628aa'
OLD={'system_a':'271a010710b067e298981798ee76b129b6b9036c82dcd427212cb2b0f51dffbd',
     'vbmeta_system_a':'80a1399ce77e68d0ae56ff089b64383ff490ecfab084c82c0459caac26bcb367'}
PROBE_PATHS={'build/'+name+'.jar' for name in ['framework','services','oplus-services']}
PROBE_PATHS.update(['build/boot/classes.dex','build/source-sha256.json','probe/classes.dex','probe/inventory.json',
                    'config/display_brightness_config_ishtar.xml','config/multimedia_display_brightness_config.xml'])

def installer(z,manifest,length):
    script=previous(z,manifest,length).replace(b'V17',b'V18').replace(b'ishtar-v17.',b'ishtar-v18.')
    require(len(script)==rp.RESERVE and b'V18 verified' in script and b'ishtar-v18.' in script,'V18 installer')
    subprocess.run(['sh','-n'],input=script,check=True)
    return script

def check_probe(work):
    receipt=json.loads((work/'probe-verified.json').read_text())
    require(set(receipt)==PROBE_PATHS and all(digest(work/path)==pin for path,pin in receipt.items()),'Build differs from successful V18 Android probe')
    require(json.loads((work/'build/source-sha256.json').read_text())==source_pins(),'Source differs from tested V18 source')

def check_build(work,root):
    check_probe(work)
    verify_timestamps(root,work)
    image=Image(work/'signed/system.img')
    pins=json.loads((work/'build/verified.json').read_text())
    require(set(pins)=={'framework','services','oplus-services'},'Framework set')
    for name,pin in pins.items():
        require(__import__('hashlib').sha256(image['/system/framework/'+name+'.jar'].read()).hexdigest()==pin==digest(work/'build'/(name+'.jar')),name)
    for path in (CONFIG,CURVE):require(image[path].read()==(work/'config'/Path(path).name).read_bytes(),path)
    require('/system/framework/framework.jar.fsv_meta' not in image,'Stale framework metadata')
    with zipfile.ZipFile(work/'build/framework.jar') as jar:
        require(jar.read('classes9.dex')==(work/'build/boot/classes.dex').read_bytes(),'Sensor helper readback')
        require(b'IshtarAppFixes' in jar.read('classes8.dex') and b'Pixel XL' in jar.read('classes8.dex'),'Retained V17 application hooks')
        require(b'IshtarParkedApps' in jar.read('classes7.dex'),'Retained V16 parked app adapter')

def build(source,work,output,root):
    side=output.with_suffix('.zip.sha256')
    for path in (output,side):
        if os.path.lexists(path):raise FileExistsError(path)
    require(source.stat().st_size==LENGTH and digest(source)==V17,'Expected verified Global V17')
    check_build(work,root)
    system,vbmeta=(work/'signed/verified').read_text().split()
    hashes={'system_a':system,'vbmeta_system_a':vbmeta}
    with zipfile.ZipFile(source) as archive:
        old=archive.read('manifest');rows=rp.read_manifest(old)
        require(list(rows)==['helper']+[name+'_a' for name in TARGETS],'Target set')
        require(archive.read(rp.INSTALLER)==previous(archive,old,LENGTH),'V17 installer identity')
        require(all(archive.read(name)==(work/name).read_bytes() for name in ['helper','bootctl']),'Recovery tools unchanged')
        manifest=old.replace(b'SKYWARD_V17 ',b'SKYWARD_V18 ')
        for key,value in hashes.items():
            require(rows[key][2]==OLD[key] and value!=OLD[key],key)
            manifest=manifest.replace(OLD[key].encode(),value.encode())
        require(rp.read_manifest(manifest)=={k:(o,n,hashes.get(k,h)) for k,(o,n,h) in rows.items()} and b'SKYWARD_V18 ' in manifest,'Only intended partitions changed')
        script=installer(archive,manifest,LENGTH)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='.v18-') as directory:
        temp=Path(directory)/output.name
        if sys.platform=='darwin':subprocess.run(['cp','-c',source,temp],check=True)
        else:shutil.copyfile(source,temp)
        require(not temp.samefile(source),'Independent archive')
        for key,value in hashes.items():patch_image(temp,'images/'+key+'.img',work/'signed'/(key[:-2]+'.img'),value)
        replace_stored(temp,{'manifest':manifest,rp.INSTALLER:script})
        require(temp.stat().st_size==LENGTH,'Fixed archive size')
        rp.audit(temp,True,require_full_physical=True)
        with zipfile.ZipFile(temp) as archive:
            require(archive.read('manifest')==manifest and archive.read(rp.INSTALLER)==installer(archive,manifest,LENGTH),'Installer readback')
            require(all(archive.read(name)==(work/name).read_bytes() for name in ['helper','bootctl']),'Recovery tool readback')
        pin=digest(temp)
        os.link(temp,output)
        with side.open('x') as stream:print(pin,'',output,file=stream)
        (work/'release-verified.json').write_text(json.dumps({'file':str(output),'size':LENGTH,'sha256':pin,'images':hashes,'installed':False},indent=2)+chr(10))
        print('V18 verified all 14 images, archive offsets, hashes and recovery installer '+pin,flush=True)

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
