"""Copy a verified V17–V19 ZIP to ishtar Download. Never install or reboot."""
from pathlib import Path
import re
import shlex
import subprocess
import sys

from checks import require
from recovery_apps import LENGTH
from update import digest


def verify_archive(archive,version=17):
    require(version in (17,18,19),'Supported recovery version')
    require(archive.name.endswith('V'+str(version)+'.zip'),'Expected a V'+str(version)+' recovery archive')
    tokens=archive.with_suffix('.zip.sha256').read_text().split()
    require(bool(tokens) and re.fullmatch('[0-9a-f]{64}',tokens[0]),'Invalid checksum sidecar')
    require(archive.stat().st_size==LENGTH and digest(archive)==tokens[0],'Archive checksum or length differs')
    return tokens[0]


def copy(archive,serial,version=17):
    archive=Path(archive).resolve()
    pin=verify_archive(archive) if version==17 else verify_archive(archive,version)
    cmd=['adb','-s',serial]
    def remote(command,timeout=30):
        return subprocess.check_output(cmd+['shell',command],stderr=subprocess.STDOUT,text=True,timeout=timeout).strip()
    q=shlex.quote
    require(remote('getprop ro.product.odm.device')=='ishtar','Unexpected connected phone')
    recovery=remote('getprop init.svc.recovery')=='running'
    if not recovery:require(remote('am get-current-user')=='0','Expected phone user 0')
    parent='/sdcard/Download'
    dest=remote('readlink -f '+parent)
    allowed=['/data/media/0/Download','/sdcard/Download'] if recovery else ['/storage/emulated/0/Download','/sdcard/Download']
    require(dest in allowed and remote('test -d '+parent+' && test -w '+parent+' && echo ready')=='ready','Download storage unavailable or locked')
    if recovery:require(' /data ' in remote('cat /proc/mounts'),'Encrypted data is not mounted')
    final=parent+'/'+archive.name
    if remote('if [ -e '+q(final)+' ] || [ -L '+q(final)+' ]; then echo exists; fi')=='exists':
        require(remote('test ! -L '+q(final)+' && sha256sum '+q(final),600).split()[0]==pin,'A different destination file already exists')
        print('Verified existing phone ZIP '+final+' '+pin,flush=True)
        return
    available=int(remote('df -k '+parent+' | tail -1').split()[3])*1024
    require(available>LENGTH+1024**3,'Insufficient phone storage for the verified copy')
    prefix='/.ishtar-v'+str(version)+'.'
    stage=remote('mktemp '+parent+prefix+'XXXXXX')
    require(re.fullmatch(re.escape(parent+prefix)+r'[A-Za-z0-9]{6}',stage),'Unexpected temporary file')
    committed=False
    try:
        print('Copying '+archive.name+' to phone staging storage',flush=True)
        subprocess.run(cmd+['push','-Z',str(archive),stage],check=True)
        require(remote('stat -c %s '+q(stage))==str(LENGTH),'Incomplete phone copy')
        if recovery:remote('chown 1023:1023 '+q(stage)+' && chmod 0660 '+q(stage))
        remote('sync',120)
        require(remote('sha256sum '+q(stage),600).split()[0]==pin,'Phone copy checksum differs')
        remote('test ! -e '+q(final)+' && test ! -L '+q(final)+' && mv -n '+q(stage)+' '+q(final)+' && test ! -e '+q(stage)+' && sync',120)
        committed=True
        require(remote('stat -c %s '+q(final))==str(LENGTH),'Final phone length differs')
        print('Verified on phone '+final+' '+pin,flush=True)
    finally:
        if not committed:
            try:remote('rm -f '+q(stage))
            except (subprocess.SubprocessError,OSError):pass


if __name__=='__main__':copy(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else 17)
