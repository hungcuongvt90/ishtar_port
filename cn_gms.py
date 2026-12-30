"""Audit full CN GMS, signed Play services and the complete Android Auto package."""
from pathlib import Path
from xml.etree import ElementTree as ET
import io
import json
import re
import subprocess
import tempfile
import zipfile

from checks import require
from images import Image
from framework_base import sdk, sha
from verify_build import (verify_cn_gms, verify_defaults, verify_locale, verify_startup,
                          verify_runtime)
import android_auto as auto

PACKAGES={'com.google.android.gms','com.google.android.gsf','com.android.vending',auto.PACKAGE}
UNRELATED_DONOR_XML={
 ('system','/my_product/product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml'):
    'fcde0d8a1595591d6dc679d2c3681b550e9e4609e9a65ab45733bd52ea694072',
 ('system_ext','/etc/permissions/vendor-oplus-hardware-cryptoeng.xml'):
    '490f697e93cccdb440d7cba601a8199d9d52c0c1451d34a26f2468e948c573ae'}


def policy_document(region,path,data):
    try:return ET.fromstring(data),None
    except ET.ParseError as error:
        require(UNRELATED_DONOR_XML.get((region,path))==sha(data),
                'Unexpected malformed policy XML '+region+':'+path+' '+str(error))
        require(b'com.google.' not in data and all(p.encode() not in data for p in PACKAGES),
                'Malformed donor XML must not contain Google policy')
        # Inspect all contents without altering the donor file. These two
        # byte-pinned files contain only OEM shared-library declarations.
        if region=='system':doc=ET.fromstring(data.replace(b'<? xml',b'<?xml',1))
        else:doc=ET.fromstring(b'<audit>'+re.sub(br'<\?xml[^>]*\?>',b'',data)+b'</audit>')
        require(all(n.tag in ('audit','permissions','library') for n in doc.iter()),
                'Unrelated donor XML gained feature/package policy')
        return doc,{'partition':region,'path':path,'sha256':sha(data),'contents':'OEM shared libraries only; original bytes retained'}


def audit_apk(data,folder,label,package):
    apk=folder/(label+'.apk');apk.write_bytes(data)
    signer=subprocess.check_output([sdk()/'apksigner','verify','--min-sdk-version','37',
        '--max-sdk-version','37','--print-certs',apk],text=True)
    badge=subprocess.check_output([sdk()/'aapt2','dump','badging',apk],text=True)
    match=re.match(r"package: name='([^']+)' versionCode='([0-9]+)' versionName='([^']*)'",badge)
    require(match is not None and match[1]==package,'CN Google package identity '+label)
    xml=auto.manifest(apk)
    (folder/(label+'.manifest.txt')).write_text(xml)
    (folder/(label+'.signer.txt')).write_text(signer)
    return {'package':package,'version_code':int(match[2]),'version_name':match[3],
            'sha256':sha(data),'signer_sha256':re.findall(r'certificate SHA-256 digest: ([0-9a-f]+)',signer)}


