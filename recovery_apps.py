"""Package verified V17 images in the fixed size Global V16 Skyward archive."""
import os
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from checks import require
from images import Image
import recovery_pack as rp
from recovery_layout import replace_stored
from recovery_verified import TARGETS, sha
from recovery_display import installer as previous
from recovery_framework import patch_image
from update import digest
from system_apps import verify_timestamps
from framework_apps import source_pins

V16 = '906bc32f5eefe5ffac06d3275077ccecc04f76b691c21d8f22961cee99af2a8c'
LENGTH = 9932336783
OLD = {'system_a':'ac3473a71ce8d41822b3d62d09300d7f9fde9453445c797e11d68f1aa04c8b85',
       'vbmeta_system_a':'62c92a5527f9ffde09be7d6c3f53fa22491c774c4515ca9364d60b1a17828f41'}


def installer(z, manifest, length):
    script = previous(z, manifest, length).replace(b'V16', b'V17').replace(b'ishtar-v16.', b'ishtar-v17.')
    require(len(script) == rp.RESERVE and b'V17 verified' in script and b'ishtar-v17.' in script, 'V17 installer')
    subprocess.run(['sh', '-n'], input=script, check=True)
    return script


def check_probe(work):
    receipt = json.loads((work/'probe-verified.json').read_text())
    required = {'build/framework.jar','build/services.jar','build/boot/classes.dex','build/source-sha256.json','probe/classes.dex'}
    require(set(receipt) == required and all(digest(work/path) == pin for path,pin in receipt.items()),
            'Build differs from the successful Android probe')
    require(json.loads((work/'build/source-sha256.json').read_text()) == source_pins(),
            'Source differs from the successful Android probe')


def check_build(work,root=None):
    check_probe(work)
    verify_timestamps(root or work.parent,work)
    image = Image(work/'signed/system.img')
    require('/system/framework/framework.jar.fsv_meta' not in image, 'Stale framework metadata')
    pins = (work/'build/verified').read_text().split()
    for file, pin in zip(('framework.jar','services.jar'), pins, strict=True):
        require(sha(image['/system/framework/'+file].read()) == pin == digest(work/'build'/file), file)
    with zipfile.ZipFile(work/'build/framework.jar') as fw:
        boot = fw.read('classes7.dex')
        require(fw.read('classes8.dex') == (work/'build/boot/classes.dex').read_bytes(), 'Stale V17 app code')
        require(b'IshtarAppFixes' in fw.read('classes8.dex') and b'Pixel XL' in fw.read('classes8.dex'), 'Missing Photos and Cloud hook')
        require(b'LAUNCHER_APP_ENABLED_DISABLED' in boot and b'ishtar_phone_apps' not in boot, 'Unexpected launcher implementation')
        require(b'Landroid/app/IshtarParkedApps;' in boot and b'android.intent.category.CAR_LAUNCHER' in boot,
                'Missing parked application adapter')
    print('Matched framework and services against the tested build', flush=True)


def build(source, work, output, root=None):
    side = output.with_suffix('.zip.sha256')
    for path in (output, side):
        if os.path.lexists(path):
            raise FileExistsError(path)
    require(source.stat().st_size == LENGTH and digest(source) == V16, 'Expected verified Global V16')
    system, vbmeta = (work/'signed/verified').read_text().split()
    hashes = {'system_a': system, 'vbmeta_system_a': vbmeta}
    check_build(work,root)
    with zipfile.ZipFile(source) as z:
        old = z.read('manifest')
        rows = rp.read_manifest(old)
        require(list(rows) == ['helper']+[t+'_a' for t in TARGETS], 'Target set')
        require(all(z.read(n) == (work/n).read_bytes() for n in ['helper','bootctl']), 'Tool identity')
        require(z.read(rp.INSTALLER) == previous(z, old, LENGTH), 'V16 installer')
        manifest = old.replace(b'SKYWARD_V16 ', b'SKYWARD_V17 ')
        for key, value in hashes.items():
            require(rows[key][2] == OLD[key] and value != OLD[key], key)
            manifest = manifest.replace(OLD[key].encode(), value.encode())
        expected = {k:(o,n,hashes.get(k,h)) for k,(o,n,h) in rows.items()}
        require(b'SKYWARD_V17 ' in manifest and rp.read_manifest(manifest) == expected, 'Only system and vbmeta_system')
        script = installer(z, manifest, LENGTH)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.v17-') as td:
        tmp = Path(td)/output.name
        if sys.platform == 'darwin':
            subprocess.run(['cp','-c',source,tmp], check=True)
        else:
            shutil.copyfile(source, tmp)
        require(not tmp.samefile(source), 'Independent workspace')
        for key, value in hashes.items():
            patch_image(tmp,'images/'+key+'.img',work/'signed'/(key[:-2]+'.img'), value)
        replace_stored(tmp, {'manifest':manifest, rp.INSTALLER:script})
        require(tmp.stat().st_size == LENGTH, 'Changed ZIP length')
        rp.audit(tmp, True, require_full_physical=True)
        with zipfile.ZipFile(tmp) as z:
            require(z.read('manifest') == manifest and z.read(rp.INSTALLER) == installer(z,manifest,LENGTH), 'Installer readback')
            require(all(z.read(n) == (work/n).read_bytes() for n in ['helper','bootctl']), 'Tool readback')
            offset = rp.data_offset(z, z.getinfo('images/system_a.img'))
            with tmp.open('rb') as stream:
                (work/'prefix').write_bytes(stream.read(offset))
        (work/'update-binary').write_bytes(script)
        (work/'manifest').write_bytes(manifest)
        pin = digest(tmp)
        os.link(tmp,output)
        with side.open('x') as f:
            print(pin, '', output, file=f)
        print('Verified all 14 images, installer, helper, offsets and CRCs', output, pin, flush=True)


if __name__ == '__main__':
    build(*map(Path,sys.argv[1:]))
