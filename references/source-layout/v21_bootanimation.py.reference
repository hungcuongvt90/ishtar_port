"""Remove only the verified OPPO prefix, preserving retained ZIP records verbatim."""
import hashlib
import io
import struct
import zipfile

from checks import require

SOURCE_SHA = '2c8dcd0bb027024750318a29c8864d966185e25cfcac11e2e89f6f45522521df'
PATH = '/my_product/media/bootanimation/bootanimation.zip'
FIRST_CLEAN = 32
PREFIX = [f'part0/FINDX_{i:03d}.png' for i in range(218)]
LOOP = [f'part1/FINDX_{i:03d}.png' for i in range(87)]
ENTRIES = ['desc.txt', 'part0/', *PREFIX, 'part1/', *LOOP]
METADATA = ('filename', 'date_time', 'compress_type', 'comment', 'extra',
            'create_system', 'create_version', 'extract_version', 'flag_bits',
            'internal_attr', 'external_attr', 'CRC', 'file_size', 'compress_size')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def trim(data):
    require(sha(data) == SOURCE_SHA, 'Expected audited Global V20 boot animation')
    with zipfile.ZipFile(io.BytesIO(data)) as original:
        infos = original.infolist()
        require(original.namelist() == ENTRIES, 'Exact original frame order')
        require(all(i.compress_type == zipfile.ZIP_STORED for i in infos),
                'Boot animation must retain stored frames')
        require(original.testzip() is None, 'Original boot animation CRCs')
        drop = set(PREFIX[:FIRST_CLEAN])
        result = bytearray()
        offsets = {}
        for index, info in enumerate(infos):
            end = infos[index + 1].header_offset if index + 1 < len(infos) else original.start_dir
            require(data[info.header_offset:info.header_offset + 4] == b'PK\x03\x04',
                    'Original local ZIP record')
            if info.filename in drop:
                continue
            offsets[info.filename] = len(result)
            result.extend(data[info.header_offset:end])
        central_start = len(result)
        cursor = original.start_dir
        for info in infos:
            require(data[cursor:cursor + 4] == b'PK\x01\x02', 'Original central ZIP record')
            nl, xl, cl = struct.unpack_from('<HHH', data, cursor + 28)
            end = cursor + 46 + nl + xl + cl
            require(data[cursor + 46:cursor + 46 + nl] == info.filename.encode(),
                    'ZIP central name and ordering')
            if info.filename not in drop:
                record = bytearray(data[cursor:end])
                struct.pack_into('<I', record, 42, offsets[info.filename])
                result.extend(record)
            cursor = end
        central_size = len(result) - central_start
        require(data[cursor:cursor + 4] == b'PK\x05\x06', 'Standard single-disk ZIP trailer')
        trailer = bytearray(data[cursor:])
        disk, cd_disk, count, total, size, start, comment_size = struct.unpack_from('<HHHHIIH', trailer, 4)
        require(disk == cd_disk == 0 and count == total == len(infos)
                and start == original.start_dir and size == cursor - start
                and len(trailer) == 22 + comment_size, 'Complete original ZIP directory')
        kept = len(infos) - len(drop)
        struct.pack_into('<HHII', trailer, 8, kept, kept, central_size, central_start)
        result.extend(trailer)
    result = bytes(result)
    verify(data, result)
    return result


def verify(source, result):
    drop = set(PREFIX[:FIRST_CLEAN])
    with zipfile.ZipFile(io.BytesIO(source)) as before, zipfile.ZipFile(io.BytesIO(result)) as after:
        require(after.testzip() is None, 'Retained boot animation CRCs')
        require(after.namelist() == [n for n in before.namelist() if n not in drop],
                'Only the 32 OPPO prefix frames removed')
        require(after.comment == before.comment, 'Retained ZIP comment')
        for info in after.infolist():
            old = before.getinfo(info.filename)
            require(all(getattr(old, k) == getattr(info, k) for k in METADATA),
                    'Retained ZIP metadata ' + info.filename)
            require(after.read(info) == before.read(info.filename),
                    'Retained animation bytes ' + info.filename)
        require([n for n in after.namelist() if n.startswith('part0/') and n.endswith('.png')]
                == PREFIX[FIRST_CLEAN:], 'Find X starts at the audited clean frame')
        require([n for n in after.namelist() if n.startswith('part1/') and n.endswith('.png')]
                == LOOP, 'Complete original looping animation')
