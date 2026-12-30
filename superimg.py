"""Read the two ishtar LP layouts, validate all copies, and place updated logical partitions."""
import hashlib
import struct
import zipfile
from pathlib import Path
from images import Image

MIB = 1 << 20
SUPER = 9 << 30
SLOT = 65536
COPIES = 6

def checked(data, pos):
    buf = bytearray(data)
    buf[pos:pos + 32] = bytes(32)
    return hashlib.sha256(buf).digest()


def validate(head):
    g = head[4096:4096+52]
    if (g[:4] != b'gDla' or g != head[8192:8192+52] or checked(g, 8) != g[8:40]
            or struct.unpack_from('<III', g, 40) != (SLOT, 3, 4096)):
        raise ValueError('LP geometry')
    offsets = [12288 + i*SLOT for i in range(COPIES)]
    t = head[offsets[0]:offsets[0]+SLOT]
    if any(head[o:o+SLOT] != t for o in offsets):
        raise ValueError('LP copies disagree')
    h, = struct.unpack_from('<I', t, 8)
    size, = struct.unpack_from('<I', t, 44)
    if (t[:4] != b'0PLA' or h != 256 or checked(t[:h], 12) != t[12:44]
            or hashlib.sha256(t[h:h+size]).digest() != t[48:80]):
        raise ValueError('LP checksum')
    po,pn,pl,eo,en,el,go,gn,gl,bo,bn,bl = struct.unpack_from('<12I', t, 80)
    if (pl, el, gl, bn, bl) != (52,24,48,1,64) or bo+bl != size:
        raise ValueError('Unsupported LP layout')
    first,align,shift,capacity = struct.unpack_from('<QIIQ', t, h+bo)
    if (first*512,align,shift,capacity) != (MIB,MIB,0,SUPER):
        raise ValueError('Unsupported device')
    parts = {}
    totals = [0]*gn
    end = MIB
    for i in range(pn):
        raw,attr,idx,num,group = struct.unpack_from('<36s4I', t, h+po+i*pl)
        name = raw.rstrip(b'\0').decode()
        if not num:
            continue
        if not name.endswith('_a') or num != 1 or idx >= en or name[:-2] in parts:
            raise ValueError(name)
        count,kind,start,dev = struct.unpack_from('<QIQI', t, h+eo+idx*el)
        if kind or dev or not count or start*512 < end or start*512 % align:
            raise ValueError(('extent', name))
        end = (start+count)*512
        totals[group] += count*512
        if end > SUPER or totals[group] > struct.unpack_from('<Q', t, h+go+group*gl+40)[0]:
            raise ValueError('super or partition group overflow')
        parts[name[:-2]] = (start*512, count*512)
    return parts


def zip_offset(z, item):
    i = z.getinfo(item)
    if i.compress_type != 0:
        raise ValueError(item)
    z.fp.seek(i.header_offset+26)
    return i.header_offset+30+sum(struct.unpack('<HH', z.fp.read(4)))


class Original:
    def __init__(self, path):
        self.path = path
        with zipfile.ZipFile(path) as z:
            self.base = zip_offset(z, 'images/super.img')
            if z.getinfo('images/super.img').file_size != SUPER:
                raise ValueError('super size')
            z.fp.seek(self.base)
            self.head = z.fp.read(MIB)
            self.parts = validate(self.head)

    def image(self, name):
        return Image(self.path, self.base + self.parts[name][0])


def align(size):
    return (size+MIB-1) & -MIB


def layout(original, sizes):
    """Keep the ishtar geometry, groups and block device, rebuild all slot copies."""
    validate(original)
    header = bytearray(original[12288:12288+256])
    go,gn,gl,bo,bn,bl = struct.unpack_from('<6I', header, 104)
    tail = original[12288+256+go:12288+256+bo+bl]
    part = bytearray()
    ext = bytearray()
    offset = MIB
    for i,(key,size) in enumerate(sizes.items()):
        if not size or size % 4096 or not key.isidentifier() or len(key) > 33:
            raise ValueError((key, size))
        for active, suffix in [(True, '_a'), (False, '_b')]:
            part.extend(struct.pack('<36s4I', (key+suffix).encode(), 1, i+int(not active), int(active), 1 if active else 2))
        ext.extend(struct.pack('<QIQI', size//512, 0, offset//512, 0))
        offset += align(size)
    tables = part+ext+tail
    struct.pack_into('<12I', header, 80, 0,len(sizes)*2,52,len(part),len(sizes),24,
                     len(part)+len(ext),gn,gl,len(part)+len(ext)+bo-go,bn,bl)
    struct.pack_into('<I', header, 44, len(tables))
    header[48:80] = hashlib.sha256(tables).digest()
    header[12:44] = checked(header, 12)
    meta = (header+tables).ljust(SLOT, b'\0')
    out = (original[:12288]+meta*COPIES).ljust(MIB, b'\0')
    validate(out)
    return out


def copy_range(src, out, length, digest=None):
    while length:
        chunk = src.read(min(length, 4*MIB))
        if not chunk:
            raise EOFError('Short image')
        out.write(chunk)
        if digest is not None:
            digest.update(chunk)
        length -= len(chunk)


def assemble(template, parts, target):
    # parts maps name to (file, start, length). Never edit any input archive.
    head = layout(template.head, {k:v[2] for k,v in parts.items()})
    positions = validate(head)
    with open(target, 'wb') as out:
        out.write(head)
        for name,(file, start, size) in parts.items():
            out.seek(positions[name][0])
            with open(file, 'rb') as src:
                src.seek(start)
                copy_range(src, out, size)
        out.truncate(SUPER)
    return positions
