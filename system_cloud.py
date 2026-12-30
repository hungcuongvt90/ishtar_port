"""Compose and compact Global V19 or the concrete CN donor, preserving all files."""
from dataclasses import replace
from pathlib import Path
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import uuid
import zipfile
import color
from checks import require
from images import Image,verify,write_tar
from sign import avbtool,private_key,clone
from superimg import Original
from update import digest
from framework_ports import source_pins
from system_ports import share_identical_files,TIMESTAMP,COMPANIONS
from verify_cloud import check_probe
import android_auto
import system_cn
import cn_gms
import photos
import permission_overlay

GLOBAL={'system':'fb803d1e0214aed468e7b0323892f4ae533ad5137513c5a7686cf30517215015',
        'vbmeta_system':'a868d30e30f2d144b2b32b9f64dfb9c1c1a2b9d753a6d4b492f50abba28e0703'}
CLUSTER=16384
CN_CLOUD='/my_stock/app/CloudService/CloudService.apk'
CN_CLOUD_SHA='6132b43926152116bfd7d6b5e6ab7734581b110c6301cba851f1859fdfbefb89'

def cloud_receipt(tree):
    data=tree[CN_CLOUD].read()
    require(hashlib.sha256(data).hexdigest()==CN_CLOUD_SHA,'Exact signed CN Cloud client used by the runtime restore probe')
    with zipfile.ZipFile(io.BytesIO(data)) as apk:
        raw=apk.read('assets/fullback_opt_config.json');config=json.loads(raw)
    modules=[module for opt in config['opts'] for module in opt['moduleList']]
    require(len(config['opts'])==13 and len(modules)==23,'Native CN backup and restore categories retained')
    names={module['name'] for module in modules}
    require({'full_third_apps','full_sys_contact','full_sys_call','full_sys_sms','full_sys_system_setting'}<=names,
            'Core restore categories present in the packaged signed client')
    find='/my_stock/priv-app/FindMyPhone/FindMyPhone.apk'
    require(hashlib.sha256(tree[find].read()).hexdigest()==
            'e6445343b40473763d6b2bb8cee5b7f89ae24fc188eb29e8dda2d334bda1af82',
            'Find My package retained while hiding unsupported UI')
    return {'cloud_apk_sha256':CN_CLOUD_SHA,'native_restore_rules_sha256':hashlib.sha256(raw).hexdigest(),
             'groups':len(config['opts']),'modules':len(modules),'find_my_package_preserved':True,
             'account_and_restore_security_unchanged':True,'cloud_restore_backend_tested':False}

def verify_cloud(tree,work):
    (work/'cloud-compatibility.json').write_text(json.dumps(cloud_receipt(tree),sort_keys=True,indent=2)+'\n')
    print('Verified packaged native CN Cloud restore client and all 23 original modules',flush=True)

def compact(root,tree,target,identity):
    require(not target.exists(),'Fresh V20 image '+str(target))
    command=[root/'erofs-utils-1.8.6/mkfs/mkfs.erofs','--quiet','--tar=f',
      '-U',str(uuid.uuid5(uuid.NAMESPACE_DNS,identity)),'-T'+str(TIMESTAMP),
      '-b4096','-zlz4hc,9','-C'+str(CLUSTER),target]
    with subprocess.Popen(command,stdin=subprocess.PIPE) as child:
        with child.stdin as pipe:write_tar(tree,pipe,TIMESTAMP)
        require(child.wait()==0,'V20 EROFS compaction '+target.name)
    verify(tree,Image(target))
    subprocess.run([root/'erofs-utils-1.8.6/fsck/fsck.erofs',target],check=True)
    print('Verified every path, byte and attribute:',target.name,target.stat().st_size,'bytes,',len(tree),'nodes',flush=True)

def expected(tree,path):
    rows={p:{'sha256':None if stat.S_ISDIR(n.mode) else hashlib.sha256(n.read()).hexdigest(),
             'mode':n.mode,'uid':n.uid,'gid':n.gid,'attrs':{k:v.hex() for k,v in n.attrs.items()}} for p,n in tree.items()}
    path.write_text(json.dumps(rows,sort_keys=True)+'\n')

def update_jars(tree,work):
    pins=json.loads((work/'build/verified.json').read_text());changed=[];relocated={}
    require(set(pins)=={'framework','services','oplus-services','telephony-common'},'Complete V20 framework set')
    for name,pin in pins.items():
        local=work/'build'/(name+'.jar');path='/system/framework/'+name+'.jar'
        require(digest(local)==pin,'Verified V20 JAR '+name)
        if tree[path].read()==local.read_bytes():continue
        tree[path]=tree[path].changed(local.read_bytes());changed.append(path)
        stale=path+'.fsv_meta'
        if stale in tree:
            backup=stale+'.reference';require(backup not in tree,'Unused metadata reference '+backup)
            tree[backup]=tree.pop(stale);relocated[stale]=backup
    return changed,relocated

def global_tree(root,work):
    base=root/'v19-final-complete/signed'
    require(all(digest(base/(n+'.img'))==p for n,p in GLOBAL.items()),'Verified Global V19 input images')
    baseline=Image(base/'system.img');tree=dict(baseline)
    changed,relocated=update_jars(tree,work)
    extra=photos.assets(tree,work/'photos');tree.update(extra)
    for path,node in baseline.items():
        final=relocated.get(path,path)
        require(tree[final].metadata()==node.metadata(),'Retained V19 metadata '+path)
        if path not in changed:require(tree[final] is node,'Unrelated V19 change '+path)
    require(tree.keys()==(baseline.keys()-relocated.keys())|set(relocated.values())|extra.keys(),'Global path accounting')
    android_auto.verify_tree(tree,work/'android-auto');photos.verify_tree(tree,work/'photos')
    sharing=share_identical_files(tree)
    (work/'delta-v20.json').write_text(json.dumps({'baseline':'verified Global V19','modified':changed,
        'relocated':relocated,'added':sorted(extra),'removed':[],'identical_file_sharing':sharing},indent=2)+'\n')
    return tree

