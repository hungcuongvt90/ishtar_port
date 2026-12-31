"""Build and probe the consolidated ports for Global or CN full GMS."""
import argparse
import fcntl
from dataclasses import replace
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zipfile

from checks import require
from images import Image, verify, write_tar
from sign import avbtool, clone, private_key
from recovery_verified import TARGETS, render
from recovery_framework import patch_image
from recovery_layout import replace_stored
from update import digest
from system_display import timestamp_options
from provenance import source_pins
from source_layout import layout, verify_preserved
from system_ports import TIMESTAMP
from system_cloud import cloud_receipt
from build_apps import run_stage
import verify_native
import framework_native
import probe_emulator
import recovery_pack as rp
import android_auto
import permission_overlay
import photos
import bootanimation as boot
import kernel_port
import kernel_verify

SRC = Path(__file__).resolve().parent
PROJECT = SRC.parent
INPUTS = json.loads((SRC / 'release-inputs.json').read_text())
NAME = INPUTS['archive_prefix']
BASE_SHA = 'f23882fcb0b03b09980a910148f0ea379e6f1968ca2489e190395a065380fc22'
RECEIPTS = {
    'probe-verified.json': '94cf97b3e9142d742fe079d17cb9f492990de878c04a8915dfd42b9bbcdd2ba9',
    'release-verified.json': '94dfa04e19f4302a0b83fb7d5018b945b51673ed1a1a098a4c8a678998aca0c5',
    'system-verified.json': '5853a1668911ac239a5b2c5ad919a863d2fcaec690a4afb7477a532717fcc7a3',
    'build/source-sha256.json': 'f1b3d94a1be31849b0362e112a93cd85ff72882694dd2dba52e43dc9dae9cf20',
}
REFERENCE = '/my_stock/etc/ishtar-reference'
CN_BASE_SHA = '855f3e6f43bceeed49e52c83727a9c96282aef62fc71e6a111190c1ade6add2e'
CN_RECEIPTS = {
    'probe-verified.json': 'cd26db2a22075939139b12e69e3c18376d65970bd393acbaa4bcc2f9daa3d352',
    'release-verified.json': '3f006ca9e4f64b18a3eb2ad9748302bbb88967a11ea09fe325edffc69f03b471',
    'system-verified.json': 'ce54142c1d144bb0e85434901754860cfcb475c2a9991d35b227160bf7784a28',
    'gms-verified.json': 'e4a677649b0a6b866a4486d1016fbcbecc8f93c536493c5d6d2175c72a6a7502',
    'cloud-compatibility.json': '8ffaa96b0695d0f7a2f56a1ff1872e3e3e7e76f5331fb532dbff07a69baf496d',
    'build/source-sha256.json': RECEIPTS['build/source-sha256.json'],
}
CN_NAME = 'ColorOS17_PMA120_17.0.2.300_CN_GMS_R8_RECOVERY_ishtar_SKYWARD_'
PACKAGES = {
    '/my_stock/priv-app/PhoneManager': ('com.coloros.phonemanager', 'PhoneManager.apk',
        '6bb35392b441881a0afe8cb7a4a216ef25815508a571fdeefcf671f114c5c37d'),
    '/my_stock/priv-app/StdSP': ('com.oplus.stdsp', 'StdSP.apk',
        'ab039f492e5d7eebe9a0a674abc17c754043c46016923cc9e40d01b0be6e5a8c'),
}
MARKET = '/my_stock/priv-app/KeKeMarket/KeKeMarket.apk'
MARKET_SHA = 'a525fd31902599921d235c66890403e256ad990908b740ce0e81e069e149e10d'


def write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + '\n')


