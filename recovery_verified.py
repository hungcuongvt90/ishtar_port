"""Build and audit the fixed-layout V14 Skyward installer from V13 and verified outputs."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile
from checks import require
import recovery_pack as rp
from recovery_layout import replace_stored
from update import digest

V13_MANIFEST = '9ca0bd1eae05a555cf9f065ab97bcb88c45617928ac062d2d09870b591b7bbff'
TEMPLATE = Path(__file__).with_name('update-binary.verified.in')
TARGETS = 'system system_ext product vendor odm vendor_dlkm system_dlkm boot init_boot vendor_boot dtbo vbmeta_system vbmeta recovery'.split()
STUB = 'META-INF/com/google/android/updater-script'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def render(z, manifest, length):
    values = {'ZIP_LENGTH': length}
    for name in ('helper','bootctl','manifest'):
        info = z.getinfo(name)
        data = manifest if name == 'manifest' else z.read(info)
        require(info.compress_type == 0 and info.file_size == len(data), name)
        if name != 'manifest':
            require(data[:6] == bytes.fromhex('7f454c460201') and data[18:20] == bytes.fromhex('b700'), name+' must be ARM64')
        for key, val in [('OFFSET',rp.data_offset(z,info)), ('SIZE',len(data)), ('HASH',sha(data))]:
            values[name.upper()+'_'+key] = val
    script=TEMPLATE.read_bytes()
    for k,v in values.items():
        marker=('@'+k+'@').encode()
        require(script.count(marker)==1,k)
        script=script.replace(marker,str(v).encode())
    require(len(script)<=rp.RESERVE and not re.search(rb'@[A-Z_]+@',script),'bad V14 template')
    subprocess.run(['sh','-n'],input=script,check=True)
    return script.ljust(rp.RESERVE,b' ')


def build(source, work, output):
    side=output.with_suffix('.zip.sha256')
    tmp=output.with_suffix('.zip.building')
    for f in (output,side,tmp):
        if os.path.lexists(f): raise FileExistsError(f)
    sys_hash,vb_hash=(work/'signed/verified').read_text().split()
    changes={'system_a':sys_hash,'vbmeta_system_a':vb_hash}
    helper=(work/'helper').read_bytes()
    bootctl=(work/'bootctl').read_bytes()
    with zipfile.ZipFile(source) as old:
        require(sha(old.read('manifest'))==V13_MANIFEST,'Expected final V13 manifest')
        original=rp.read_manifest(old.read('manifest'))
        require(list(original)==['helper']+[t+'_a' for t in TARGETS],'Unexpected targets')
        with zipfile.ZipFile(tmp,'x',allowZip64=True) as z:
            z.writestr(rp.INSTALLER,b' '*rp.RESERVE)
            z.writestr(STUB,b'# stub'+bytes([10]))
            z.writestr('helper',helper)
            z.writestr('bootctl',bootctl)
            z.writestr('manifest',b' '*4096)
            hashes={'helper':sha(helper)}
            for part in TARGETS:
                key=part+'_a'
                name='images/'+key+'.img'
                _,length,expected=original[key]
                print('Packing',key,flush=True)
                stream=(work/'signed'/(part+'.img')).open('rb') if key in changes else old.open(name)
                h=hashlib.sha256()
                with stream as src, z.open(name,'w',force_zip64=length>=0xFFFFFFFF) as dest:
                    while block:=src.read(4<<20):
                        h.update(block)
                        dest.write(block)
                hashes[key]=h.hexdigest()
                require(hashes[key]==changes.get(key,expected) and z.getinfo(name).file_size==length,'Size or hash mismatch '+key)
    with zipfile.ZipFile(tmp) as z:
        lines=['title=ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY_SKYWARD_V14 for Xiaomi 13 Ultra (ishtar)']
        for key,value in hashes.items():
            info=z.getinfo(key if key=='helper' else 'images/'+key+'.img')
            lines.append(f'{key}={rp.data_offset(z,info)},{info.file_size},{value}')
        manifest=(chr(10).join(lines)+chr(10)).encode().ljust(4096,b' ')
        script=render(z,manifest,tmp.stat().st_size)
    replace_stored(tmp,{'manifest':manifest,rp.INSTALLER:script})
    rp.audit(tmp,True,require_full_physical=True)
    with zipfile.ZipFile(tmp) as z:
        require(z.read('manifest')==manifest and z.read('bootctl')==bootctl and z.read('helper')==helper, 'tool readback')
        require(z.read(rp.INSTALLER)==render(z,manifest,tmp.stat().st_size), 'installer readback')
        with tmp.open('rb') as stream:
            (work/'prefix').write_bytes(stream.read(rp.data_offset(z,z.getinfo('images/system_a.img'))))
        (work/'update-binary').write_bytes(script)
        (work/'manifest').write_bytes(manifest)
    pin=digest(tmp)
    os.link(tmp,output)
    tmp.unlink()
    with side.open('x') as f:
        print(pin,'',output,file=f)
    print('Verified',output,pin)

if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
