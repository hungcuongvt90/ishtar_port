"""Build, test and package V17. An optional copy never installs or reboots."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from checks import require
from update import digest
from recovery_apps import LENGTH, V16

SRC=Path(__file__).resolve().parent
PROJECT=SRC.parent
NAME='ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY_ishtar_SKYWARD_'


def run_stage(name,command,work,env):
    log=work/(name+'.log')
    print('Running '+name+' — '+str(log),flush=True)
    with log.open('w') as stream:
        result=subprocess.run(list(map(str,command)),cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(name+' failed. '+str(log)+'\n'+log.read_text(errors='replace')[-6000:])
    print('Passed '+name,flush=True)


def build(source,root,work,output,serial,push=False):
    source,root=(Path(p).resolve() for p in (source,root))
    work,output=(Path(p).absolute() for p in (work,output))
    for path in (work,output,output.with_suffix('.zip.sha256')):
        if os.path.lexists(path):raise FileExistsError(path)
    require(source.stat().st_size==LENGTH and digest(source)==V16,'Expected verified Global V16')
    require(bool(serial) and not serial.startswith('-'),'An explicit ADB device serial is required')
    env=dict(os.environ)
    env['PYTHONPATH']=str(SRC)
    env['PYTHONDONTWRITEBYTECODE']='1'
    env['PATH']=os.pathsep.join([str(root/'erofs-utils-1.8.6/mkfs'),str(root/'erofs-utils-1.8.6/fsck'),env.get('PATH','')])
    work.mkdir(parents=True)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        for name in ('helper','bootctl'):
            (work/name).write_bytes(archive.read(name))
    python=[sys.executable,'-Bu']
    stages=[
        ('framework',python+[SRC/'framework_apps.py',root,work/'build']),
        ('tests',python+['-m','unittest','discover','-s',SRC/'tests','-v']),
        ('probe',['sh',SRC/'probe_apps.sh',work,serial]),
        ('system',python+[SRC/'system_apps.py',root,work]),
        ('package',python+[SRC/'recovery_apps.py',source,work,output,root]),
    ]
    for name,command in stages:run_stage(name,command,work,env)
    if push:run_stage('copy',python+[SRC/'copy_recovery_zip.py',output,serial],work,env)
    print('V17 ZIP verified '+str(output),flush=True)
    print('No installation or reboot was requested.',flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=PROJECT/'patched'/(NAME+'V16.zip'))
    parser.add_argument('--root',type=Path,default=PROJECT/'.ishtar-work')
    parser.add_argument('--work',type=Path,help='Fresh build directory, defaults to ROOT/v17-build')
    parser.add_argument('--output',type=Path,default=PROJECT/'patched'/(NAME+'V17.zip'))
    parser.add_argument('--serial',required=True)
    parser.add_argument('--push',action='store_true',help='Copy the verified ZIP to Download without installing')
    args=parser.parse_args()
    build(args.source,args.root,args.work or args.root/'v17-build',args.output,args.serial,args.push)


if __name__=='__main__':main()
