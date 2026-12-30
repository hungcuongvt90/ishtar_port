"""Build ishtar ODM and the regional vendor with matching input and Zygote settings."""
import ctypes as c
import ctypes.util
import hashlib
import stat
from dataclasses import replace
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from images import Image, pack
from superimg import Original, copy_range
from color import BASE
from checks import Checks, require

SERVICE = '/bin/hw/vendor.xiaomi.hardware.vibratorfeature.service'
MANIFEST = '/etc/vintf/manifest/vendor.xiaomi.hardware.vibratorfeature.service.xml'
PROP = '/build.prop'



PORTS = '/etc/input-port-associations.xml'
PORTS_OFFSET = 752295760
PORTS_SOURCE = b'<!-- vendor config for GSI -->\n<miui-placeholder></miui-placeholder>'
PORTS_FIXED = b'<!-- vendor config for GSI -->\n<ports/>\n'.ljust(len(PORTS_SOURCE), b' ')


def fix_ports(tree, stream):
    node = tree[PORTS]
    if node.read() != PORTS_SOURCE or node.nid != 23509241:
        raise ValueError('Unexpected vendor input port XML or inode')
    stream.seek(PORTS_OFFSET)
    if stream.read(len(PORTS_SOURCE)) != PORTS_SOURCE:
        raise ValueError('Unexpected inline vendor input port extent')
    stream.seek(PORTS_OFFSET)
    stream.write(PORTS_FIXED)


def verify_ports(tree):
    data = tree[PORTS].read()
    if data != PORTS_FIXED or ET.fromstring(data).tag != 'ports':
        raise ValueError('Invalid vendor input port map')


def once(data, before, after):
    if data.count(before) != 1 or len(before) != len(after):
        raise ValueError(('Unexpected input', before))
    return data.replace(before, after)


def cluster(f, pos, original, updated):
    lib = c.CDLL(ctypes.util.find_library('lz4') or 'liblz4.so')
    f.seek(pos)
    src = f.read(4096).lstrip(b'\0')
    dec = c.create_string_buffer(len(original))
    n = lib.LZ4_decompress_safe_partial(src, dec, len(src), len(original), len(original))
    if n != len(original) or dec.raw != original or len(updated) != n:
        raise ValueError('Unexpected EROFS cluster at ' + str(pos))
    buf = c.create_string_buffer(4096)
    size = lib.LZ4_compress_HC(updated, buf, n, len(buf), 12)
    if not size:
        raise ValueError('Edited cluster does not fit')
    f.seek(pos)
    f.write(buf.raw[:size].rjust(4096, b'\0'))


ACDB = '/etc/acdbdata/'
ACDB_NAMES = ('kalama_mtp', 'kalama')
ACDB_FILES = {
    'Forte_acdb_cal.acdb': '9a52756240f8f2617a62cfee4b9a8112d8afdb6631de6084322a7cc03393a3dd',
    'Forte_workspaceFileXml.qwsp': '1d62a5c44ae5886dc1147ba44507c69d2600daa621ca58d0c6368663c57e02a8',
}
CONFIG_LABEL = b'u:object_r:vendor_configs_file:s0'


def check_calibration(tree):
    directory = tree[ACDB + 'Forte']
    if (directory.mode, directory.uid, directory.gid, directory.attrs.get('security.selinux')) != (
            stat.S_IFDIR | 0o755, 0, 0, CONFIG_LABEL):
        raise ValueError('Unexpected ishtar calibration directory')
    for name, expected in ACDB_FILES.items():
        node = tree[ACDB + 'Forte/' + name]
        if (node.mode != stat.S_IFREG | 0o644 or (node.uid, node.gid) != (0, 0)
                or node.attrs.get('security.selinux') != CONFIG_LABEL
                or hashlib.sha256(node.read()).hexdigest() != expected):
            raise ValueError('Unexpected Xiaomi calibration file ' + name)
    return directory