def sign_global(root,work,trees,template):
    from recovery_pack import read_manifest
    import zipfile
    with zipfile.ZipFile(template) as z:sizes={k[:-2]:v[1] for k,v in read_manifest(z.read('manifest')).items() if k.endswith('_a')}
    run,read=avbtool(root);key=private_key();out=work/'signed';out.mkdir()
    base=root/'v19-final-complete/signed';prior,descriptors=read(base/'vbmeta_system.img')
    for name in ('system','system_ext'):
        raw=work/'raw'/(name+'.img');target=out/(name+'.img');clone(raw,target)
        run('add_hashtree_footer','--image',target,'--partition_name',name,'--hash_algorithm','sha256',
            '--do_not_generate_fec','--partition_size',sizes[name])
        verify(trees[name],Image(target));run('verify_image','--image',target)
    product=root/'global-v4/product.img';require(digest(product)==COMPANIONS['product'],'Unchanged Global product')
    (out/'product.img').symlink_to(product.resolve())
    run('extract_public_key','--key',key,'--output',out/'public.bin')
    require((out/'public.bin').read_bytes() in (base/'vbmeta_system.img').read_bytes(),'Retained development AVB key')
    args=[]
    for name in ('system','system_ext','product'):args+=['--include_descriptors_from_image',out/(name+'.img')]
    run('make_vbmeta_image','--algorithm','SHA256_RSA2048','--key',key,'--rollback_index',prior.rollback_index,
        '--output',out/'vbmeta_system.img','--padding_size',sizes['vbmeta_system'],*args)
    head,new=read(out/'vbmeta_system.img');old={d.partition_name:d for d in descriptors};new={d.partition_name:d for d in new}
    require(head.flags==prior.flags==0 and head.rollback_index==prior.rollback_index and set(new)==set(old)=={'system','system_ext','product'},'Global AVB levels and partition set')
    require(old['product'].encode()==new['product'].encode(),'Unchanged product descriptor')
    run('verify_image','--image',out/'vbmeta_system.img','--key',key)
    hashes={name+'_a':digest(out/(name+'.img')) for name in ('system','system_ext','vbmeta_system')}
    require(all((out/(n[:-2]+'.img')).stat().st_size==sizes[n[:-2]] for n in hashes),'Global exact physical image capacities')
    receipt={'images':hashes,'base_system':GLOBAL['system'],'all_contents_and_attributes_verified':True,
        'nodes':{n:len(t) for n,t in trees.items()},'removed':[],'cluster':CLUSTER,
        'permission_logic_unchanged':True,'photos_receipt_sha256':digest(work/'photos/verified.json'),
        'permission_overlay_receipt_sha256':digest(work/'permission-overlay/verified.json')}
    (work/'system-verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')

def build_global(root,work,template):
    pins=source_pins();check_probe(work);raw=work/'raw';raw.mkdir()
    tree=global_tree(root,work);verify_cloud(tree,work);expected(tree,work/'expected-system.json')
    ext=Image(root/'global-v4/system_ext.img');require(digest(root/'global-v4/system_ext.img')==COMPANIONS['system_ext'],'Verified Global system_ext')
    extras=permission_overlay.assets(ext,work/'permission-overlay');ext.update(extras)
    permission_overlay.verify_tree(ext,work/'permission-overlay');expected(ext,work/'expected-system_ext.json')
    compact(root,tree,raw/'system.img','ishtar.gl.v20.system')
    compact(root,ext,raw/'system_ext.img','ishtar.gl.v20.system_ext')
    sign_global(root,work,{'system':tree,'system_ext':ext},template)
    require(source_pins()==pins,'Source changed during V20 Global image build')

def build_cn(root,base,work):
    pins=source_pins();check_probe(work);raw=work/'raw';raw.mkdir(exist_ok=True)
    tree=Image(base/'cn/system.img');old=Original(Path(color.BASE['cn'])).image('system');color.system(tree,old,base,'cn')
    tree=system_cn.apply_ports(tree,base,work)
    verify_cloud(tree,work)
    extra=photos.assets(tree,work/'photos');tree.update(extra);photos.verify_tree(tree,work/'photos');share_identical_files(tree)
    cn_gms.verify(tree,Image(base/'cn/packed/product.img'),Image(base/'cn/packed/system_ext.img'),old,
        Image(base/'gl/my_product.img'),work,Image(base/'cn-vendor.img'))
    expected(tree,work/'expected-system.json')
    compact(root,tree,raw/'system.img','ishtar.cn.v20.system')
    require(source_pins()==pins,'Source changed during V20 CN image build')
    (work/'raw-system-verified.json').write_text(json.dumps({'sha256':digest(raw/'system.img'),'nodes':len(tree),'cluster':CLUSTER,
        'all_paths_contents_and_metadata_verified':True,'source_pins':pins,'expected_tree_sha256':digest(work/'expected-system.json'),
        'photos_receipt_sha256':digest(work/'photos/verified.json'),'added_v20':sorted(extra)},sort_keys=True,indent=2)+'\n')

if __name__=='__main__':
    if sys.argv[1]=='gl':build_global(*map(Path,sys.argv[2:]))
    elif sys.argv[1]=='cn':build_cn(*map(Path,sys.argv[2:]))
