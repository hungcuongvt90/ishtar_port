"""Package verified V16 images in the fixed size Global V15 Skyward archive."""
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
from recovery_framework import installer as previous, patch_image
from update import digest

V15 = '54667e6a4e392b56d4dfd11547ad9057cb468fc530d8ed131028196d40120422'
LENGTH = 9932336783
OLD = {'system_a':'277b663ef8b15e23be9865101aec3282a44a552326180877ce69103964077397',
       'vbmeta_system_a':'487307f5b29ffd048f8abe5c3de2a319796636dfd2a1bb3eba4bce94feb3c8ab'}


def installer(z, manifest, length):
    script = previous(z, manifest, length).replace(b'V15', b'V16').replace(b'ishtar-v15.', b'ishtar-v16.')
    require(len(script) == rp.RESERVE and b'V16 verified' in script and b'ishtar-v16.' in script, 'V16 installer')
    subprocess.run(['sh', '-n'], input=script, check=True)
    return script


def check_probe(work):
    receipt = json.loads((work/'probe-verified.json').read_text())
    required = {'build/framework.jar','build/services.jar','build/boot/classes.dex','probe/classes.dex'}
    require(set(receipt) == required and all(digest(work/path) == pin for path,pin in receipt.items()),
            'Build differs from the successful Android probe')


def check_build(work):
    check_probe(work)
    image = Image(work/'signed/system.img')
    require('/system/framework/framework.jar.fsv_meta' not in image, 'Stale framework metadata')
    pins = (work/'build/verified').read_text().split()
    for file, pin in zip(('framework.jar','services.jar'), pins, strict=True):
        require(sha(image['/system/framework/'+file].read()) == pin == digest(work/'build'/file), file)
    with zipfile.ZipFile(work/'build/framework.jar') as fw:
        boot = fw.read('classes7.dex')
        require(boot == (work/'build/boot/classes.dex').read_bytes(), 'Stale boot code')
        require(b'LAUNCHER_APP_ENABLED_DISABLED' in boot and b'ishtar_phone_apps' not in boot, 'Unexpected launcher implementation')
        require(b'Landroid/app/IshtarParkedApps;' in boot and b'android.intent.category.CAR_LAUNCHER' in boot,
                'Missing parked application adapter')
    print('Matched framework and services against the tested build', flush=True)


def build(source, work, output):
    side = output.with_suffix('.zip.sha256')
    for path in (output, side):
        if os.path.lexists(path):
            raise FileExistsError(path)
    require(source.stat().st_size == LENGTH and digest(source) == V15, 'Expected verified Global V15')
    system, vbmeta = (work/'signed/verified').read_text().split()
    hashes = {'system_a': system, 'vbmeta_system_a': vbmeta}
    check_build(work)
    with zipfile.ZipFile(source) as z:
        old = z.read('manifest')
        rows = rp.read_manifest(old)
        require(list(rows) == ['helper']+[t+'_a' for t in TARGETS], 'Target set')
        require(all(z.read(n) == (work/n).read_bytes() for n in ['helper','bootctl']), 'Tool identity')
        require(z.read(rp.INSTALLER) == previous(z, old, LENGTH), 'V15 installer')
        manifest = old.replace(b'SKYWARD_V15 ', b'SKYWARD_V16 ')
        for key, value in hashes.items():
            require(rows[key][2] == OLD[key] and value != OLD[key], key)
            manifest = manifest.replace(OLD[key].encode(), value.encode())
        expected = {k:(o,n,hashes.get(k,h)) for k,(o,n,h) in rows.items()}
        require(b'SKYWARD_V16 ' in manifest and rp.read_manifest(manifest) == expected, 'Only system and vbmeta_system')
        script = installer(z, manifest, LENGTH)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.v16-') as td:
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