def baseline(prior, source, *, cn=False):
    for name, pin in (CN_RECEIPTS if cn else RECEIPTS).items():
        require(digest(prior / name) == pin, 'Immutable base receipt ' + name)
    release = json.loads((prior / 'release-verified.json').read_text())
    require(digest(source) == release['sha256'] == (CN_BASE_SHA if cn else BASE_SHA)
            and source.stat().st_size == release['size'], 'Published regional base archive')
    if cn:
        signed = json.loads((prior / 'system-verified.json').read_text())
        require(signed['images'] == release['images'] and set(signed['images']) == {n+'_a' for n in TARGETS}
                and signed['avb_flags'] == 0 and signed['gms_receipt_sha256'] == CN_RECEIPTS['gms-verified.json'],
                'Complete verified CN GMS base')
    old_sources = json.loads((prior / 'build/source-sha256.json').read_text())
    current = source_pins()
    verify_preserved(old_sources, current)
    probes = json.loads((prior / 'probe-verified.json').read_text())
    require(probes.keys() == set(layout()['previous_probe_paths'])
            and all(digest(prior / name) == pin for name, pin in probes.items()),
            'All original V20 probe inputs and evidence retained')
    for name, pin in release['images'].items():
        require(digest(prior / 'signed' / (name[:-2] + '.img')) == pin, 'V20 image ' + name)
    with zipfile.ZipFile(source) as archive:
        rows = rp.read_manifest(archive.read('manifest'))
        require(list(rows) == ['helper'] + [n + '_a' for n in TARGETS], 'All fourteen V20 targets')
        require(all(rows[n][2] == pin for n, pin in release['images'].items()), 'V20 image manifest')
    return current, rows


def compose(before, replacements, *, cn=False):
    tree = dict(before)
    packages = {} if cn else PACKAGES
    additions, modified = {}, []
    if not cn:
        require(REFERENCE not in tree and boot.PATH + '.reference' not in tree, 'Fresh port reference paths')
        additions[REFERENCE] = replace(tree['/my_stock/etc'], size=0, override=b'')
        original = tree[boot.PATH]
        tree[boot.PATH] = original.changed(boot.trim(original.read()))
        additions[boot.PATH + '.reference'] = original
        modified.append(boot.PATH)
    moved = {}
    for folder, (package, apk, pin) in packages.items():
        paths = {p for p in tree if p == folder or p.startswith(folder + '/')}
        require(folder in paths and folder + '/' + apk in paths, 'Complete audited package tree ' + package)
        require(boot.sha(tree[folder + '/' + apk].read()) == pin, 'Audited signed APK ' + package)
        target = REFERENCE + '/' + PurePosixPath(folder).name
        for path in paths:
            moved[path] = target + path[len(folder):] + ('.reference' if path == folder + '/' + apk else '')
    for old, new in moved.items():
        additions[new] = tree.pop(old)
    whiteouts = {folder: before[boot.PATH] for folder in packages}
    for path, data in replacements.items():
        require(path.startswith('/system/framework/') and path.endswith('.jar') and path in tree, 'Existing framework path ' + path)
        if tree[path].read() == data:
            continue
        tree[path] = tree[path].changed(data)
        modified.append(path)
        stale = path + '.fsv_meta'
        if stale in tree:
            reference = stale + '.ishtar-reference'
            require(reference not in tree, 'Fresh metadata reference ' + reference)
            moved[stale] = reference
            whiteouts[stale] = tree[path]
            additions[reference] = tree.pop(stale)
    tree.update(additions)
    for path, node in before.items():
        final = moved.get(path, path)
        require(tree[final].metadata() == node.metadata(), 'Retained V20 attributes ' + path)
        if path not in modified:
            require(tree[final] is node, 'Unrelated V20 file changed ' + path)
    require(tree.keys() == (before.keys() - moved.keys()) | additions.keys(), 'Exact port path accounting')
    files = dict(additions)
    files.update({p: tree[p] for p in modified})
    for path, template in whiteouts.items():
        whiteout = str(PurePosixPath(path).with_name('.wh.' + PurePosixPath(path).name))
        files[whiteout] = template.changed(b'')
    for path in list(files):
        for parent in PurePosixPath(path).parents:
            files[str(parent)] = tree[str(parent)]
    delta = {'modified': modified, 'relocated': moved, 'removed_without_reference': [],
             'added': sorted(additions.keys() - moved.values()),
             'disabled_packages': [row[0] for row in packages.values()]}
    return tree, files, delta


def check_runtime(work, emulated):
    if emulated:
        probe_emulator.check(work)
    else:
        verify_native.check_probe(work)


