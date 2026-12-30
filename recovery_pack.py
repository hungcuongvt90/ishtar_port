#!/usr/bin/env python3
"""Repair and audit the stored R8 recovery ZIP using its actual ZIP offsets."""
from __future__ import annotations

import argparse
import hashlib
import re
import struct
import zipfile
import zlib
from pathlib import Path

INSTALLER = 'META-INF/com/google/android/update-binary'
MANIFEST = 'manifest'
RESERVE = 16_384
INSTALLER_MEMBERS = ('helper', 'bootctl', 'manifest')
CHECK_COMMAND = re.compile(rb'(?m)^[ \t]*check\b(?!\().*$')
SEEK_COMMAND = re.compile(rb'(?m)^[ \t]*raw_seek\b(?!\().*$')
LINE = re.compile(rb'(?m)^raw_seek ([0-9]+|@MANIFEST_OFFSET@) ([0-9]+|@MANIFEST_SIZE@) > (/tmp/ishtar-r8-recovery/manifest|"\$work/manifest")')

# AVB footer images must include the footer at the physical end of the
# corresponding partition. A short image can pass a ZIP hash audit while
# leaving the old or zero-filled tail on the phone, which the bootloader
# reports as a corrupted slot.
FULL_PHYSICAL_IMAGES = {
    'boot_a': 201_326_592,
    'init_boot_a': 8_388_608,
    'vendor_boot_a': 100_663_296,
    'dtbo_a': 25_165_824,
    'recovery_a': 104_857_600,
}


def data_offset(z: zipfile.ZipFile, entry: zipfile.ZipInfo) -> int:
    z.fp.seek(entry.header_offset)
    raw = z.fp.read(30)
    if len(raw) != 30:
        raise ValueError(f'truncated local header for {entry.filename}')
    fields = struct.unpack('<IHHHHHIIIHH', raw)
    if fields[0] != 0x04034B50:
        raise ValueError(f'invalid local header for {entry.filename}')
    name_len, extra_len = fields[-2:]
    name = z.fp.read(name_len)
    if name.decode('utf-8') != entry.filename:
        raise ValueError(f'local/central name mismatch for {entry.filename}')
    return entry.header_offset + 30 + name_len + extra_len


