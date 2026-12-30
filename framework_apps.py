"""Extend the verified V16 framework with one process local application hook."""
from pathlib import Path
import io, os, sys, zipfile, shutil, json
from checks import require
from java_sources import source_path
from framework import android_jar, classpath
from framework_base import run, sdk, check_dex
from framework_display import restore_flags
from images import Image
from update import digest

FRAMEWORK='410d203909ed14b43837533267ea11815a6698c0753b25dc28b1599ca331f1e9'
SERVICES='915ebb4bc9b7107183c5348f173ac64176deb6635299bb553bacf5619f54ecd3'
SRC=Path(__file__).resolve().parent
SOURCES=('IshtarPort.java','java_sources.py',
         'framework_apps.py','probe_apps.sh','tests/AppFixesCheck.java')

def source_pins():
    return {name:digest(SRC/name) for name in SOURCES}

def build(root,out):
    sources=source_pins()
    out.mkdir(parents=True,exist_ok=True)
    tree=Image(root/'v16/signed/system.img')
    raw=tree['/system/framework/framework.jar'].read()
    import hashlib
    require(hashlib.sha256(raw).hexdigest()==FRAMEWORK,'Expected verified V16 framework')
    classes=out/'classes'
    classes.mkdir(exist_ok=True)
    run('javac','--release','8','-g:none','-Xlint:-options','-cp',android_jar(),'-d',classes,source_path('IshtarAppFixes.java', out))
    helper=out/'boot'
    helper.mkdir(exist_ok=True)
    run(sdk()/'d8','--release','--min-api','28','--no-desugaring','--output',helper,*classes.rglob('*.class'))
    check_dex((helper/'classes.dex').read_bytes())
    cp=classpath()
    run('javac','-cp',cp,'-d',out,*[source_path(n+'.java', out) for n in ['IshtarHooks','IshtarDex','AppHooks']])
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.testzip() is None and 'classes8.dex' not in z.namelist(),'V16 boot archive')
        before=out/'application.in.dex'
        after=out/'application.out.dex'
        before.write_bytes(z.read('classes.dex'))
        run('java','-Xmx2200m','-cp',str(out)+os.pathsep+cp,'AppHooks',before,after)
        after.write_bytes(restore_flags(before.read_bytes(),after.read_bytes()))
        run(sdk()/'dexdump','-c',after)
        temp=out/'framework.unaligned.jar'
        with zipfile.ZipFile(temp,'w') as dest:
            for i in z.infolist(): dest.writestr(i,after.read_bytes() if i.filename=='classes.dex' else z.read(i.filename))
            dest.writestr(zipfile.ZipInfo('classes8.dex',(2009,1,1,0,0,0)),(helper/'classes.dex').read_bytes())
    run(sdk()/'zipalign','-f','4',temp,out/'framework.jar')
    run(sdk()/'zipalign','-c','4',out/'framework.jar')
    with zipfile.ZipFile(out/'framework.jar') as final,zipfile.ZipFile(io.BytesIO(raw)) as original:
        require(final.testzip() is None and len(final.namelist())==len(original.namelist())+1,'Framework readback')
        for name in original.namelist():
            require(final.read(name)==(after.read_bytes() if name=='classes.dex' else original.read(name)),name)
    temp.unlink()
    (out/'services.jar').write_bytes(tree['/system/framework/services.jar'].read())
    require(digest(out/'services.jar')==SERVICES,'V16 services')
    require(source_pins()==sources,'Source changed during framework compilation')
    (out/'source-sha256.json').write_text(json.dumps(sources,sort_keys=True,indent=2)+chr(10))
    (out/'verified').write_text(digest(out/'framework.jar')+' '+SERVICES+chr(10))
    print('Verified V17 framework and retained V16 services',(out/'verified').read_text(),flush=True)

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
