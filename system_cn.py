"""Compose the PMA120 CN port from its own donors and retain every R8 path."""
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import os
import stat
import subprocess
import sys
import uuid

import color
from checks import require
from images import Image, verify, write_tar
from superimg import Original
from update import digest
from system_display import properties, features
from sensor_config import PANEL, CONFIG, CURVE, brightness, curves
from framework_ports import source_pins
from system_ports import share_identical_files, TIMESTAMP
import android_auto
import framework_cn
import ir_remote

CLUSTER=16384


def compact(root, tree, target):
    require(not target.exists(), 'Fresh CN image '+str(target))
    command=[root/'erofs-utils-1.8.6/mkfs/mkfs.erofs','--quiet','--tar=f',
             '-U',str(uuid.uuid5(uuid.NAMESPACE_DNS,'ishtar.cn.v19.'+target.stem)),
             '-T'+str(TIMESTAMP),'-b4096','-zlz4hc,9','-C'+str(CLUSTER),target]
    with subprocess.Popen(command,stdin=subprocess.PIPE) as child:
        with child.stdin as pipe:write_tar(tree,pipe,TIMESTAMP)
        require(child.wait()==0,'CN EROFS compaction '+target.name)
    verify(tree,Image(target))
    subprocess.run([root/'erofs-utils-1.8.6/fsck/fsck.erofs',target],check=True)
    print('Verified CN',target.name,target.stat().st_size,'bytes',len(tree),'nodes',flush=True)


def remote_assets(tree,folder):
    """Keep CN's existing signed APK at its original path and supply its libs."""
    require(ir_remote.DEST not in tree,'No duplicate installed IR app')
    origin=ir_remote.ORIGIN
    apk=origin+'/ConsumerIRApp.apk'
    require(hashlib.sha256(tree[apk].read()).hexdigest()==ir_remote.APK_SHA,'Original CN IR client')
    pending=ir_remote.assets(tree,folder)
    added={}
    for path,node in pending.items():
        target=origin+path.removeprefix(ir_remote.DEST)
        if target in tree:
            require(tree[target].metadata()==node.metadata() and
                    (stat.S_ISDIR(node.mode) or tree[target].read()==node.read()),
                    'Retain existing CN IR file '+target)
        else:added[target]=node
    require({p for p in tree if p.endswith('/ConsumerIRApp.apk')}=={apk},'Unique CN IR APK')
    return added


def apply_ports(tree,base,work):
    baseline=dict(tree);changed=set();relocated={}
    def put(path,data,template=None):
        node=tree.get(path,template)
        require(node is not None,'File metadata template '+path)
        tree[path]=node.changed(data);changed.add(path)
    pins=json.loads((work/'build/verified.json').read_text())
    require(set(pins)==set(framework_cn.SOURCE),'Complete CN framework set')
    for name,pin in pins.items():
        local=work/'build'/(name+'.jar');path='/system/framework/'+name+'.jar'
        require(digest(local)==pin,'Audited CN framework '+name)
        if tree[path].read()!=local.read_bytes():
            put(path,local.read_bytes())
            for suffix in ('.fsv_meta',):
                stale=path+suffix
                if stale in tree:
                    backup=stale+'.reference'
                    require(backup not in tree,'Unused stale metadata reference')
                    tree[backup]=tree.pop(stale);relocated[stale]=backup
    # R8 normalized both CN selectors to the same native five-choice list.
    for path in ('/my_product/build.prop','/system/build.prop'):
        put(path,properties(tree[path].read(),path.startswith('/my_product')))
    display='/my_product/etc/permissions/oplus.product.display_features.xml'
    put(display,features(tree[display].read()))
    panel=Image(base/'mi/product.img')[PANEL].read()
    default=Image(base/'cn/packed/system_ext.img')['/etc/display_brightness_config_default.xml'].read()
    config=brightness(default,panel);curve=curves(tree[CURVE].read(),panel)
    put(CONFIG,config,tree[CURVE]);put(CURVE,curve)
    (work/'config').mkdir()
    for path,data in ((CONFIG,config),(CURVE,curve)):(work/'config'/Path(path).name).write_bytes(data)
    tree.update(remote_assets(tree,work/'remote'))
    tree.update(android_auto.assets(tree,work/'android-auto'))
    android_auto.verify_tree(tree,work/'android-auto')
    require(tree.keys()==(baseline.keys()-relocated.keys())|(tree.keys()-baseline.keys()),'CN path accounting')
    for path,node in baseline.items():
        target=relocated.get(path,path)
        require(tree[target].metadata()==node.metadata(),'Retained CN metadata '+path)
        if path not in changed and path!=android_auto.BASE:
            require(tree[target] is node,'Unrelated CN path changed '+path)
    for source,target in relocated.items():
        require(tree[target].read()==baseline[source].read(),'Stale metadata retained byte-identically')
    sharing=share_identical_files(tree)
    delta={'modified':sorted(changed|{android_auto.BASE}),
           'added':sorted(tree.keys()-baseline.keys()),'relocated':relocated,'removed':[],
           'retained_ir_apk':ir_remote.ORIGIN+'/ConsumerIRApp.apk',
           'preserved_references':{android_auto.BASE:android_auto.BACKUP},'identical_file_sharing':sharing}
    (work/'delta-cn-v19.json').write_text(json.dumps(delta,sort_keys=True,indent=2)+'\n')
    return tree


