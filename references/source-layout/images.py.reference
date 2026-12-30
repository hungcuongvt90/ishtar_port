"""Read Android EROFS metadata and write a tree without mounting it on the host."""
import ctypes as c
import io
import os
import stat
import struct
import subprocess
import tarfile
import uuid
from dataclasses import dataclass, replace
from pathlib import Path

LIB = c.CDLL(os.fspath(Path(__file__).with_name('reader.so')))
VISIT = c.CFUNCTYPE(c.c_int, c.c_char_p, c.c_uint64, c.c_uint64, c.c_uint, c.c_uint,
                    c.c_uint, c.c_void_p, c.c_uint)
LIB.open_image.argtypes = [c.c_char_p, c.c_uint64, VISIT]
LIB.open_image.restype = c.c_void_p
LIB.read_node.argtypes = [c.c_void_p, c.c_uint64, c.c_void_p, c.c_uint64]
LIB.close_image.argtypes = [c.c_void_p]
LIB.close_image.restype = None


@dataclass(frozen=True)
class Node:
    image: object
    nid: int
    size: int
    mode: int
    uid: int
    gid: int
    attrs: dict
    override: bytes | None = None

    def read(self):
        if self.override is not None:
            return self.override
        if not self.size:
            return b''
        data = c.create_string_buffer(self.size)
        if LIB.read_node(self.image.handle, self.nid, data, self.size):
            raise ValueError((self.image.file, self.nid))
        return data.raw

    def changed(self, data):
        return replace(self, override=data, size=len(data))

    def metadata(self):
        return self.mode, self.uid, self.gid, self.attrs


class Image(dict):
    def __init__(self, path, offset=0):
        super().__init__()
        self.file = path
        self.handle = None
        errors = []

        @VISIT
        def add(raw, nid, size, mode, uid, gid, buf, length):
            try:
                name = raw.decode() or '/'
                if name in self or '..' in name.split('/') or not name.startswith('/'):
                    raise ValueError(name)
                attrs = {}
                data = c.string_at(buf, length)
                while data:
                    key, data = data.split(b'\0', 1)
                    n, = struct.unpack_from('=I', data)
                    attrs[key.decode()] = data[4:4+n]
                    data = data[4+n:]
                self[name] = Node(self, nid, size, mode, uid, gid, attrs)
                return 0
            except Exception as exc:
                errors.append(exc)
                return -1

        self.handle = LIB.open_image(os.fsencode(path), offset, add)
        if not self.handle:
            raise ValueError((path, offset, errors))

    def __del__(self):
        if self.handle:
            LIB.close_image(self.handle)


def write_tar(tree, pipe, timestamp=1230768000):
    with tarfile.open(fileobj=pipe, mode='w|', bufsize=65536) as tar:
        seen = {}
        for path, node in sorted(tree.items()):
            info = tarfile.TarInfo('.' + path if path != '/' else '.')
            info.mode = stat.S_IMODE(node.mode)
            info.uid, info.gid = node.uid, node.gid
            info.mtime = timestamp
            stream = None
            if stat.S_ISDIR(node.mode):
                info.type = tarfile.DIRTYPE
            elif stat.S_ISLNK(node.mode):
                info.type = tarfile.SYMTYPE
                info.linkname = node.read().decode()
            elif stat.S_ISREG(node.mode):
                key = id(node.image), node.nid
                if key in seen and node.override is None:
                    info.type, info.linkname = tarfile.LNKTYPE, seen[key]
                else:
                    if node.override is None:
                        seen[key] = info.name
                    info.size = node.size
                    stream = io.BytesIO(node.read())
            else:
                raise ValueError((path, node.mode))
            if info.type != tarfile.LNKTYPE:
                info.pax_headers = {'SCHILY.xattr.' + k: v.decode('utf-8', 'surrogateescape')
                                    for k, v in sorted(node.attrs.items())}
            tar.addfile(info, stream)


def pack(tree, out, compression='lz4hc,9', cluster=4096):
    out = Path(out)
    ident = str(uuid.uuid5(uuid.NAMESPACE_DNS, 'ishtar.' + out.name))
    cmd = ['mkfs.erofs', '--quiet', '--tar=f', '-U', ident, '-T1230768000',
           '-b4096', '-z' + compression, '-C' + str(cluster), str(out)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as child:
        with child.stdin as pipe:
            write_tar(tree, pipe)
        if child.wait():
            raise RuntimeError(cmd)
    verify(tree, Image(out))


def verify(tree, image):
    diff = tree.keys() ^ image.keys()
    if diff:
        raise ValueError(('path diff', len(diff), sorted(diff)[:10]))
    for name, node in tree.items():
        built = image[name]
        if node.metadata() != built.metadata():
            raise ValueError(('metadata', name, node.metadata(), built.metadata()))
        if not stat.S_ISDIR(node.mode) and node.read() != built.read():
            raise ValueError(('contents', name))
