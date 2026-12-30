import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import package
import update


class Bootloader:
    def __init__(self, **changes):
        self.calls = []
        self.props = {'product':'ishtar', 'unlocked':'yes', 'is-userspace':'no',
                      'current-slot':'b', 'slot-unbootable:a':'no', 'snapshot-update-status':'none'}
        self.props.update({'partition-size:'+part:hex(size) for part,_,size in ITEMS})
        self.props.update(changes)
        self.stop = None
        self.activate = True

    def __call__(self, *args):
        self.calls.append(args)
        if self.stop and self.stop in args:
            raise RuntimeError('Test failure')
        if args[0] == 'getvar':
            return '(bootloader) '+args[1]+': '+self.props[args[1]]+'\nFinished.\n'
        if args == ('set_active','a') and self.activate:
            self.props['current-slot'] = 'a'
        return 'OKAY'


ITEMS = [(name,Path(name+'.img'),update.SUPER_SIZE if name=='super' else 4096) for name in update.TARGETS]


class FastbootTests(unittest.TestCase):
    def setUp(self):
        cm = contextlib.redirect_stdout(io.StringIO())
        cm.__enter__()
        self.addCleanup(cm.__exit__,None,None,None)

    def test_check_only(self):
        device = Bootloader()
        update.preflight(device, ITEMS)
        self.assertTrue(all(a[0]=='getvar' for a in device.calls))
        self.assertTrue(all(('getvar','partition-size:'+p) in device.calls for p in update.TARGETS))

    def test_success(self):
        device = Bootloader()
        update.flash(device,ITEMS)
        writes = [a for a in device.calls if a[0]!='getvar']
        self.assertEqual(writes,[('-S','256M','flash',n,str(p)) for n,p,_ in ITEMS]+[('set_active','a')])
        self.assertEqual(device.calls[-2:],[('getvar','current-slot'),('getvar','slot-unbootable:a')])

    def test_invalid_preflight(self):
        for key,value in [('product','other'),('is-userspace','yes'),('unlocked','no'),('current-slot','c'),
                          ('partition-size:vbmeta_a','0x2'),('partition-size:super',hex(update.SUPER_SIZE+1)),
                          ('slot-unbootable:a','unknown'),('snapshot-update-status','merging'),
                          ('snapshot-update-status','unknown'),('product','ishtar\nproduct: other')]:
            with self.subTest(key=key,value=value):
                device = Bootloader(**{key:value})
                with self.assertRaises(RuntimeError):
                    update.flash(device,ITEMS)
                self.assertTrue(all(a[0]=='getvar' for a in device.calls))

    def test_missing_var(self):
        with self.assertRaises(RuntimeError):
            update.getvar(lambda *args:'OKAY', 'current-slot')

    def test_stops_on_error(self):
        for fail in ('init_boot_a','set_active'):
            device = Bootloader()
            device.stop = fail
            with self.assertRaises(RuntimeError):
                update.flash(device,ITEMS)
            self.assertIn(fail,device.calls[-1])

    def test_slot_did_not_change(self):
        device = Bootloader()
        device.activate = False
        with self.assertRaises(RuntimeError):
            update.flash(device,ITEMS)
        with self.assertRaises(RuntimeError):
            update.flash(Bootloader(**{'slot-unbootable:a':'yes'}),ITEMS)

    def test_fastboot_command_errors(self):
        for rc,log in [(1,'Error'),(0,'FAILED (remote)')]:
            with patch('update.subprocess.run',return_value=subprocess.CompletedProcess([],rc,log)):
                with self.assertRaises(RuntimeError):
                    update.fastboot('test')('getvar','product')

    def test_offline_verify(self):
        with tempfile.TemporaryDirectory() as d, patch.object(update,'SUPER_SIZE',16):
            root=Path(d)
            (root/'images').mkdir()
            spec={'device':'ishtar','title':'TEST','images':{}}
            for n in update.TARGETS:
                p=root/'images'/(n.removesuffix('_a')+'.img')
                p.write_bytes(bytes(16))
                spec['images'][n]={'size':16,'sha256':update.digest(p)}
            (root/'manifest.json').write_text(json.dumps(spec))
            self.assertEqual(len(update.verify(root)),7)
            for data in (b'partial', b'x'*16):
                p.write_bytes(data)
                with self.assertRaises(ValueError):
                    update.verify(root)
            spec['device']='other'
            (root/'manifest.json').write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError,'device'):
                update.verify(root)


