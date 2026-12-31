"""Exercise the shipped boot helper in an isolated API 37 emulator, never on a phone."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

from checks import require
from framework import android_jar
from framework_base import D8, sdk
from framework_native import check_runtime_dex
from provenance import source_pins
from update import digest

TESTS = Path(__file__).resolve().parent / 'tests'
JARS = ('framework', 'services', 'oplus-services', 'telephony-common')
HELPER = 'build/apps/boot/classes.dex'
PROBE = 'emulator/check.dex'
LOG = 'emulator/tethering.log'
DEVICE = 'emulator/device.json'
PROPERTIES = {'ro.kernel.qemu': '1', 'ro.build.version.sdk': '37', 'sys.boot_completed': '1'}
RECEIPT = 'emulator-verified.json'


def _build(work):
    paths = [HELPER, 'build/hooks.tsv', 'build/source-sha256.json', 'build/verified.json',
             *(f'build/{name}.jar' for name in JARS)]
    pins = {path: digest(work / path) for path in paths}
    require(json.loads((work / 'build/source-sha256.json').read_text()) == source_pins(),
            'Sources differ from the framework build')
    require(json.loads((work / 'build/verified.json').read_text()) ==
            {name: pins[f'build/{name}.jar'] for name in JARS}, 'Framework JAR verification mismatch')
    hooks = (work / 'build/hooks.tsv').read_text().splitlines()
    require(hooks and hooks[-1].startswith('PASS|') and any(
        line.startswith('CALL|Lcom/android/server/vibrator/VibrationSettings;-><init>(')
        and line.endswith('|Landroid/app/IshtarTethering;->attach(Landroid/content/Context;)V')
        for line in hooks), 'Missing audited tether startup hook')
    with zipfile.ZipFile(work / 'build/framework.jar') as jar:
        require(jar.namelist().count('classes8.dex') == 1, 'Expected one framework classes8.dex')
        helper = jar.read('classes8.dex')
    require(helper == (work / HELPER).read_bytes(), 'Shipped framework differs from the boot helper')
    check_runtime_dex(helper)
    return pins


def _compile(work, directory):
    require(digest(sdk() / 'lib/d8.jar') == D8, 'Unexpected emulator probe D8 revision')
    cp = os.pathsep.join(map(str, (work / 'build/apps/classes', android_jar())))
    subprocess.run(['javac', '--release', '8', '-g:none', '-Xlint:-options', '-implicit:none',
                    '-cp', cp, '-d', directory, TESTS / 'ProbeMain.java', TESTS / 'TetheringCheck.java'], check=True)
    # Only compile the harness. The actual helper must come from the rebuilt framework.
    subprocess.run([sdk() / 'd8', '--release', '--min-api', '28', '--no-desugaring',
                    '--output', directory, *sorted(directory.rglob('*.class'))], check=True)
    (work / PROBE).write_bytes((directory / 'classes.dex').read_bytes())


def _serial(serial):
    require(isinstance(serial, str) and re.fullmatch(r'emulator-[0-9]{4,5}', serial),
            'An explicit Android emulator serial is required')


def _evidence(work, pins):
    device = json.loads((work / DEVICE).read_text())
    _serial(device['serial'])
    require(device['properties'] == PROPERTIES and device['fingerprint'].strip(),
            'Expected a booted Android API 37 emulator')
    check_runtime_dex((work / PROBE).read_bytes())
    result = {**pins, **{path: digest(work / path) for path in (DEVICE, LOG, PROBE)}}
    require(device['remote_sha256'] == {'classes8.dex': pins[HELPER], 'check.dex': result[PROBE]},
            'Emulator DEX readback differs from tested files')
    lines = (work / LOG).read_text().splitlines()
    require('PASS Android boot task and tether callback registration' in lines
            and 'PASS partial USB readiness, active peer, stop and stale retry' in lines
            and any(line.startswith('PASS tether link transitions') for line in lines),
            'Missing ART startup or tether transition results')
    return result


def check(work):
    work = Path(work)
    receipt = json.loads((work / RECEIPT).read_text())
    require(receipt == _evidence(work, _build(work)), 'Emulator probe inputs or results changed')


def run(work, serial):
    work = Path(work)
    (work / RECEIPT).unlink(missing_ok=True)
    _serial(serial)
    pins = _build(work)
    adb = sdk().parents[1] / 'platform-tools/adb'

    def guest(*args):
        return subprocess.check_output([adb, '-s', serial, *args], text=True, timeout=90).strip()

    props = {name: guest('shell', 'getprop', name) for name in PROPERTIES}
    require(props == PROPERTIES, 'Refusing to run outside a booted API 37 Android emulator')
    device = {'serial': serial, 'properties': props, 'fingerprint': guest('shell', 'getprop', 'ro.build.fingerprint')}
    (work / 'emulator').mkdir(exist_ok=True)
    with TemporaryDirectory(dir=work / 'emulator') as directory:
        _compile(work, Path(directory))
    remote = guest('shell', 'mktemp', '-d', '/data/local/tmp/ishtar-art.XXXXXX')
    require(re.fullmatch(r'/data/local/tmp/ishtar-art\.[A-Za-z0-9]{6}', remote), 'Invalid emulator temp directory')
    try:
        device['remote_sha256'] = {}
        for name, path in (('classes8.dex', HELPER), ('check.dex', PROBE)):
            target = f'{remote}/{name}'
            guest('push', work / path, target)
            guest('shell', 'chmod', '444', target)
            pin, actual = guest('shell', 'sha256sum', target).split()
            require(actual == target and pin == digest(work / path), 'Emulator transfer mismatch: ' + name)
            device['remote_sha256'][name] = pin
        (work / DEVICE).write_text(json.dumps(device, indent=2, sort_keys=True) + '\n')
        command = [adb, '-s', serial, 'shell', f'CLASSPATH={remote}/classes8.dex:{remote}/check.dex:$SYSTEMSERVERCLASSPATH',
                   'app_process', '-Xverify:all', '/system/bin', 'ProbeMain', 'android.app.TetheringCheck', 'emulator']
        with (work / LOG).open('w') as log:
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=90)
        print((work / LOG).read_text(), end='', flush=True)
        status.check_returncode()
    finally:
        guest('shell', 'rm', '-rf', remote)
    require(pins == _build(work), 'Framework changed during the emulator test')
    result = _evidence(work, pins)
    (work / RECEIPT).write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')


if __name__ == '__main__':
    run(*sys.argv[1:])
