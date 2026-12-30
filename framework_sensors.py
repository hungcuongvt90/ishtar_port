"""Preserve V17 and add scoped ishtar light, AOD, CCT and HANS adapters."""
from pathlib import Path
import io,json,os,sys,zipfile
from checks import require
from java_sources import source_path
from framework import android_jar,classpath
from framework_base import run,sdk,check_dex,hidden,sha
from framework_display import restore_flags
from images import Image
from update import digest

SRC=Path(__file__).resolve().parent
PINS={'framework':'4b93ce859c47897de1b1c920d8c96ce6164af7fef6349a35bcc69e0bc16eed92',
      'services':'915ebb4bc9b7107183c5348f173ac64176deb6635299bb553bacf5619f54ecd3',
      'oplus-services':'29721cb1a725d649e0977296cd0b55af5bdb530c9dbc6b81baba4e28b7d6b033'}
SOURCES=('IshtarPort.java','java_sources.py','framework_sensors.py','sensor_config.py','system_sensors.py',
         'build_sensors.py','recovery_sensors.py','probe_sensors.sh','tests/SensorsCheck.java',
         'tests/SensorInventoryCheck.java','tests/SensorFrameworkCheck.java','tests/test_sensor_integration.py','ishtar_sensors.json')

def source_pins():return {name:digest(SRC/name) for name in SOURCES}

def helpers(out):
    classes=out/'classes';classes.mkdir(parents=True,exist_ok=True)
    stubs={
      'SensorEvent.java':'package android.hardware; public class SensorEvent {public Sensor sensor; public float[] values; public int accuracy; public long timestamp; public SensorEvent(Sensor s,int a,long t,float[] v) {}}',
      'IshtarShake.java':'package android.hardware; class IshtarShake {static boolean register(SensorManager m,SensorEventListener l,Sensor s,int r){return false;} static SensorEventListener remove(SensorEventListener l){return l;}}'}
    inputs=[]
    for name,text in stubs.items():
        p=out/name;p.write_text(text);inputs.append(p)
    run('javac','--release','8','-g:none','-Xlint:-options','-cp',android_jar(),'-d',classes,*inputs,source_path('IshtarSensors.java', out))
    boot=out/'boot';boot.mkdir(exist_ok=True)
    generated=sorted((classes/'android/hardware').glob('IshtarSensors*.class'))
    require(len(generated)==5,'Sensor helper class set')
    run(sdk()/'d8','--release','--min-api','28','--no-desugaring','--output',boot,*generated)
    check_dex((boot/'classes.dex').read_bytes())
    run(sdk()/'dexdump','-c',boot/'classes.dex')

def build(root,out):
    pins=source_pins();out.mkdir(parents=True,exist_ok=True)
    helpers(out)
    cp=classpath()
    run('javac','-cp',cp,'-d',out,*(source_path(name+'.java', out) for name in ['IshtarHooks','IshtarDex','SensorHooks']))
    tree=Image(root/'v17/signed/system.img')
    for name in PINS:
        raw=tree['/system/framework/'+name+'.jar'].read()
        require(sha(raw)==PINS[name],'Expected verified V17 '+name)
        target=out/(name+'.jar')
        if name=='services':target.write_bytes(raw);continue
        entry,mode=('classes2.dex','boot') if name=='framework' else ('classes.dex','server')
        before=out/(name+'.in.dex');after=out/(name+'.out.dex')
        with zipfile.ZipFile(io.BytesIO(raw)) as original:
            before.write_bytes(original.read(entry))
            run('java','-Xmx2000m','-cp',str(out)+os.pathsep+cp,'SensorHooks',mode,before,after)
            data=after.read_bytes()
            if hidden(before.read_bytes()) is not None:data=restore_flags(before.read_bytes(),data)
            else:require(hidden(data) is None,'Unexpected hidden API table')
            after.write_bytes(data);check_dex(data);run(sdk()/'dexdump','-c',after)
            temp=out/(name+'.unaligned.jar')
            payload={i.filename:original.read(i) for i in original.infolist()}
            require(len(payload)==len(original.infolist()) and not any(k.upper().endswith(('.RSA','.DSA','.SF','.EC')) for k in payload),'Unsigned unique framework archive')
            payload[entry]=data
            if name=='framework':
                require('classes9.dex' not in payload,'Fresh V18 helper slot')
                payload['classes9.dex']=(out/'boot/classes.dex').read_bytes()
            with zipfile.ZipFile(temp,'w') as dest:
                for info in original.infolist():dest.writestr(info,payload[info.filename])
                if name=='framework':dest.writestr(zipfile.ZipInfo('classes9.dex',(2009,1,1,0,0,0)),payload['classes9.dex'])
        run(sdk()/'zipalign','-f','4',temp,target);run(sdk()/'zipalign','-c','4',target)
        with zipfile.ZipFile(target) as result:
            require(result.testzip() is None and result.namelist()==list(payload) and all(result.read(k)==v for k,v in payload.items()),'JAR contents and order')
        temp.unlink()
    require(source_pins()==pins,'Source changed during compilation')
    (out/'verified.json').write_text(json.dumps({name:digest(out/(name+'.jar')) for name in PINS},sort_keys=True,indent=2)+chr(10))
    (out/'source-sha256.json').write_text(json.dumps(pins,sort_keys=True,indent=2)+chr(10))
    print('Verified scoped V18 framework and retained all V17 application hooks',flush=True)

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
