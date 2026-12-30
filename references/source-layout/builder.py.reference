"""Dependency-aware host build. Keep unverified packages in the private work tree."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

from checks import Checks, Failures, require

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
GL = 'CPH2841_17.0.2.300.zip'
CN = 'PMA120_17.0.2.300.zip'
MI = 'ishtar-ota_full-OS4.0.2.0.XMACNXM-user-17.0-cc3b903381.zip'
BASES = {'cn': 'ColorOS_17_China_PMA110_GMS_for_ishtar_v1.0.zip',
         'gl': 'ColorOS_17_Global_CPH2841_for_ishtar_v1.0.zip'}
AVB_SHA = 'e5a664a38db623da00f080219bc0ee60a640a9dc4a872803616fae4938ac749b'


def confirm(file, expected):
    with Path(file).open('rb') as src:
        h = hashlib.sha256()
        for block in iter(lambda: src.read(4 << 20), b''):
            h.update(block)
    require(h.hexdigest() == expected, 'Unexpected SHA-256 for ' + str(file))


def inputs():
    lines = (SRC/'inputs.sha256').read_text().splitlines()
    data = [line.split('  ', 1) for line in lines]
    require(len(data) == 5 and {name for _, name in data} == {CN,GL,MI,*BASES.values()},
            'Expected all five unique input names')
    return {name: sha for sha, name in data}


def destinations(regions, work, output):
    from package import NAMES
    for region in regions:
        name = NAMES[region] + '_ishtar_TEST.zip'
        for suffix in ('', '.sha256'):
            yield work/'candidates'/(name+suffix), output/(name+suffix)


def publish(regions, work, output):
    # Link without replacement. No existing release or checksum is overwritten.
    output.mkdir(exist_ok=True)
    pairs = list(destinations(regions, work, output))
    for src, dst in pairs:
        require(src.is_file() and not src.is_symlink(), 'Missing candidate ' + str(src))
        require(not os.path.lexists(dst), 'Release already exists ' + str(dst))
    linked = []
    try:
        for src, dst in pairs:
            os.link(src, dst)
            linked.append((src, dst))
    except Exception:
        for src, dst in reversed(linked):
            if dst.exists() and dst.samefile(src):
                dst.unlink()
        raise
    for src, dst in pairs:
        src.unlink()
        print('Published', dst, flush=True)


def candidate(work, region):
    from package import build
    from verify_build import verify
    out = work/'candidates'
    build(work, region, out)
    verify(region, work, deep=True, output=out)


def build(selection, work, output):
    regions = ('gl','cn','mi') if selection == 'all' else (selection,)
    checks = Checks()
    run = checks.run
    command = lambda *args: subprocess.run(args, check=True)
    for name in ('payload-dumper-go','mkfs.erofs','openssl',os.environ.get('CC','cc')):
        run('tool '+name, require, shutil.which(name), 'Missing '+name)
    if selection != 'mi':
        for name in ('java','javac'):
            run('tool '+name, require, shutil.which(name), 'Missing '+name)
    run('AVB tool', lambda: confirm(os.environ['ISHTAR_AVBTOOL'], AVB_SHA))
    run('AVB copy', lambda: shutil.copyfile(os.environ['ISHTAR_AVBTOOL'],work/'avbtool.py'),
        needs=('AVB tool',))
    run('EROFS',lambda: require(Path(os.environ['ISHTAR_EROFS_SRC'],'lib/.libs/liberofs.a').is_file(),
                                'Missing erofs-utils library'))
    run('reader',lambda: command('sh',SRC/'compile.sh',os.environ['ISHTAR_EROFS_SRC']),
        needs=('EROFS','tool '+os.environ.get('CC','cc')))
    files = run('source manifest',inputs)
    if files:
        for file, sha in files.items():
            print('Verifying',file,flush=True)
            run(file,confirm,file,sha)
    # No work on an unverified donor. Other verified inputs can still be checked.
    def modules():
        import color, framework, hardware, hyper, sign
        from superimg import Original
        require(sign.AVB_SHA256 == AVB_SHA and color.BASE == BASES, 'Inconsistent donor or tool pins')
        return color,framework,hardware,hyper,sign,Original
    mods = run('imports',modules,needs=('reader',))
    def extract(region, file, parts):
        print('Extracting',region,flush=True)
        command('payload-dumper-go','-p',parts,'-o',work/region,file)
        missing = [p for p in parts.split(',') if not (work/region/(p+'.img')).is_file()]
        require(not missing,'Missing payloads '+str(missing))
    def payload(region,file,parts):
        run('extract '+region,extract,region,file,parts,needs=(file,'tool payload-dumper-go','imports'))
    if mods:
        color,framework,hardware,hyper,sign,Original = mods
        folded = ','.join(('system','system_ext','product',*color.FOLD))
        payload('gl',GL,folded if 'gl' in regions else 'my_product')
        if 'cn' in regions:
            payload('cn',CN,folded)
        mi_parts = 'system,product,system_ext,odm,vendor,system_dlkm,vendor_dlkm,mi_product,mi_ext,boot,init_boot,dtbo,vendor_boot,vbmeta,vbmeta_system'
        payload('mi',MI,mi_parts if 'mi' in regions else 'product')
    if selection != 'mi':
        run('odm',lambda: hardware.patch(Original(BASES['cn']),'odm',work/'odm.img','cn'),
            needs=('imports',BASES['cn'],'tool mkfs.erofs'))
    for region in regions:
        if region=='mi':
            run('mi product',lambda: hyper.build(work),needs=('extract mi','extract gl','tool mkfs.erofs'))
            deps = ('mi product',BASES['cn'])
        else:
            run(region+' vendor', lambda: hardware.patch(Original(BASES[region]), 'vendor',
                                                         work/(region+'-vendor.img'), region),
                needs=('imports', BASES[region]))
            base = ('extract '+region,BASES[region])
            run(region+' framework',lambda: framework.prepare(work,region),needs=(*base,'tool java','tool javac'))
            for part in ('product','system_ext','system'):
                extra = () if part!='system' else (region+' framework','extract mi','extract gl')
                run(region+' '+part,lambda: color.build(region,work,part),needs=(*base,*extra,'tool mkfs.erofs'))
            deps = (region+' product',region+' system_ext',region+' system','odm',region+' vendor',BASES['cn'])
        run(region+' sign',lambda: sign.sign(work,region),needs=(*deps,'AVB copy','tool openssl'))
    # A single failure in any selected variant prevents publication of the batch.
    for region in regions:
        run(region+' verify ZIP',candidate,work,region,needs=(region+' sign',))
    if checks.errors or checks.blocked:
        checks.blocked['publication'] = list(checks.errors) + list(checks.blocked)
    else:
        run('publication',publish,regions,work,output)
    checks.report(work/'build-report.json')


if __name__ == '__main__':
    if len(sys.argv)!=3 or sys.argv[1] not in ('gl','cn','mi','all'):
        sys.exit('Usage: build.sh {gl|cn|mi|all} NEW_WORK_DIRECTORY')
    os.chdir(ROOT)
    stage = Path(sys.argv[2]).absolute()
    stage.mkdir(mode=0o700)
    try:
        build(sys.argv[1],stage,ROOT/'patched')
    except Failures as exc:
        sys.exit('Build failed. See '+str(stage/'build-report.json')+'\n'+str(exc))
