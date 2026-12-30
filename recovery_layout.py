"""Build the Skyward-only Global V5 ZIP from the audited Global V4 image set."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
import zlib

import recovery_pack as rp
from update import digest

SOURCE_SHA = 'd4cf6d0c3ae6f29f6b408e6b1d40253b8e813fa55b1747d628f35d447e0b2f6a'
TEMPLATE = Path(__file__).with_name('update-binary.skyward.in')
LABEL = b'R8_RECOVERY_SKYWARD_V5'


def render(manifest, manifest_offset, zip_size):
    helper_offset, helper_size, helper_hash = rp.read_manifest(manifest)['helper']
    values = {
        'TITLE': manifest.splitlines()[0].removeprefix(b'title=').decode('ascii'),
        'HELPER_OFFSET': helper_offset, 'HELPER_SIZE': helper_size, 'HELPER_HASH': helper_hash,
        'MANIFEST_OFFSET': manifest_offset, 'MANIFEST_SIZE': len(manifest),
        'MANIFEST_HASH': hashlib.sha256(manifest).hexdigest(), 'ZIP_LENGTH': zip_size,
    }
    data = TEMPLATE.read_bytes()
    for k, v in values.items():
        data = data.replace(('@' + k + '@').encode(), str(v).encode('ascii'))
    if len(data) > rp.RESERVE or re.search(rb'@[A-Z_]+@', data):
        raise ValueError('unresolved or oversized updater')
    subprocess.run(['sh', '-n'], input=data, check=True)
    return data.ljust(rp.RESERVE, b' ')


def replace_stored(file, changes):
    """Replace fixed-length stored members and both CRC records on a private copy."""
    edits = []
    with zipfile.ZipFile(file) as z, file.open('rb') as raw:
        cursor = z.start_dir
        if len(z.namelist()) != len(set(z.namelist())) or not set(changes) <= set(z.namelist()):
            raise ValueError('unexpected or duplicate ZIP members')
        for info in z.infolist():
            raw.seek(cursor)
            h = raw.read(46)
            nl, xl, cl = struct.unpack_from('<HHH', h, 28)
            if h[:4] != b'PK\x01\x02' or raw.read(nl) != info.filename.encode():
                raise ValueError('central directory mismatch')
            if info.filename in changes:
                data = changes[info.filename]
                if info.flag_bits or info.compress_type or len(data) != info.file_size:
                    raise ValueError('expected fixed-size stored member ' + info.filename)
                z.read(info)
                for offset in (info.header_offset + 14, cursor + 16):
                    raw.seek(offset)
                    if raw.read(4) != struct.pack('<I', info.CRC):
                        raise ValueError('unexpected CRC')
                    edits.append((offset, struct.pack('<I', zlib.crc32(data))))
                edits.append((rp.data_offset(z, info), data))
            cursor += 46 + nl + xl + cl
    with file.open('r+b') as raw:
        for offset, data in edits:
            raw.seek(offset)
            if raw.write(data) != len(data):
                raise IOError('short write')
        raw.flush()
        os.fsync(raw.fileno())


def build(source, helper_path, output):
    side = output.with_suffix('.zip.sha256')
    if any(p.exists() or p.is_symlink() for p in (output, side)):
        raise FileExistsError(output)
    if digest(source) != SOURCE_SHA:
        raise ValueError('expected verified Global V4 source')
    helper = helper_path.read_bytes()
    if helper[:6] != b'\x7fELF\x02\x01' or helper[18:20] != b'\xb7\x00' or b'preflight' not in helper:
        raise ValueError('expected Android arm64 helper with preflight')
    with zipfile.ZipFile(source) as z:
        old = z.read('manifest')
        before = rp.read_manifest(old)
        count = z.getinfo('helper').file_size
        if len(helper) > count or len(before) != 14:
            raise ValueError('helper exceeds reservation or wrong image count')
        helper = helper.ljust(count, b'\0')
        new = old.replace(b'R8_RECOVERY_SKYWARD_V4', LABEL, 1).replace(
            before['helper'][2].encode(), hashlib.sha256(helper).hexdigest().encode(), 1)
        rows = rp.read_manifest(new)
        if LABEL not in new or any(rows[n] != v for n, v in before.items() if n != 'helper'):
            raise ValueError('unexpected image change')
        script = render(new, rp.data_offset(z, z.getinfo('manifest')), source.stat().st_size)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.build-v5-') as folder:
        tmp = Path(folder) / output.name
        # shutil.copyfile may use APFS cloning on newer Python versions.
        if os.uname().sysname == 'Darwin':
            subprocess.run(['cp', '-c', str(source.resolve()), str(tmp.resolve())], check=True)
        else:
            shutil.copyfile(source, tmp)
        if tmp.samefile(source):
            raise ValueError('expected an independent staging copy')
        replace_stored(tmp, {'helper': helper, 'manifest': new, rp.INSTALLER: script})
        rp.audit(tmp, verify_hashes=True, require_full_physical=True)
        with zipfile.ZipFile(tmp) as z:
            if z.read('helper') != helper or z.read('manifest') != new or z.read(rp.INSTALLER) != script:
                raise ValueError('install components failed readback')
        pin = digest(tmp)
        signed = Path(folder) / side.name
        signed.write_text(pin + '  ' + output.name + '\n')
        os.link(tmp, output)
        os.link(signed, side)
        print('Global V5', output, output.stat().st_size, pin, flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('helper', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    build(args.source, args.helper, args.output)
