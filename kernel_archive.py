"""Verify complete kernel/toolchain contents independently of tar/gzip metadata."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import sys
import tarfile

from checks import require
from update import digest

SRC = Path(__file__).resolve().parent


def content_digest(archive):
    rows = []
    names = set()
    with tarfile.open(archive, 'r|gz') as stream:
        for member in stream:
            path = PurePosixPath(member.name)
            require(not path.is_absolute() and '..' not in path.parts, 'Safe kernel input path')
            name = path.as_posix()
            require(name not in names, 'Unique kernel input path ' + name)
            names.add(name)
            if member.isdir():
                continue
            require(name != '.' and (member.isfile() or member.issym()), 'Regular input or symlink ' + name)
            permissions = stat.S_IMODE(member.mode)
            types = (0, stat.S_IFREG, stat.S_IFLNK) if member.issym() else (0, stat.S_IFREG)
            require(permissions & ~0o777 == 0 and
                    member.mode in tuple(kind | permissions for kind in types),
                    'Original input permissions and type ' + name)
            sha = hashlib.sha256()
            if member.issym():
                kind = 'symlink'
                # Linux extracts symlinks with 0777 permissions. Gitiles
                # may encode the header as 100644 while retaining type=link.
                permissions = 0o777
                sha.update(member.linkname.encode('utf-8', 'surrogateescape'))
            else:
                kind = 'file'
                with stream.extractfile(member) as data:
                    while chunk := data.read(4 * 1024 * 1024):
                        sha.update(chunk)
            rows.append([name, kind, permissions, sha.hexdigest()])
    require(rows, 'Complete nonempty kernel input')
    rows.sort()
    return hashlib.sha256(json.dumps(rows, ensure_ascii=True, separators=(',', ':')).encode()).hexdigest()


def verify(source_archive, compiler_archive):
    pins = json.loads((SRC / 'kernel/inputs.json').read_text())
    result = {}
    for name, archive in (('source', source_archive), ('clang', compiler_archive)):
        content = content_digest(archive)
        require(content == pins[name + '_content_sha256'], 'Complete pinned kernel input differs: ' + str(archive))
        raw = digest(archive)
        result[name] = {'archive_sha256': raw, 'content_sha256': content,
                        'upstream_git_tree': pins[name + '_git_tree'],
                        'matches_original_archive_bytes': raw == pins[name + '_archive_sha256']}
    return result


if __name__ == '__main__':
    require(len(sys.argv) == 3, 'Usage: kernel_archive.py COMMON_TAR_GZ CLANG_TAR_GZ')
    print(json.dumps(verify(*map(Path, sys.argv[1:])), sort_keys=True, indent=2))