def check_audio_paths(tree):
    directory = check_calibration(tree)
    for name in ACDB_NAMES:
        link = tree[ACDB + name]
        if (link.mode != stat.S_IFLNK | 0o777 or (link.uid, link.gid) != (0, 0)
                or link.attrs != directory.attrs or link.read() != b'Forte'):
            raise ValueError('Invalid Xiaomi calibration link ' + name)


def prepare_odm(tree):
    # The Xiaomi vibrator waits for AGM before publishing IVibrator. PAL looks
    # up the platform name even though Xiaomi stores the calibration as Forte.
    # Both names must resolve on the read-only ODM before class hal starts.
    directory = check_calibration(tree)
    for name in ACDB_NAMES:
        if ACDB + name in tree:
            raise ValueError('Conflicting calibration path ' + name)
    code = tree[SERVICE].read()
    if hashlib.sha256(code).hexdigest() != '013e274acfc4c733951fb416e21438973b0f544cf0a987e5ebe20257caa80955':
        raise ValueError('Unexpected Xiaomi vibrator service')
    new = once(code, b'/vibratorfeature\0', b'/default'.ljust(17, b'\0'))
    xml = tree[MANIFEST].read()
    edited = once(xml, b'IVibrator/vibratorfeature</fqname>', b'IVibrator/default</fqname>        ')
    if ET.fromstring(edited).findtext('hal/fqname') != 'IVibrator/default':
        raise ValueError('Unexpected manifest')
    tree[SERVICE] = tree[SERVICE].changed(new)
    tree[MANIFEST] = tree[MANIFEST].changed(edited)
    for name in ACDB_NAMES:
        tree[ACDB + name] = replace(directory.changed(b'Forte'), mode=stat.S_IFLNK | 0o777)
    check_audio_paths(tree)


ZYGOTE = {'gl': b'zygote64', 'cn': b'zygote64_32'}


def vendor_properties(data, region):
    current = [v for v in data.splitlines() if v.startswith(b'ro.zygote=')]
    require(current == [b'ro.zygote=zygote64_32'], 'Unexpected donor Zygote')
    if ZYGOTE[region] == b'zygote64_32':
        return data
    return once(data, b'\nro.zygote=zygote64_32\n', b'\nro.zygote=zygote64\n# \n')


def patch(original, name, dest, region):
    require(region in ZYGOTE and Path(original.path).resolve() == Path(BASE[region]).resolve(),
            'Mismatched hardware donor')
    tree = original.image(name)
    if name == 'odm':
        prepare_odm(tree)
        pack(tree, dest)
        check_audio_paths(Image(dest))
        print('Verified', dest, 'Forte calibration and IVibrator/default')
        return
    if name != 'vendor':
        raise ValueError(name)
    offset, size = original.parts[name]
    with open(original.path, 'rb') as src, open(dest, 'w+b') as f:
        src.seek(original.base + offset)
        copy_range(src, f, size)
        data = tree[PROP].read()
        checks = Checks()
        new = checks.run('Zygote', vendor_properties, data, region)
        if region == 'gl':
            checks.run('Global vendor cluster', lambda: cluster(f, 4096, data[:9620], new[:9620]),
                       needs=('Zygote',))
        checks.run('input port extent', fix_ports, tree, f)
        checks.finish()
    result = Image(dest)
    verify_ports(result)
    if result[PORTS].metadata() != tree[PORTS].metadata():
        raise ValueError(PORTS)
    if result[PROP].read() != new or result[PROP].metadata() != tree[PROP].metadata():
        raise ValueError(PROP)
    print('Verified', dest, PROP)


if __name__ == '__main__':
    stage = Path(sys.argv[1])
    patch(Original(BASE['cn']), 'odm', stage/'odm.img', 'cn')
    for region in BASE:
        patch(Original(BASE[region]), 'vendor', stage/(region+'-vendor.img'), region)
