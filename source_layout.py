"""Verify preserved source history independently of production file names."""
import json
from pathlib import Path

from checks import require
from update import digest

SRC = Path(__file__).resolve().parent
MANIFEST = SRC / 'references/source-layout/preserved.json'


def layout():
    return json.loads(MANIFEST.read_text())


def verify_preserved(previous, current):
    saved = layout()
    before = saved['sources']
    require(before.keys() - previous.keys() == set(saved['baseline_additions'])
            and previous.keys() <= before.keys()
            and {name for name, pin in previous.items() if before.get(name) != pin}
            == set(saved['baseline_changes']),
            'Only the reviewed port changes preceded the source layout cleanup')
    for name, row in saved['files'].items():
        require(current.get(row['reference']) == row['sha256'],
                'Byte-preserved original source ' + name)
        require(row['active'] in current, 'Active source retained ' + row['active'])
        if row['active'] != name:
            require(not (SRC / name).exists(), 'No duplicate production source ' + name)
    for name, pin in before.items():
        if name in saved['files']:
            require(saved['files'][name]['sha256'] == pin, 'Original source receipt ' + name)
        else:
            require(current.get(name) == pin, 'Unchanged original asset/reference ' + name)
    require(current.keys() == set(saved['active_paths']), 'Explicit complete source inventory')


def reference_name(name):
    """Find a former standalone unit after its host class received a stable name."""
    names = layout()['java_units']
    old = next((old for old, new in names.items() if new + '.java' == name), None)
    return (old + '.java') if old else name


def normalize_java(text):
    import re
    names = layout()['java_units']
    pattern = re.compile(r'\b(' + '|'.join(map(re.escape, names)) + r')\b')
    return pattern.sub(lambda match: names[match[0]], text)
