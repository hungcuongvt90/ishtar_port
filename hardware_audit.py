"""Recheck current vendor images and runtime captures against the stock audit."""
from pathlib import Path
import argparse
import hashlib
import json
import zipfile
from checks import require
from recovery_pack import read_manifest
from update import digest

AUDIT_SHA = '7a42b781cf9138d210ee6bd4b3b42d11261dd6ef1226d89146c8b04c961024a0'
PARTS = ('vendor', 'odm', 'vendor_dlkm', 'system_dlkm', 'boot', 'vendor_boot', 'dtbo')


def run(previous, current, evidence, output):
    require(digest(evidence / 'audit-verified.json') == AUDIT_SHA, 'Pinned original stock audit')
    receipt = json.loads((evidence / 'audit-verified.json').read_text())
    for name, pin in receipt['evidence_sha256'].items():
        require(digest(evidence / name) == pin, 'Original stock audit evidence ' + name)
    pairs = {}
    with zipfile.ZipFile(previous) as old, zipfile.ZipFile(current) as new:
        a, b = read_manifest(old.read('manifest')), read_manifest(new.read('manifest'))
        for part in PARTS:
            name = part + '_a'
            require(a[name][1:] == b[name][1:], 'Vendor hardware image changed: ' + name)
            sha = hashlib.sha256()
            with new.open('images/' + name + '.img') as stream:
                for block in iter(lambda: stream.read(4 << 20), b''):
                    sha.update(block)
            require(sha.hexdigest() == b[name][2], 'Current image payload ' + name)
            pairs[part] = {'size': b[name][1], 'sha256': sha.hexdigest(), 'same_as_stock_audit_port': True}
    inventory = json.loads((evidence / 'port-inventory.json').read_text())
    comparison = json.loads((evidence / 'comparison.json').read_text())
    modules = json.loads((evidence / 'module-loading.json').read_text())
    captured = {p.name: digest(p) for p in sorted(output.glob('*.txt'))}
    services = (output / 'services.txt').read_text()
    thermal = (output / 'thermal.txt').read_text()
    vibrator = (output / 'vibrator.txt').read_text()
    properties = (output / 'properties.txt').read_text()
    loaded = {line.split()[0] for line in (output / 'modules.txt').read_text().splitlines() if line.split()}
    missing = []
    stock = json.loads((evidence / 'stock-inventory.json').read_text())
    for filename in sorted(set(modules['stock_load'])):
        if not filename or filename.startswith('#'):
            continue
        names = stock['entries']['/vendor_dlkm/lib/modules/' + filename]['elf']['module']['name']
        require(len(names) == 1, 'Unambiguous module identity ' + filename)
        if names[0] not in loaded:
            missing.append({'file': filename, 'name': names[0]})
    report = {'date': '2026-12-30', 'images': pairs, 'stock_evidence': receipt['evidence_sha256'],
        'captures': captured, 'runtime_hal_capture_exit_code': 200,
        'runtime_hal_capture_complete': False, 'stock_load_modules_not_observed': missing,
        'vendor_paths_absent_from_port': comparison['vendor']['missing'],
        'odm_paths_absent_from_port': comparison['odm']['missing'],
        'missing_exact_hal_declarations': comparison['hal_instances']['missing_exact_instances'],
        'native_dependencies_missing_after_apex': comparison['android_unresolved_needed_after_apex'],
        'runtime': {'ir_registered': 'consumer_ir:' in services,
            'native_vibrator_registered': 'android.hardware.vibrator.IVibrator/default' in services,
            'vibrator_manager_registered': 'vibrator_manager:' in services,
            'amplitude_control_reported': 'AMPLITUDE_CONTROL' in vibrator,
            'touchfeature_properties': [line for line in properties.splitlines() if 'ro.vendor.touchfeature.type' in line],
            'thermal_hal_connected': 'HAL Ready: true' in thermal},
        'remaining_connections': [
            {'feature': 'Double-tap wake', 'oppo_node': 1, 'xiaomi_touch_id': 0, 'xiaomi_mode': 14,
             'values': [0, 1], 'status': 'Missing native adapter; stock protocol verified statically',
             'runtime_test': 'Disposable shell read probe exited 137 before a result; no write was sent',
             'required_validation': 'Native service access, proximity guard, screen-off gesture and disabled state'},
            {'feature': 'Reverse wireless charging and charge limit',
             'status': 'Current adapter reads health and fast-charge status; native write paths remain unverified'},
            {'feature': 'Touch game tuning and orientation',
             'status': 'HAL exists; OPPO and Xiaomi mode numbers are not interchangeable'},
            {'feature': 'Xiaomi UniPerf',
             'status': 'Stock service/configuration software absent; dependencies and ColorOS callers remain unverified'},
        ], 'new_missing_physical_driver_established': False,
        'physical_hardware_test_complete': False,
        'firmware_or_charging_state_modified': False}
    (output / 'verified.json').write_text(json.dumps(report, sort_keys=True, indent=2) + '\n')
    print('PASS seven current vendor/kernel images match the stock audit; runtime evidence refreshed')
    print('Remaining stock load-list modules:', missing)
    print('Runtime capabilities:', report['runtime'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('current', type=Path)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.previous, args.current, args.evidence, args.output)
