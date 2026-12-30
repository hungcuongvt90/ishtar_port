"""Build a resource-only CN-style skin for the retained Google permission module."""
from dataclasses import replace
from pathlib import Path
import json
import re
import shutil
import stat
import subprocess
import sys
import zipfile
import io
import copy
from checks import require
from framework import android_jar
from framework_base import sdk,sha
from update import digest

SRC=Path(__file__).resolve().parent
SOURCE=SRC/'assets/permission-overlay'
PACKAGE='com.ishtar.permissioncontroller.overlay.coloros'
TARGET='com.google.android.permissioncontroller'
DEST='/overlay/IshtarPermissionControllerOverlay'
APK=DEST+'/IshtarPermissionControllerOverlay.apk'
TARGET_SHA='6cf9509ebb4664fee24ef84396a31379f91ec4562a6852af5c570891bc1b8e67'

def from_rom(root,work):
    from images import Image
    from system_cloud import GLOBAL
    image=root/'v19-final-complete/signed/system.img'
    require(digest(image)==GLOBAL['system'],'Verified Global source for permission resources')
    data=Image(image)['/system/apex/com.google.android.permission_compressed.apex'].read()
    folder=work/'permission-target';folder.mkdir()
    with zipfile.ZipFile(io.BytesIO(data)) as z:data=z.read('original_apex')
    with zipfile.ZipFile(io.BytesIO(data)) as z:payload=z.read('apex_payload.img')
    (folder/'payload.img').write_bytes(payload)
    target=folder/'GooglePermissionController.apk'
    data=subprocess.check_output(['7z','x','-so',folder/'payload.img',
        'priv-app/GooglePermissionController@372527060/GooglePermissionController.apk'])
    require(sha(data)==TARGET_SHA,'Exact original permission APK from the retained signed APEX')
    target.write_bytes(data);return target

