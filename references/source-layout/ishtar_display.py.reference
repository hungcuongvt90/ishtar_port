"""Pinned CPH2841 and PMA120 product declarations for the physical ishtar display and vibrator."""
from hashlib import sha256
from xml.etree import ElementTree

from checks import Checks, require

PRODUCT = '/my_product/build.prop'
PERMISSIONS = '/my_product/etc/permissions/'
RING = PERMISSIONS + 'oplus.feature.android.xml'
AUDIO = PERMISSIONS + 'oplus.product.feature_multimedia_unique.xml'
HAPTIC_CHANNEL = b'oplus.software.audio.haptic_channel_support'
DISPLAY = PERMISSIONS + 'oplus.product.display_features.xml'
LINEAR = b'oplus.software.vibrator_lmvibrator'
SWITCH = b'oplus.software.display.resolution_switch_support'
NATIVE_ZOOM = b'500,560,640,680,720'
FDH = b'ro.density.screenzoom.fdh='
QDH = b'ro.density.screenzoom.qdh='

# Keep CRLF where present. Whole-file pins also protect all unrelated haptic
# capabilities and every other property, including user-visible region defaults.
PINS = {
    AUDIO: ('b68f088414304987ed543e27445d1a06b47d0dce11113a36e049ca5d74ff0720',
            '79bda2d7ce51a11a1289111f73ed1878455cc46ec5abedc1aef83e09b22ad2a3'),
    RING: ('6cf1a421b7f6623fe2fe95e82d5264ac832de9f894b54bec7724b58e8df9c9f1',
           '0601aba0c6cf4d42c83acc5b8b6e9b7d36298401a70e2d2afacbe2a07624a3ed'),
    DISPLAY: ('51ef7e79a863863fa60d869184b82eeacb4ebf2207932ee2568974a9378d3fa1',
              '94ded3d88b04d116f4b027485a6a42bd78d93fb42d6fd517e2ed10f47d69f7a0'),
    PRODUCT: ('2d4143137d9af724b78bc3fd37886a54ed847fac75277af0491ffba4e812d77d',
              'bd7e7a0b07c0187fbe1d69913865b544c1c5796d30478b1ae1b025cbbcf45163'),
}


CN_PINS = {
    AUDIO: ('72cc2685c3faa752c79b4c6d6dd8541ed8488fb1ee1884cbd82a082ea7f4b3c6',
            'c88dc5a3954b9de531edf5deec2f385077d863d154fbf3e991855ffd705d83ba'),
    RING: PINS[RING],
    DISPLAY: PINS[DISPLAY],
    PRODUCT: ('d276842da63598bc1306d0af4c81f77689b90e044db7f39c0183e0e90140ec57',
              '42283f7c50c57538f2e62f88bae723dd5dc36a329a816f35a6085037725943a4'),
}
REGION_PINS = {'gl': PINS, 'cn': CN_PINS}


def remove_feature(data, feature):
    # Telecom chooses SystemVibrator with USAGE_NOTIFICATION_RINGTONE when
    # the proprietary LM effect provider is absent. Do not alter touch effects.
    # Synchronized ringtones cause Telecom to skip the vibrator entirely
    # when the audio channel is advertised. Ishtar cannot play that channel.
    ending = b'"/>' if feature == HAPTIC_CHANNEL else b'" />'
    tag = b'<oplus-feature name="' + feature + ending
    root = ElementTree.fromstring(data)
    matches = root.findall(".//oplus-feature[@name='" + feature.decode() + "']")
    lines = data.splitlines(keepends=True)
    require(len(matches) == 1 and sum(item.strip() == tag for item in lines) == 1,
            'Expected one enabled ' + feature.decode())
    changed = b''.join(item for item in lines if item.strip() != tag)
    ElementTree.fromstring(changed)
    return changed


def native_zoom(data):
    # Both persisted selector 2 and native selector 3 must resolve to the same
    # five real panel zoom choices. Never write secure settings at startup.
    lines = data.splitlines()
    old = FDH + b'380,420,480,510,540'
    for key, value in ((FDH, old), (QDH, QDH + NATIVE_ZOOM),
                       (b'ro.sf.lcd_density=', b'ro.sf.lcd_density=640'),
                       (b'ro.oplus.density.qhd_default=', b'ro.oplus.density.qhd_default=640'),
                       (b'ro.oplus.density.fhd_default=', b'ro.oplus.density.fhd_default=640')):
        require([line for line in lines if line.startswith(key)] == [value], key.decode())
    return data.replace(old + b'\n', FDH + NATIVE_ZOOM + b'\n')


def declarations(tree, region, verify=False, batch=None):
    pins = REGION_PINS[region]
    checks = batch if batch is not None else Checks()
    pending = {}

    def one(key, operation, *args):
        before, after = pins[key]
        data = tree[key].read()
        if not verify:
            require(sha256(data).hexdigest() == before, 'Unexpected donor ' + key)
            data = operation(data, *args)
        require(sha256(data).hexdigest() == after, 'Unexpected output ' + key)
        if not verify:
            pending[key] = tree[key].changed(data)

    checks.run('ringtone vibrator capability', one, RING, remove_feature, LINEAR)
    checks.run('ringtone audio haptics', one, AUDIO, remove_feature, HAPTIC_CHANNEL)
    checks.run('native resolution capability', one, DISPLAY, remove_feature, SWITCH)
    checks.run('native screen zoom', one, PRODUCT, native_zoom)
    if batch is None:
        checks.finish()
    if len(pending) == len(pins):
        tree.update(pending)
