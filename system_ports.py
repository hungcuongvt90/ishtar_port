"""Compact the retained V18 tree with CN IR Remote and the complete Android Auto."""
from pathlib import Path
import json
import subprocess
import sys
import uuid
import hashlib
import stat
import struct
import tempfile
from collections import defaultdict
from checks import require
from images import Image, verify, write_tar
from sign import avbtool, private_key
from update import digest
from framework_ports import BASE_SYSTEM, PINS
from ir_remote import assets, DEST, APK_SHA
import android_auto

TIMESTAMP=1798502400
CAPACITY=5366452224
VBMETA='4dd16f76c273c5188f019758320d3be6492cf355f4bb6b7b39d79e072e00e920'
COMPANIONS={'system_ext':'1e4e78700e9a69eb7dc6873ff2f06e28d7c4e06c04709c68613be6d9206e8acd',
            'product':'0802440682f4e9e47bc9ced72ac081df18cb167922fd3ca607cdd83c30d88774'}


def share_identical_files(tree):
    """Retain every path and byte while hard-linking identical immutable files."""
    candidates=defaultdict(list)
    for path,node in tree.items():
        if stat.S_ISREG(node.mode) and node.size>=65536 and node.override is None:
            key=(node.size,node.mode,node.uid,node.gid,tuple(sorted(node.attrs.items())))
            candidates[key].append((path,node))
    shared={}
    for rows in candidates.values():
        if len({(id(n.image),n.nid) for _,n in rows})<2:continue
        seen={}
        for path,node in sorted(rows):
            data=node.read();pin=hashlib.sha256(data).digest()
            if pin not in seen:seen[pin]=(path,node);continue
            original,reference=seen[pin]
            if reference.image is node.image and reference.nid==node.nid:continue
            require(reference.metadata()==node.metadata() and reference.read()==data,'Exact file sharing '+path)
            tree[path]=reference;shared[path]=original
    return shared


def compose(root, work):
    baseline=Image(root/'v18-final/signed/system.img')
    tree=dict(baseline)
    pins=json.loads((work/'build/verified.json').read_text())
    require(set(pins)==set(PINS),'Complete final framework set')
    changed=[]
    for name in PINS:
        local=work/'build'/(name+'.jar')
        require(digest(local)==pins[name], 'Verified '+name)
        path='/system/framework/'+name+'.jar'
        data=local.read_bytes()
        if tree[path].read()!=data:
            require(name=='framework','Unexpected change to retained services '+name)
            tree[path]=tree[path].changed(data);changed.append(path)
    extra=assets(tree,work/'remote')
    auto=android_auto.assets(tree,work/'android-auto')
    changed.extend(sorted(auto.keys()&baseline.keys()))
    extra.update({p:n for p,n in auto.items() if p not in baseline})
    tree.update(extra);tree.update(auto)
    require(tree.keys()==baseline.keys()|extra.keys(),'No V18 files removed')
    for path,node in baseline.items():
        require(tree[path].metadata()==node.metadata(),'Retained file metadata '+path)
        require(path in changed or tree[path] is node,'Unrelated V18 file replaced '+path)
    android_auto.verify_tree(tree,work/'android-auto')
    shared=share_identical_files(tree)
    (work/'delta-v19.json').write_text(json.dumps({'modified':changed,'added':sorted(extra),'removed':[],
        'preserved_references':{android_auto.BASE:android_auto.BACKUP},'identical_file_sharing':shared},indent=2)+'\n')
    return tree


