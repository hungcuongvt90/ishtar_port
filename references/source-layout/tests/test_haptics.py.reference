"""The Xiaomi vibrator depends on AGM resolving the Forte calibration at boot."""
from dataclasses import replace
from pathlib import Path
import stat
import tempfile
import unittest

from color import BASE
from hardware import (ACDB, ACDB_FILES, ACDB_NAMES, MANIFEST, SERVICE,
                      check_audio_paths, prepare_odm)
from images import Image, pack
from superimg import Original


class HapticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Original(BASE['cn']).image('odm')

    def setUp(self):
        self.tree = dict(self.source)

    def test_same_xiaomi_inputs_both_regions(self):
        gl = Original(BASE['gl']).image('odm')
        for key in [SERVICE, MANIFEST] + [ACDB + 'Forte/' + f for f in ACDB_FILES]:
            self.assertEqual(gl[key].read(), self.source[key].read())
            self.assertEqual(gl[key].metadata(), self.source[key].metadata())

    def test_default_service_and_early_audio(self):
        prepare_odm(self.tree)
        self.assertEqual(set(self.tree)-set(self.source), {ACDB+n for n in ACDB_NAMES})
        self.assertEqual({k for k,v in self.source.items() if self.tree[k] is not v},
                         {SERVICE, MANIFEST})
        self.assertIn(b'IVibrator/default</fqname>', self.tree[MANIFEST].read())
        self.assertEqual(self.tree[SERVICE].read()[0x8763:0x876c], b'/default\0')
        self.assertEqual(self.tree[SERVICE].metadata(), self.source[SERVICE].metadata())
        check_audio_paths(self.tree)
        for name in ACDB_NAMES:
            node = self.tree[ACDB+name]
            self.assertTrue(stat.S_ISLNK(node.mode))
            self.assertEqual(node.read(), b'Forte')
        with self.assertRaises(ValueError):
            prepare_odm(self.tree)

    def test_bad_calibration_or_conflicting_path(self):
        for f in ACDB_FILES:
            tree = dict(self.tree)
            k = ACDB + 'Forte/' + f
            tree[k] = tree[k].changed(b'bad calibration')
            with self.assertRaisesRegex(ValueError, 'calibration file'):
                prepare_odm(tree)
        self.tree[ACDB+'kalama_mtp'] = self.tree[ACDB+'Forte']
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            prepare_odm(self.tree)
        self.assertIs(self.tree[SERVICE], self.source[SERVICE])

    def test_wrong_link_or_label_rejected(self):
        prepare_odm(self.tree)
        key = ACDB+'kalama'
        link = self.tree[key]
        for bad in [link.changed(b'../Forte'), replace(link, mode=stat.S_IFREG | 0o644),
                    replace(link, attrs={}), replace(link, uid=2000)]:
            self.tree[key] = bad
            with self.assertRaisesRegex(ValueError, 'calibration link'):
                check_audio_paths(self.tree)

    def test_links_survive_erofs_pack(self):
        prepare_odm(self.tree)
        subset = {k:v for k,v in self.tree.items() if k in ('/', '/etc', ACDB[:-1])
                  or k.startswith(ACDB)}
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp)/'odm.img'
            pack(subset, image)
            check_audio_paths(Image(image))