def verify(system,product,ext,old,donor,work,vendor=None):
    verify_cn_gms(system,product,ext,old,donor,work/'android-auto')
    verify_defaults(system,'cn');verify_locale(system,product,'cn');verify_startup(system)
    if vendor is not None:verify_runtime(system,old,vendor,'cn')
    folder=work/'gms';folder.mkdir(exist_ok=True)
    apexes=[p for p in product if p.startswith('/apex/com.google.android.gmssystem.') and p.endswith('.apex')]
    require(len(apexes)==1,'One full Google Play services APEX')
    apex=apexes[0];data=product[apex].read()
    local=folder/'play-services.apex';local.write_bytes(data)
    apex_signer=subprocess.check_output([sdk()/'apksigner','verify','--min-sdk-version','37',
        '--max-sdk-version','37','--print-certs',local],text=True)
    (folder/'play-services-apex.signer.txt').write_text(apex_signer)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        require(archive.testzip() is None and 'apex_pubkey' in archive.namelist(),'Intact signed GMS APEX')
        manifest=archive.read('apex_manifest.pb')
        require(b'com.google.android.gmssystem' in manifest,'Google Play services APEX manifest')
        payload=folder/'play-services-payload.img';payload.write_bytes(archive.read('apex_payload.img'))
    tree=Image(payload)
    apks=[p for p in tree if p.endswith('.apk')]
    require(len(apks)==1 and 'PrebuiltGmsCore' in apks[0],'Full embedded Play services APK')
    apps={'play-services':audit_apk(tree[apks[0]].read(),folder,'play-services','com.google.android.gms')}
    for label,path,pkg in (
        ('play-store','/my_product/priv-app/Phonesky/Phonesky.apk','com.android.vending'),
        ('gsf','/my_product/non_overlay/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk','com.google.android.gsf')):
        apps[label]=audit_apk(system[path].read(),folder,label,pkg)
    permissions=json.loads((work/'android-auto/permissions.json').read_text())
    require(set(permissions['platform_privileged'])<=auto.allowlist(system),'CN Android Auto privileged permissions')
    features=set();disabled=[];unrelated=[]
    roots=[('system',system),('product',product),('system_ext',ext)]
    if vendor is not None:roots.append(('vendor',vendor))
    for region,source in roots:
        for path,node in source.items():
            if not path.endswith('.xml') or not any(s in path for s in ('/etc/permissions/','/etc/sysconfig/')):continue
            doc,exception=policy_document(region,path,node.read())
            if exception:unrelated.append(exception)
            features.update(n.get('name') for n in doc.iter('feature'))
            for n in doc.iter():
                if n.tag in ('disabled-preinstalled-package','disabled-package') and n.get('name',n.get('package')) in PACKAGES:
                    disabled.append(region+':'+path)
    require(not disabled,'Google packages disabled by system policy '+str(disabled))
    if vendor is not None:
        require({'android.hardware.usb.accessory','android.hardware.bluetooth','android.hardware.wifi'}<=features,
                'CN projection transport features')
    # Parse identities, including apps outside the Google donor directories.
    installed={p:[] for p in PACKAGES}
    with tempfile.TemporaryDirectory(dir=folder,prefix='identity-') as scratch:
        temp=Path(scratch)/'scan.apk'
        for region,source in roots:
            for path,node in source.items():
                if not path.endswith('.apk'):continue
                temp.write_bytes(node.read())
                pkg=subprocess.check_output([sdk()/'aapt2','dump','packagename',temp],text=True).strip()
                if pkg in PACKAGES:installed[pkg].append(region+':'+path)
    require(installed['com.google.android.gms']==[],'Duplicate standalone Play services APK')
    require(installed['com.google.android.gsf']==['system:/my_product/non_overlay/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk'],
            'One Google Services Framework package')
    require(installed['com.android.vending']==['system:/my_product/priv-app/Phonesky/Phonesky.apk'],'One Play Store package')
    require(set(installed[auto.PACKAGE])=={'system:'+auto.BASE}|{'system:'+auto.DEST+'/'+n for n in auto.APKS if n!='base.apk'},
            'One complete Android Auto split group without a second package location')
    receipt={'apex':{'path':apex,'sha256':sha(data),'embedded_apk':apks[0]},'apps':apps,
             'android_auto':{'version':auto.VERSION_NAME,'apks':auto.APKS,
                             'all_platform_privileged_permissions_allowlisted':True},
             'installed_package_paths':installed,'features':sorted(features),'cn_gms_disable_controls_absent':True,
             'inspected_unrelated_donor_xml':unrelated,
             'physical_cn_boot_tested':False,'vehicle_connection_tested':False}
    (work/'gms-verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    print('Verified full CN Google Play services, GSF, Play Store and complete Android Auto integration',flush=True)
