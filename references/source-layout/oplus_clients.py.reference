"""Pinned Global and CN .300 optional OPPO Binder lookups, only on ishtar."""
import hashlib
from struct import pack, pack_into, unpack_from
from checks import Checks, require

INPUT = '/lib64/lib_inputflingerEx.so'
AUDIO = '/lib64/libaudioclientextimpl.so'
VIDEO = '/system/lib64/liboplusvideoboostservice.so'
PERF = '/system/lib64/oplus_performance_shared.so'
# Original SHA-256, ARM64 BL, lookup PLT, fromBinder PLT.
SITES = {
    INPUT: ('838b218d834cdd4052f6a72a04013d6250a006b73fc4fd6b42fe88dd205cb5b6', 0x4b24, 0x5920, 0x5938),
    AUDIO: ('1e472a5d6a036670af2ec02720b8faca5699931b1475837b856d3d439f780351', 0x1cc14, 0x2d058, 0x2d070),
    VIDEO: ('53d5546ccba7564a90032fe1e7b0ebd37d7346a63e9f38436424f5b2070d3634', 0x20418, 0x32c60, 0x32c78),
    PERF: ('7651c2b8eac89fe8fa55302304a7b79f5a706b4322eccb55042a15379207e28a', 0x10790, 0x1fda8, 0x1fdc0),
}
CN_SITES = {
    INPUT: ('0132f8ce41e4f1479a00bb75866d9402973c96ce2c54ad7e2a8c0e50e91424e4', 0x3b24, 0x4920, 0x4938),
    AUDIO: ('0d317f46bb8ce4dcfe61d935b94f26bcc7a133c377ddb3c7fe86cf0fd5fa157f', 0x19c14, 0x2a058, 0x2a070),
    VIDEO: ('5e42d7ec179ebb6f3575ddc5e6eaf8a1e97176e7acf0f015a99e60f4c71756a7', 0x1d418, 0x2fc60, 0x2fc78),
    PERF: ('f8076d080613544cf3f49dba3eb04f2fb1634206b8d7610358239661571f8625', 0xe790, 0x1dda8, 0x1ddc0),
}
REGION_SITES = {'gl': SITES, 'cn': CN_SITES}
# POWER compare, report instruction and PLT, existing checkService caller and PLT.
POWER = {'gl': (0x550c, 0x5534, 0x5860, 0x47c4, 0x58d8),
         'cn': (0x450c, 0x4534, 0x4860, 0x37c4, 0x48d8)}
GET = b'AServiceManager_getService\0'
CHECK = b'AServiceManager_checkService\0'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def call(pc, target):
    require((target - pc) % 4 == 0 and 0 < target-pc < 1 << 27, 'Invalid BL displacement')
    return pack('<I', 0x94000000 | ((target-pc) >> 2))


def check_site(data, name, patched, region):
    _, pc, target, convert = REGION_SITES[region][name]
    require(data.startswith(b'\x7fELF\x02\x01') and data[18:20] == b'\xb7\0', 'Expected ELF64 ARM64')
    if name == INPUT:
        compare, report, reporter, previous, lookup = POWER[region]
        require(data[compare:compare+4] == bytes.fromhex('7fd20171') and
                data[report:report+4] == call(report, reporter) and
                data[previous:previous+4] == call(previous, lookup) and
                data.count(CHECK) == 1 and b'IOplusProject10fromBinder' in data, 'Unexpected key reporter')
        if patched:
            target = lookup
    else:
        symbol = CHECK if patched else GET
        require(data.count(symbol) == 1 and (GET if patched else CHECK) not in data and
                symbol + b'_ZN4aidl6vendor5oplus8hardware11performance12IPerformance10fromBinder'
                in data, 'Unexpected performance import')
    block = (bytes.fromhex('2015889a') + call(pc, target) +
             bytes.fromhex('e00700f9e8830091e0230091') + call(pc+16, convert))
    require(data[pc-4:pc+20] == block and data.count(block) == 1, 'Unexpected Binder call site')


