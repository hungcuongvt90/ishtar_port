"""Retain V16 content and stamp replaced system packages for Android to rescan."""
from pathlib import Path
import subprocess,sys,datetime,os
from checks import require
from system_display import build as base_build,SIGNED

TIMESTAMP=1798502400  # 2026-12-29 00:00:00 UTC

def prepare_assets(root,out):
    sources={name:root/'v16'/name for name in ['cn-AIUnit.apk','cn-FindMyPhone.apk','cn-OppoGallery2.apk','erofs-v16']}
    sources.update({('cn-'+pkg+'.apk'):root/'v15/cloud'/('cn-'+pkg+'.apk')
                    for pkg in ['com.heytap.cloud','com.oplus.blacklistapp']})
    for name,source in sources.items():
        require(source.exists(),'Missing retained input '+str(source))
        path=out/name
        if not os.path.lexists(path):path.symlink_to(source.resolve())

def build(root,out):
    require(datetime.datetime.fromtimestamp(TIMESTAMP,datetime.timezone.utc).isoformat()=='2026-12-29T00:00:00+00:00','Package timestamp')
    prepare_assets(root,out)
    base_build(root,out,TIMESTAMP)
    verify_timestamps(root,out)

def verify_timestamps(root,out):
    tool=root/'erofs-utils-1.8.6/dump/dump.erofs'
    image=out/'signed/system.img'
    paths={'/system/framework/framework.jar'}
    for path in SIGNED: paths.update([path,str(Path(path).parent)])
    lines=[]
    for path in sorted(paths):
        result=subprocess.check_output([tool,'--path='+path,image],text=True,env={**os.environ,'TZ':'UTC'})
        require('Timestamp: 2026-12-29 00:00:00.000000000' in result,'Expected changed package timestamp '+path)
        lines.append(path+' '+str(TIMESTAMP))
    (out/'package-timestamps.txt').write_text(chr(10).join(lines)+chr(10))
    print('Verified refreshed application directory and APK timestamps',flush=True)

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
