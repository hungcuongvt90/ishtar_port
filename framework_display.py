"""Build the two V16 framework archives on top of the pinned V15 release."""
from pathlib import Path
import hashlib, os, io, zipfile, subprocess, struct, zlib, sys
from images import Image
from checks import require
from java_sources import source_path, source_text
from framework import android_jar, classpath, STUBS
from framework_base import check_dex, sha, sdk, D8, SRC, run, hidden, u32, SERVICES

FRAMEWORK='5acbe03bb1dacf737f3ffb85e419a829675060ce47d9b810a0518576d740e5bd'


def restore_flags(before, after):
    check_dex(before); check_dex(after)
    _, old = hidden(before)
    pos, new = hidden(after)
    end=4 + 4*u32(before,96)
    require(u32(before,96)==u32(after,96) and len(old)==len(new) and old[:end]==new[:end], 'Hidden API layout')
    require(all(a==b or (a,b)==(7,0) or ((a ^ b)==32 and a&32) for a,b in zip(old[end:],new[end:])), 'Unexpected hidden API values')
    data=bytearray(after)
    data[pos:pos+len(old)]=old
    data[12:32]=hashlib.sha1(data[32:]).digest()
    struct.pack_into('<I',data,8,zlib.adler32(data[12:]))
    check_dex(data)
    require(hidden(data)[1]==old,'API flags changed')
    return bytes(data)


def change(text, old, new):
    require(text.count(old)==1,'Missing or ambiguous '+old)
    return text.replace(old,new)


def helpers(work):
    require(sha((sdk()/'lib/d8.jar').read_bytes())==D8,'D8 version')
    stubs = dict(STUBS)
    del stubs['android/util/Log.java']
    stubs['android/app/ActivityThread.java']='package android.app; public class ActivityThread {public static native Application currentApplication();}'
    stubs['android/hardware/SensorEvent.java']='package android.hardware; public class SensorEvent { public Sensor sensor; public float[] values; public long timestamp; public int accuracy; public SensorEvent(Sensor s,int a,long t,float[] data) {} }'
    stubs['DisplayTransformManager.java']='package com.android.server.display.color; public class DisplayTransformManager {public void setColorMatrix(int level, float[] matrix) {} public boolean setColorMode(int mode,float[] night,float[] dim,int gamut) {return true;} public float[] getColorMatrix(int level) {return null;} }'
    panel=source_text('IshtarPanel.java')
    panel=change(panel,'mode == VIVID ? 1.10f : mode == NATURAL ? 1.04f : 1f','com.android.server.IshtarScreen.saturation(mode)')
    panel=change(panel,'float[] gain = gains(rgb);','float[] gain = gains(com.android.server.IshtarScreen.white(mode,rgb));')
    panel=change(panel,'String rgb = null;', 'com.android.server.IshtarScreen.seed(context); String rgb = null;')
    stubs['IshtarPanel.java']=panel
    stubs['IshtarFodEngine.java']=change(source_text('IshtarFodEngine.java'),'return new int[]{size[0], position[0], position[1]};','return IshtarScreen.indicator(size[0],position[0],position[1]);')
    classes=work/'classes'; classes.mkdir(exist_ok=True)
    for previous in classes.rglob("Ishtar*.class"): previous.unlink()
    inputs=[]
    for p,b in stubs.items():
        f=work/'src'/p; f.parent.mkdir(parents=True,exist_ok=True); f.write_text(b);inputs.append(f)
    run('javac','--release','8','-encoding','UTF-8','-g:none','-Xlint:-options','-cp',android_jar(),'-d',classes,*inputs,
        *(source_path(x+'.java', work) for x in ['IshtarScreen','IshtarMotion','IshtarPhoneApps','IshtarParkedApps','IshtarAutoUnlock','IshtarShake']))
    for kind,prefix in [('boot','android'),('system','com/android/server')]:
        dest=work/kind;dest.mkdir(exist_ok=True)
        generated=sorted((classes/prefix).rglob('Ishtar*.class'))
        run(sdk()/'d8','--release','--min-api','28','--no-desugaring','--output',dest,*generated)
        check_dex((dest/'classes.dex').read_bytes())
        run(sdk()/'dexdump','-c',dest/'classes.dex')
        print(kind, [f.name for f in generated],flush=True)


def build(root, work):
    work.mkdir(parents=True,exist_ok=True)
    cp=classpath()
    run('javac','-cp',cp,'-d',work,*(source_path(j+'.java', work) for j in ['IshtarHooks','IshtarDex','CompatibilityHooks']))
    helpers(work)
    image=Image(root/'v15/signed/system.img')
    for name, pin, methods in [('framework',FRAMEWORK,('activity','sensors')),('services',SERVICES,('fod','panel'))]:
        raw=image['/system/framework/'+name+'.jar'].read()
        require(sha(raw)==pin,'Unexpected '+name)
        unaligned=work/(name+'.unaligned.jar');target=work/(name+'.jar')
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),name)
            payload={k:z.read(k) for k in z.namelist()}
            for index,method in enumerate(methods):
                key=['classes.dex','classes2.dex'][index]
                src=work/(method+'.in.dex'); dst=work/(method+'.out.dex')
                src.write_bytes(payload[key]);check_dex(payload[key]);print('Building',method,flush=True)
                run('java','-Xmx2200m','-cp',str(work)+os.pathsep+cp,'CompatibilityHooks',method,src,dst,work/'system/classes.dex')
                data=dst.read_bytes()
                if name=='framework':
                    data=restore_flags(payload[key],data);dst.write_bytes(data)
                else:require(hidden(data) is None and hidden(payload[key]) is None,'Service flags')
                run(sdk()/'dexdump','-c',dst);check_dex(data);payload[key]=data
            with zipfile.ZipFile(unaligned,'w') as out:
                for i in z.infolist():
                    require(not i.filename.upper().endswith(('.RSA','.SF','.EC','.DSA')),'Signed JAR')
                    out.writestr(i,payload[i.filename])
                if name=='framework':
                    require('classes6.dex' in payload and 'classes7.dex' not in payload,'Unexpected boot JAR')
                    payload['classes7.dex']=(work/'boot/classes.dex').read_bytes()
                    out.writestr(zipfile.ZipInfo('classes7.dex',(2009,1,1,0,0,0)),payload['classes7.dex'])
        run(sdk()/'zipalign','-f','4',unaligned,target);run(sdk()/'zipalign','-c','4',target)
        with zipfile.ZipFile(target) as z:
            require(z.testzip() is None and z.namelist()==list(payload) and all(z.read(k)==v for k,v in payload.items()),'JAR readback')
        unaligned.unlink()
        print(name,sha(target.read_bytes()),flush=True)
    (work/'verified').write_text(' '.join(sha((work/(n+'.jar')).read_bytes()) for n in ['framework','services'])+chr(10))


if __name__=='__main__': build(*map(Path,sys.argv[1:]))