def rename_performance_import(data):
    # Each of these three exact DSOs has one getService import, one relocation,
    # and one caller in OplusPerformanceController::initHal. The two bytes of
    # growth fit inside the original alignment gap. Keep all section addresses,
    # symbol indices, code, versions and relocation entries unchanged.
    out = bytearray(data)
    shoff, = unpack_from('<Q', data, 40)
    width, count = unpack_from('<HH', data, 58)
    require(width == 64, 'ELF section header width')
    sections = [unpack_from('<IIQQQQIIQQ', data, shoff+i*width) for i in range(count)]
    strings = sections[9]
    start, size = strings[4:6]
    end = start+size
    require(strings[1] == 3 and strings[3] == start and sections[10][4] >= end+2
            and data[end:end+2] == bytes(2), 'No dynstr alignment room')
    pivot = data.index(GET)-start
    require(0 < pivot < size-len(GET) and data[start+pivot-1] == 0, 'Unexpected name offset')
    out[start:end+2] = data[start:end].replace(GET, CHECK)
    pack_into('<Q', out, shoff+9*width+32, size+2)
    seen = []
    growth = []

    def update(pos, fmt='<I'):
        offset, = unpack_from(fmt, data, pos)
        require(0 <= offset < size, 'Bad ELF string offset')
        if offset == pivot:
            seen.append(pos)
        elif offset > pivot:
            require(offset >= pivot+len(GET), 'Shared suffix in imported name')
            pack_into(fmt, out, pos, offset+2)

    linked = [s for s in sections if s[6] == 9]
    require(sorted(s[1] for s in linked) == [6, 11, 0x6ffffffe], 'Unexpected dynstr users')
    for section in linked:
        kind, base, length = section[1], section[4], section[5]
        if kind == 11:  # SHT_DYNSYM
            for pos in range(base, base+length, 24):
                update(pos)
            require(len(seen) == 1 and data[seen[0]+4:seen[0]+8] == b'\x12\0\0\0',
                    'Expected one undefined function')
        if kind == 6:  # SHT_DYNAMIC
            for pos in range(base, base+length, 16):
                tag, val = unpack_from('<QQ', data, pos)
                if tag in (1, 14, 15, 29):  # NEEDED, SONAME, RPATH, RUNPATH
                    update(pos+8, '<Q')
                if tag == 10:
                    require(val == size, 'Invalid DT_STRSZ')
                    pack_into('<Q', out, pos+8, size+2)
                    growth.append(pos)
        if kind == 0x6ffffffe:  # SHT_GNU_verneed
            pos = base
            for i in range(section[7]):
                _, num, _, aux, step = unpack_from('<HHIII', data, pos)
                update(pos+4)
                sub = pos+aux
                for j in range(num):
                    require(sub+16 <= base+length, 'Bad version record')
                    update(sub+8)
                    sub += unpack_from('<I', data, sub+12)[0]
                pos += step
    require(len(seen) == len(growth) == 1 and len(out) == len(data), 'Invalid import rewrite')
    return bytes(out)


def fix_client(data, name, region):
    expected, pc, _, _ = REGION_SITES[region][name]
    require(sha(data) == expected, 'Unexpected .300 donor ' + name)
    check_site(data, name, False, region)
    if name == INPUT:
        # Redirect the Theia IOplusProject lookup to the existing checkService
        # PLT. Preserve the POWER comparison, handling of null, and key delivery.
        result = data[:pc]+call(pc, POWER[region][-1])+data[pc+4:]
    else:
        result = rename_performance_import(data)
    check_site(result, name, True, region)
    return result


def clients(tree, names, checks, region, verify=False):
    outputs = REGION_OUTPUTS[region]
    def one(name):
        node = tree[name]
        if verify:
            check_site(node.read(), name, True, region)
            require(sha(node.read()) == outputs[name], 'Wrong installed library')
        else:
            result = fix_client(node.read(), name, region)
            require(sha(result) == outputs[name], 'Unexpected output')
            tree[name] = node.changed(result)
    for name in names:
        checks.run(name, one, name)

OUTPUTS = {
    INPUT: 'b7edfb8e3c23a61148ae2638f15d4b28ed89834d93b2c2088c6d0c6d79af3c42',
    AUDIO: 'f96115c7137bd8f3ed2a51d1808519615cd8df37194c43eb3b9d8a54afb0acfd',
    VIDEO: '2a0756f78d10b00ecce9fc7996f8875f503a0677e063befa32cf2bfac21f67cb',
    PERF: 'd829218eee96049609fd924d8b8d11e1e757b2cf82b436c42f9568d5d9ed61e1',
}
CN_OUTPUTS = {
    INPUT: '8a13ffd9314e0905763ff4b0983c37606213dd9e1d5693ab45cfd4cd1a626be0',
    AUDIO: '8c60c7bdeafca0983ea8d0b31774e696516413daef5ed3d40e3770f5228c2062',
    VIDEO: 'af7ceaa9dacc3f05029e45d74f7eec31929a18f3b926ebc92f684389440aa0a8',
    PERF: 'a8f954645787b0cba842ed372a3c91dc8df125ecd7e0fb3dbfb98403694ff3dc',
}
REGION_OUTPUTS = {'gl': OUTPUTS, 'cn': CN_OUTPUTS}
