"""Sign CN's fourteen concrete images for the existing Skyward logical layout."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import zipfile

from checks import require
from images import Image
from sign import avbtool, private_key, clone, BOOT, SYSTEM, HARDWARE
from superimg import Original, copy_range
from update import digest
from recovery_verified import TARGETS
from recovery_ports import V18, LENGTH
from recovery_pack import read_manifest, FULL_PHYSICAL_IMAGES

RECOVERY='skyward-src/recovery/skyward-v0.5.2-ishtar-coloros17-legacy-lz4fix.img'
RECOVERY_SHA='2fc9e0c0d7910b2191b165f4195dcde608cada7b13074f19b563d922b006162c'
DONOR='ColorOS_17_China_PMA110_GMS_for_ishtar_v1.0.zip'


def prefix_digest(path,length):
    pin=hashlib.sha256()
    with path.open('rb') as stream:
        while length:
            data=stream.read(min(length,4<<20));require(bool(data),'Short image '+str(path))
            pin.update(data);length-=len(data)
    return pin.hexdigest()


def capacities(template):
    require(template.stat().st_size==LENGTH and digest(template)==V18,'Audited Skyward V18 layout source')
    with zipfile.ZipFile(template) as archive:rows=read_manifest(archive.read('manifest'))
    require(list(rows)==['helper']+[p+'_a' for p in TARGETS],'Fourteen Skyward targets')
    return {name:rows[name+'_a'][1] for name in TARGETS}


def build(root,base,work,template):
    sizes=capacities(template);run,read=avbtool(root);key=private_key()
    out=work/'signed';out.mkdir()
    system_receipt=json.loads((work/'raw-system-verified.json').read_text())
    require(system_receipt['all_paths_contents_and_metadata_verified'] and
            digest(work/'raw/system.img')==system_receipt['sha256'],'CN system tree verification')
    aux=json.loads((work/'auxiliary-verified.json').read_text())
    require(set(aux)=={'product','system_ext','vendor','odm'},'All four concrete CN auxiliary images')
    for name,row in aux.items():
        require(row['all_paths_contents_and_metadata_verified'] and digest(work/'raw'/(name+'.img'))==row['sha256'],
                'Verified CN auxiliary '+name)
    donor=Original(Path(DONOR));prior=work/'avb-input';prior.mkdir()
    with zipfile.ZipFile(donor.path) as archive:
        for name in ('vbmeta','vbmeta_system'):
            (prior/(name+'.img')).write_bytes(archive.read('images/'+name+'.img'))
        for name in BOOT:
            with archive.open('images/'+name+'.img') as src,(out/(name+'.img')).open('wb') as dst:
                __import__('shutil').copyfileobj(src,dst,4<<20)
            run('resize_image','--image',out/(name+'.img'),'--partition_size',sizes[name])
            run('verify_image','--image',out/(name+'.img'))
    main,chains=read(prior/'vbmeta.img');previous,_=read(prior/'vbmeta_system.img')
    chains={d.partition_name:d for d in chains if hasattr(d,'public_key')}
    require(set(chains)=={'recovery','vbmeta_system'},'CN AVB chain names')
    for name in ('vendor_dlkm','system_dlkm'):
        start,length=donor.parts[name]
        with donor.path.open('rb') as src,(out/(name+'.img')).open('wb') as dst:
            src.seek(donor.base+start);copy_range(src,dst,length)
        if length!=sizes[name]:run('resize_image','--image',out/(name+'.img'),'--partition_size',sizes[name])
        run('verify_image','--image',out/(name+'.img'))
    for name in (*SYSTEM,'vendor','odm'):
        raw=work/'raw'/(name+'.img');target=out/(name+'.img')
        clone(raw,target)
        run('add_hashtree_footer','--image',target,'--partition_name',name,'--hash_algorithm','sha256',
            '--do_not_generate_fec','--partition_size',sizes[name])
        require(prefix_digest(target,raw.stat().st_size)==digest(raw),'CN signed data matches raw '+name)
    recovery=Path(RECOVERY);require(digest(recovery)==RECOVERY_SHA,'Pinned compatible Skyward recovery')
    clone(recovery,out/'recovery.img')
    _,descriptors=read(recovery)
    descriptor,=[d for d in descriptors if getattr(d,'partition_name',None)=='recovery']
    recovery_payload=prefix_digest(recovery,descriptor.image_size)
    run('erase_footer','--image',out/'recovery.img')
    run('add_hash_footer','--image',out/'recovery.img','--partition_name','recovery',
        '--partition_size',sizes['recovery'],'--algorithm','SHA256_RSA2048','--key',key,
        '--rollback_index','1','--hash_algorithm','sha256','--salt',descriptor.salt.hex())
    require(prefix_digest(out/'recovery.img',descriptor.image_size)==recovery_payload,'Skyward recovery payload unchanged')
    run('extract_public_key','--key',key,'--output',out/'development.avbpubkey')
    def make(name,parts,index,extra=()):
        args=[]
        for part in parts:args+=['--include_descriptors_from_image',out/(part+'.img')]
        run('make_vbmeta_image','--algorithm','SHA256_RSA2048','--key',key,'--rollback_index',index,
            '--output',out/(name+'.img'),'--padding_size',sizes[name],*args,*extra)
        header,_=read(out/(name+'.img'))
        require(header.flags==0 and header.rollback_index==index,'CN AVB header '+name)
    make('vbmeta_system',SYSTEM,previous.rollback_index)
    labels=[name+':'+str(chains[name].rollback_index_location)+':'+str(out/'development.avbpubkey')
            for name in ('recovery','vbmeta_system')]
    make('vbmeta',BOOT+HARDWARE,main.rollback_index,[v for label in labels for v in ('--chain_partition',label)])
    run('verify_image','--image',out/'vbmeta.img','--key',key,'--follow_chain_partitions',
        *[v for label in labels for v in ('--expected_chain_partition',label)])
    run('verify_image','--image',out/'vbmeta_system.img','--key',key)
    hashes={}
    for name in TARGETS:
        image=out/(name+'.img');require(image.stat().st_size==sizes[name],'Exact Skyward capacity '+name)
        if name+'_a' in FULL_PHYSICAL_IMAGES:
            with image.open('rb') as stream:stream.seek(-64,2);require(stream.read(4)==b'AVBf','Physical footer '+name)
        hashes[name+'_a']=digest(image)
    receipt={'images':hashes,'sizes':sizes,'source_donor':DONOR,'template_sha256':V18,
             'raw_system_sha256':system_receipt['sha256'],'auxiliary_receipt_sha256':digest(work/'auxiliary-verified.json'),
             'gms_receipt_sha256':digest(work/'gms-verified.json'),'recovery_payload_unchanged':True,
             'avb_flags':0,'rollback_index':{'vbmeta':main.rollback_index,'vbmeta_system':previous.rollback_index,'recovery':1}}
    (work/'system-verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    print('Verified all fourteen CN images, exact capacities and the complete signed AVB chain',flush=True)


if __name__=='__main__':build(*map(Path,sys.argv[1:]))
