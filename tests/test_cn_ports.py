"""CN source preservation, original IR location, archive safety and release gates."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import hashlib
import stat
import zipfile

from images import Node
import java_sources
import build_cn as driver
import recovery_cn as archive
import system_cn as system
import ir_remote as remote
import test_recovery_verified


class CNV19InstallerTests(test_recovery_verified.RecoveryVerifiedTests):
    def simulate(self,*args,**kwargs):
        with patch('recovery_verified.render',side_effect=lambda *a:archive.installer(*a).replace(b'/tmp/ishtar-cn-v19.',b'/tmp/ishtar-v14.')):
            return super().simulate(*args,**kwargs)


class CNV19Tests(TestCase):
    def test_cn_mode_preserves_both_legacy_modes_and_reference_source(self):
        current=java_sources.source_text('IshtarHooks.java')
        current=current.replace('(region.equals("gl") || region.equals("cn-v19"))','region.equals("gl")')
        current=current.replace('else if (!region.equals("cn-v19")) {','else {')
        self.assertEqual(current,(java_sources.REFERENCES/'IshtarHooks.java.reference').read_text())
        self.assertEqual(len(java_sources.UNITS),26)

    def test_remote_libraries_use_existing_cn_path_without_second_app(self):
        class Directory(Node):
            def read(self):raise AssertionError('Directory data must not be read using a synthetic inode')
        directory=Directory(None,1,128,stat.S_IFDIR|0o755,0,0,{'security.selinux':b'u:object_r:system_file:s0'})
        data=b'original signed CN remote'
        apk=Node(None,2,len(data),stat.S_IFREG|0o644,0,0,directory.attrs,data)
        library=apk.changed(b'native library')
        tree={remote.ORIGIN:directory,remote.ORIGIN+'/ConsumerIRApp.apk':apk}
        pending={remote.DEST:directory,remote.DEST+'/ConsumerIRApp.apk':apk,
                 remote.DEST+'/lib':directory,remote.DEST+'/lib/arm64':directory,
                 remote.DEST+'/lib/arm64/libkksdk.so':library}
        with patch.object(remote,'APK_SHA',hashlib.sha256(data).hexdigest()),patch.object(remote,'assets',return_value=pending):
            added=system.remote_assets(tree,None)
            self.assertEqual(set(added),{remote.ORIGIN+'/lib',remote.ORIGIN+'/lib/arm64',remote.ORIGIN+'/lib/arm64/libkksdk.so'})
            self.assertIs(tree[remote.ORIGIN+'/ConsumerIRApp.apk'],apk)
            self.assertNotIn(remote.DEST,tree|added)
            damaged=tree|{remote.ORIGIN+'/lib/arm64/libkksdk.so':apk.changed(b'wrong lib')}
            with self.assertRaisesRegex(ValueError,'Retain existing'):system.remote_assets(damaged,None)
            with self.assertRaisesRegex(ValueError,'duplicate'):system.remote_assets(tree|{remote.DEST:directory},None)

    def test_runtime_failure_blocks_signing_and_publication(self):
        with TemporaryDirectory() as td:
            root=Path(td);template=root/'template.zip'
            with zipfile.ZipFile(template,'w') as z:z.writestr('helper',b'helper');z.writestr('bootctl',b'bootctl')
            def failed(name,*args):
                if name=='system':raise RuntimeError('CN probe failed')
            with patch.object(driver,'check_inputs'),patch.object(driver,'capacities'),patch.object(driver,'run_stage',side_effect=failed) as stage:
                with self.assertRaisesRegex(RuntimeError,'CN probe failed'):
                    driver.build(root,root,root/'work',root/'release.zip','device',template)
            self.assertEqual([call.args[0] for call in stage.call_args_list],['tests','auxiliary','system'])
            self.assertFalse((root/'release.zip').exists())