def prepare(root,work,target):
    out=work/'permission-overlay';out.mkdir()
    require(target.is_file(),'Original Google permission target APK')
    require(digest(target)==TARGET_SHA,'Pinned original Google permission controller')
    shutil.copyfile(target,out/'GooglePermissionController.apk')
    target=out/'GooglePermissionController.apk'
    overlayable=subprocess.check_output([sdk()/'aapt2','dump','overlayable',target],text=True)
    allowed=set(re.findall(r'^    (style/\S+)$',overlayable.split('name="PermissionControllerStyles"',1)[1].split('name=',1)[0],re.M))
    from xml.etree import ElementTree as ET
    mapping=ET.fromstring((SOURCE/'res/xml/overlays.xml').read_bytes())
    wanted={n.get('target') for n in mapping}
    require(wanted and wanted<=allowed,'Every permission style is explicitly overlayable '+str(wanted-allowed))
    (out/'overlayable.txt').write_text(overlayable)
    # A more specific target configuration wins over an unqualified RRO.
    # Mirror the pinned target's v36 styles so expressive dialogs use our skin.
    table=subprocess.check_output([sdk()/'aapt2','dump','resources',target],text=True)
    configurations={name:set() for name in wanted};current=None
    for line in table.splitlines():
        match=re.match(r'    resource \S+ (style/\S+)',line)
        if match:current=match[1]
        match=re.match(r'      \(([^)]*)\) \(style\)',line)
        if match and current in configurations:configurations[current].add(match[1])
    require(all(value and value<={'','v36'} for value in configurations.values()),'Pinned permission style configurations')
    expressive={name.removeprefix('style/') for name,value in configurations.items() if 'v36' in value}
    require(len(expressive)==12,'All twelve API 36 expressive styles identified')
    resources=out/'resource-src';shutil.copytree(SOURCE/'res',resources)
    versioned=ET.Element('resources')
    for style in ET.fromstring((SOURCE/'res/values/styles.xml').read_bytes()):
        if style.get('name') in expressive:versioned.append(copy.deepcopy(style))
    require(len(versioned)==12,'Complete versioned permission styling')
    (resources/'values-v36').mkdir()
    ET.ElementTree(versioned).write(resources/'values-v36/styles.xml',encoding='utf-8',xml_declaration=True)
    subprocess.run([sdk()/'aapt2','compile','--dir',resources,'-o',out/'compiled.zip'],check=True)
    subprocess.run([sdk()/'aapt2','link','--no-resource-deduping','--manifest',SOURCE/'AndroidManifest.xml',
        '-I',android_jar(),'-o',out/'unsigned.apk',out/'compiled.zip'],check=True)
    subprocess.run([sdk()/'zipalign','-f','4',out/'unsigned.apk',out/'aligned.apk'],check=True)
    keys=root/'build-keys';keys.mkdir(exist_ok=True);key=keys/'ishtar-resource-overlay.jks'
    if not key.exists():
        subprocess.run(['keytool','-genkeypair','-keystore',key,'-storepass','ishtar-development',
            '-keypass','ishtar-development','-alias','ishtar-resources','-keyalg','RSA','-keysize','2048',
            '-validity','10000','-dname','CN=Ishtar Resource Overlay Development'],check=True,capture_output=True)
    apk=out/'IshtarPermissionControllerOverlay.apk'
    subprocess.run([sdk()/'apksigner','sign','--ks',key,'--ks-pass','pass:ishtar-development',
        '--key-pass','pass:ishtar-development','--ks-key-alias','ishtar-resources','--out',apk,out/'aligned.apk'],check=True)
    signer=subprocess.check_output([sdk()/'apksigner','verify','--print-certs',apk],text=True)
    xml=subprocess.check_output([sdk()/'aapt2','dump','xmltree',apk,'--file','AndroidManifest.xml'],text=True)
    require('package="'+PACKAGE+'"' in xml and 'targetPackage' in xml and '"'+TARGET+'"' in xml,'Overlay target identity')
    require('hasCode(0x0101000c)=false' in xml and 'isStatic(0x0101055a)=true' in xml,'Static resource-only overlay')
    with zipfile.ZipFile(apk) as z:
        require(z.testzip() is None and not any(n.endswith(('.dex','.so')) for n in z.namelist()),'Permission overlay has no executable code')
    receipt={'package':PACKAGE,'target':TARGET,'overlayable':'PermissionControllerStyles','priority':20,
        'apk_sha256':digest(apk),'target_sha256':digest(target),'mapped_styles':sorted(wanted),
        'mapped_style_configurations':{name:sorted(value) for name,value in sorted(configurations.items())},
        'signer_sha256':re.findall(r'certificate SHA-256 digest: ([0-9a-f]+)',signer),
        'permission_logic_unchanged':True,'source':'PMA120 CN 17.00.002 OplusPermissionGrant styles adapted to public Android widget attributes',
        'files':{n:digest(out/n) for n in ('IshtarPermissionControllerOverlay.apk','GooglePermissionController.apk','overlayable.txt')}}
    (out/'verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    (out/'signer.txt').write_text(signer)
    print('Verified permission overlay, original controller retained and '+str(len(wanted))+' allowed styles',flush=True)

def assets(tree,folder):
    receipt=json.loads((folder/'verified.json').read_text())
    require(receipt['package']==PACKAGE and receipt['target']==TARGET and receipt['permission_logic_unchanged'],'Permission overlay receipt')
    require(all(digest(folder/name)==pin for name,pin in receipt['files'].items()),'Permission styling assets changed')
    require(DEST not in tree,'Unused permission overlay path')
    file=next(n for p,n in tree.items() if p.startswith('/overlay/') and p.endswith('.apk'))
    return {DEST:replace(tree['/overlay'],nid=-20601),
            APK:replace(file,nid=-20602,mode=stat.S_IFREG|0o644).changed((folder/'IshtarPermissionControllerOverlay.apk').read_bytes())}

def verify_tree(tree,folder):
    receipt=json.loads((folder/'verified.json').read_text())
    require(sha(tree[APK].read())==receipt['apk_sha256'],'Packaged permission styling')

if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
