"""Rebuild the Photos, launcher and panel hooks on the exact verified V19 JARs."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import zipfile

from checks import require
from framework import android_jar, classpath
from java_sources import source_path
from framework_base import check_dex, hidden, run, sdk
from update import digest
from framework_display import helpers, restore_flags
from framework_ports import source_pins
from framework_cn import write_jar

INPUTS={
 'gl':{'framework':'e9a98a6a8bb0077ba908124093a312ffabd2088e4cff5f98f7a2171e96087067',
       'services':'915ebb4bc9b7107183c5348f173ac64176deb6635299bb553bacf5619f54ecd3',
       'oplus-services':'82a473814f1cff109d1c5f365d7cf3863512263a27361bd1e44139b86bc64b00',
       'telephony-common':'11df48f87f668435db90f0333f2d72310c60352fbd8c268e1cf91609851028b7'},
 'cn':{'framework':'01ad8f71b7dc48c7f57333e5ed0e248f9e3f52ff28f592b5ca05ca4336c2d306',
       'services':'f3b7fbc82c13ebf6844bd42a28211fc385a149849b46b4e165c0805277fa63ae',
       'oplus-services':'6fa338778b0c9bd325b2f35bc51547140423f9ac02580bbcec534716e0ccb802',
       'telephony-common':'b4e5e3bb34d54d1121c6e2ae73164a57d7de31e480dec3be10859b7107d11985'}}


def build(base,out,region):
    pins=source_pins();expected=INPUTS[region]
    require(not out.exists(),'Fresh V20 framework output')
    require({name:digest(base/(name+'.jar')) for name in expected}==expected,'Pinned verified '+region+' V19 framework set')
    out.mkdir(parents=True);cp=classpath()
    run('javac','-cp',cp,'-d',out,*(source_path(name+'.java',out) for name in
        ('IshtarHooks','IshtarDex','AppHooks','SensorHooks','PanelHooks','IshtarHookAudit')))
    (out/'v16').mkdir();helpers(out/'v16')
    app=out/'v17';classes=app/'classes';classes.mkdir(parents=True)
    run('javac','--release','8','-g:none','-Xlint:-options','-cp',android_jar(),'-d',classes,source_path('IshtarAppFixes.java',app))
    (app/'boot').mkdir()
    run(sdk()/'d8','--release','--min-api','28','--no-desugaring','--output',app/'boot',*classes.rglob('*.class'))
    # Sensor source and all sensor DEX entries remain exactly those from V19.
    shutil.copytree(base/'v18/classes',out/'v18/classes')
    java=['java','-Xmx2200m','-cp',str(out)+os.pathsep+cp]
    def patch(label,data,tool,*args,flags=False):
        before=out/(label+'.in.dex');after=out/(label+'.out.dex');before.write_bytes(data)
        run(*java,tool,*[before if value=='@in' else after if value=='@out' else value for value in args])
        result=after.read_bytes()
        if flags:result=restore_flags(data,result);after.write_bytes(result)
        else:require(hidden(data) is None and hidden(result) is None,'Unchanged service hidden-API state')
        check_dex(result);run(sdk()/'dexdump','-c',after)
        return result
    raw={name:(base/(name+'.jar')).read_bytes() for name in expected}
    with zipfile.ZipFile(base/'framework.jar') as archive:
        activity=patch('photos',archive.read('classes.dex'),'AppHooks','photos','@in','@out',flags=True)
        properties=patch('cloud-properties',archive.read('classes3.dex'),'AppHooks','properties','@in','@out',flags=True)
    write_jar(raw['framework'],out/'framework.jar',{'classes.dex':activity,'classes3.dex':properties,
        'classes7.dex':(out/'v16/boot/classes.dex').read_bytes(),'classes8.dex':(app/'boot/classes.dex').read_bytes()})
    with zipfile.ZipFile(base/'services.jar') as archive:
        panel=patch('panel-helpers',archive.read('classes2.dex'),'PanelHooks','helpers','@in',out/'v16/system/classes.dex','@out')
    panel=patch('panel-gamut',panel,'PanelHooks','gamut','@in','@out')
    write_jar(raw['services'],out/'services.jar',{'classes2.dex':panel})
    with zipfile.ZipFile(base/'oplus-services.jar') as archive:
        feature=patch('panel-refresh',archive.read('classes.dex'),'PanelHooks','refresh','@in','@out')
    write_jar(raw['oplus-services'],out/'oplus-services.jar',{'classes.dex':feature})
    (out/'telephony-common.jar').write_bytes(raw['telephony-common'])
    report=subprocess.check_output([*java,'IshtarHookAudit',*[str(out/(name+'.jar')) for name in expected]],text=True)
    require(report.splitlines()[-1].startswith('PASS|'),'Complete V20 helper graph')
    required=('IshtarAppFixes;->beforeBind','IshtarAppFixes;->photoFeature',
              'IshtarAppFixes;->cloudProperty','IshtarPanel;->afterColorMode','IshtarPanel;->setColorMode',
              'IshtarAutoUnlock;->attach','IshtarAutoUnlock;->downgradeCategory')
    require(all(value in report for value in required),'Photos, display, Cloud and user Auto hooks present')
    (out/'hooks.tsv').write_text(report)
    (out/'verified.json').write_text(json.dumps({name:digest(out/(name+'.jar')) for name in expected},sort_keys=True,indent=2)+'\n')
    (out/'v19-inputs.json').write_text(json.dumps({'region':region,'jars':expected},sort_keys=True,indent=2)+'\n')
    require(source_pins()==pins,'Sources changed during V20 framework build')
    (out/'source-sha256.json').write_text(json.dumps(pins,sort_keys=True,indent=2)+'\n')
    print(report.splitlines()[-1],flush=True)


if __name__=='__main__':build(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
