"""V17 installer, build provenance, package timestamps and build driver checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import hashlib
import io
import json
import stat
import shutil
import subprocess
import tarfile
import zipfile

import test_recovery_verified
import recovery_apps as archive
import system_apps as system
from system_display import timestamp_options
import build_apps as driver
import copy_recovery_zip as copier
from images import Node, write_tar, pack


class ReleaseTests(test_recovery_verified.RecoveryVerifiedTests):
    def simulate(self,*args,**kwargs):
        with patch('recovery_verified.render',side_effect=lambda *a:archive.installer(*a).replace(b'/tmp/ishtar-v17.',b'/tmp/ishtar-v14.')):
            return super().simulate(*args,**kwargs)


class AppIntegrationTests(TestCase):
    def receipt(self,root):
        paths=['build/framework.jar','build/services.jar','build/boot/classes.dex',
               'build/source-sha256.json','probe/classes.dex']
        receipt={}
        for name in paths:
            path=root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(json.dumps(archive.source_pins()).encode() if name.endswith('.json') else name.encode())
            receipt[name]=hashlib.sha256(path.read_bytes()).hexdigest()
        (root/'probe-verified.json').write_text(json.dumps(receipt))
        return receipt

    def test_probe_receipt_rejects_changed_binary_or_source(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            self.receipt(root)
            archive.check_probe(root)
            with patch.object(archive,'source_pins',return_value={'changed':'source'}):
                with self.assertRaisesRegex(ValueError,'Source differs'):archive.check_probe(root)
            (root/'build/framework.jar').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'Build differs'):archive.check_probe(root)

    def test_probe_receipt_requires_exact_artifact_set(self):
        for extra in (True,False):
            with TemporaryDirectory() as td:
                root=Path(td)
                receipt=self.receipt(root)
                if extra:receipt['unrelated']=receipt['probe/classes.dex']
                else:receipt.pop('build/source-sha256.json')
                (root/'probe-verified.json').write_text(json.dumps(receipt))
                with self.assertRaisesRegex(ValueError,'Build differs'):archive.check_probe(root)

    def test_source_pins_and_existing_outputs(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=root/'foreign.zip';output=root/'out.zip'
            source.write_bytes(b'foreign')
            with self.assertRaisesRegex(ValueError,'verified Global V16'):archive.build(source,root,output)
            self.assertFalse(output.exists())
            for path in (output,output.with_suffix('.zip.sha256')):
                path.write_bytes(b'preserve')
                with self.assertRaises(FileExistsError):archive.build(source,root,output)
                self.assertEqual(path.read_bytes(),b'preserve')
                path.unlink()
            output.symlink_to(root/'absent')
            with self.assertRaises(FileExistsError):archive.build(source,root,output)

    def test_tar_timestamp_reaches_files_and_directories(self):
        origin=object()
        folder=Node(origin,1,0,stat.S_IFDIR|0o755,0,0,{})
        file=Node(origin,2,0,stat.S_IFREG|0o644,0,0,{}).changed(b'CN APK')
        tree={'/':folder,'/app':folder,'/app/Cloud.apk':file}
        for timestamp in (1230768000,system.TIMESTAMP):
            stream=io.BytesIO()
            write_tar(tree,stream,timestamp)
            stream.seek(0)
            with tarfile.open(fileobj=stream) as archive_file:
                self.assertEqual({x.mtime for x in archive_file}, {timestamp})

    def test_timestamp_verification_uses_utc_and_rejects_old_directory(self):
        with TemporaryDirectory() as td:
            root=Path(td);out=root/'out';out.mkdir()
            text='Timestamp: 2026-12-29 00:00:00.000000000'
            with patch('system_apps.subprocess.check_output',return_value=text) as call:
                system.verify_timestamps(root,out)
                self.assertEqual(call.call_count,1+2*len(system.SIGNED))
                self.assertTrue(all(x.kwargs['env']['TZ']=='UTC' for x in call.call_args_list))
            entries=(out/'package-timestamps.txt').read_text()
            self.assertIn('/my_stock/app/CloudService '+str(system.TIMESTAMP),entries)
            with patch('system_apps.subprocess.check_output',return_value='Timestamp: 2009-01-01 00:00:00.000000000'):
                with self.assertRaisesRegex(ValueError,'Expected changed package timestamp'):system.verify_timestamps(root,out)

    def test_incremental_image_preserves_replacement_tar_timestamps(self):
        with TemporaryDirectory() as td:
            root=Path(td);image=root/'system.img';origin=object()
            folder=Node(origin,1,0,stat.S_IFDIR|0o755,0,0,{})
            file=Node(origin,2,0,stat.S_IFREG|0o644,0,0,{}).changed(b'new APK contents')
            tree={'/':folder,'/app':folder,'/app/Cloud.apk':file}
            pack(tree,image)
            stream=io.BytesIO();write_tar(tree,stream,system.TIMESTAMP)
            tool=Path(shutil.which('mkfs.erofs')).resolve()
            self.assertEqual(timestamp_options(1230768000),['-T1230768000'])
            subprocess.run([tool,'--incremental=data','--tar=f',*timestamp_options(system.TIMESTAMP),'-b4096','-zlz4hc,9','-C4096',image],input=stream.getvalue(),check=True,capture_output=True)
            dump=tool.parent.parent/'dump/dump.erofs'
            for path in ('/app','/app/Cloud.apk'):
                text=subprocess.check_output([dump,'--path='+path,image],text=True,env={**__import__('os').environ,'TZ':'UTC'})
                self.assertIn('Timestamp: 2026-12-29 00:00:00.000000000',text)

    def test_pack_checks_timestamps_before_opening_system(self):
        with patch.object(archive,'check_probe'),patch.object(archive,'verify_timestamps',side_effect=ValueError('old timestamp')),patch.object(archive,'Image') as image:
            with self.assertRaisesRegex(ValueError,'old timestamp'):archive.check_build(Path('/build'))
            image.assert_not_called()


class DriverTests(TestCase):
    def source(self,root):
        source=root/'source.zip'
        with zipfile.ZipFile(source,'w') as archive_file:
            archive_file.writestr('helper',b'verified helper')
            archive_file.writestr('bootctl',b'verified boot control')
        return source

    def test_full_pipeline_includes_all_verification_and_optional_copy(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=self.source(root);work=root/'fresh'
            with patch.object(driver,'LENGTH',source.stat().st_size),patch.object(driver,'V16',hashlib.sha256(source.read_bytes()).hexdigest()),patch.object(driver,'run_stage') as run:
                driver.build(source,root,work,root/'V17.zip','test-device',True)
            self.assertEqual([x.args[0] for x in run.call_args_list],['framework','tests','probe','system','package','copy'])
            self.assertEqual((work/'helper').read_bytes(),b'verified helper')
            self.assertEqual(run.call_args_list[4].args[1][-1],root.resolve())
            commands=' '.join(str(x.args[1]) for x in run.call_args_list)
            self.assertNotIn('reboot',commands)
            self.assertNotIn('flash',commands)

    def test_failed_probe_blocks_system_and_packaging(self):
        with TemporaryDirectory() as td:
            root=Path(td);source=self.source(root)
            def stage(name,*unused):
                if name=='probe':raise RuntimeError('failed Android test')
            with patch.object(driver,'LENGTH',source.stat().st_size),patch.object(driver,'V16',hashlib.sha256(source.read_bytes()).hexdigest()),patch.object(driver,'run_stage',side_effect=stage) as run:
                with self.assertRaisesRegex(RuntimeError,'Android test'):driver.build(source,root,root/'fresh',root/'V17.zip','test-device')
            self.assertEqual([x.args[0] for x in run.call_args_list],['framework','tests','probe'])

    def test_driver_preserves_dangling_output_link(self):
        with TemporaryDirectory() as td:
            root=Path(td);output=root/'V17.zip';output.symlink_to(root/'missing')
            with self.assertRaises(FileExistsError):driver.build(root/'absent.zip',root,root/'work',output,'test-device')
            self.assertTrue(output.is_symlink())
            self.assertFalse((root/'work').exists())

    def test_copy_rechecks_host_checksum(self):
        with TemporaryDirectory() as td:
            archive_file=Path(td)/'test-V17.zip';archive_file.write_bytes(b'test ZIP')
            pin=hashlib.sha256(archive_file.read_bytes()).hexdigest()
            side=archive_file.with_suffix('.zip.sha256');side.write_text(pin+'  test-V17.zip')
            with patch.object(copier,'LENGTH',archive_file.stat().st_size):
                self.assertEqual(copier.verify_archive(archive_file),pin)
                side.write_text('0'*64+'  test-V17.zip')
                with self.assertRaisesRegex(ValueError,'checksum or length'):copier.verify_archive(archive_file)
                side.write_text('not a checksum')
                with self.assertRaisesRegex(ValueError,'Invalid checksum'):copier.verify_archive(archive_file)

    def test_copy_rejects_another_phone_before_writing(self):
        with TemporaryDirectory() as td:
            archive_file=Path(td)/'test-V17.zip';archive_file.write_bytes(b'test ZIP')
            with patch.object(copier,'verify_archive',return_value='0'*64),patch.object(copier.subprocess,'check_output',return_value='another-device'),patch.object(copier.subprocess,'run') as push:
                with self.assertRaisesRegex(ValueError,'Unexpected connected phone'):copier.copy(archive_file,'test-device')
                push.assert_not_called()
