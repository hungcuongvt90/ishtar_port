"""Check the rebuilt GKI's complete published ABI, configuration and module trust."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zlib

from checks import require
from update import digest
from kernel_prepare import RELEASE
import kernel_ci

SRC = Path(__file__).resolve().parent
ARTIFACTS = ('Image', 'Module.symvers', 'System.map', '.config', 'patches.json')


def source_pins():
    paths = [SRC / name for name in ('kernel_prepare.py', 'kernel_build.sh', 'kernel_verify.py',
                                     'kernel_archive.py', 'kernel_ci.py')]
    paths.extend(path for path in (SRC / 'kernel').iterdir() if path.is_file())
    return {str(path.relative_to(SRC)): digest(path) for path in sorted(paths)}


def configuration(text):
    result = {}
    for line in text.splitlines():
        if line.startswith('CONFIG_'):
            name, value = line.split('=', 1)
            result[name] = value
        else:
            match = re.fullmatch(r'# (CONFIG_\w+) is not set', line)
            if match:
                result[match[1]] = 'n'
    return result


def check_embedded_config(kernel, config):
    marker = b'IKCFG_ST'
    start = kernel.find(marker + b'\x1f\x8b')
    require(start >= 0, 'Missing embedded kernel config')
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    data = decoder.decompress(kernel[start + len(marker):], len(config) + 1)
    require(decoder.eof and decoder.unused_data.startswith(b'IKCFG_ED') and data == config,
            'Embedded kernel config differs from build output')


def inspect(work):
    pins = json.loads((SRC / 'kernel/inputs.json').read_text())
    original = configuration((SRC / 'kernel/base.config').read_text())
    current = configuration((work / '.config').read_text())
    changed = {key for key in original.keys() | current.keys() if original.get(key) != current.get(key)}
    allowed = {'CONFIG_CC_CAN_LINK', 'CONFIG_CC_CAN_LINK_STATIC', 'CONFIG_UAPI_HEADER_TEST',
               'CONFIG_PAHOLE_VERSION', 'CONFIG_SYSTEM_TRUSTED_KEYS',
               'CONFIG_UNUSED_KSYMS_WHITELIST', 'CONFIG_WQ_POWER_EFFICIENT_DEFAULT'}
    ci = (work / 'ci').is_dir()
    release = kernel_ci.RELEASE if ci else RELEASE
    if ci:
        allowed.update({'CONFIG_LOCALVERSION', 'CONFIG_LTO_CLANG_FULL', 'CONFIG_LTO_CLANG_THIN'})
        repo = pins['ci']['repository'].split('/')[1]
        directory = f'/home/runner/work/{repo}/{repo}/ci/ishtar'
        require(current.get('CONFIG_LTO_CLANG_THIN') == 'y' and current.get('CONFIG_LTO_CLANG_FULL') == 'n'
                and current.get('CONFIG_LOCALVERSION') == '"-android13-8-ishtar"'
                and current.get('CONFIG_LOCALVERSION_AUTO') == current.get('CONFIG_MODULE_SCMVERSION') == 'y',
                'GitHub kernel requires ThinLTO and SCM revision metadata')
        require(current.get('CONFIG_UNUSED_KSYMS_WHITELIST') == json.dumps(directory + '/abi_symbollist.raw'),
                'GitHub kernel ABI allowlist')
        certificate_path = directory + '/original-signing.pem'
    else:
        certificate_path = 'original-signing.pem'
    require(changed <= allowed, 'Unreviewed kernel configuration changes: ' + str(sorted(changed - allowed)))
    require(current['CONFIG_WQ_POWER_EFFICIENT_DEFAULT'] == 'y', 'Native power-efficient workqueues')
    require(current['CONFIG_SYSTEM_TRUSTED_KEYS'] == json.dumps(certificate_path),
            'Original module signing certificate selected')
    expected = {name: int(crc, 16) for name, crc in json.loads((SRC / 'kernel/abi-symbols.json').read_text()).items()}
    symbols = {}
    for line in (work / 'Module.symvers').read_text().splitlines():
        columns = line.split()
        require(len(columns) in (4, 5), 'Kernel symbol version format')
        crc, name = int(columns[0], 16), columns[1]
        require(name not in symbols or symbols[name] == crc, 'Consistent exported symbol ' + name)
        symbols[name] = crc
    external = set(pins['external_abi_symbols'])
    missing = expected.keys() - external - symbols.keys()
    different = {name for name in expected.keys() & symbols.keys() if expected[name] != symbols[name]}
    require(not missing and not different, 'Original GKI ABI differs: missing=' + str(sorted(missing))
            + ' changed=' + str(sorted(different)))
    kernel = (work / 'Image').read_bytes()
    require(kernel[56:60] == b'ARM\x64' and b'Linux version ' + release.encode() + b' ' in kernel,
            'Exact ARM64 GKI release and image format')
    if ci:
        check_embedded_config(kernel, (work / '.config').read_bytes())
    require(b'ishtar_tether_ttl\0' in kernel, 'Kernel forwarding interface linked into Image')
    certificate = (SRC / 'kernel/original-signing.der').read_bytes()
    require(certificate in kernel, 'Original GKI module trust certificate retained')
    patches = json.loads((work / 'patches.json').read_text())
    require(patches == pins['patched_source_files'], 'All six reviewed kernel source files')
    require(patches['net/ishtar_tether.c'] == digest(SRC / 'kernel/ishtar_tether.c')
            and patches['include/net/ishtar_tether.h'] == digest(SRC / 'kernel/ishtar_tether.h'),
            'Compiled kernel helper sources differ')
    report = {'gki_release': release, 'baseline_abi_symbols': len(expected),
            'verified_kernel_abi_symbols': len(expected.keys() - external),
            'unchanged_external_module_abi_symbols': sorted(external),
            'kernel_configuration_changes': {key: [original.get(key), current.get(key)] for key in sorted(changed)},
            'original_module_trust_certificate_retained': True,
            'ipv4_ttl_increment': 1, 'ipv6_hop_limit_increment': 1,
            'bpf_redirect_path_included': True, 'battery_workqueue_option_enabled': True,
            'kernel_booted_on_phone': False, 'physical_tether_packets_captured': False,
            'battery_improvement_measured': False}
    if ci:
        report['ci'] = kernel_ci.check_evidence(work, report)
    return report


def seal(work):
    report = inspect(work)
    report['sources'] = source_pins()
    report['artifacts'] = {name: digest(work / name) for name in ARTIFACTS}
    (work / 'verified.json').write_text(json.dumps(report, sort_keys=True, indent=2) + '\n')
    return report


def verify(work):
    report = json.loads((work / 'verified.json').read_text())
    require(report['sources'] == source_pins(), 'Kernel source differs from verified build')
    require(report['artifacts'] == {name: digest(work / name) for name in ARTIFACTS}, 'Kernel artifacts differ from verified build')
    fresh = inspect(work)
    require({k: v for k, v in report.items() if k not in ('artifacts', 'sources')} == fresh,
            'Complete kernel compatibility receipt')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    print(json.dumps(seal(args.work), sort_keys=True, indent=2))
