from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from images import Node
import recovery_pack
import trim_global

class FixedGlobal(TestCase):
    def test_installer_calls_only_write_and_verify(self):
        data=Path(recovery_pack.__file__).with_name('update-binary.recovery.in').read_text()
        self.assertNotIn('resize',data)
        self.assertIn('for mode in write verify; do',data)
        self.assertIn('@HELPER_HASH@',data)
        self.assertEqual(data.count('--mode '),1)

    def test_overrides_must_include_both_signed_images(self):
        with TemporaryDirectory() as td:
            d=Path(td)
            helper=d/'helper'
            helper.write_bytes(b'test')
            with self.assertRaisesRegex(ValueError,'together'):
                recovery_pack.rebuild(d/'src',d/'out',helper,helper,image_overrides={'system_a':helper})
            with self.assertRaisesRegex(ValueError,'length'):
                recovery_pack.rebuild(d/'src',d/'out',helper,helper,image_overrides={'system_a':helper,'vbmeta_system_a':helper})
            self.assertFalse((d/'out').exists())

    def test_trimming_is_global_only_and_preserves_sibling_packages(self):
        n=Node(None,0,0,0,0,0,{}).changed(b'fixture')
        tree={k:n for k in trim_global.KEEP}
        launcher='/my_product/etc/launcher/default_workspace.xml'
        tree[launcher]=n.changed(b'<root xmlns:launcher="urn:test"><favorite launcher:packageName="com.coloros.video"/><favorite launcher:packageName="com.coloros.videotest"/></root>')
        for path in trim_global.APPS:
            tree[path]=tree[path+'/'+path.rsplit('/',1)[-1]+'.apk']=tree[path+'/oat/test']=n
            tree[path+'Test']=n
        before=dict(tree)
        trim_global.trim(tree,'cn')
        self.assertEqual(tree,before)
        with self.assertRaises(ValueError):
            trim_global.trim(tree,'gl')
        self.assertEqual(tree,before)
        with patch.dict(trim_global.APPS,{k:(v[0],trim_global.sha256(b'fixture').hexdigest()) for k,v in trim_global.APPS.items()}):
            trim_global.trim(tree,'gl')
        self.assertFalse(any(trim_global.excluded(k) for k in tree))
        self.assertTrue(all(k in tree for k in trim_global.KEEP))
        self.assertTrue(all(k+'Test' in tree for k in trim_global.APPS))
        self.assertIn(b'videotest',tree[launcher].read())
        self.assertNotIn(b'com.coloros.video"',tree[launcher].read())
