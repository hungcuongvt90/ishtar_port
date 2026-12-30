"""Run the rendered script with fake targets, including already-selected slots."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import os
import subprocess
import zipfile
import recovery_verified as v


class RecoveryVerifiedTests(TestCase):
    def simulate(self, current, active, fail='', corrupt=False, probe=False):
        with TemporaryDirectory() as td:
            root=Path(td)
            state=root/'state'
            state.write_text(str(active))
            log=root/'log'
            log.touch()
            helper=b'''#!/bin/sh
echo "$2 $4" >> "$LOG"
[ "$FAIL" != "$2" ]
'''
            ctl=b'''#!/bin/sh
case "$1" in
get-current-slot) echo "$CURRENT" ;;
get-active-boot-slot) [ "$FAIL" != probe ] && cat "$STATE" ;;
set-active-boot-slot) echo "select $2" >> "$LOG"; [ "$FAIL" != set ] || exit 1
  if [ "$FAIL" != readback ]; then echo "$2" > "$STATE"; fi ;;
esac
'''
            arc=root/'package.zip'
            manifest=b'test manifest'
            with zipfile.ZipFile(arc,'w') as z:
                for name,d in [('helper',helper),('bootctl',ctl)]:
                    z.writestr(name,bytes.fromhex('7f454c460201')+bytes(12)+bytes.fromhex('b700')+d)
                z.writestr('manifest',manifest)
            with zipfile.ZipFile(arc) as z:
                script=v.render(z,manifest,arc.stat().st_size).decode().rstrip()
                for name,d in [('helper',helper),('bootctl',ctl)]:
                    info=z.getinfo(name)
                    off=v.rp.data_offset(z,info)
                    script=script.replace(f'raw_seek {off} {info.file_size} ',f'raw_seek {off+20} {len(d)} ').replace(v.sha(z.read(name)),v.sha(d))
                if corrupt:
                    with arc.open('r+b') as raw:
                        raw.seek(off+20)
                        raw.write(b'!')
            script=script.replace('/sideload/package.zip',str(arc)).replace('/tmp/ishtar-v14.',td+'/ishtar-v14.')
            a=script.index('raw_seek()')
            b=script.index('raw_seek ',a)
            script=script[:a]+'''raw_seek() { dd if="$ARCHIVE" bs=1 skip="$1" count="$2" 2>/dev/null; }
stat() { wc -c < "$3" | tr -d ' '; }
sha256sum() { shasum -a 256 "$1"; }
'''+script[b:]
            (root/'updater').write_text(script)
            args=['bash',root/'updater','3','',arc]
            if probe:
                args.append('--probe-only')
            result=subprocess.run(args,capture_output=True,text=True,
                env=dict(os.environ,FAIL=fail,CURRENT=str(current),LOG=str(log),STATE=str(state)),timeout=10)
            self.assertFalse(list(root.glob('ishtar-v14.*')))
            return result,log.read_text().splitlines(),int(state.read_text())

    def test_probe_never_runs_helper_or_changes_slot(self):
        for current in (0,1):
            result,log,state=self.simulate(current,current,probe=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('Target slot '+('B' if current==0 else 'A'),result.stdout)
            self.assertEqual(log,[])
            self.assertEqual(state,current)

    def test_rejects_unknown_slots_before_preflight(self):
        for current,active in [(2,0),(0,2)]:
            result,log,state=self.simulate(current,active)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(log,[])
            self.assertEqual(state,active)

    def test_both_directions_independent_of_next_boot(self):
        for current in [0,1]:
            for active in [0,1]:
                result,log,next_slot=self.simulate(current,active)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertEqual(next_slot,1-current)
                self.assertEqual(log,[f'{x} {next_slot}' for x in ['preflight','write','verify','select']])

    def test_no_selection_before_success(self):
        for stage in ['probe','preflight','write','verify','corrupt']:
            result,log,state=self.simulate(0,0,stage,stage=='corrupt')
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(state,0)
            self.assertNotIn('select 1',log)
            if stage in ['probe','preflight','corrupt']:
                self.assertNotIn('write 1',log)

    def test_selection_failure_and_wrong_readback(self):
        for stage in ['set','readback']:
            result,log,state=self.simulate(0,0,stage)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(log[-1],'select 1')
            self.assertEqual(state,0)