def digest_member(z: zipfile.ZipFile, name: str) -> str:
    h = hashlib.sha256()
    with z.open(name) as src:
        for block in iter(lambda: src.read(4 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read_manifest(data: bytes) -> dict[str, tuple[int, int, str]]:
    rows = {}
    for raw in data.splitlines():
        raw = raw.strip()
        if not raw or b'=' not in raw or raw.startswith(b'title=') or raw.startswith(b'#'):
            continue
        key, value = raw.decode('ascii').split('=', 1)
        if key == 'helper':
            key = 'helper'
        off, size, sha = value.split(',')
        rows[key] = (int(off), int(size), sha)
    return rows


def installer_checks(script: bytes) -> dict[str, str]:
    """Parse the three checksum commands from the bootctl Skyward installer."""
    checks = {}
    for line in CHECK_COMMAND.findall(script):
        match = re.fullmatch(rb'check (helper|bootctl|manifest) ([0-9a-f]{64})', line.strip(b' \t'))
        if not match:
            raise ValueError('Malformed installer check command')
        name, pin = match.groups()
        key = name.decode('ascii')
        if key in checks:
            raise ValueError('Duplicate installer check for ' + key)
        checks[key] = pin.decode('ascii')
    for key in INSTALLER_MEMBERS:
        if key not in checks:
            raise ValueError('Missing installer check for ' + key)
    return checks


def audit_installer(z: zipfile.ZipFile) -> None:
    info = z.getinfo(INSTALLER)
    if info.compress_type != zipfile.ZIP_STORED or info.file_size != RESERVE:
        raise ValueError('Unexpected installer storage or reserved size')
    script = z.read(info)
    # Earlier layouts use the recovery's own bootctl and have no check commands.
    if 'bootctl' not in z.namelist() and b'$work/bootctl' not in script and not CHECK_COMMAND.search(script):
        manifest_info = z.getinfo(MANIFEST)
        matches = list(LINE.finditer(script))
        if len(matches) != 1:
            raise ValueError('Installer must contain one manifest seek')
        found_offset, found_size = map(int, matches[0].group(1, 2))
        if (manifest_info.compress_type != zipfile.ZIP_STORED or found_offset != data_offset(z, manifest_info)
                or found_size != manifest_info.file_size):
            raise ValueError('Installer manifest seek does not match ZIP layout')
        return

    checks = installer_checks(script)
    seeks = {}
    for line in SEEK_COMMAND.findall(script):
        match = re.fullmatch(rb'raw_seek ([0-9]+) ([0-9]+) > "\$work/(helper|bootctl|manifest)"'
                             rb"(?: \|\| fail 'Cannot extract \3')?", line.strip(b' \t'))
        if not match:
            raise ValueError('Malformed installer raw_seek command')
        offset, size, target = match.groups()
        name = target.decode('ascii')
        if name in seeks:
            raise ValueError('Duplicate installer seek for ' + name)
        seeks[name] = (int(offset), int(size))
    for name, pin in checks.items():
        if name not in seeks or name not in z.namelist():
            raise ValueError('Missing installer seek or ZIP entry for ' + name)
        info = z.getinfo(name)
        offset, size = seeks[name]
        if (info.compress_type != zipfile.ZIP_STORED or info.compress_size != info.file_size
                or size != info.file_size or offset != data_offset(z, info)):
            raise ValueError(f'Installer {name} seek does not match stored ZIP layout')
        # Hash exactly the bytes dd extracts, including all manifest padding.
        z.fp.seek(offset)
        data = z.fp.read(size)
        if len(data) != size or hashlib.sha256(data).hexdigest() != pin:
            raise ValueError('Installer SHA-256 mismatch for ' + name)


def audit(path: Path, verify_hashes: bool, *, require_full_physical: bool = False) -> None:
    with zipfile.ZipFile(path) as z:
        if len(set(z.namelist())) != len(z.namelist()):
            raise ValueError('Duplicate ZIP entry')
        audit_installer(z)
        if z.testzip() is not None:
            raise ValueError('ZIP CRC check failed')
        actual_manifest = data_offset(z, z.getinfo(MANIFEST))
        spec = read_manifest(z.read(MANIFEST))
        if 'helper' not in spec:
            raise ValueError('Missing helper manifest row')
        for name, (offset, size, expected) in spec.items():
            member = name if name == 'helper' else 'images/' + name + '.img'
            info = z.getinfo(member)
            if info.compress_type != zipfile.ZIP_STORED or info.file_size != size:
                raise ValueError('Unexpected stored member or size for ' + member)
            expected_size = FULL_PHYSICAL_IMAGES.get(name)
            if require_full_physical and expected_size is not None:
                if size != expected_size:
                    raise ValueError(f'{member} must occupy its full physical partition ({expected_size} bytes)')
                with z.open(member) as image:
                    image.seek(size - 64)
                    if image.read(4) != b'AVBf':
                        raise ValueError(f'{member} has no AVB footer at the physical end')
            if data_offset(z, info) != offset:
                raise ValueError('Manifest offset mismatch for ' + member)
            if verify_hashes and digest_member(z, member) != expected:
                raise ValueError('SHA-256 mismatch for ' + member)
        print(f'Audited {path} with {len(spec) - 1} images and actual manifest offset {actual_manifest}')


def repair(path: Path) -> None:
    with zipfile.ZipFile(path) as z:
        info = z.getinfo(INSTALLER)
        manifest = z.getinfo(MANIFEST)
        if info.compress_type != zipfile.ZIP_STORED or info.file_size != RESERVE:
            raise ValueError('Unexpected installer storage or reserved size')
        offset = data_offset(z, manifest)
        script_offset = data_offset(z, info)
        with path.open('rb') as raw:
            raw.seek(script_offset)
            script = raw.read(RESERVE)
        matches = list(LINE.finditer(script))
        if len(matches) != 1:
            raise ValueError('Installer must contain one manifest seek')
        old = matches[0]
        replacement = f'raw_seek {offset} {manifest.file_size} > '.encode() + old.group(3)
        updated = script[:old.start()] + replacement + script[old.end():]
        if len(updated) < RESERVE:
            updated = updated.rstrip(b' ').ljust(RESERVE, b' ')
        if len(updated) != RESERVE:
            raise ValueError('Offset replacement changed the reserved installer length')
        crc = __import__('zlib').crc32(updated)
        with path.open('r+b') as raw:
            raw.seek(script_offset)
            raw.write(updated)
            raw.seek(info.header_offset + 14)
            raw.write(struct.pack('<I', crc))
        # Update the central record in place. ZIP append mode does not persist
        # mutations to an existing ZipInfo on every Python version.
        with path.open('r+b') as raw:
            raw.seek(0, 2)
            file_end = raw.tell()
            with zipfile.ZipFile(path) as z:
                pos = z.start_dir
            while pos + 46 <= file_end:
                raw.seek(pos)
                header = raw.read(46)
                if header[:4] != b'PK\x01\x02':
                    break
                name_len, extra_len, comment_len = struct.unpack_from('<HHH', header, 28)
                local_header = struct.unpack_from('<I', header, 42)[0]
                name = raw.read(name_len).decode('utf-8')
                if name == INSTALLER and local_header == info.header_offset:
                    raw.seek(pos + 16)
                    raw.write(struct.pack('<I', crc))
                    break
                pos += 46 + name_len + extra_len + comment_len
            else:
                raise ValueError('Installer central-directory record not found')
    audit(path, verify_hashes=False)


def rebuild(source: Path, output: Path, helper_path: Path, installer_template: Path | None = None,
            *, image_overrides: dict[str, Path] | None = None) -> None:
    """Repack a recovery ZIP from its template and a replacement helper."""
    helper = helper_path.read_bytes()
    title = 'ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY for Xiaomi 13 Ultra (ishtar)'
    image_names = [
        'system_a', 'system_ext_a', 'product_a', 'vendor_a', 'odm_a',
        'vendor_dlkm_a', 'system_dlkm_a', 'boot_a', 'init_boot_a',
        'vendor_boot_a', 'dtbo_a', 'vbmeta_system_a', 'vbmeta_a',
    ]
    image_overrides = image_overrides or {}
    if image_overrides:
        if set(image_overrides) != {'system_a', 'vbmeta_system_a'}:
            raise ValueError('Replace system_a and its signed vbmeta_system_a together')
        if installer_template is None:
            raise ValueError('Use the fixed-layout recovery template')
        if (image_overrides['system_a'].stat().st_size, image_overrides['vbmeta_system_a'].stat().st_size) != (5366452224, 4096):
            raise ValueError('Unexpected fixed Global R8 image length')
        title = title.replace('R8_RECOVERY', 'R8_RECOVERY_SKYWARD_V4')
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    tmp = output.with_suffix(output.suffix + '.building')
    if tmp.exists() or tmp.is_symlink():
        raise FileExistsError(tmp)
    with zipfile.ZipFile(source) as zin:
        template = installer_template.read_bytes() if installer_template else zin.read(INSTALLER)
        if image_overrides and (b'resize' in template or b'for mode in write verify; do' not in template):
            raise ValueError('Expected fixed-layout updater')
        if len(template) > RESERVE:
            raise ValueError('Installer template exceeds its reserved size')
        template = template.ljust(RESERVE, b' ')
        with zipfile.ZipFile(tmp, 'w', allowZip64=True) as zout:
            def add(name: str, data: bytes) -> zipfile.ZipInfo:
                info = zipfile.ZipInfo(name, (2026, 12, 25, 0, 0, 0))
                info.compress_type = zipfile.ZIP_STORED
                info.external_attr = (0o100755 if name == INSTALLER else 0o100644) << 16
                zout.writestr(info, data)
                return zout.getinfo(name)

            add(INSTALLER, template)
            add('META-INF/com/google/android/updater-script', zin.read('META-INF/com/google/android/updater-script'))
            helper_padded = helper
            if len(helper_padded) < 900_000:
                helper_padded += b'\0' * (900_000 - len(helper_padded))
            hi = add('helper', helper_padded)
            add(MANIFEST, b' ' * 4096)
            rows = [('helper', data_offset(zout, hi), len(helper_padded), hashlib.sha256(helper_padded).hexdigest())]
            for name in image_names:
                member = 'images/' + name + '.img'
                src_info = zin.getinfo(member)
                info = zipfile.ZipInfo(member, (2026, 12, 25, 0, 0, 0))
                info.compress_type = zipfile.ZIP_STORED
                info.external_attr = 0o100644 << 16
                h = hashlib.sha256()
                replacement = image_overrides.get(name)
                length = replacement.stat().st_size if replacement else src_info.file_size
                stream = replacement.open('rb') if replacement else zin.open(member)
                with stream as src, zout.open(info, 'w', force_zip64=length >= 0xFFFFFFFF) as dst:
                    # ZipFile.open has emitted the local header before yielding.
                    offset = zout.fp.tell()
                    while True:
                        block = src.read(4 << 20)
                        if not block:
                            break
                        h.update(block)
                        dst.write(block)
                if info.file_size != length:
                    raise ValueError('Image length changed for '+name)
                rows.append((name, offset, length, h.hexdigest()))
            manifest_text = 'title=' + title + '\n' + ''.join(f'{n}={o},{s},{h}\n' for n,o,s,h in rows)
            manifest = manifest_text.encode('ascii').ljust(4096, b' ')
            mi = zout.getinfo(MANIFEST)
            moff = mi.header_offset + 30 + len(mi.filename.encode()) + len(mi.extra)
            script = template
            replacements = {
                b'@TITLE@': title.encode(),
                b'@HELPER_OFFSET@': str(rows[0][1]).encode(),
                b'@HELPER_SIZE@': str(rows[0][2]).encode(),
                b'@HELPER_HASH@': rows[0][3].encode(),
                b'@MANIFEST_OFFSET@': str(moff).encode(),
                b'@MANIFEST_SIZE@': b'4096',
            }
            for old, new in replacements.items():
                if script.count(old) != 1:
                    raise ValueError('Missing or duplicate installer placeholder ' + old.decode())
                script = script.replace(old, new)
            script = script.rstrip(b' ')
            if len(script) > RESERVE or len(manifest) != 4096:
                raise ValueError('Expanded recovery metadata exceeds reserved space')
            script = script.ljust(RESERVE, b' ')
            ii = zout.getinfo(INSTALLER)
            ioff = ii.header_offset + 30 + len(ii.filename.encode()) + len(ii.extra)
        # ZipFile writes its in-memory central records when the context closes.
        # Restore the fixed-length installer and manifest CRC values afterward.
        with tmp.open('r+b') as raw:
            raw.seek(moff)
            raw.write(manifest)
            raw.seek(ioff)
            raw.write(script)
            for entry, data in ((ii, script), (mi, manifest)):
                raw.seek(entry.header_offset + 14)
                raw.write(struct.pack('<I', zlib.crc32(data)))
            pos = zout.start_dir
            end = tmp.stat().st_size
            while pos + 46 <= end:
                raw.seek(pos)
                header = raw.read(46)
                if header[:4] != b'PK\x01\x02':
                    break
                nl,xl,cl = struct.unpack_from('<HHH', header, 28)
                name = raw.read(nl).decode('utf-8')
                if name == INSTALLER:
                    raw.seek(pos + 16)
                    raw.write(struct.pack('<I', zlib.crc32(script)))
                elif name == MANIFEST:
                    raw.seek(pos + 16)
                    raw.write(struct.pack('<I', zlib.crc32(manifest)))
                pos += 46 + nl + xl + cl
    audit(tmp, verify_hashes=bool(image_overrides))
    tmp.replace(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('--audit', action='store_true', help='audit without changing the ZIP')
    parser.add_argument('--hashes', action='store_true', help='also hash every stored image')
    parser.add_argument('--rebuild-from', type=Path, help='source ZIP template to stream into a fresh package')
    parser.add_argument('--helper', type=Path, help='replacement Android helper for --rebuild-from')
    parser.add_argument('--installer-template', type=Path, help='API 3 update-binary template for --rebuild-from')
    parser.add_argument('--fixed-global', type=Path, help='Directory with Global system.img and vbmeta_system.img for the existing A layout')
    args = parser.parse_args()
    if args.fixed_global and not args.rebuild_from:
        parser.error('--fixed-global requires --rebuild-from')
    if args.rebuild_from:
        if not args.helper:
            parser.error('--rebuild-from requires --helper')
        overrides = {key + '_a': args.fixed_global / (key + '.img') for key in ('system','vbmeta_system')} if args.fixed_global else None
        rebuild(args.rebuild_from, args.zip, args.helper, args.installer_template, image_overrides=overrides)
        if overrides or not args.hashes:
            return
    elif not args.audit:
        repair(args.zip)
    audit(args.zip, verify_hashes=args.hashes, require_full_physical=args.hashes)


if __name__ == '__main__':
    main()
