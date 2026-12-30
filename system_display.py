"""Compose selected signed CN applications and V16 framework changes with Global V15."""
from pathlib import Path, PurePosixPath
import io, os, re, sys, subprocess, zipfile, stat
import xml.etree.ElementTree as ET
from system_base import BASE, JAR
from checks import require
from images import Image, verify, write_tar
from ishtar_display import DISPLAY, PRODUCT, SWITCH
from framework_base import sdk, sha, SERVICES
from sign import avbtool, private_key
from update import digest

STOCK='/my_stock/priv-app/'
FIND=STOCK+'FindMyPhone'
APPS='/my_stock/etc/extension/com.oplus.app-features.xml'
PERMS='/my_stock/etc/permissions/privapp-permissions-oplus.xml'
FW='/system/framework/framework.jar'
LOW=(360,390,420,450,480)
HIGH=(480,520,560,600,640)
OEM='159e6f37c336f2f41272542dbc1dc85721dd567ed4ac68ac13f2e43003ce0dce'
OPLUS='c9305ee38a28e5ee0e469b7f66164af4dc680d6141b8f56a090e6de25578b651'
CLOUD='03c89daffa92c8084821603398f748fd2ff7d02964894684c1200010e12203c7'
GL15='277b663ef8b15e23be9865101aec3282a44a552326180877ce69103964077397'
SIGNED={
 '/my_stock/app/CloudService/CloudService.apk':('6132b43926152116bfd7d6b5e6ab7734581b110c6301cba851f1859fdfbefb89',CLOUD,'com.heytap.cloud',110030),
 STOCK+'AIUnit/AIUnit.apk':('f970539a5dca2728e9354db92bf18aa1f13d1823cb54e9ad816797375dcae7dd',OPLUS,'com.oplus.aiunit',1700039),
 STOCK+'BlackListApp/BlackListApp.apk':('19892c06cdb274000027ea237c67cd5d0473c8af34e940b2c1f75055d6c7fb5d',OPLUS,'com.oplus.blacklistapp',17035000),
 FIND+'/FindMyPhone.apk':('e6445343b40473763d6b2bb8cee5b7f89ae24fc188eb29e8dda2d334bda1af82',OEM,'com.coloros.findmyphone',100012),
 STOCK+'OppoGallery2/OppoGallery2.apk':('bd6096eed044b17183e6d5ccc91fb9865364ac66268baae2cf5999813753c1f0',OEM,'com.coloros.gallery3d',17031012)}
LIBS={'libaiunit_base_jni.so':'d5cf162c714cd32f73c4fa88e7f7fd0148567c10bd5d8afce15f96de6f8e8645',
      'libaiunit_framework.so':'0fa16449a05ade3a57d19d7e0ee6bded5f25b5e79291e9c3eb62aa2e4b46c977',
      'libaiunit_framework_jni.so':'157e2f890b65ed0de71c51ceb345b360f0904611bba33506276d6061bc45c0b8'}


def once(data,before,after):
    require(data.count(before)==1,'Expected one '+repr(before))
    return data.replace(before,after)


def properties(data,product):
    pairs={'ro.sf.lcd_density':('640','560')}
    if product:
        pairs.update({'ro.oplus.density.fhd_default':('640','420'),'ro.oplus.density.qhd_default':('640','560')})
        for name,values in [('fdh',LOW),('qdh',HIGH)]:
            pairs['ro.density.screenzoom.'+name]=('500,560,640,680,720',','.join(map(str,values)))
        require(b'ro.oplus.resolution.high=1440,3200' in data and b'ro.oplus.resolution.low=1080,2400' in data,'Panel bounds')
    else:pairs['ro.boot.lcd_density']=('640','560')
    for name,(old,new) in pairs.items():
        anchor=(name+'='+old).encode()
        require([l for l in data.splitlines() if l.startswith((name+'=').encode())]==[anchor],name)
        data=once(data,anchor,(name+'='+new).encode())
    return data


def features(data):
    root=ET.fromstring(data)
    names={n.get('name') for n in root.iter('oplus-feature')}
    require('oplus.software.display.resolution_switch_disableauto_support' not in names,'Auto disabled')
    anchor=b'<oplus-feature name="oplus.software.app_resolution_switch" />'
    for k in (SWITCH,b'oplus.software.display.wm_size_resolution_switch_support'):
        require(k.decode() not in names,'Unexpected resolution defaults')
        data=once(data,anchor,b'<oplus-feature name="'+k+b'" />'+bytes([13,10])+b'    '+anchor)
    ET.fromstring(data)
    return data