def preserved_ports(tree, prior, work, *, emulated=False, cn=False):
    check_runtime(work, emulated)
    jars = json.loads((work / 'build/verified.json').read_text())
    require(set(jars) == {'framework', 'services', 'oplus-services', 'telephony-common'}, 'Four V20 framework JARs')
    for name, pin in jars.items():
        require(boot.sha(tree['/system/framework/' + name + '.jar'].read())
                == pin == digest(work / 'build' / (name + '.jar')), 'Freshly tested framework JAR ' + name)
    if cn:
        gms = json.loads((prior / 'gms-verified.json').read_text())
        for app, pkg in [('play-store', 'com.android.vending'), ('gsf', 'com.google.android.gsf')]:
            path, = gms['installed_package_paths'][pkg]
            require(path.startswith('system:') and boot.sha(tree[path[7:]].read()) == gms['apps'][app]['sha256'],
                    'Original signed CN GMS ' + app)
    else:
        require(boot.sha(tree[MARKET].read()) == MARKET_SHA, 'Original signed App Market retained')
    require(cloud_receipt(tree) == json.loads((prior / 'cloud-compatibility.json').read_text()),
            'User-validated OPPO Cloud restore configuration retained')
    android_auto.verify_tree(tree, prior / 'android-auto')
    photos.verify_tree(tree, prior / 'photos')
    return jars


def image(root, prior, work, rows, *, emulated=False, cn=False):
    original = prior / 'signed/system.img'
    replacements = {'/system/framework/' + n + '.jar': (work / 'build' / (n + '.jar')).read_bytes()
                    for n in ('framework', 'services', 'oplus-services', 'telephony-common')}
    tree, files, delta = compose(Image(original), replacements, cn=cn)
    jars = preserved_ports(tree, prior, work, emulated=emulated, cn=cn)
    write_json(work / 'delta-port.json', delta)
    out = work / 'signed'
    out.mkdir()
    target = out / 'system.img'
    vbmeta = out / 'vbmeta_system.img'
    run, read = avbtool(root)
    old_header, descriptors = read(prior / 'signed/vbmeta_system.img')
    old = {d.partition_name: d for d in descriptors}
    clone(original, target)
    require(not target.samefile(original), 'Independent system image clone')
    os.truncate(target, old['system'].image_size)
    command = [root / 'erofs-utils-1.8.6/mkfs/mkfs.erofs', '--incremental=data',
               '--aufs', '--ovlfs-strip=1', '--tar=f', *timestamp_options(TIMESTAMP),
               '-b4096', '-zlz4hc,9', '-C16384', target]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as child:
        with child.stdin as pipe:
            write_tar(files, pipe, TIMESTAMP)
        require(child.wait() == 0, 'Incremental EROFS build')
    require(target.stat().st_size <= 5324124160, 'System partition and AVB headroom')
    verify(tree, Image(target))
    print('Verified every base path, byte and attribute against the intended port tree', len(tree), flush=True)
    run('add_hashtree_footer', '--image', target, '--partition_name', 'system',
        '--hash_algorithm', 'sha256', '--do_not_generate_fec', '--partition_size', rows['system_a'][1])
    key = private_key()
    run('extract_public_key', '--key', key, '--output', out / 'public.bin')
    require((out / 'public.bin').read_bytes() in (prior / 'signed/vbmeta_system.img').read_bytes(),
            'Original development AVB signing key')
    for name in ('product', 'system_ext'):
        (out / (name + '.img')).symlink_to((prior / 'signed' / (name + '.img')).resolve())
    args = []
    for name in ('system', 'system_ext', 'product'):
        args += ['--include_descriptors_from_image', out / (name + '.img')]
    run('make_vbmeta_image', '--algorithm', 'SHA256_RSA2048', '--key', key,
        '--rollback_index', old_header.rollback_index, '--output', vbmeta,
        '--padding_size', rows['vbmeta_system_a'][1], *args)
    header, descriptors = read(vbmeta)
    new = {d.partition_name: d for d in descriptors}
    require(header.flags == old_header.flags == 0 and header.rollback_index == old_header.rollback_index
            and new.keys() == old.keys() == {'system', 'system_ext', 'product'}, 'Retained AVB chain configuration')
    for name in ('system_ext', 'product'):
        require(old[name].encode() == new[name].encode(), 'Unchanged AVB descriptor ' + name)
    run('verify_image', '--image', vbmeta, '--key', key)
    run('verify_image', '--image', target)
    subprocess.run([root / 'erofs-utils-1.8.6/fsck/fsck.erofs', target], check=True)
    final = Image(target)
    verify(tree, final)
    preserved_ports(final, prior, work, emulated=emulated, cn=cn)
    if cn:
        apex = json.loads((prior / 'gms-verified.json').read_text())['apex']
        require(boot.sha(Image(out / 'product.img')[apex['path']].read()) == apex['sha256'],
                'Full Play services APEX retained')
        extras = {'gms_receipt_sha256': CN_RECEIPTS['gms-verified.json']}
    else:
        permission_overlay.verify_tree(Image(out / 'system_ext.img'), prior / 'permission-overlay')
        extras = {'unchanged_app_market_sha256': MARKET_SHA, 'bootanimation_sha256': boot.sha(final[boot.PATH].read())}
    pins = {name + '_a': digest(out / (name + '.img')) for name in ('system', 'vbmeta_system')}
    require(all((out / (n[:-2] + '.img')).stat().st_size == rows[n][1] for n in pins), 'Full physical image capacities')
    write_json(work / 'system-verified.json', {'images': pins, 'all_paths_bytes_attributes_verified': True,
        'verified_framework_jars': jars, **extras, 'delta': delta, 'nodes': len(final)})
    return pins


