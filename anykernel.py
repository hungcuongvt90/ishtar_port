"""Build a Skyward AnyKernel3 test ZIP from the same verified CI input as the ROM."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import zipfile

from checks import require
import kernel_port
import recovery_pack
from update import digest

ROOT = Path(__file__).resolve().parents[1] / '.ishtar-work'
# Exact installed Global boot and root AVB bytes, including padding. The root
# descriptor occupies the first 8192 bytes of a potentially larger partition.
OLD_BOOT = 'db2c832e9a3e7fc3b9178aee88ded20e12c50f9344533c253dd8744b0cc7a78e'
OLD_META = 'dc4b4ed18606e3453c5bb9f681cc8867069c432956bec26ab73f494c942629c2'
OLD_IMAGE = 'a6873f5b75144db7138799e561e2c64c385ea47ce7ffed2019e0946e5c912109'
BASE_META = '8d2a55b9552e015ed11957a24ff777835e142b3d897f05b436dea9317c73b60e'
SIGNER = '7ac2fb9af0c5e2dad49b040c51c9eb31aea489ed34098301318c1cef05cf8fe6'
BOOTCTL = '42d410dba0044abba036fae22d04a65fea87f73a0696b94b0d0cadefbe0c9340'
ANDROID = 'META-INF/com/google/android/'
# https://github.com/osm0sis/AnyKernel3 (master and arm64-tools respectively).
CORE = '41f04bdb4ee30a44e429c2c1131d5e8bb32b15f1'
ARM64 = 'cc7d2cee9b1b4298f6ab8666eb4486dea342748c'
UPSTREAM = {
    'LICENSE': (CORE, 'LICENSE', 'df6f65da47d459fdf2a2ef0eadb34f37d838befc91352b64a84f35507bea95cd'),
    ANDROID + 'updater-script': (CORE, ANDROID + 'updater-script', '32973f7f95a7ca60e4be7b740f05d5faa394c7a9cddea23fd3cf636cabb43711'),
    'tools/ak3-core.sh': (CORE, 'tools/ak3-core.sh', '0544478d92865e2f16aab00676de475af8bbbb0abecea738716f4aea3f484c9b'),
    'tools/busybox': (ARM64, 'busybox', 'c629fce4b0dd3ba9775f851d0941e74582115f423258d3a79800f2bd11d30f5c'),
    'tools/magiskboot': (ARM64, 'magiskboot', '97e9ec75731103d31c9e1effca7a50c6444309ce8f78c2ec27e9fe721da4bb54'),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def upstream(checkout):
    if not checkout.exists():
        subprocess.run(['git', 'init', '-q', checkout], check=True)
        subprocess.run(['git', '-C', checkout, 'fetch', '--depth=1',
                        'https://github.com/osm0sis/AnyKernel3.git', CORE, ARM64], check=True)
    files = {}
    for name, (ref, path, pin) in UPSTREAM.items():
        data = subprocess.check_output(['git', '-C', checkout, 'show', ref + ':' + path])
        require(sha(data) == pin, 'Unexpected upstream AnyKernel3 file: ' + name)
        files[name] = data
    return files


# Skyward already detached the running system. Do not use AK3's generic
# recovery mount/setup routines or its optional modules and postinstall paths.
LAUNCH = r'''#!/sbin/sh
export OUTFD=$2
fail() { echo "ui_print $1" > /proc/self/fd/"$OUTFD"; exit 1; }
[ "$1" = 3 ] && [ "$3" = /sideload/package.zip ] || fail 'Use Skyward Install'
case "$4" in ''|retry) ;; *) fail 'Unexpected installer mode' ;; esac
umask 077
AKHOME=$(mktemp -d /tmp/ishtar-ak.XXXXXX) || fail 'Cannot prepare RAM directory'
case "$AKHOME" in /tmp/ishtar-ak.??????) ;; *) fail 'Invalid RAM directory' ;; esac
export AKHOME
trap 'cd /; rm -rf "$AKHOME"' EXIT
cd "$AKHOME" && mkdir tools bin || fail 'Cannot prepare installer'
extract() {
    unzip -p "$3" "$1" > "$1" || fail "Cannot extract $1"
    result=$(sha256sum "$1") || fail "Cannot hash $1"
    [ "${result%% *}" = "$2" ] || fail "$1 checksum mismatch"
}
@EXTRACT@
# Concatenate in explicit order, independently of ZIP directory ordering.
for item in boot.header Image boot.tail; do
    unzip -p "$3" "$item" >> boot-new.img || fail 'Cannot prepare boot image'
done
chmod 700 tools/* || fail 'Cannot prepare tools'
tools/busybox --install -s "$AKHOME/bin" || fail 'Cannot set up BusyBox'
export PATH="$AKHOME/tools:$AKHOME/bin:$PATH"
tools/busybox ash anykernel.sh || exit 1
exit 0
'''


# The generic magiskboot repack would not reproduce the ROM's original GKI
# trailer, AVB footer and signed parent descriptor. Use AK3 split_boot for
# the backup and kernel check, then install the exact host-signed pair.
INSTALL = r'''# AnyKernel3 by osm0sis @ xda-developers
properties() { '
kernel.string=Ishtar GKI @RELEASE@
do.devicecheck=1
device.name1=ishtar
do.modules=0
do.cleanup=1
'; }
boot_value() {
    awk -F= -v key="androidboot.$1" '{
        gsub(/[[:space:]]/, "", $1)
        if ($1 == key) {gsub(/[[:space:]",]/, "", $2); print $2}
    }' /proc/bootconfig
}
# Use bootconfig for device/slot, as in the full Skyward installer. Require
# boot control to agree on both the current slot and the next boot slot.
select_slot() {
    [ "$(boot_value hardware.sku)" = ishtar ] || return 1
    case "$(boot_value vbmeta.device_state)" in
        unlocked) ;;
        '') [ "$(boot_value verifiedbootstate)" = orange ] || return 1 ;;
        *) return 1 ;;
    esac
    SLOT=$(boot_value slot_suffix)
    case "$SLOT" in _a) index=0 ;; _b) index=1 ;; *) return 1 ;; esac
    [ "$(bootctl get-current-slot)" = "$index" ] &&
    [ "$(bootctl get-active-boot-slot)" = "$index" ]
}
check_hash() {
    local result
    result=$(sha256sum "$1") && [ "${result%% *}" = "$2" ]
}
read_meta() { dd if="$META" of="$1" bs=4096 count=2 iflag=fullblock; }
write_checked() {
    dd if="$1" of="$2" bs=1048576 conv=notrunc,fsync || return 1
    if [ "$2" = "$META" ]; then
        read_meta readback.img && check_hash readback.img "$3"
    else
        check_hash "$2" "$3"
    fi
}
install_pair() {
    check_hash boot-new.img @NEW_BOOT@ && check_hash vbmeta.img @NEW_META@ || abort 'Damaged target images'
    split_boot
    check_hash "$BOOTIMG" @OLD_BOOT@ && check_hash "$SPLITIMG/kernel" @OLD_IMAGE@ || abort 'Unexpected installed boot image'
    read_meta original-vbmeta.img && check_hash original-vbmeta.img @OLD_META@ || abort 'Unexpected installed vbmeta'
    ui_print "Verified active slot $SLOT. Installing @RELEASE@"
    # Preserve the vbmeta tail. Never select a slot or modify init_boot.
    if ! write_checked boot-new.img "$BLOCK" @NEW_BOOT@; then
        write_checked "$BOOTIMG" "$BLOCK" @OLD_BOOT@ || abort 'Boot restore failed. Stay in recovery.'
        abort 'Boot failed readback. Original restored.'
    fi
    if ! write_checked vbmeta.img "$META" @NEW_META@; then
        failed=0
        write_checked original-vbmeta.img "$META" @OLD_META@ || failed=1
        write_checked "$BOOTIMG" "$BLOCK" @OLD_BOOT@ || failed=1
        [ "$failed" = 0 ] || abort 'Restore failed. Stay in recovery.'
        abort 'vbmeta failed readback. Original pair restored.'
    fi
    ui_print 'Boot and root vbmeta verified. Full ROM required for updated tethering callbacks.'
}
select_slot || { echo 'Incompatible device, locked bootloader or pending slot change' >&2; exit 1; }
BLOCK=/dev/block/by-name/boot
META=/dev/block/by-name/vbmeta$SLOT
# Pass the independently checked suffix directly to AK3, without its
# automatic postinstall slot inversion or fallback to an unslotted node.
IS_SLOT_DEVICE=0
PATCH_VBMETA_FLAG=0
. tools/ak3-core.sh
[ "$BLOCK" = "/dev/block/by-name/boot$SLOT" ] || abort 'Incorrect boot partition'
for part in "$BLOCK" "$META"; do
    [ -b "$part" ] && [ "$(blockdev --getro "$part")" = 0 ] || abort "Cannot write $part"
done
[ "$(blockdev --getsize64 "$BLOCK")" = 201326592 ] &&
[ "$(blockdev --getsize64 "$META")" -ge 8192 ] || abort 'Invalid partition capacities'
mountpoint -q /metadata || abort 'Metadata not mounted'
[ ! -s /metadata/ota/state ] || [ "$(cat /metadata/ota/state)" = none ] || abort 'Pending OTA'
if [ -d /metadata/ota/snapshots ]; then
    snapshots=$(ls -A /metadata/ota/snapshots) && [ -z "$snapshots" ] || abort 'OTA snapshots present'
fi
install_pair
'''


def install_script(release, images):
    values = {'RELEASE': release, 'OLD_BOOT': OLD_BOOT, 'OLD_META': OLD_META,
              'OLD_IMAGE': OLD_IMAGE, 'NEW_BOOT': images['boot_a'], 'NEW_META': images['vbmeta_a']}
    script = INSTALL
    for key, value in values.items():
        script = script.replace('@' + key + '@', value)
    return script.encode()


def write_zip(path, files, boot, image_sha):
    size = struct.unpack_from('<I', boot, 8)[0]
    require(sha(boot[4096:4096 + size]) == image_sha, 'Image in boot differs from verified kernel')
    extract = '\n'.join(f'extract {name} {sha(data)} "$3"' for name, data in files.items()
                        if name.startswith('tools/') or name in ('anykernel.sh', 'vbmeta.img'))
    files[ANDROID + 'update-binary'] = LAUNCH.replace('@EXTRACT@', extract).encode()
    files.update({'boot.header': boot[:4096], 'Image': boot[4096:4096 + size], 'boot.tail': boot[4096 + size:]})
    for name in ('anykernel.sh', ANDROID + 'update-binary'):
        subprocess.run(['sh', '-n'], input=files[name], check=True)
    with zipfile.ZipFile(path, 'x') as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            executable = name.startswith('tools/') or name in ('anykernel.sh', ANDROID + 'update-binary')
            info.external_attr = (0o100755 if executable else 0o100644) << 16
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(path) as z:
        require(z.namelist() == list(files) and all(z.read(n) == data for n, data in files.items()),
                'AnyKernel ZIP readback mismatch')
        require(z.read('boot.header') + z.read('Image') + z.read('boot.tail') == boot,
                'Reconstructed boot differs from signed image')


def build(source, kernel_build, work, output, ak3):
    side = output.with_suffix('.zip.sha256')
    tmp = output.with_suffix('.zip.building')
    for path in (output, side, tmp, work):
        require(not os.path.lexists(path), 'Refusing overwrite ' + str(path))
    files = upstream(ak3)
    with zipfile.ZipFile(source) as z:
        rows = recovery_pack.read_manifest(z.read('manifest'))
        files['tools/bootctl'] = z.read('bootctl')
    require(sha(files['tools/bootctl']) == BOOTCTL and rows['vbmeta_a'][1:] == (8192, BASE_META)
            and rows['boot_a'][1] == 201326592, 'Wrong Global source archive')
    (work / 'signed').mkdir(parents=True)
    images = kernel_port.build(ROOT, source, work, rows, kernel_build)
    report = json.loads((work / 'kernel/verified.json').read_text())
    kernel = report['kernel']
    require(report['new_root_public_key_sha256'] == SIGNER and report['new_root_signature_verified']
            and kernel['ci']['qemu']['emulated_boot_passed'] and images['boot_a'] != OLD_BOOT,
            'Expected new CI kernel with existing signing key and verified QEMU boot')
    boot = (work / 'signed/boot.img').read_bytes()
    files['vbmeta.img'] = (work / 'signed/vbmeta.img').read_bytes()
    require(sha(boot) == images['boot_a'] and sha(files['vbmeta.img']) == images['vbmeta_a'],
            'Changed signed boot or root metadata')
    files['anykernel.sh'] = install_script(kernel['gki_release'], images)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_zip(tmp, files, boot, kernel['artifacts']['Image'])
    pin = digest(tmp)
    receipt = {'sha256': pin, 'images': images, 'kernel': kernel['gki_release'],
               'ci_run': kernel['ci']['run_id'], 'anykernel_core': CORE, 'arm64_tools': ARM64,
               'installed_boot_required': OLD_BOOT, 'installed_vbmeta_required': OLD_META,
               'rom_framework_included': False, 'physical_flash_tested': False}
    (work / 'anykernel-verified.json').write_text(json.dumps(receipt, indent=2) + '\n')
    os.link(tmp, output)
    tmp.unlink()
    with side.open('x') as stream:
        stream.write(pin + '  ' + output.name + '\n')
    print('AnyKernel3 ZIP:', output, pin)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'kernel-build', 'work', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--ak3', type=Path, default=ROOT / 'anykernel')
    build(**vars(parser.parse_args()))