def app_features(data):
    anchor=b'<app_feature name="os.graphic.gallery.photoeditor.aibesttake" args="int:1"/>'
    keys=['os.graphic.gallery.photoeditor.'+k for k in ('ai_retoucher','ailighting','eliminate_pen')]
    keys.append('oplus.software.quick_lunch_app_by_chop')
    for key in keys:
        require(key.encode() not in data,key)
        data=once(data,anchor,anchor+bytes([10,9])+('<app_feature name="'+key+'" args="boolean:true"/>').encode())
    ET.fromstring(data)
    return data


def permissions(data,cn):
    for pkg,values in [('com.coloros.findmyphone',['STATUS_BAR','READ_PRECISE_PHONE_STATE']),('com.coloros.gallery3d',['GET_APP_OPS_STATS'])]:
        selector='.//privapp-permissions[@package="'+pkg+'"]'
        refs=set()
        for suffix in ['','-products','-product']:
            xml=ET.fromstring(cn[PERMS.replace('.xml',suffix+'.xml')].read())
            refs.update(n.get('name') for n in xml.findall(selector+'/permission'))
        anchor=('<privapp-permissions package="'+pkg+'">').encode()
        for v in values:
            key='android.permission.'+v
            require(key in refs and ET.fromstring(data).find(selector+'/permission[@name="'+key+'"]') is None,'CN permission '+v)
            data=once(data,anchor,anchor+bytes([13,10])+('        <permission name="'+key+'"/>').encode())
    ET.fromstring(data)
    return data


def app_check(path,node,folder):
    pin,certificate,package,version=SIGNED[path]
    local=folder/('cn-'+(package if package in ('com.heytap.cloud','com.oplus.blacklistapp') else PurePosixPath(path).stem)+'.apk')
    if not local.exists() and package in ('com.heytap.cloud','com.oplus.blacklistapp'):local=folder.parent/'v15/cloud'/local.name
    require(sha(node.read())==pin==digest(local),path)
    signer=subprocess.check_output([sdk()/'apksigner','verify','--min-sdk-version','37','--max-sdk-version','37','--print-certs',local],text=True)
    require('certificate SHA-256 digest: '+certificate in signer,path+' signer')
    badge=subprocess.check_output([sdk()/'aapt2','dump','badging',local],text=True)
    require(badge.startswith("package: name='%s' versionCode='%d'"%(package,version)),package)
    print('Verified signed app',package,version,flush=True)


def compose(root,work):
    tree=Image(root/'v15/signed/system.img'); cn=Image(root/'cn/signed/system.img')
    require(sha(tree[JAR].read())==SERVICES,'V15 services')
    files={}; drops=[]
    def put(k,b):
        tree[k]=files[k]=tree[k].changed(b)
    def drop(k):
        require(k in tree,k)
        for p in list(tree):
            if p==k or p.startswith(k+'/'):del tree[p]
        path=PurePosixPath(k);files[str(path.with_name('.wh.'+path.name))]=tree[JAR].changed(b'');drops.append(k)
    for p,h in zip([FW,JAR],(work/'build/verified').read_text().split(),strict=True):
        data=(work/'build'/PurePosixPath(p).name).read_bytes()
        require(sha(data)==h,'Rebuilt '+p)
        put(p,data)
    drop(FW+'.fsv_meta')
    for p in (PRODUCT,'/system/build.prop'):put(p,properties(tree[p].read(),p==PRODUCT))
    put(DISPLAY,features(tree[DISPLAY].read()))
    put(APPS,app_features(tree[APPS].read()))
    put(PERMS,permissions(tree[PERMS].read(),cn))
    require(FIND not in tree and cn[FIND].metadata()==tree[STOCK+'BlackListApp'].metadata(),'Find My metadata')
    tree[FIND]=files[FIND]=cn[FIND]
    for path in SIGNED:
        app_check(path,cn[path],work)
        if path in tree:require(tree[path].metadata()==cn[path].metadata(),path+' attributes')
        tree[path]=files[path]=cn[path]
        for old in [path+'.prof',str(PurePosixPath(path).parent/'oat')]:
            if old in tree:drop(old)
    prefix=STOCK+'AIUnit/lib/arm64/'
    require({k for k in tree if k.startswith(prefix)}=={k for k in cn if k.startswith(prefix)},'AI library list')
    for k in tree:
        if k.startswith(prefix) and tree[k].read()!=cn[k].read():
            d=cn[k].read(); require(sha(d)==LIBS[k[len(prefix):]],k);put(k,d)
    for k in list(files):
        for p in PurePosixPath(k).parents:files[str(p)]=tree[str(p)]
    (work/'delta.txt').write_text(chr(10).join(['+ '+k for k in sorted(files) if not stat.S_ISDIR(files[k].mode) and '/.wh.' not in k]+['- '+k for k in drops])+chr(10))
    return tree,files


