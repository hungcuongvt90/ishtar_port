"""Apply the concrete V19 hooks to the PMA120 CN archives, preserving CN classes."""
from pathlib import Path
import io,json,os,subprocess,sys,zipfile
from checks import require
from images import Image
from update import digest
from framework_base import sdk,sha,check_dex,hidden,run,CN_RESULT
from framework import android_jar,classpath,engine,panel
from java_sources import source_path
from framework_display import helpers,restore_flags
from framework_sensors import helpers as sensor_helpers
from superimg import Original
from framework_ports import source_pins

SOURCE={'framework':'bc48b7374c2f51328eae331ff3214ff87cb9005bf536424ef7f8b2de40f6bd20',
        'services':'d526cfadef1d326595bffcac0f2dacb0fbb698b7f2c1eed161b34cb512bd2692',
        'oplus-services':CN_RESULT['oplus-services'][0],
        'telephony-common':CN_RESULT['telephony-common'][0]}


def write_jar(raw,target,replacements,extras=()):
    temp=target.with_suffix('.unaligned.jar')
    with zipfile.ZipFile(io.BytesIO(raw)) as before,zipfile.ZipFile(temp,'w') as after:
        require(before.testzip() is None and len(before.namelist())==len(set(before.namelist())),'CN source JAR')
        require(not any(n.upper().endswith(('.RSA','.DSA','.SF','.EC')) for n in before.namelist()),'Unsigned CN framework archive')
        for entry in before.infolist():after.writestr(entry,replacements.get(entry.filename,before.read(entry)))
        for name,data in extras:
            require(name not in before.namelist(),'Unused CN helper DEX slot '+name)
            after.writestr(zipfile.ZipInfo(name,(2009,1,1,0,0,0)),data)
    run(sdk()/'zipalign','-f','4',temp,target);run(sdk()/'zipalign','-c','4',target)
    with zipfile.ZipFile(io.BytesIO(raw)) as before,zipfile.ZipFile(target) as after:
        require(after.namelist()==before.namelist()+[n for n,_ in extras] and after.testzip() is None,'CN JAR entry order')
        for entry in before.namelist():
            require(after.read(entry)==replacements.get(entry,before.read(entry)),'Only intended CN DEX entries replaced '+entry)
    temp.unlink()


def build(tree,donor,out):
    pins=source_pins()
    out.mkdir(parents=True,exist_ok=True)
    raw={name:tree['/system/framework/'+name+'.jar'].read() for name in SOURCE}
    require({n:sha(b) for n,b in raw.items()}==SOURCE,'Verified CN R8 framework inputs')
    cp=classpath()
    hook_source=source_path('IshtarHooks.java',out)
    run('javac','-cp',cp,'-d',out,hook_source,*(source_path(n+'.java',out) for n in
        ('IshtarDex','CompatibilityHooks','AppHooks','SensorHooks','PanelHooks','SensorCallAudit','IshtarHookAudit')))
    (out/'v16').mkdir();helpers(out/'v16')
    (out/'v18').mkdir();sensor_helpers(out/'v18')
    app=out/'v17';classes=app/'classes';classes.mkdir(parents=True)
    run('javac','--release','8','-g:none','-Xlint:-options','-cp',android_jar(),'-d',classes,
        source_path('IshtarAppFixes.java',app))
    (app/'boot').mkdir()
    run(sdk()/'d8','--release','--min-api','28','--no-desugaring','--output',app/'boot',*classes.rglob('*.class'))
    java=['java','-Xmx2000m','-cp',str(out)+os.pathsep+cp]
    def patch(label,data,tool,*arguments,flags=False):
        before=out/(label+'.in.dex');after=out/(label+'.out.dex');before.write_bytes(data)
        run(*java,tool,*[before if a=='@in' else after if a=='@out' else a for a in arguments])
        result=after.read_bytes()
        if flags:result=restore_flags(data,result);after.write_bytes(result)
        else:require(hidden(data) is None and hidden(result) is None,'CN service hidden API flags')
        check_dex(result);run(sdk()/'dexdump','-c',after)
        return result
    with zipfile.ZipFile(io.BytesIO(raw['framework'])) as archive:
        activity=archive.read('classes.dex');sensors=archive.read('classes2.dex')
        require(len([n for n in archive.namelist() if n.endswith('.dex')])==6,'CN base framework DEX set')
    activity=patch('activity',activity,'CompatibilityHooks','activity','@in','@out',flags=True)
    activity=patch('application',activity,'AppHooks','@in','@out',flags=True)
    sensors=patch('sensors',sensors,'CompatibilityHooks','sensors','@in','@out',flags=True)
    sensors=patch('sensor-adapters',sensors,'SensorHooks','boot','@in','@out',flags=True)
    write_jar(raw['framework'],out/'framework.jar',{'classes.dex':activity,'classes2.dex':sensors},
        [(f'classes{i}.dex',(out/f'v{v}/boot/classes.dex').read_bytes()) for i,v in ((7,16),(8,17),(9,18))])
    # Keep the CN ActivityManager/Circle to Search edits and all other CN bodies.
    # The enrollment mode adds the same ten wrappers to these actual CN clients.
    prior=Original(donor).image('system')['/system/framework/services.jar'].read()
    with zipfile.ZipFile(io.BytesIO(prior)) as archive:(out/'services.original.dex').write_bytes(archive.read('classes.dex'))
    engine_dex=engine(out)
    with zipfile.ZipFile(io.BytesIO(raw['services'])) as archive:
        primary=archive.read('classes.dex');secondary=archive.read('classes2.dex')
    primary=patch('enrollment',primary,'IshtarHooks','@in',out/'services.original.dex','@out','services','cn-v19',engine_dex)
    primary=patch('fod',primary,'CompatibilityHooks','fod','@in','@out',out/'v16/system/classes.dex')
    secondary=panel(out,cp,secondary)
    secondary=patch('panel',secondary,'CompatibilityHooks','panel','@in','@out',out/'v16/system/classes.dex')
    write_jar(raw['services'],out/'services.jar',{'classes.dex':primary,'classes2.dex':secondary})
    with zipfile.ZipFile(io.BytesIO(raw['oplus-services'])) as archive:server=archive.read('classes.dex')
    server=patch('server-sensors',server,'SensorHooks','server','@in','@out')
    write_jar(raw['oplus-services'],out/'oplus-services.jar',{'classes.dex':server})
    (out/'telephony-common.jar').write_bytes(raw['telephony-common'])
    report=subprocess.check_output([*java,'IshtarHookAudit',*[str(out/(n+'.jar')) for n in SOURCE]],text=True)
    require(report.splitlines()[-1].startswith('PASS|'),'Complete CN hook graph')
    (out/'hooks.tsv').write_text(report)
    result={n:digest(out/(n+'.jar')) for n in SOURCE}
    (out/'verified.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    (out/'cn-inputs.json').write_text(json.dumps({'jars':SOURCE,'source_pins':pins,
        'donor':str(donor),'donor_sha256':digest(donor)},sort_keys=True,indent=2)+'\n')
    require(source_pins()==pins,'CN sources changed during framework compilation')
    (out/'source-sha256.json').write_text(json.dumps(pins,sort_keys=True,indent=2)+'\n')
    print(report.splitlines()[-1],flush=True)


if __name__=='__main__':
    base,donor,out=map(Path,sys.argv[1:]);build(Image(base/'system.img'),donor,out)
