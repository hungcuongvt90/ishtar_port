"""Rebuild the verified V13 EROFS image with the V14 framework and sign its descriptors."""
from pathlib import Path
import os
import subprocess
import sys
from checks import require
from images import Image, verify, write_tar
from framework_base import SERVICES
from sign import avbtool, clone, private_key
from update import digest

BASE = {'system':'f09e61a4347063c2977d876bd2f967e14047586dad3d1b08adc04512278d0d31',
        'system_ext':'1e4e78700e9a69eb7dc6873ff2f06e28d7c4e06c04709c68613be6d9206e8acd',
        'product':'0802440682f4e9e47bc9ced72ac081df18cb167922fd3ca607cdd83c30d88774',
        'vbmeta_system':'b67a37d831e9594251359af0deaaff5de00d0226c7d5624f202590db39d28768'}
JAR='/system/framework/services.jar'


def build(work, output):
    run, read = avbtool(work)
    source = work/'fpfix-manual/fixed-global'
    base = {p: (source if p in ('system','vbmeta_system') else work/'global-v4')/(p+'.img') for p in BASE}
    for name, path in base.items():
        require(digest(path)==BASE[name], 'Unexpected '+str(path))
    jar=output/'gl/framework/services.jar'
    require(digest(jar)==SERVICES, 'Unexpected services.jar')
    dest=output/'signed'
    dest.mkdir()
    sysimg=dest/'system.img'
    vb=dest/'vbmeta_system.img'
    prev, desc=read(base['vbmeta_system'])
    key=private_key()
    run('extract_public_key','--key',key,'--output',dest/'public.bin')
    require((dest/'public.bin').read_bytes() in base['vbmeta_system'].read_bytes(), 'V13 development key mismatch')
    for p in ('system_ext','product'):
        (dest/(p+'.img')).symlink_to(base[p].resolve())
    data_size=next(d.image_size for d in desc if d.partition_name=='system')
    tree=Image(base['system'])
    tree[JAR]=tree[JAR].changed(jar.read_bytes())
    clone(base['system'],sysimg)
    os.truncate(sysimg,data_size)
    print('Updating services.jar',flush=True)
    changed={p:tree[p] for p in ['/', '/system', '/system/framework', JAR]}
    with subprocess.Popen(['mkfs.erofs','--incremental=data','--tar=f','-T1230768000','-b4096','-zlz4hc,9','-C4096',str(sysimg)],stdin=subprocess.PIPE) as proc:
        with proc.stdin as pipe:
            write_tar(changed,pipe)
        require(proc.wait()==0,'Incremental EROFS build failed')
    print('Checking all files and attributes',sysimg.stat().st_size,flush=True)
    verify(tree,Image(sysimg))
    run('add_hashtree_footer','--image',sysimg,'--partition_name','system','--hash_algorithm','sha256',
        '--do_not_generate_fec','--partition_size',base['system'].stat().st_size)
    args=[]
    for p in ('system','system_ext','product'):
        args.extend(['--include_descriptors_from_image',dest/(p+'.img')])
    run('make_vbmeta_image','--algorithm','SHA256_RSA2048','--key',key,'--rollback_index',prev.rollback_index,
        '--output',vb,'--padding_size',4096,*args)
    head, descriptors=read(vb)
    require(head.flags==prev.flags and head.rollback_index==prev.rollback_index and vb.stat().st_size==4096,'vbmeta_system metadata')
    require({d.partition_name for d in descriptors}=={'system','system_ext','product'}, 'descriptor names')
    run('verify_image','--image',vb,'--key',key)
    run('verify_image','--image',sysimg)
    subprocess.run([work/'erofs-utils-1.8.6/fsck/fsck.erofs',sysimg],check=True)
    require(Image(sysimg)[JAR].read()==jar.read_bytes(), 'final JAR')
    (dest/'verified').write_text(digest(sysimg)+' '+digest(vb)+chr(10))
    print('Signed and verified',dest)

if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