def kernel_metadata(work, rows, pins, stock_kernel):
    system = {'system_a', 'vbmeta_system_a'}
    if stock_kernel:
        require(set(pins) == system, 'Stock build may replace only system and vbmeta_system')
        baseline = json.loads((SRC / 'kernel/inputs.json').read_text())
        require(rows['boot_a'][2] == baseline['global_boot_sha256'], 'Original Global boot image')
        return {'stock_kernel': True, 'kernel_forwarding_and_idle_patch_included': False,
                'boot_sha256': rows['boot_a'][2], 'vbmeta_sha256': rows['vbmeta_a'][2],
                'kernel_sha256': baseline['base_kernel_sha256'], 'kernel_release': baseline['release']}
    require(set(pins) == system | {'boot_a', 'vbmeta_a'}, 'Complete custom kernel image set')
    receipt = work / 'kernel/verified.json'
    evidence = json.loads(receipt.read_text())
    require(evidence['images'] == {key: pins[key] for key in ('boot_a', 'vbmeta_a')}
            and evidence['new_root_signature_verified'] is True, 'Verified kernel and matching root metadata')
    return {'stock_kernel': False, 'kernel_forwarding_and_idle_patch_included': True,
            'boot_sha256': pins['boot_a'], 'vbmeta_sha256': pins['vbmeta_a'],
            'kernel_sha256': evidence['kernel']['artifacts']['Image'],
            'kernel_release': evidence['kernel']['gki_release'], 'kernel_compatibility_receipt_sha256': digest(receipt)}


def release_installer(script, old_manifest, manifest, previous_label, target_label, *, cn=False):
    """Bind the installer to the final, padded manifest without moving ZIP entries."""
    checks = rp.installer_checks(script)
    original = hashlib.sha256(old_manifest).hexdigest()
    require(checks['manifest'] == original, 'Base installer manifest SHA-256 mismatch')
    require(len(manifest) == len(old_manifest), 'Fixed manifest reservation')
    prefix = b'ishtar-cn-' if cn else b'ishtar-'
    old_temp = prefix + previous_label.lower() + b'.'
    new_temp = prefix + target_label.lower() + b'.'
    script = script.replace(previous_label, target_label).replace(old_temp, new_temp)
    checks['manifest'] = hashlib.sha256(manifest).hexdigest()
    script, count = re.subn(rb'(?m)^check manifest ' + original.encode() + rb'$',
                            b'check manifest ' + checks['manifest'].encode(), script)
    require(count == 1 and rp.installer_checks(script) == checks, 'Unique installer manifest binding')
    require(len(script) == rp.RESERVE and target_label + b' verified' in script and new_temp in script,
            'Labelled installer identity')
    subprocess.run(['sh', '-n'], input=script, check=True)
    return script


