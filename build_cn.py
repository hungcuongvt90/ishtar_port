"""Build the concrete PMA120 CN GMS Skyward ZIP with bundled Android Auto."""
import argparse
import json
import os
from pathlib import Path
import sys
import zipfile

from builder import inputs, confirm
from checks import require
from build_apps import run_stage, SRC, PROJECT, NAME
from sign_cn import capacities

OUTPUT='ColorOS17_PMA120_17.0.2.300_CN_GMS_R8_RECOVERY_ishtar_SKYWARD_V19.zip'


def check_inputs(base):
    for name,pin in inputs().items():confirm(PROJECT/name,pin)
    expected=json.loads((SRC/'cn-inputs.json').read_text())
    require(len(expected)==19,'Complete CN baseline input pin set')
    for name,pin in expected.items():
        confirm(base/name,pin)
    print('Verified all five donors and nineteen CN baseline inputs',flush=True)


def build(base,root,work,output,serial,template):
    base,root,work,output,template=(Path(p).absolute() for p in (base,root,work,output,template))
    require(bool(serial) and not serial.startswith('-'),'Explicit ADB serial for CN runtime probes')
    for path in (output,output.with_suffix('.zip.sha256'),work/'raw/system.img',work/'build'):
        require(not os.path.lexists(path),'Refusing to overwrite '+str(path))
    check_inputs(base);capacities(template)
    work.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(template) as archive:
        for name in ('helper','bootctl'):
            target=work/name;require(not target.exists(),'Fresh recovery tool path '+name)
            target.write_bytes(archive.read(name))
    env=dict(os.environ,PYTHONPATH=str(SRC),PYTHONDONTWRITEBYTECODE='1')
    env['PATH']=os.pathsep.join([str(root/'erofs-utils-1.8.6/mkfs'),
                               str(root/'erofs-utils-1.8.6/fsck'),env.get('PATH','')])
    python=[sys.executable,'-Bu']
    stages=[('tests',python+['-m','unittest','discover','-s',SRC/'tests','-v']),
            ('auxiliary',python+[SRC/'system_cn.py','--auxiliary',root,base,work]),
            ('system',python+[SRC/'system_cn.py',root,base,work,serial]),
            ('sign',python+[SRC/'sign_cn.py',root,base,work,template]),
            ('package',python+[SRC/'recovery_cn.py',template,work,output])]
    for name,command in stages:run_stage(name,command,work,env)
    print('CN V19 recovery ZIP complete '+str(output)+'. No installation or reboot was requested.',flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-work',type=Path,required=True,help='Verified CN R8 extracted and prepared donor stage')
    parser.add_argument('--root',type=Path,default=PROJECT/'.ishtar-work')
    parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=PROJECT/'patched'/OUTPUT)
    parser.add_argument('--serial',required=True)
    parser.add_argument('--template',type=Path,default=PROJECT/'patched'/(NAME+'V18.zip'))
    args=parser.parse_args();build(args.base_work,args.root,args.work,args.output,args.serial,args.template)


if __name__=='__main__':main()
