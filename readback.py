"""Compare an ishtar ZIP or local build directory with the flashed images over recovery ADB."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

from update import SUPER_SIZE, TARGETS, digest


def validate_manifest(spec):
    images = spec['images']
    if spec['device'] != 'ishtar' or tuple(images) != TARGETS or images['super']['size'] != SUPER_SIZE:
        raise ValueError('Unexpected device or image set')
    for part, row in images.items():
        size = row['size']
        if (type(size) is not int or size <= 0 or not isinstance(row['sha256'], str) or
                not re.fullmatch('[0-9a-f]{64}', row['sha256'])):
            raise ValueError('Invalid image entry for '+part)
    return images


def manifest(archive):
    if archive.is_dir():
        images = validate_manifest(json.loads((archive/'manifest.json').read_text()))
        for part, row in images.items():
            path = archive/'images'/(part.removesuffix('_a')+'.img')
            if path.stat().st_size != row['size'] or digest(path) != row['sha256']:
                raise ValueError('Local image mismatch for '+part)
        return images
    checksum = archive.with_suffix('.zip.sha256').read_text().split()
    if len(checksum) != 2 or checksum[1] != archive.name or digest(archive) != checksum[0]:
        raise ValueError('ZIP checksum or filename mismatch')
    with ZipFile(archive) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError('Duplicate ZIP entry')
        images = validate_manifest(json.loads(z.read('manifest.json')))
        for part, row in images.items():
            member = z.getinfo('images/'+part.removesuffix('_a')+'.img')
            if row['size'] != member.file_size:
                raise ValueError('Invalid image entry for '+part)
    return images


def readback(serial, archive):
    images = manifest(archive)

    def shell(command):
        return subprocess.check_output(['adb', '-s', serial, 'shell', command],
                                       text=True, timeout=300).strip()

    state = shell('getprop ro.product.device; getprop ro.boot.slot_suffix; getprop init.svc.recovery')
    if state.splitlines() != ['ishtar', '_a', 'running']:
        raise RuntimeError('Expected ishtar in slot A recovery')
    # Some physical partitions are larger than their payload. Only compare the
    # bytes the installer supplied. Super must match across the entire device.
    for part in (*TARGETS[1:], 'super'):
        block = '/dev/block/by-name/'+part
        length = images[part]['size']
        capacity = int(shell('blockdev --getsize64 '+block))
        if capacity < length or (part == 'super' and capacity != length):
            raise RuntimeError('Unexpected capacity for '+part)
        result = shell(f'set -o pipefail || exit 1; head -c {length} {block} | sha256sum')
        if result.split() != [images[part]['sha256'], '-']:
            raise RuntimeError('Readback failed for '+part)
        print(part, length, images[part]['sha256'], 'matched', flush=True)
    print('All seven payloads matched. Android boot status requires a separate test.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial', help='ADB serial in recovery')
    parser.add_argument('archive', type=Path, help='ZIP with adjacent .zip.sha256 or trusted local build directory')
    args = parser.parse_args()
    readback(args.serial, args.archive)
