"""Import an exact, successful ishtar kernel build from the owner's GitHub Actions."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

from checks import require
from update import digest

SRC = Path(__file__).resolve().parent
PINS = json.loads((SRC / 'kernel/inputs.json').read_text())
CI = PINS['ci']
RELEASE = CI['release_prefix'] + CI['revision'][:12]
ARCHIVE = 'ishtar-kernel.tar.gz'
BOT = 'github-actions[bot]'
PAYLOAD = {'Image', '.config', 'Module.symvers', 'System.map', 'kernel.release', 'kernel.btf',
           'lz4check.ko', 'compiler.log', 'btf-preflight.log', 'build.log', 'ccache.log',
           'source.json', 'result.json', 'config-changes.json', 'abi-report.json',
           'verified.json', 'emulation-setup.log', 'qemu-preflight.log', 'qemu.log', 'emulated-verified.json'}


def check_run(run, run_id):
    owner = CI['repository'].split('/')[0]
    require(run['id'] == run_id and run['repository']['full_name'] == CI['repository']
            and run['head_repository']['full_name'] == CI['repository']
            and run['head_branch'] == CI['branch'] and run['head_sha'] == CI['revision']
            and run['actor']['login'] == owner and run['triggering_actor']['login'] == owner
            and run['event'] in ('push', 'workflow_dispatch') and run['path'] == CI['workflow']
            and run['status'] == 'completed' and run['conclusion'] == 'success',
            'Expected a successful owner build of the reviewed kernel revision')
    return f"ishtar-ci-{run_id}-{run['run_attempt']}"


def check_release(release, tag):
    require(release['author']['login'] == BOT and release['tag_name'] == tag
            and release['target_commitish'] == CI['revision'] and release['prerelease']
            and not release['draft'], 'Unexpected kernel CI release identity')
    assets = {a['name']: a for a in release['assets']}
    require(len(release['assets']) == 2 and set(assets) == {ARCHIVE, ARCHIVE + '.sha256'},
            'Expected only the kernel tarball and its checksum')
    for name, asset in assets.items():
        url = f"https://github.com/{CI['repository']}/releases/download/{tag}/{name}"
        require(asset['uploader']['login'] == BOT and asset['state'] == 'uploaded'
                and asset['browser_download_url'] == url and 0 < asset['size'] < 256 << 20
                and re.fullmatch(r'sha256:[0-9a-f]{64}', asset['digest']), 'Unexpected release asset ' + name)
    return assets


def unpack(archive, target):
    seen = set()
    size = 0
    with tarfile.open(archive, 'r|gz') as stream:
        for entry in stream:
            if entry.name == '.' and entry.isdir():
                continue
            name = entry.name.removeprefix('./')
            size += entry.size
            require(name in PAYLOAD | {'SHA256SUMS'} and entry.isfile() and name not in seen
                    and 0 <= entry.size and size <= 512 << 20, 'Unexpected archive entry ' + name)
            seen.add(name)
            with stream.extractfile(entry) as data, (target / name).open('xb') as out:
                shutil.copyfileobj(data, out)
    require(seen == PAYLOAD | {'SHA256SUMS'}, 'Incomplete kernel CI artifacts')
    verify_manifest(target)


def verify_manifest(target):
    lines = (target / 'SHA256SUMS').read_text().splitlines()
    require(sorted(lines) == sorted(digest(target / name) + '  ./' + name for name in PAYLOAD),
            'Exact CI SHA256SUMS and artifact set')


def check_sources(repo):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args])
    revision = CI['revision']
    require(git('rev-parse', revision + '^{tree}').decode().strip() == CI['tree'], 'Reviewed kernel tree')
    def source(name):
        return git('show', revision + ':' + name)
    inputs = json.loads(source('ci/ishtar/inputs.json'))
    for name in PINS.keys() & inputs.keys():
        require(PINS[name] == inputs[name], 'Kernel and ROM inputs disagree on ' + name)
    for name in ('base.config', 'original-signing.der', 'abi-symbols.json'):
        require(source('ci/ishtar/' + name) == (SRC / 'kernel' / name).read_bytes(), 'ROM input ' + name)
    for path, blob in inputs['preserved_source_blobs'].items():
        require(git('rev-parse', revision + ':' + path).decode().strip() == blob, 'Preserved source ' + path)
    patches = {name: hashlib.sha256(source(name)).hexdigest() for name in PINS['patched_source_files']}
    require(patches == PINS['patched_source_files'], 'Reviewed kernel forwarding implementation')
    return patches


def packet_results():
    for version in (4, 6):
        for name, start, end in (('normal inactive', 64, 63), ('normal selected', 64, 64),
                                 ('normal lower boundary', 2, 2), ('normal return', 64, 63),
                                 ('local origin', 64, 64), ('expired packet', 1, -1),
                                 ('maximum hop', 255, 255), ('BPF inactive', 64, 63),
                                 ('BPF selected', 64, 64), ('BPF lower boundary', 2, 2),
                                 ('BPF maximum', 255, 255), ('BPF expired', 1, -1)):
            yield f'PASS {name} IPv{version} input={start} output={end}'
    for name, end in (('invalid updates preserve selection', 64), ('unselected downstream', 63),
                      ('unselected upstream', 63), ('device down invalidates selection', 63)):
        yield f'PASS {name} IPv4 input=64 output={end}'


def check_boot(text):
    lines = text.splitlines()
    require('Linux version ' + RELEASE + ' ' in text and 'ISHTAR EMULATED BOOT\nY\n' in text
            and 'PASS ISHTAR LZ4 24 kernel round trips' in text and 'LZ4_STATUS=0' in lines
            and 'NETCHECK_STATUS=0' in lines and 'PASS COMPLETE EMULATED KERNEL BOOT AND FORWARDING' in lines
            and not any(x in text for x in ('FAIL ', 'Kernel panic', 'Oops:', 'BUG:', 'CFI failure')),
            'Clean QEMU boot of this kernel with native idle workqueues and LZ4 checks')
    require(sorted(line for line in lines if line.startswith('PASS ') and ' input=' in line)
            == sorted(packet_results()), 'Exact native and BPF packet cases and results')


def check_cpu(folder):
    models = []
    for name in ('qemu-preflight.log', 'emulation-setup.log'):
        log = (folder / name).read_text()
        selected = re.findall(r'^Ishtar QEMU CPU: (.+)$', log, re.M)
        require(len(selected) == 1 and selected[0] in ('cortex-a76', 'cortex-a72', 'max'),
                'Expected one supported QEMU CPU in ' + name)
        models.append(selected[0])
    require(models[0] == models[1], 'QEMU CPU differs between preflight and boot')
    return models[0]


def check_evidence(work, report):
    folder = work / 'ci'
    def read(name):
        return json.loads((folder / name).read_text())
    verify_manifest(folder)
    run = read('run.json')
    tag = check_run(run, run['id'])
    assets = check_release(read('release.json'), tag)
    require(read('result.json') == {'GITHUB_REPOSITORY': CI['repository'], 'GITHUB_SHA': CI['revision'],
            'GITHUB_RUN_ID': str(run['id']), 'GITHUB_RUN_ATTEMPT': str(run['run_attempt']),
            'BUILD_RESULT': 'success', 'EMULATION_RESULT': 'success'}, 'Checks passed in the same CI attempt')
    require(read('source.json') == {'revision': CI['revision'], 'tree': CI['tree'],
            'original_user_branch': CI['original_branch_revision'], 'android_baseline_commit': PINS['commit'],
            'android_baseline_tree': PINS['source_git_tree'], 'toolchain_commit': PINS['clang_commit'],
            'toolchain_content_sha256': PINS['clang_content_sha256']}, 'Kernel, baseline and compiler provenance')
    for name in ('Image', '.config', 'Module.symvers', 'System.map'):
        require(digest(work / name) == digest(folder / name), 'CI payload ' + name)
    abi = {'baseline_symbols': report['baseline_abi_symbols'], 'kernel_symbols_checked': report['verified_kernel_abi_symbols'],
           'expected_external_module_symbols': report['unchanged_external_module_abi_symbols'], 'missing': [], 'changed': {}}
    require(read('abi-report.json') == abi and read('config-changes.json') == report['kernel_configuration_changes'],
            'Independent local ABI and configuration checks agree with CI')
    checks = read('verified.json')
    expected = dict(abi, configuration_changes=report['kernel_configuration_changes'], gki_release=RELEASE,
                    original_module_certificate_retained=True, module_crc_checks_retained=True,
                    selinux_implementation_preserved=True, thin_lto=True, kernel_built_on_github=True, cpu_limit=4)
    require(all(checks[k] == v for k, v in expected.items()) and (folder / 'kernel.release').read_text().strip() == RELEASE,
            'CI kernel identity, protections and four-CPU build')
    btf = (folder / 'kernel.btf').read_bytes()
    require(btf.startswith(b'\x9f\xeb\x01\x00') and len(btf) > 24 and btf in (work / 'Image').read_bytes(),
            'BTF data embedded in this Image')
    log = folder / 'qemu.log'
    check_boot(log.read_text())
    emulated = read('emulated-verified.json')
    require(emulated['qemu_log_sha256'] == digest(log) and emulated['packet_cases'] == 28
            and emulated['lz4_round_trips'] == 24 and emulated['native_power_efficient_workqueues'] is True
            and emulated['emulated_boot_passed'] is True, 'QEMU receipt and log match')
    return {'repository': CI['repository'], 'revision': CI['revision'], 'tree': CI['tree'], 'run_id': run['id'],
            'attempt': run['run_attempt'], 'archive_digest': assets[ARCHIVE]['digest'], 'tag': tag,
            'image_sha256': digest(work / 'Image'), 'qemu': emulated, 'qemu_cpu': check_cpu(folder),
            'evidence_sha256': {name: digest(folder / name) for name in ('run.json', 'release.json', 'SHA256SUMS')},
            'thin_lto': True}


def download(url, path):
    subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location', '--proto', '=https',
                    '--retry', '3', '--max-time', '300', '--output', path, url], check=True)


def collect(run_id, repo, destination):
    import kernel_verify
    require(not destination.exists() and not destination.is_symlink(), 'Fresh kernel output directory')
    patches = check_sources(repo)
    api = 'https://api.github.com/repos/' + CI['repository']
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.kernel-import-') as tmp:
        root = Path(tmp)
        work = root / 'kernel'
        folder = work / 'ci'
        folder.mkdir(parents=True)
        download(f'{api}/actions/runs/{run_id}', folder / 'run.json')
        tag = check_run(json.loads((folder / 'run.json').read_text()), run_id)
        download(f'{api}/releases/tags/{tag}', folder / 'release.json')
        assets = check_release(json.loads((folder / 'release.json').read_text()), tag)
        for name, asset in assets.items():
            download(asset['browser_download_url'], root / name)
            require((root / name).stat().st_size == asset['size'] and 'sha256:' + digest(root / name) == asset['digest'],
                    'GitHub asset digest ' + name)
        require((root / (ARCHIVE + '.sha256')).read_text() == digest(root / ARCHIVE) + '  ' + ARCHIVE + '\n',
                'Published CI archive checksum')
        unpack(root / ARCHIVE, folder)
        for name in ('Image', '.config', 'Module.symvers', 'System.map'):
            (work / name).hardlink_to(folder / name)
        (work / 'patches.json').write_text(json.dumps(patches, sort_keys=True, indent=2) + '\n')
        report = kernel_verify.seal(work)
        require(kernel_verify.verify(work) == report and 'ci' in report, 'Verified CI kernel import')
        work.rename(destination)
        return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=int)
    parser.add_argument('repo', type=Path, help='Local checkout of the kernel repository')
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    print(json.dumps(collect(args.run, args.repo, args.destination), sort_keys=True, indent=2))