def package(source, work, output, rows, pins, label=None, *, stock_kernel=False, emulated=False, cn=False):
    check_runtime(work, emulated)
    metadata = kernel_metadata(work, rows, pins, stock_kernel)
    require(not os.path.lexists(output) and not os.path.lexists(output.with_suffix('.zip.sha256')),
            'Preserve existing ZIP and checksum')
    require(json.loads((work / 'system-verified.json').read_text())['images'] == pins
            and all(digest(work / 'signed' / (name[:-2] + '.img')) == pin for name, pin in pins.items()),
            'Verified images changed after complete filesystem and AVB verification')
    label = label or INPUTS['label']
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,31}', label) is not None, 'Safe release label')
    previous_label = INPUTS['base_label'].encode()
    target_label = label.encode()
    require(target_label != previous_label and len(target_label) == len(previous_label),
            'New release label fits the fixed archive layout')
    with zipfile.ZipFile(source) as archive:
        old_manifest = archive.read('manifest')
        manifest = old_manifest.replace(b'SKYWARD_' + previous_label + b' ', b'SKYWARD_' + target_label + b' ')
        require(manifest != old_manifest, 'New release title')
        for name, pin in pins.items():
            manifest = manifest.replace(rows[name][2].encode(), pin.encode())
        expected = {n: (o, s, pins.get(n, h)) for n, (o, s, h) in rows.items()}
        require(rp.read_manifest(manifest) == expected and len(manifest) == len(old_manifest), 'Release manifest and fixed offsets')
        script = release_installer(archive.read(rp.INSTALLER), old_manifest, manifest,
                                   previous_label, target_label, cn=cn)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.ishtar-release-') as folder:
        temp = Path(folder) / output.name
        if sys.platform == 'darwin':
            subprocess.run(['cp', '-c', source, temp], check=True)
        else:
            shutil.copyfile(source, temp)
        require(not temp.samefile(source), 'Independent release archive')
        for name, pin in pins.items():
            patch_image(temp, 'images/' + name + '.img', work / 'signed' / (name[:-2] + '.img'), pin)
        replace_stored(temp, {'manifest': manifest, rp.INSTALLER: script})
        require(temp.stat().st_size == source.stat().st_size, 'Fixed Skyward ZIP layout')
        rp.audit(temp, True, require_full_physical=True)
        with zipfile.ZipFile(source) as before, zipfile.ZipFile(temp) as after:
            require(before.namelist() == after.namelist(), 'Retained recovery ZIP member order')
            if metadata['stock_kernel']:
                original = before.read('images/boot_a.img')
                require(original == after.read('images/boot_a.img') and
                        before.read('images/vbmeta_a.img') == after.read('images/vbmeta_a.img'),
                        'Original boot and root vbmeta bytes')
                size = struct.unpack_from('<I', original, 8)[0]
                require(original[:8] == b'ANDROID!' and
                        hashlib.sha256(original[4096:4096 + size]).hexdigest() == metadata['kernel_sha256'],
                        'Original Global kernel payload')
            else:
                kernel_port.verify_packed(after, work, metadata)
            changed = {'manifest', rp.INSTALLER, *('images/' + n + '.img' for n in pins)}
            for info in before.infolist():
                other = after.getinfo(info.filename)
                if info.filename not in changed:
                    require(info.CRC == other.CRC and info.file_size == other.file_size, 'Retained ZIP payload ' + info.filename)
            require(after.read('manifest') == manifest and after.read(rp.INSTALLER) == script, 'Final installer readback')
            rendered = render(after, manifest, temp.stat().st_size)
            if cn:
                rendered = rendered.rstrip(b' ').replace(b'Global ishtar', b'CN GMS ishtar')
            prefix = b'ishtar-cn-' if cn else b'ishtar-'
            rendered = rendered.replace(b'V14', target_label).replace(b'ishtar-v14.', prefix + target_label.lower() + b'.')
            require(script == rendered.ljust(rp.RESERVE, b' '),
                    'Installer differs from final archive length, offsets, checksums or verified template')
        pin = digest(temp)
        require(source_pins() == json.loads((work / 'source-sha256.json').read_text()), 'Sources changed before publication')
        os.link(temp, output)
    with output.with_suffix('.zip.sha256').open('x') as stream:
        print(pin, '', output.name, file=stream)
    write_json(work / 'release-verified.json', {'file': str(output), 'sha256': pin, 'size': output.stat().st_size,
        'region': 'cn' if cn else 'gl', 'label': label, 'base_release_sha256': CN_BASE_SHA if cn else BASE_SHA,
        'changed_images': pins, 'all_fourteen_images_audited': True,
        'inherited_base_receipts': CN_RECEIPTS if cn else RECEIPTS, 'new_framework_runtime_probe_performed': not emulated,
        'framework_probe_mode': 'emulator_boot_helper' if emulated else 'ishtar_phone',
        'prior_phone_probe_sha256': INPUTS['tested_framework_probe_sha256'] if emulated else None,
        'runtime_probe_receipt_sha256': digest(work / (probe_emulator.RECEIPT if emulated else 'probe-verified.json')),
        'sources_sha256': digest(work / 'build/source-sha256.json'),
        'manifest_sha256': hashlib.sha256(manifest).hexdigest(), 'installer_checks': rp.installer_checks(script),
        'physical_double_tap_and_reverse_charging_tested': False,
        'physical_charge_limit_and_game_touch_tested': False,
        'touch_direction_and_game_lifecycle_bridge_included': True,
        'charge_limit_pause_resume_bridge_included': True,
        'uniperf_and_custom_game_sensitivity_ported': False,
        'new_rom_flashed': False,
        **metadata,
        'kernel_boot_and_packet_capture_tested': False,
        'battery_idle_improvement_measured': False,
        'live_package_test_receipt_sha256': None if cn else digest(work / 'oppo-removal-tested.json'),
        'gui_install_tested': False,
        'cloud_restore': 'CN restore configuration preserved' if cn else 'Configuration preserved; user confirmed Global V20 restore worked'})
    print(('CN GMS ' if cn else 'Global ') + label + ' ready:', output, pin, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--region', choices=('gl','cn'), default='gl')
    parser.add_argument('--root', type=Path, default=PROJECT / '.ishtar-work')
    parser.add_argument('--label', default=INPUTS['label'], help='Output ZIP/installer label')
    parser.add_argument('--prior', type=Path)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--framework-input', type=Path)
    parser.add_argument('--work', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--device-test', type=Path, default=PROJECT / INPUTS['package_test_receipt'])
    kernel = parser.add_mutually_exclusive_group()
    kernel.add_argument('--kernel-build', type=Path, default=PROJECT / '.ishtar-work/tethering/kernel-build',
                        help='Kernel output verified by kernel_verify.py')
    kernel.add_argument('--stock-kernel', action='store_true', help='Retain the original Global boot and root vbmeta')
    runtime = parser.add_mutually_exclusive_group(required=True)
    runtime.add_argument('--serial', help='Connected ishtar for full framework probes')
    runtime.add_argument('--emulator', help='Test the boot callback repair in an isolated API 37 emulator')
    args = parser.parse_args()
    emulated = args.emulator is not None
    cn = args.region == 'cn'
    name = CN_NAME if cn else NAME
    args.prior = args.prior or (args.root / 'v20-cn-release' if cn else PROJECT / INPUTS['base_work'])
    args.source = args.source or PROJECT / 'patched' / (name + INPUTS['base_label'] + '.zip')
    args.framework_input = args.framework_input or (args.root / 'cn-v19-final/build' if cn else PROJECT / INPUTS['framework_input'])
    args.work = args.work or args.root / ('cn-release' if cn else 'global-release')
    require(not cn or not (emulated or args.stock_kernel), 'CN requires the verified kernel and Xiaomi probes')
    if emulated:
        require(re.fullmatch(r'emulator-[0-9]{4,5}', args.emulator), 'Explicit emulator serial')
    else:
        require(args.serial and not args.serial.startswith('-'), 'Explicit connected device for temporary probes')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,31}', args.label) is not None, 'Safe release label')
    require(args.label != INPUTS['base_label'] and len(args.label) == len(INPUTS['base_label']),
            'New release label fits the fixed archive layout')
    folder = PROJECT / 'patched'
    if args.stock_kernel:
        folder = folder / 'stock-kernel'
    args.output = args.output or folder / (name + args.label + '.zip')
    for field in ('root', 'prior', 'source', 'framework_input', 'work', 'output', 'device_test', 'kernel_build'):
        setattr(args, field, getattr(args, field).resolve())
    for path in (args.work, args.output, args.output.with_suffix('.zip.sha256')):
        require(not os.path.lexists(path), 'Refusing overwrite ' + str(path))
    pins, rows = baseline(args.prior, args.source, cn=cn)
    if not args.stock_kernel:
        kernel_verify.verify(args.kernel_build)
    if not cn:
        device = json.loads(args.device_test.read_text())
        require(all(device.get(n) is True for n in ('both_oppo_packages_disabled', 'data_preserved',
                'regular_install_update_uninstall_passed', 'app_market_and_native_installer_preserved',
                'google_verifier_preserved')), 'Successful live package lifecycle checks with both OPPO packages disabled')
    args.work.mkdir(parents=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if cn:
        shutil.copyfile(args.prior / 'gms-verified.json', args.work / 'gms-verified.json')
    else:
        shutil.copyfile(args.device_test, args.work / 'oppo-removal-tested.json')
    write_json(args.work / 'source-sha256.json', pins)
    for name in ('remote', 'android-auto', 'photos', 'permission-overlay'):
        (args.work / name).symlink_to((args.prior / name).resolve(), target_is_directory=True)
    env = dict(os.environ, PYTHONPATH=str(SRC), PYTHONDONTWRITEBYTECODE='1')
    env['JAVA_TOOL_OPTIONS'] = (env.get('JAVA_TOOL_OPTIONS', '') + ' -XX:TieredStopAtLevel=1').strip()
    env['PATH'] = os.pathsep.join([str(Path(env.get('ANDROID_HOME', env.get('ANDROID_SDK_ROOT', ''))) / 'platform-tools'),
        str(args.root / 'erofs-utils-1.8.6/mkfs'), str(args.root / 'erofs-utils-1.8.6/fsck'), env.get('PATH', '')])
    python = [sys.executable, '-Bu']
    run_stage('tests', python + ['-m', 'unittest', 'discover', '-s', str(SRC / 'tests'), '-v'], args.work, env)
    if emulated:
        framework_native.repair_runtime(PROJECT / INPUTS['tested_framework_work'], args.work / 'build',
                                        INPUTS['tested_framework_probe_sha256'])
        run_stage('emulator', python + [SRC / 'probe_emulator.py', args.work, args.emulator], args.work, env)
    else:
        run_stage('framework', python + [SRC / 'framework_native.py', args.framework_input, args.work / 'build', args.region],
                  args.work, env)
        with (args.root / 'phone-probe.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            run_stage('probe', ['sh', SRC / 'probe.sh', args.work, args.serial], args.work, env)
    check_runtime(args.work, emulated)
    images = image(args.root, args.prior, args.work, rows, emulated=emulated, cn=cn)
    if cn:
        for part in set(TARGETS) - {'system', 'product', 'system_ext', 'boot', 'vbmeta', 'vbmeta_system'}:
            (args.work / 'signed' / (part+'.img')).symlink_to(args.prior / 'signed' / (part+'.img'))
    if not args.stock_kernel:
        images.update(kernel_port.build(args.root, args.source, args.work, rows, args.kernel_build, cn=cn))
        receipt = json.loads((args.work / 'system-verified.json').read_text())
        receipt['images'] = images
        receipt['kernel_receipt_sha256'] = digest(args.work / 'kernel/verified.json')
        write_json(args.work / 'system-verified.json', receipt)
    require(source_pins() == pins, 'Sources unchanged during release image build')
    package(args.source, args.work, args.output, rows, images, args.label,
            stock_kernel=args.stock_kernel, emulated=emulated, cn=cn)
    require(source_pins() == pins, 'Sources unchanged during release packaging')


if __name__ == '__main__':
    main()
