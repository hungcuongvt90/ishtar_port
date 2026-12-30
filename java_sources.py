"""Compile every port component from the canonical IshtarPort.java bundle."""
from functools import lru_cache
from pathlib import Path
import base64
import hashlib
import os
import subprocess
import sys

SRC = Path(__file__).resolve().parent
BUNDLE = SRC / 'IshtarPort.java'
REFERENCES = SRC / 'references/standalone-java'
UNITS = frozenset((
    'IshtarHookAudit.java', 'FodChecks.java', 'IshtarAppFixes.java', 'IshtarHaptics.java', 'HapticHooks.java', 'IshtarTethering.java',
    'IshtarTouch.java', 'TouchHooks.java', 'IshtarReverse.java', 'ReverseHooks.java', 'IshtarAutoUnlock.java', 'IshtarCharger.java',
    'IshtarCharge.java', 'IshtarFodEngine.java', 'IshtarHooks.java',
    'IshtarMotion.java', 'IshtarPanel.java', 'IshtarParkedApps.java',
    'IshtarPhoneApps.java', 'IshtarDex.java', 'IshtarScreen.java',
    'IshtarSensors.java', 'IshtarShake.java', 'CompatibilityHooks.java',
    'AppHooks.java', 'SensorHooks.java', 'PanelHooks.java', 'SensorCallAudit.java',
))


@lru_cache(maxsize=2)
def _read_bundle(pin):
    result = subprocess.run(['java', '--source', '21', BUNDLE, '--dump'],
                            check=True, stdout=subprocess.PIPE)
    if hashlib.sha256(BUNDLE.read_bytes()).hexdigest() != pin:
        raise ValueError('Java bundle changed during export')
    sources = {}
    for line in result.stdout.splitlines():
        name, encoded = line.split(b'\t', 1)
        name = name.decode('ascii')
        if name not in UNITS or name in sources:
            raise ValueError('Unexpected or duplicate Java unit: ' + name)
        sources[name] = base64.b64decode(encoded, validate=True)
        sources[name].decode('utf-8')
    if sources.keys() != UNITS:
        raise ValueError('Incomplete Java source bundle')
    return sources


def source_bytes(name):
    return _read_bundle(hashlib.sha256(BUNDLE.read_bytes()).hexdigest())[name]


def source_text(name):
    return source_bytes(name).decode('utf-8')


def source_path(name, work):
    """Write generated inputs under WORK, never over retained source files."""
    data = source_bytes(name)
    folder = Path(work) / 'java-sources'
    if folder.is_symlink():
        raise ValueError('Generated Java directory must not be a symlink')
    folder.mkdir(parents=True, exist_ok=True)
    if folder.resolve() == SRC:
        raise ValueError('Refusing to overwrite retained Java sources')
    path = folder / name
    if path.is_symlink():
        raise ValueError('Generated Java input must not be a symlink')
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)
    return path


def provenance():
    return {name: hashlib.sha256((SRC / name).read_bytes()).hexdigest()
            for name in ('IshtarPort.java', 'java_sources.py')}


def export(destination):
    destination = Path(destination)
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    sources = {name: source_bytes(name) for name in sorted(UNITS)}
    destination.mkdir(parents=True)
    for name, data in sources.items():
        (destination / name).write_bytes(data)


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != '--export':
        raise SystemExit('Usage: java_sources.py --export NEW_DIRECTORY')
    export(sys.argv[2])
