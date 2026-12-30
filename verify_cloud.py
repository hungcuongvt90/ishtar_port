"""Bind the V20 runtime results to the exact source, JARs and bundled assets."""
import json
from pathlib import Path
from checks import require
from update import digest
from recovery_ports import PROBE_PATHS as PREVIOUS
from framework_ports import source_pins
import photos as photos

PROBE_PATHS=set(PREVIOUS)
PROBE_PATHS.update('photos/'+name for name in photos.APKS)
PROBE_PATHS.update({'photos/verified.json','photos/PixelMask-MIT.txt','permission-overlay/verified.json',
 'permission-overlay/IshtarPermissionControllerOverlay.apk','permission-overlay/GooglePermissionController.apk',
 'permission-overlay/overlayable.txt','probe/permission-idmap.txt','probe/permission-day.png','probe/permission-night.png'})

def probe_paths(work):
    receipt=json.loads((work/'photos/verified.json').read_text())
    return PROBE_PATHS|{'photos/lib/arm64/'+n for n in receipt['native']}

def check_probe(work):
    receipt=json.loads((work/'probe-verified.json').read_text())
    require(set(receipt)==probe_paths(work) and all(digest(work/p)==pin for p,pin in receipt.items()),
            'Build differs from successful V20 Android probe')
    require(json.loads((work/'build/source-sha256.json').read_text())==source_pins(),
            'Source differs from tested V20 source')