def auxiliary(root,base,work):
    work.mkdir(parents=True,exist_ok=True);(work/'raw').mkdir(exist_ok=True)
    receipt_path=work/'auxiliary-verified.json'
    receipt=json.loads(receipt_path.read_text()) if receipt_path.exists() else {}
    for name,source in (('product',base/'cn/packed/product.img'),('vendor',base/'cn-vendor.img'),
                        ('odm',base/'odm.img'),('system_ext',base/'cn/packed/system_ext.img')):
        target=work/'raw'/(name+'.img')
        if name in receipt:
            row=receipt[name]
            require(row['source_sha256']==digest(source) and row['sha256']==digest(target)
                    and row['all_paths_contents_and_metadata_verified'],'Retained CN auxiliary verification '+name)
            continue
        tree=Image(source);sharing=share_identical_files(tree);compact(root,tree,target)
        receipt[name]={'source':str(source),'source_sha256':digest(source),'sha256':digest(target),
                      'nodes':len(tree),'size':target.stat().st_size,
                      'all_paths_contents_and_metadata_verified':True,'sharing':sharing}
        receipt_path.write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')


def build(root,base,work,serial):
    pins=source_pins()
    work.mkdir(parents=True,exist_ok=True);(work/'raw').mkdir(exist_ok=True)
    tree=Image(base/'cn/system.img');old=Original(Path(color.BASE['cn'])).image('system')
    color.system(tree,old,base,'cn')
    print('Composed actual PMA120 CN R8 system',len(tree),'nodes',flush=True)
    framework_cn.build(tree,Path(color.BASE['cn']),work/'build')
    ir_remote.prepare(root,work)
    android_auto.prepare(root,work,tree)
    tree=apply_ports(tree,base,work)
    subprocess.run(['sh',Path(__file__).with_name('probe_ports.sh'),work.resolve(),serial],
                   cwd=Path(__file__).resolve().parents[1],check=True,
                   env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parent)))
    from cn_gms import verify as verify_gms
    verify_gms(tree,Image(base/'cn/packed/product.img'),Image(base/'cn/packed/system_ext.img'),
               old,Image(base/'gl/my_product.img'),work,Image(base/'cn-vendor.img'))
    expected={path:{'sha256':hashlib.sha256(node.read()).hexdigest() if not stat.S_ISDIR(node.mode) else None,
                    'mode':node.mode,'uid':node.uid,'gid':node.gid,
                    'attrs':{k:v.hex() for k,v in node.attrs.items()}} for path,node in tree.items()}
    (work/'expected-system.json').write_text(json.dumps(expected,sort_keys=True)+'\n')
    compact(root,tree,work/'raw/system.img')
    require(source_pins()==pins,'CN sources changed during image build')
    receipt={'sha256':digest(work/'raw/system.img'),'nodes':len(tree),'cluster':CLUSTER,
             'all_paths_contents_and_metadata_verified':True,'source_pins':pins,
             'expected_tree_sha256':digest(work/'expected-system.json')}
    (work/'raw-system-verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')


if __name__=='__main__':
    if sys.argv[1]=='--auxiliary':auxiliary(*map(Path,sys.argv[2:]))
    else:build(*map(Path,sys.argv[1:4]),sys.argv[4])
