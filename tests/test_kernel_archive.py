"""Input verification retains full contents while ignoring archive packaging."""
import gzip
import io
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import kernel_archive
from update import digest


class KernelArchiveTests(TestCase):
    def archive(self, path, rows, timestamp=0):
        with path.open('wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=timestamp) as compressed:
            with tarfile.open(fileobj=compressed, mode='w|', format=tarfile.PAX_FORMAT) as stream:
                for name, content, mode, kind in rows:
                    member = tarfile.TarInfo(name)
                    member.mode = mode
                    member.mtime = timestamp
                    member.type = kind
                    if kind == tarfile.REGTYPE:
                        member.size = len(content)
                        stream.addfile(member, io.BytesIO(content))
                    else:
                        member.linkname = content
                        stream.addfile(member)
        return path

    def baseline(self, root):
        rows = [('bin/tool', b'compiler bytes', 0o755, tarfile.REGTYPE),
                ('bin/alias', 'tool', 0o777, tarfile.SYMTYPE)]
        original = self.archive(root / 'original.gz', rows)
        pin = kernel_archive.content_digest(original)
        (root / 'kernel').mkdir()
        (root / 'kernel/inputs.json').write_text(json.dumps({
            name + key: value for name in ('source', 'clang') for key, value in (
                ('_content_sha256', pin), ('_archive_sha256', digest(original)), ('_git_tree', '0' * 40))}))
        return rows, original

    def test_container_metadata_does_not_change_pinned_full_contents(self):
        with TemporaryDirectory() as td:
            root = Path(td); rows, original = self.baseline(root)
            other = self.archive(root / 'other.gz', list(reversed(rows)), 1234567)
            self.assertNotEqual(digest(original), digest(other))
            with patch.object(kernel_archive, 'SRC', root):
                report = kernel_archive.verify(other, original)
            self.assertFalse(report['source']['matches_original_archive_bytes'])
            self.assertTrue(report['clang']['matches_original_archive_bytes'])

    def test_data_permissions_and_symlink_changes_are_rejected(self):
        with TemporaryDirectory() as td:
            root = Path(td); rows, original = self.baseline(root)
            changes = [[('bin/tool', b'changed bytes', 0o755, tarfile.REGTYPE), rows[1]],
                       [('bin/tool', rows[0][1], 0o644, tarfile.REGTYPE), rows[1]],
                       [rows[0], ('bin/alias', 'elsewhere', 0o777, tarfile.SYMTYPE)]]
            with patch.object(kernel_archive, 'SRC', root):
                for index, changed in enumerate(changes):
                    with self.subTest(index=index), self.assertRaises(ValueError):
                        kernel_archive.verify(self.archive(root / 'changed.gz', changed), original)

    def test_unsafe_duplicate_and_special_entries_are_rejected(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            cases = [[('../escape', b'x', 0o644, tarfile.REGTYPE)],
                     [('/absolute', b'x', 0o644, tarfile.REGTYPE)],
                     [('same', b'x', 0o644, tarfile.REGTYPE)] * 2,
                     [('hard', 'target', 0o644, tarfile.LNKTYPE)],
                     [('special', '', 0o644, tarfile.FIFOTYPE)],
                     [('setuid', b'x', 0o4644, tarfile.REGTYPE)]]
            for index, rows in enumerate(cases):
                with self.subTest(index=index), self.assertRaises(ValueError):
                    kernel_archive.content_digest(self.archive(root / 'bad.gz', rows))

    def test_complete_manifest_rejects_missing_and_extra_files(self):
        with TemporaryDirectory() as td:
            root = Path(td); rows, original = self.baseline(root)
            with patch.object(kernel_archive, 'SRC', root):
                for changed in (rows[:1], rows + [('extra', b'x', 0o644, tarfile.REGTYPE)]):
                    with self.subTest(rows=changed), self.assertRaises(ValueError):
                        kernel_archive.verify(self.archive(root / 'changed.gz', changed), original)
