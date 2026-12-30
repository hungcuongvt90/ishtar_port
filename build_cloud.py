"""Rebuild, probe and package the Global or concrete full-GMS CN V20 release."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import zipfile
import fcntl
from checks import require
from build_apps import run_stage,SRC,PROJECT,NAME
from recovery_cloud import V19,V18,LENGTH
from update import digest
from permission_overlay import from_rom

CN_NAME='ColorOS17_PMA120_17.0.2.300_CN_GMS_R8_RECOVERY_ishtar_SKYWARD_V20.zip'

def build(region,root,work,output,serial,template,base):
    root,work,output,template,base=(Path(p).absolute() for p in (root,work,output,template,base))
    for p in (work,output,output.with_suffix('.zip.sha256')):require(not os.path.lexists(p),'Refusing overwrite '+str(p))
    require(serial and not serial.startswith('-'),'Explicit ADB serial for temporary V20 runtime probes')
    require(template.stat().st_size==LENGTH and digest(template)==(V19 if region=='gl' else V18),'Pinned Skyward template')
    if region=='cn':
        from build_cn import check_inputs
        check_inputs(base)
    work.mkdir(parents=True);output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(template) as z:
        for n in ('helper','bootctl'):(work/n).write_bytes(z.read(n))
    # Assets have independent signature/ABI receipts; their runtime parsing is
    # repeated using the final JARs, separately for each region.
    prior=root/('v19-final-complete' if region=='gl' else 'cn-v19-final')
    for n in ('remote','android-auto'):shutil.copytree(prior/n,work/n)
    target=from_rom(root,work)
    env=dict(os.environ,PYTHONPATH=str(SRC),PYTHONDONTWRITEBYTECODE='1')
    env['PATH']=os.pathsep.join([str(root/'erofs-utils-1.8.6/mkfs'),str(root/'erofs-utils-1.8.6/fsck'),env.get('PATH','')])
    python=[sys.executable,'-Bu']
    stages=[('photos',python+[SRC/'photos.py',work]),
       ('permission-overlay',python+[SRC/'permission_overlay.py',root,work,target]),
       ('tests',python+['-m','unittest','discover','-s',SRC/'tests','-v']),
       ('framework',python+[SRC/'framework_cloud.py',prior/'build',work/'build',region]),
       ('probe',['sh',SRC/'probe_cloud.sh',work,serial])]
    if region=='gl':stages += [('system',python+[SRC/'system_cloud.py','gl',root,work,template])]
    else:
        # Reuse the four byte-verified, fully compacted native CN partitions.
        (work/'raw').mkdir();aux=json.loads((prior/'auxiliary-verified.json').read_text())
        for n,row in aux.items():
            old=prior/'raw'/(n+'.img');require(digest(old)==row['sha256'],'Verified CN auxiliary '+n)
            os.link(old,work/'raw'/(n+'.img'))
        shutil.copyfile(prior/'auxiliary-verified.json',work/'auxiliary-verified.json')
        stages += [('system',python+[SRC/'system_cloud.py','cn',root,base,work]),
                   ('sign',python+[SRC/'sign_cn.py',root,base,work,template])]
    stages += [('package',python+[SRC/'recovery_cloud.py',template,work,output,region])]
    for name,command in stages:
        if name=='probe':
            with (root/'v20-phone-probe.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                run_stage(name,command,work,env)
        else:run_stage(name,command,work,env)
    print('V20 '+region+' ZIP ready:',output,flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--region',choices=('gl','cn'),required=True)
    p.add_argument('--root',type=Path,default=PROJECT/'.ishtar-work');p.add_argument('--work',type=Path)
    p.add_argument('--output',type=Path);p.add_argument('--serial',required=True);p.add_argument('--template',type=Path)
    p.add_argument('--base-work',type=Path,default=PROJECT/'.ishtar-work/cn-v19-base/work');a=p.parse_args()
    template=a.template or PROJECT/'patched'/(NAME+('V19.zip' if a.region=='gl' else 'V18.zip'))
    output=a.output or PROJECT/'patched'/(NAME+'V20.zip' if a.region=='gl' else CN_NAME)
    build(a.region,a.root,a.work or a.root/('v20-'+a.region+'-final'),output,a.serial,template,a.base_work)

if __name__=='__main__':main()
