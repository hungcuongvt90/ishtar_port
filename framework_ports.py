"""Rebuild the consolidated Java units and audit the complete shipped hook graph."""
from pathlib import Path
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from checks import require
from framework import classpath
from images import Image
from java_sources import source_path
from framework_base import run, sdk, sha
from update import digest
from provenance import source_pins
import framework_display
import framework_apps
import framework_sensors

SRC = Path(__file__).resolve().parent
BASE_SYSTEM = '48fef383f5dd14bb653c213718ebdc36ecb157effbe32e02b2af1fbe78192858'
PINS = {'framework': '2421fb9bc268878f03ce9d0b911abdb7857042557d388d463407e14488eafd01',
        'services': '915ebb4bc9b7107183c5348f173ac64176deb6635299bb553bacf5619f54ecd3',
        'oplus-services': '82a473814f1cff109d1c5f365d7cf3863512263a27361bd1e44139b86bc64b00',
        'telephony-common': '11df48f87f668435db90f0333f2d72310c60352fbd8c268e1cf91609851028b7'}


def same_entries(a, b, exceptions=()):
    with zipfile.ZipFile(a) as x, zipfile.ZipFile(b) as y:
        require(x.namelist()==y.namelist(), 'Retained JAR entry set and order')
        for name in x.namelist():
            if name not in exceptions:
                require(x.read(name)==y.read(name), 'Unexpected DEX/resource change '+name)


def build(root, out):
    pins = source_pins()
    out.mkdir(parents=True, exist_ok=True)
    require(digest(root/'v18-final/signed/system.img')==BASE_SYSTEM, 'Expected verified V18 system')
    tree = Image(root/'v18-final/signed/system.img')
    # Re-run every generation's patch-shape, inverse-edit and hidden-API checks.
    for version, builder in ((16,framework_display), (17,framework_apps), (18,framework_sensors)):
        builder.build(root, out/('v'+str(version)))
    same_entries(out/'v16/framework.jar', root/'v16/build/framework.jar', ('classes.dex','classes7.dex'))
    require(digest(out/'v16/services.jar')==PINS['services'], 'All original service hooks retained')
    require(digest(out/'v17/framework.jar')==framework_sensors.PINS['framework'], 'Reproduced released V17 hooks')
    for name in ('framework','services','oplus-services'):
        require(digest(out/'v18'/(name+'.jar'))==PINS[name], 'Reproduced released V18 '+name)
    for name, pin in PINS.items():
        data = tree['/system/framework/'+name+'.jar'].read()
        require(sha(data)==pin, 'V18 input '+name)
        (out/(name+'.jar')).write_bytes(data)
    # Carry the user's current activity/package-manager hooks and helper DEX.
    # V17 also edits classes.dex, so apply its patcher to the rebuilt V16 DEX.
    from framework_display import restore_flags
    with zipfile.ZipFile(out/'v16/framework.jar') as rebuilt:
        before=out/'application.in.dex';before.write_bytes(rebuilt.read('classes.dex'))
    after=out/'application.out.dex'
    cp=classpath()
    run('java','-Xmx2200m','-cp',str(out/'v17')+os.pathsep+cp,
        'AppHooks',before,after)
    after.write_bytes(restore_flags(before.read_bytes(),after.read_bytes()))
    target = out/'framework.jar'
    temporary = out/'framework.unaligned.jar'
    with zipfile.ZipFile(target) as original, zipfile.ZipFile(temporary,'w') as dest:
        for info in original.infolist():
            replacement={'classes7.dex':out/'v16/boot/classes.dex','classes.dex':after}
            dest.writestr(info, replacement[info.filename].read_bytes()
                          if info.filename in replacement else original.read(info))
    run(sdk()/'zipalign','-f','4',temporary,target)
    run(sdk()/'zipalign','-c','4',target)
    temporary.unlink()
    same_entries(target,out/'v18/framework.jar',('classes.dex','classes7.dex'))
    run('javac','-cp',cp,'-d',out,source_path('IshtarHookAudit.java',out),
        source_path('SensorCallAudit.java',out),source_path('PanelHooks.java',out),
        source_path('IshtarHooks.java',out))
    report=subprocess.check_output(['java','-Xmx1800m','-cp',str(out)+os.pathsep+cp,
        'IshtarHookAudit',*[str(out/(n+'.jar')) for n in PINS]],text=True)
    (out/'hooks.tsv').write_text(report)
    require(report.splitlines()[-1].startswith('PASS|'), 'Complete hook audit')
    require('CALL|' in report and 'IshtarAutoUnlock;->downgradeCategory' in report
            and 'IshtarAutoUnlock;->attach' in report, 'User activity/package-manager edits retained')
    current={name:digest(out/(name+'.jar')) for name in PINS}
    (out/'verified.json').write_text(json.dumps(current,sort_keys=True,indent=2)+'\n')
    require(source_pins()==pins,'Source changed during complete framework rebuild')
    (out/'source-sha256.json').write_text(json.dumps(pins,sort_keys=True,indent=2)+'\n')
    print(report.splitlines()[-1], flush=True)


if __name__=='__main__': build(*map(Path,sys.argv[1:]))