def timestamp_options(timestamp):
    # Incremental EROFS loads the original superblock's build time. Keep the
    # tar entry times when stamping replacement packages with a newer date.
    return ['-T'+str(timestamp)]+(['--mkfs-time','--preserve-mtime'] if timestamp!=1230768000 else [])


def build(root,work,timestamp=1230768000):
    run,read=avbtool(root)
    src=root/'fpfix-manual/fixed-global'; base={k:(src if k in ['system','vbmeta_system'] else root/'global-v4')/(k+'.img') for k in BASE}
    print('Checking images',flush=True)
    for k,p in base.items():require(digest(p)==BASE[k],str(p))
    require(digest(root/'v15/signed/system.img')==GL15,'Global V15 input')
    prev,desc=read(base['vbmeta_system']); data_size=next(d.image_size for d in desc if d.partition_name=='system')
    tree,files=compose(root,work)
    dst=work/'signed';dst.mkdir();sysimg=dst/'system.img';vb=dst/'vbmeta_system.img'
    for k in ['product','system_ext']:(dst/(k+'.img')).symlink_to(base[k].resolve())
    key=private_key();run('extract_public_key','--key',key,'--output',dst/'public.bin')
    require((dst/'public.bin').read_bytes() in base['vbmeta_system'].read_bytes(),'Development key')
    subprocess.run(['cp','-c',base['system'],sysimg],check=True)
    require(not sysimg.samefile(base['system']),'Independent clone');os.truncate(sysimg,data_size)
    mkfs=work/'erofs-v16/mkfs/mkfs.erofs'
    with subprocess.Popen([mkfs,'--incremental=data','--aufs','--ovlfs-strip=1','--tar=f',*timestamp_options(timestamp),'-b4096','-zlz4hc,9','-C4096',sysimg],stdin=subprocess.PIPE) as proc:
        with proc.stdin as pipe:write_tar(files,pipe,timestamp)
        require(proc.wait()==0,'mkfs')
    print('Checking all EROFS contents and attributes',sysimg.stat().st_size,flush=True)
    require(sysimg.stat().st_size<=5324124160,'System partition too small')
    verify(tree,Image(sysimg))
    print('Compared all',len(tree),'tree nodes with V15 and intended changes',flush=True)
    run('add_hashtree_footer','--image',sysimg,'--partition_name','system','--hash_algorithm','sha256','--do_not_generate_fec','--partition_size',base['system'].stat().st_size)
    args=[]
    for p in ('system','system_ext','product'):args.extend(['--include_descriptors_from_image',dst/(p+'.img')])
    run('make_vbmeta_image','--algorithm','SHA256_RSA2048','--key',key,'--rollback_index',prev.rollback_index,'--output',vb,'--padding_size',4096,*args)
    head,descriptors=read(vb)
    require(head.flags==prev.flags and head.rollback_index==prev.rollback_index and vb.stat().st_size==4096,'vbmeta header')
    require({d.partition_name for d in descriptors}=={'system','system_ext','product'},'descriptor set')
    run('verify_image','--image',vb,'--key',key); run('verify_image','--image',sysimg)
    subprocess.run([root/'erofs-utils-1.8.6/fsck/fsck.erofs',sysimg],check=True)
    final=Image(sysimg)
    for p in (JAR,FW,*SIGNED):require(final[p].read()==tree[p].read(),'Final contents '+p)
    (dst/'verified').write_text(digest(sysimg)+' '+digest(vb)+chr(10));print('Signed and verified V16 system',flush=True)

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
