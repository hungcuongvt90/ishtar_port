"""Create a local AVB trust chain for an unlocked development device."""
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from color import BASE
from superimg import Original, layout, copy_range, SUPER

BOOT = ('boot','vendor_boot','init_boot','dtbo')
SYSTEM = ('system','system_ext','product')
HARDWARE = ('vendor','odm','vendor_dlkm','system_dlkm')
XIAOMI = ('mi_ext','mi_product')
AVB_SHA256 = 'e5a664a38db623da00f080219bc0ee60a640a9dc4a872803616fae4938ac749b'


def avbtool(stage):
    tool = stage/'avbtool.py'
    if hashlib.sha256(tool.read_bytes()).hexdigest() != AVB_SHA256:
        raise ValueError('Unexpected AOSP avbtool revision')
    def run(*args):
        subprocess.run([sys.executable,tool,*map(str,args)],check=True)
    spec = importlib.util.spec_from_file_location('avbtool',tool)
    avb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(avb)
    def read(path):
        return avb.Avb()._parse_image(avb.ImageHandler(str(path),read_only=True))[1:3]
    return run,read


def private_key():
    path = Path(os.environ.get('ISHTAR_AVB_KEY',Path.home()/'.config/ishtar-port/development.pem'))
    if not path.exists():
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as fd:
            subprocess.run(['openssl','genrsa','2048'],stdout=fd,check=True)
    if path.stat().st_mode & 0o077:
        raise ValueError('Private signing key must be owner-only')
    return path


def clone(src, dst):
    if src.stat().st_size > SUPER:
        raise ValueError('Unfinished input ' + str(src))
    if dst.is_symlink() or dst.resolve() == src.resolve():
        raise ValueError(dst)
    if sys.platform == 'darwin' and not dst.exists():
        if subprocess.run(['cp','-c',src,dst]).returncode == 0:
            return
    shutil.copyfile(src,dst)


def sign(stage,region):
    run,read = avbtool(stage)
    key = private_key()
    folder = stage/region
    out = folder/'signed'
    out.mkdir(exist_ok=True)
    mi = region == 'mi'
    base = Original(Path(BASE['cn' if mi else region]))
    other = HARDWARE + (XIAOMI if mi else ())
    vb_source = folder/'vbmeta.img'
    system_source = folder/'vbmeta_system.img'
    def img(name):
        return out/(name+'.img')
    if not mi:
        with zipfile.ZipFile(base.path) as z:
            for name in BOOT + ('vbmeta','vbmeta_system'):
                with z.open('images/'+name+'.img') as f, (folder/(name+'.img')).open('wb') as dst:
                    shutil.copyfileobj(f,dst,4<<20)
    main,descriptors = read(vb_source)
    system,_ = read(system_source)
    chains = {d.partition_name:d for d in descriptors if hasattr(d,'public_key')}
    if set(chains) != {'recovery','vbmeta_system'}:
        raise ValueError('Unexpected OEM chain')
    (out/'recovery.avbpubkey').write_bytes(chains['recovery'].public_key)
    run('extract_public_key','--key',key,'--output',out/'ishtar.avbpubkey')
    for name in BOOT + other + SYSTEM:
        target = img(name)
        rebuild = name == 'product' or (not mi and name in SYSTEM + ('vendor','odm'))
        if mi or name in BOOT or name in SYSTEM:
            clone((folder/'packed' if rebuild else folder)/(name+'.img'),target)
        elif name in ('odm','vendor'):
            source = 'odm.img' if name == 'odm' else region+'-vendor.img'
            clone(stage/source,target)
        else:
            start,size = base.parts[name]
            with base.path.open('rb') as f, target.open('wb') as dst:
                f.seek(base.base+start)
                copy_range(f,dst,size)
        if rebuild:
            print('Adding SHA-256 tree',name,flush=True)
            args = []
            if region == 'gl' and name == 'system':
                # Place the AVB footer at the end of ishtar's existing slot A extent.
                args += ['--partition_size', '5366452224']
            if mi:
                _,previous = read(folder/'product.img')
                for desc in previous:
                    if hasattr(desc,'key'):
                        args += ['--prop',desc.key+':'+desc.value.decode()]
            run('add_hashtree_footer','--image',target,'--partition_name',name,
                '--hash_algorithm','sha256','--do_not_generate_fec',*args)
    sizes = {name:img(name).stat().st_size for name in SYSTEM+other}
    print('LP sizes',sizes,'headroom before alignment',SUPER-sum(sizes.values()),flush=True)
    layout(base.head,sizes)
    def make(name, partitions, index, limit, extra=()):
        args = []
        for part in partitions:
            args.extend(['--include_descriptors_from_image', img(part)])
        run('make_vbmeta_image','--algorithm','SHA256_RSA2048','--key',key,
            '--rollback_index',index,'--output',img(name),'--padding_size',limit,*args,*extra)
        if img(name).stat().st_size != limit or read(img(name))[0].flags != 0:
            raise ValueError(name)
    make('vbmeta_system',SYSTEM,system.rollback_index,4096)
    labels = [f'{k}:{chains[k].rollback_index_location}:{out/file}' for k,file in
              [('recovery','recovery.avbpubkey'),('vbmeta_system','ishtar.avbpubkey')]]
    make('vbmeta',BOOT+other,main.rollback_index,8192,
         [v for label in labels for v in ('--chain_partition',label)])
    run('verify_image','--image',img('vbmeta'),'--key',key,
        *[v for label in labels for v in ('--expected_chain_partition',label)])
    run('verify_image','--image',img('vbmeta_system'),'--key',key)
    print('Verified signed partition set',region,flush=True)


if __name__ == '__main__':
    sign(Path(sys.argv[2]),sys.argv[1])
