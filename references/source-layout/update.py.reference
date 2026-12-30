"""Cross-platform, no-wipe fastboot installer. Default action is offline verification."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

TARGETS = ('super','boot_a','init_boot_a','vendor_boot_a','dtbo_a','vbmeta_system_a','vbmeta_a')


SUPER_SIZE = 9 << 30


def digest(file):
    h = hashlib.sha256()
    with file.open('rb') as stream:
        for data in iter(lambda: stream.read(4<<20),b''):
            h.update(data)
    return h.hexdigest()


def verify(folder):
    spec = json.loads((folder/'manifest.json').read_text())
    if spec['device'] != 'ishtar' or tuple(spec['images']) != TARGETS:
        raise ValueError('Unexpected device or partition manifest')
    items = []
    for part, info in spec['images'].items():
        path = folder/'images'/(part.removesuffix('_a')+'.img')
        if info['size'] <= 0 or path.stat().st_size != info['size'] or digest(path) != info['sha256']:
            raise ValueError('Corrupt image ' + part)
        items.append((part,path,info['size']))
    if items[0][2] != SUPER_SIZE:
        raise ValueError('Invalid super size')
    print('Verified',spec['title'],flush=True)
    return items


def fastboot(serial):
    def run(*args):
        p = subprocess.run(['fastboot','-s',serial,*args],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        if p.returncode or 'FAILED' in p.stdout:
            raise RuntimeError(p.stdout)
        return p.stdout
    return run


def getvar(run, name):
    text = run('getvar',name)
    values = re.findall(r'(?m)^[ \t]*(?:\(bootloader\)[ \t]*)?'+re.escape(name)+r':[ \t]*(\S+)',text)
    if len(values) != 1:
        raise RuntimeError('Missing or ambiguous ' + name)
    return values[0].lower()


def preflight(run, items):
    def get(name):
        return getvar(run,name)
    if tuple(part for part,_,_ in items) != TARGETS or items[0][2] != SUPER_SIZE:
        raise ValueError('Incomplete or invalid image set')
    if get('product') != 'ishtar' or get('unlocked') != 'yes' or get('is-userspace') != 'no':
        raise RuntimeError('Requires unlocked ishtar in bootloader fastboot')
    if get('current-slot') not in ('a','b') or get('slot-unbootable:a') not in ('yes','no'):
        raise RuntimeError('Invalid slot')
    if get('snapshot-update-status') != 'none':
        raise RuntimeError('Pending or unknown snapshot update')
    for part,_,size in items:
        capacity = int(get('partition-size:'+part),0)
        if size <= 0 or capacity < size or (part == 'super' and capacity != size):
            raise RuntimeError('Unexpected partition size ' + part)
    print('Device, slot, snapshot and capacity checks passed.', flush=True)


def flash(run, items):
    preflight(run,items)
    for part,path,_ in items:
        print('Writing',part,flush=True)
        run('-S','256M','flash',part,str(path))
    run('set_active','a')
    if getvar(run,'current-slot') != 'a' or getvar(run,'slot-unbootable:a') != 'no':
        raise RuntimeError('Cannot verify slot A. Stay in fastboot.')
    print('Fastboot accepted all writes. Slot A selected. No readback, format or reboot performed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check',metavar='SERIAL',help='Read-only bootloader preflight')
    mode.add_argument('--flash',metavar='SERIAL',help='Replace super and slot A boot images on this device')
    args = parser.parse_args()
    files = verify(Path(__file__).resolve().parent)
    if args.check:
        preflight(fastboot(args.check),files)
    if args.flash:
        print('This replaces the entire OS, including both logical slots. Confirm backups, matching firmware and no pending OTA.')
        if input('Type FLASH ISHTAR to proceed: ') != 'FLASH ISHTAR':
            raise SystemExit('Cancelled before writing')
        flash(fastboot(args.flash),files)
