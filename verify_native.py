"""Bind native hardware and ColorOS controller checks to the exact native-port build."""
import json
from checks import require
from update import digest
from framework_ports import source_pins
from verify_cloud import probe_paths as previous_paths


def probe_paths(work):
    return previous_paths(work) | {
        'probe/android_app_TetheringCheck.log',
        'probe/android_app_HapticsCheck.log',
        'probe/android_os_ChargerBridgeCheck.log',
        'probe/com_android_server_NativeHardwareCheck.log',
        'probe/com_android_server_display_color_PanelRoutingCheck.log',
    }


def check_probe(work):
    receipt = json.loads((work / 'probe-verified.json').read_text())
    require(receipt.keys() == probe_paths(work) and all(digest(work / p) == h for p, h in receipt.items()),
            'Build differs from the complete successful phone probe')
    require(json.loads((work / 'build/source-sha256.json').read_text()) == source_pins(),
            'Source differs from the tested source')
    for name in ('android_app_TetheringCheck', 'android_os_ChargerBridgeCheck', 'android_app_HapticsCheck', 'com_android_server_NativeHardwareCheck',
                 'com_android_server_display_color_PanelRoutingCheck'):
        require('PASS ' in (work / 'probe' / (name + '.log')).read_text(), 'Native hardware/controller probe ' + name)