def verify_signed(root, work, tree=None):
    """Verify a complete signed image, including after an interrupted final check."""
    base=root/'v18-final/signed';dest=work/'signed'
    require(digest(base/'system.img')==BASE_SYSTEM,'Expected verified V18 system')
    require(digest(base/'vbmeta_system.img')==VBMETA,'Expected verified V18 system descriptor')
    if tree is None:tree=compose(root,work)
    system=dest/'system.img';vbmeta=dest/'vbmeta_system.img'
    require(system.stat().st_size==CAPACITY,'System footer at physical partition end')
    with system.open('rb') as stream:
        stream.seek(-64,2);magic,major,minor,data_size,offset,length=struct.unpack('!4s2L3Q28x',stream.read(64))
    require(magic==b'AVBf' and major==1 and 0<data_size<=5324124160
            and data_size<=offset<offset+length<CAPACITY-64,'Complete system AVB footer')
    final=Image(system);verify(tree,final)
    run,read=avbtool(root);key=private_key()
    previous,descriptors=read(base/'vbmeta_system.img');head,new=read(vbmeta)
    require(head.flags==previous.flags and head.rollback_index==previous.rollback_index
            and vbmeta.stat().st_size==4096,'Unchanged AVB flags, rollback level and descriptor size')
    old={d.partition_name:d for d in descriptors};new={d.partition_name:d for d in new}
    require(set(old)==set(new)=={'system','system_ext','product'},'AVB partition set')
    for part in COMPANIONS:
        require(old[part].encode()==new[part].encode(),'Unchanged '+part+' descriptor')
    # avbtool resolves descriptor images beside vbmeta, including retained images.
    with tempfile.TemporaryDirectory(dir=work,prefix='verify-chain-') as folder:
        folder=Path(folder)
        for name in ('system','vbmeta_system'):(folder/(name+'.img')).symlink_to((dest/(name+'.img')).resolve())
        for name,pin in COMPANIONS.items():
            source=root/'global-v4'/(name+'.img')
            require(digest(source)==pin,'Retained '+name+' partition')
            (folder/(name+'.img')).symlink_to(source.resolve())
        run('verify_image','--image',folder/'vbmeta_system.img','--key',key)
        run('verify_image','--image',system)
    subprocess.run([root/'erofs-utils-1.8.6/fsck/fsck.erofs',system],check=True)
    require(hashlib.sha256(final[DEST+'/ConsumerIRApp.apk'].read()).hexdigest()==APK_SHA,'Signed IR APK readback')
    android_auto.verify_tree(final,work/'android-auto')
    pins={'system_a':digest(system),'vbmeta_system_a':digest(vbmeta)}
    (dest/'verified').write_text(pins['system_a']+' '+pins['vbmeta_system_a']+'\n')
    receipt={'images':pins,'base_system':BASE_SYSTEM,'data_size':data_size,'nodes':len(tree),
             'all_contents_and_attributes_verified':True,'removed':[]}
    (work/'system-verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    print('Verified every retained file, IR assets, Android Auto splits, filesystem and AVB chain',flush=True)


def build(root, work):
    base=root/'v18-final/signed'
    require(digest(base/'system.img')==BASE_SYSTEM,'Expected verified V18 system')
    require(digest(base/'vbmeta_system.img')==VBMETA,'Expected verified V18 system descriptor')
    tree=compose(root,work)
    dest=work/'signed';dest.mkdir()
    system=dest/'system.img';vbmeta=dest/'vbmeta_system.img'
    mkfs=root/'erofs-utils-1.8.6/mkfs/mkfs.erofs'
    # A full compact rebuild drops obsolete storage extents, not live files.
    command=[mkfs,'--quiet','--tar=f','-U',str(uuid.uuid5(uuid.NAMESPACE_DNS,'ishtar.global.v19')),
             '-T'+str(TIMESTAMP),'-b4096','-zlz4hc,9','-C4096',system]
    with subprocess.Popen(command,stdin=subprocess.PIPE) as child:
        with child.stdin as pipe:write_tar(tree,pipe,TIMESTAMP)
        require(child.wait()==0,'Full EROFS compaction failed')
    data_size=system.stat().st_size
    require(data_size<=5324124160,'System partition too small for retained files, IR and Android Auto')
    print('Compacted EROFS bytes',data_size,'while retaining',len(tree),'nodes',flush=True)
    verify(tree,Image(system))
    run,read=avbtool(root)
    previous,descriptors=read(base/'vbmeta_system.img')
    key=private_key()
    run('extract_public_key','--key',key,'--output',dest/'public.bin')
    require((dest/'public.bin').read_bytes() in (base/'vbmeta_system.img').read_bytes(),'Same development signing key')
    run('add_hashtree_footer','--image',system,'--partition_name','system','--hash_algorithm','sha256',
        '--do_not_generate_fec','--partition_size',CAPACITY)
    args=['--include_descriptors_from_image',system]
    for part,pin in COMPANIONS.items():
        source=root/'global-v4'/(part+'.img')
        require(digest(source)==pin,'Retained '+part+' partition')
        args+=['--include_descriptors_from_image',source]
    run('make_vbmeta_image','--algorithm','SHA256_RSA2048','--key',key,
        '--rollback_index',previous.rollback_index,'--output',vbmeta,'--padding_size',4096,*args)
    verify_signed(root,work,tree)


if __name__=='__main__':
    if sys.argv[1]=='--verify-signed':verify_signed(*map(Path,sys.argv[2:]))
    else:build(*map(Path,sys.argv[1:]))
