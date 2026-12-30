"""Rebuild, audit, probe and package the ports, CN IR Remote and tested Android Auto."""
import argparse
import os
import sys
import zipfile
from pathlib import Path
from checks import require
from update import digest
from build_apps import run_stage,NAME,SRC,PROJECT
from recovery_ports import LENGTH,V18


def build(source,root,work,output,serial,push=False):
    source,root=(Path(p).resolve() for p in (source,root))
    work,output=(Path(p).absolute() for p in (work,output))
    for path in (work,output,output.with_suffix('.zip.sha256')):
        if os.path.lexists(path):raise FileExistsError(path)
    require(source.stat().st_size==LENGTH and digest(source)==V18,'Expected verified Global V18')
    require(bool(serial) and not serial.startswith('-'),'An explicit ADB device serial is required')
    env=dict(os.environ,PYTHONPATH=str(SRC),PYTHONDONTWRITEBYTECODE='1')
    env['PATH']=os.pathsep.join([str(root/'erofs-utils-1.8.6/mkfs'),
        str(root/'erofs-utils-1.8.6/fsck'),env.get('PATH','')])
    work.mkdir(parents=True);output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        for name in ('helper','bootctl'):(work/name).write_bytes(archive.read(name))
    python=[sys.executable,'-Bu']
    stages=[('framework',python+[SRC/'framework_ports.py',root,work/'build']),
            ('remote',python+[SRC/'ir_remote.py',root,work]),
            ('android-auto',python+[SRC/'android_auto.py',root,work]),
            ('tests',python+['-m','unittest','discover','-s',SRC/'tests','-v']),
            ('probe',['sh',SRC/'probe_ports.sh',work,serial]),
            ('system',python+[SRC/'system_ports.py',root,work]),
            ('package',python+[SRC/'recovery_ports.py',source,work,output,root])]
    for name,command in stages:run_stage(name,command,work,env)
    if push:run_stage('copy',python+[SRC/'copy_recovery_zip.py',output,serial,'19'],work,env)
    print('Verified V19 '+str(output)+'. No installation or reboot was requested.',flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=PROJECT/'patched'/(NAME+'V18.zip'))
    parser.add_argument('--root',type=Path,default=PROJECT/'.ishtar-work')
    parser.add_argument('--work',type=Path)
    parser.add_argument('--output',type=Path,default=PROJECT/'patched'/(NAME+'V19.zip'))
    parser.add_argument('--serial',required=True)
    parser.add_argument('--push',action='store_true')
    args=parser.parse_args()
    build(args.source,args.root,args.work or args.root/'v19-build',args.output,args.serial,args.push)


if __name__=='__main__':main()
