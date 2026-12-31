"""Rebuild native hardware bridges while retaining the verified framework ports."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import zipfile

from checks import require
from framework import android_jar, classpath
from java_sources import source_path
from framework_base import check_dex, hidden, run, sdk, u32, D8
from update import digest
from framework_display import helpers, restore_flags
from framework_ports import source_pins
from framework_cn import write_jar
from framework_cloud import INPUTS


def check_runtime_dex(data):
    # The ROM's LambdaMetafactory is a stub. A call site can verify on ART
    # but throw BootstrapMethodError when system_server first executes it.
    check_dex(data)
    table = u32(data, 52)
    kinds = {u32(data, table + 4 + i * 12) & 0xffff for i in range(u32(data, table))}
    require(0x0007 not in kinds and b'Ljava/lang/invoke/LambdaMetafactory;' not in data,
            'Unsupported dynamic call site in framework helper DEX')


def build_runtime(out):
    require(digest(sdk() / 'lib/d8.jar') == D8, 'D8 version')
    app = out / 'apps'
    classes = app / 'classes'
    classes.mkdir(parents=True)
    run('javac', '--release', '8', '-g:none', '-Xlint:-options', '-cp', android_jar(), '-d', classes,
        source_path('IshtarAppFixes.java', app), source_path('IshtarHaptics.java', app), source_path('IshtarCharger.java', app),
        source_path('IshtarTethering.java', app))
    (app / 'boot').mkdir()
    run(sdk() / 'd8', '--release', '--min-api', '28', '--no-desugaring', '--output', app / 'boot', *classes.rglob('*.class'))
    check_runtime_dex((app / 'boot/classes.dex').read_bytes())
    return app


def repair_runtime(previous, out, probe_sha256):
    """Keep the previously tested JARs and replace just the broken boot helper DEX."""
    pins = source_pins()
    probe = previous / 'probe-verified.json'
    require(digest(probe) == probe_sha256, 'Pinned prior Global framework probe')
    artifacts = json.loads(probe.read_text())
    require(all(digest(previous / path) == pin for path, pin in artifacts.items()),
            'Original framework or runtime evidence changed')
    original = previous / 'build'
    expected = json.loads((original / 'verified.json').read_text())
    require(expected.keys() == INPUTS['gl'].keys() and all(
            artifacts['build/' + name + '.jar'] == pin for name, pin in expected.items()),
            'All four previously tested framework JARs')
    out.mkdir()
    app = build_runtime(out)
    helper = (app / 'boot/classes.dex').read_bytes()
    with zipfile.ZipFile(original / 'framework.jar') as jar:
        require(b'Ljava/lang/invoke/LambdaMetafactory;' in jar.read('classes8.dex'),
                'Expected the original dynamic callback implementation')
    write_jar((original / 'framework.jar').read_bytes(), out / 'framework.jar', {'classes8.dex': helper})
    for name in expected.keys() - {'framework'}:
        target = out / (name + '.jar')
        shutil.copyfile(original / target.name, target)
        require(digest(target) == expected[name], 'Unchanged ' + name)
    cp = classpath()
    run('javac', '-cp', cp, '-d', out, source_path('IshtarHookAudit.java', out))
    java = ['java', '-XX:TieredStopAtLevel=1', '-Xmx2200m', '-cp', str(out) + os.pathsep + cp]
    audit(out, 'gl', expected, pins, java, runtime_only=True)


def build(base, out, region):
    pins = source_pins()
    expected = INPUTS[region]
    require(not out.exists(), 'Fresh framework output')
    require({name: digest(base / (name + '.jar')) for name in expected} == expected,
            'Pinned verified ' + region + ' V19 framework set')
    out.mkdir(parents=True)
    cp = classpath()
    run('javac', '-cp', cp, '-d', out, *(source_path(name + '.java', out) for name in
        ('IshtarHooks', 'IshtarDex', 'AppHooks', 'SensorHooks', 'PanelHooks', 'HapticHooks', 'TouchHooks', 'ReverseHooks', 'IshtarHookAudit')))
    (out / 'display').mkdir()
    helpers(out / 'display')
    app = build_runtime(out)
    touch = out / 'touch'
    (touch / 'classes').mkdir(parents=True)
    run('javac', '--release', '8', '-g:none', '-Xlint:-options', '-cp', android_jar(), '-d', touch / 'classes',
        source_path('IshtarTouch.java', touch), source_path('IshtarReverse.java', touch))
    (touch / 'dex').mkdir()
    run(sdk() / 'd8', '--release', '--min-api', '28', '--no-desugaring', '--output', touch / 'dex',
        *(touch / 'classes').rglob('*.class'))
    shutil.copytree(base / 'v18/classes', out / 'sensors/classes')
    # The host's OpenJDK 21.0.2 C2 compiler can crash in TreeMap.put while
    # dexlib compares large classes. C1 produces the same DEX without that JIT.
    java = ['java', '-XX:TieredStopAtLevel=1', '-Xmx2200m', '-cp', str(out) + os.pathsep + cp]

    def patch(label, data, tool, *args, flags=False):
        before, after = out / (label + '.in.dex'), out / (label + '.out.dex')
        before.write_bytes(data)
        run(*java, tool, *[before if v == '@in' else after if v == '@out' else v for v in args])
        result = after.read_bytes()
        if flags:
            result = restore_flags(data, result)
            after.write_bytes(result)
        else:
            require(hidden(data) is None and hidden(result) is None, 'Unchanged service hidden-API state')
        check_dex(result)
        run(sdk() / 'dexdump', '-c', after)
        return result

    raw = {name: (base / (name + '.jar')).read_bytes() for name in expected}
    with zipfile.ZipFile(base / 'framework.jar') as archive:
        activity = patch('photos', archive.read('classes.dex'), 'AppHooks', 'photos', '@in', '@out', flags=True)
        properties = patch('cloud-properties', archive.read('classes3.dex'), 'AppHooks', 'properties', '@in', '@out', flags=True)
        window = patch('window-option', archive.read('classes4.dex'), 'AppHooks', 'window', '@in', '@out', flags=True)
    activity = patch('charging-label', activity, 'AppHooks', 'labels', '@in', '@out', flags=True)
    write_jar(raw['framework'], out / 'framework.jar', {'classes.dex': activity, 'classes3.dex': properties,
        'classes4.dex': window, 'classes7.dex': (out / 'display/boot/classes.dex').read_bytes(),
        'classes8.dex': (app / 'boot/classes.dex').read_bytes()})
    with zipfile.ZipFile(base / 'services.jar') as archive:
        face = patch('face-help', archive.read('classes.dex'), 'AppHooks', 'face', '@in', '@out')
        panel = patch('panel-helpers', archive.read('classes2.dex'), 'PanelHooks', 'helpers', '@in', out / 'display/system/classes.dex', '@out')
        native = patch('haptic-native', archive.read('classes3.dex'), 'HapticHooks', 'services', '@in', '@out')
    panel = patch('panel-gamut', panel, 'PanelHooks', 'gamut', '@in', '@out')
    panel = patch('touch-helpers', panel, 'TouchHooks', 'helpers', '@in', touch / 'dex/classes.dex', '@out')
    write_jar(raw['services'], out / 'services.jar', {'classes.dex': face, 'classes2.dex': panel, 'classes3.dex': native})
    with zipfile.ZipFile(base / 'oplus-services.jar') as archive:
        feature = patch('panel-refresh', archive.read('classes.dex'), 'PanelHooks', 'refresh', '@in', '@out')
        feedback = patch('haptic-oem', archive.read('classes2.dex'), 'HapticHooks', 'feedback', '@in', '@out')
        nodes = patch('touch-routing', archive.read('classes3.dex'), 'TouchHooks', 'route', '@in', '@out')
    feature = patch('game-routing', feature, 'TouchHooks', 'game', '@in', '@out')
    feature = patch('reverse-routing', feature, 'ReverseHooks', '@in', '@out')
    write_jar(raw['oplus-services'], out / 'oplus-services.jar', {'classes.dex': feature, 'classes2.dex': feedback, 'classes3.dex': nodes})
    (out / 'telephony-common.jar').write_bytes(raw['telephony-common'])
    audit(out, region, expected, pins, java)


def audit(out, region, expected, pins, java, *, runtime_only=False):
    report = subprocess.check_output([*java, 'IshtarHookAudit', *[str(out / (n + '.jar')) for n in expected]], text=True)
    require(report.splitlines()[-1].startswith('PASS|'), 'Complete helper graph')
    required = ('IshtarAppFixes;->beforeBind', 'IshtarAppFixes;->photoFeature', 'IshtarAppFixes;->cloudProperty',
                'IshtarPanel;->afterColorMode', 'IshtarPanel;->handleColorMode', 'IshtarPanel;->setColorMode',
                'IshtarHaptics;->attach', 'IshtarHaptics;->observeServer', 'IshtarHaptics;->intensity',
                'IshtarHaptics;->scale', 'IshtarHaptics;->feedback',
                'IshtarTouch;->write', 'IshtarTouch;->read', 'IshtarTouch;->support', 'IshtarTouch;->game',
                'IshtarReverse;->get', 'IshtarReverse;->set', 'IshtarReverse;->setConfig',
                'IshtarCharger;->attach', 'IshtarCharger;->getConfig', 'IshtarCharger;->online', 'IshtarCharger;->label',
                'IshtarTethering;->attach',
                'IshtarAutoUnlock;->attach', 'IshtarAutoUnlock;->downgradeCategory')
    if not runtime_only:
        required += ('IshtarAppFixes;->enrollHelp', 'IshtarAppFixes;->screenshotOption',
                     'IshtarPhoneApps$FacePreview;->attach')
    require(all(v in report for v in required), 'Existing ports, display and native haptic hooks present')
    (out / 'hooks.tsv').write_text(report)
    (out / 'verified.json').write_text(json.dumps({n: digest(out / (n + '.jar')) for n in expected}, sort_keys=True, indent=2) + '\n')
    (out / 'framework-inputs.json').write_text(json.dumps({'region': region, 'jars': expected}, sort_keys=True, indent=2) + '\n')
    require(source_pins() == pins, 'Sources changed during framework build')
    (out / 'source-sha256.json').write_text(json.dumps(pins, sort_keys=True, indent=2) + '\n')
    print(report.splitlines()[-1], flush=True)


if __name__ == '__main__':
    build(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
