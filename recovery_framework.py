"""Build the Global display update from a verified, fixed-size Skyward V14 ZIP."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

from checks import require
import recovery_pack as rp
from recovery_layout import replace_stored
from recovery_verified import render, TARGETS
from update import digest

V14 = '9f435e1a3dd9d36d5ada1b8f594d07bf0bccb2d915694a1249221df0cda7f456'


def installer(z, manifest, length):
    template = render(z, manifest, length)
    script = template.replace(b'V14', b'V15').replace(b'ishtar-v14.', b'ishtar-v15.')
    require(len(script) == rp.RESERVE and b'V15 verified' in script, 'V15 template')
    subprocess.run(['sh', '-n'], input=script, check=True)
    return script


def patch_image(archive, name, image, expected):
    """Stream changes into an independent copy. Leave equal APFS blocks shared."""
    with zipfile.ZipFile(archive) as z, archive.open('r+b') as raw:
        info = z.getinfo(name)
        require(not info.flag_bits and info.compress_type == zipfile.ZIP_STORED and
                info.file_size == image.stat().st_size == info.compress_size, name)
        data = rp.data_offset(z, info)
        central = z.start_dir
        for item in z.infolist():
            raw.seek(central)
            header = raw.read(46)
            nl, xl, cl = struct.unpack_from('<HHH', header, 28)
            require(header[:4] == b'PK\x01\x02' and raw.read(nl) == item.filename.encode(), 'ZIP central entry')
            if item.filename == name:
                break
            central += 46 + nl + xl + cl
        offsets = [info.header_offset + 14, central + 16]
        for offset in offsets:
            raw.seek(offset)
            require(raw.read(4) == struct.pack('<I', info.CRC), 'ZIP source CRC')
        h, crc, pos, written = hashlib.sha256(), 0, 0, 0
        with image.open('rb') as src:
            while chunk := src.read(256 * 1024):
                h.update(chunk)
                crc = zlib.crc32(chunk, crc)
                raw.seek(data + pos)
                if raw.read(len(chunk)) != chunk:
                    raw.seek(data + pos)
                    require(raw.write(chunk) == len(chunk), 'Short write')
                    written += len(chunk)
                pos += len(chunk)
        require(pos == info.file_size and h.hexdigest() == expected, 'Wrong verified image '+name)
        for offset in offsets:
            raw.seek(offset)
            require(raw.write(struct.pack('<I', crc)) == 4, 'CRC write')
        raw.flush()
        os.fsync(raw.fileno())
        print(name, written, 'bytes updated', flush=True)


def build(source, work, output):
    side = output.with_suffix('.zip.sha256')
    for path in [output, side]:
        if os.path.lexists(path):
            raise FileExistsError(path)
    require(digest(source) == V14, 'Expected verified Global V14')
    system, vbmeta = (work/'signed/verified').read_text().split()
    hashes = {'system_a': system, 'vbmeta_system_a': vbmeta}
    with zipfile.ZipFile(source) as z:
        old = z.read('manifest')
        rows = rp.read_manifest(old)
        require(list(rows) == ['helper']+[t+'_a' for t in TARGETS], 'Target set')
        require(all(z.read(name) == (work/name).read_bytes() for name in ['helper','bootctl']), 'Tool identity')
        require(z.read(rp.INSTALLER) == render(z, old, source.stat().st_size), 'V14 installer')
        manifest = old.replace(b'SKYWARD_V14 ', b'SKYWARD_V15 ')
        for key, value in hashes.items():
            manifest = manifest.replace(rows[key][2].encode(), value.encode())
        expected = {k: (o, n, hashes.get(k, h)) for k,(o,n,h) in rows.items()}
        require(b'SKYWARD_V15 ' in manifest and rp.read_manifest(manifest) == expected, 'Only system and vbmeta_system')
        script = installer(z, manifest, source.stat().st_size)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.v15-') as td:
        tmp = Path(td)/output.name
        if sys.platform == 'darwin':
            subprocess.run(['cp', '-c', source, tmp], check=True)
        else:
            shutil.copyfile(source, tmp)
        require(not tmp.samefile(source), 'Independent workspace')
        for key, value in hashes.items():
            patch_image(tmp, 'images/'+key+'.img', work/'signed'/(key[:-2]+'.img'), value)
        replace_stored(tmp, {'manifest': manifest, rp.INSTALLER: script})
        rp.audit(tmp, True, require_full_physical=True)
        with zipfile.ZipFile(tmp) as z:
            require(z.read('manifest') == manifest and z.read(rp.INSTALLER) == installer(z,manifest,tmp.stat().st_size), 'V15 installer readback')
            offset = rp.data_offset(z,z.getinfo('images/system_a.img'))
            with tmp.open('rb') as f:
                (work/'prefix').write_bytes(f.read(offset))
        (work/'update-binary').write_bytes(script)
        (work/'manifest').write_bytes(manifest)
        pin = digest(tmp)
        os.link(tmp,output)
        with side.open('x') as f:
            print(pin, '', output, file=f)
        print('Verified all 14 images, installer, helper, offsets and CRCs', output, pin, flush=True)


if __name__ == '__main__':
    build(*map(Path,sys.argv[1:]))