class RecoveryTests(unittest.TestCase):
    # Execute the real generated script with ordinary files only. No device or
    # system block node is accessible through the substituted partition path.
    def simulate(self, case):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)
            data=b'ishtar'+bytes(range(256))*17
            arc=home/'source.zip'
            arc.write_bytes(data[:-1] if case=='short' else data)
            (home/'holders').mkdir()
            if case=='mapped':
                (home/'holders/dm-1').touch()
            for part in ['super','boot_a']:
                (home/part).write_bytes(b'initial')
            spec={}
            for part,off,n in [('super',6,4096),('boot_a',4102,256)]:
                spec[part]={'offset':off,'size':n,'sha256':hashlib.sha256(data[off:off+n]).hexdigest()}
            if case=='wrong':
                arc.write_bytes(data[:-1]+b'X')
            text=package.recovery('TEST',spec,len(data)).decode()
            text=text.replace('/dev/block/bootdevice/by-name','"$TMP"').replace('/dev/block/by-name','"$TMP"')
            text=text.replace('-b "$','-f "$').replace('/sys/class/block/$'+'{real##*/}/holders','$TMP/holders')
            self.assertNotIn('/dev/block/', text)
            self.assertNotIn('/sys/class/', text)
            stage=home/'script'
            stage.write_text(r'''
getprop() { if [ "$1" = ro.product.device ]; then echo ishtar; else echo unlocked; fi; }
if [ "$CASE" != missing ]; then
bootctl() {
    case "$1" in
        get-active-boot-slot) if [ -f selected ] && [ "$CASE" != slotb ]; then echo 0; else echo 1; fi ;;
        get-number-slots) echo 2 ;;
        get-snapshot-merge-status) if [ "$CASE" = pending ]; then echo merging; else echo none; fi ;;
        set-active-boot-slot) [ "$CASE" != failed ] && [ "$2" = 0 ] && : > selected ;;
        is-slot-bootable) if [ "$CASE" = unbootable ]; then echo 0; return 1; else echo 1; fi ;;
        *) return 1 ;;
    esac
}
fi
sync() { :; }
stat() { python3 -c 'import os,sys;print(os.stat(sys.argv[1]).st_size)' "$3"; }
readlink() { echo super; }
blockdev() { if [ "$CASE" = small ]; then echo 1; else echo 4096; fi; }
dd() {
    case "$1" in
        if=*) python3 -c 'import sys;f=open(sys.argv[1][3:],"rb");f.seek(int(sys.argv[2][5:]));sys.stdout.buffer.write(f.read(int(sys.argv[3][6:])))' "$1" "$4" "$5" || return 1
              [ "$CASE" != readerror ] ;;
        of=*) echo write >> writes
              [ "$CASE" != writeerror ] || return 1
              target=$(printf '%s' "$1" | cut -c4-)
              cat > "$target" || return 1
              if [ "$CASE" = corrupt ]; then echo bad > "$target"; fi ;;
        *) return 1 ;;
    esac
}
''' + text)
            if not shutil.which('sha256sum'):
                stage.write_text('sha256sum() { shasum -a 256; }\n'+stage.read_text())
            result=subprocess.run(['bash',stage,'3','',arc],cwd=home,env={**os.environ,'TMP':d,'CASE':case},
                                  text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90)
            writes=(home/'writes').read_text().count('write') if (home/'writes').exists() else 0
            return result.returncode,result.stdout,writes,(home/'selected').exists()

    def test_success(self):
        rc,out,n,selected=self.simulate('ok')
        self.assertEqual((rc,n,selected),(0,2,True),out)
        self.assertIn('All image readbacks passed',out)

    def test_no_writes(self):
        for case,detail in [('missing','Missing bootctl'),('short','truncated ZIP'),('wrong','Bad source for boot_a'),
                            ('small','Target too small'),('pending','OTA state'),('readerror','Bad source'),('mapped','mapped')]:
            with self.subTest(case=case):
                rc,out,n,selected=self.simulate(case)
                self.assertEqual((rc,n,selected),(1,0,False),out)
                self.assertIn(detail,out)

    def test_write_failures(self):
        for case,detail in [('corrupt','Readback failed'),('writeerror','Write failed')]:
            with self.subTest(case=case):
                rc,out,n,selected=self.simulate(case)
                self.assertEqual((rc,n,selected),(1,1,False),out)
                self.assertIn(detail,out)

    def test_slot_failures(self):
        for case,detail in [('failed','Cannot activate'),('slotb','A was not selected'),('unbootable','A is unbootable')]:
            with self.subTest(case=case):
                rc,out,n,_=self.simulate(case)
                self.assertEqual((rc,n),(1,2),out)
                self.assertIn(detail,out)
                self.assertNotIn('All image readbacks passed',out)
