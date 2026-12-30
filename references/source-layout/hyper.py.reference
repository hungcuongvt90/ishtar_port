"""Add Global Google apps to Xiaomi's CN Android 17 product image only."""
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from images import Image, pack
from color import under

# Preload APKs are retained separately for optional installation. Keep the
# system input method and all Xiaomi services, camera and gallery components.
EXTRAS = ('MiShop',)
NAMES = {
    'Phonesky':'com.android.vending', 'GooglePartnerSetup':'com.google.android.partnersetup',
    'GoogleRestore':'com.google.android.apps.restore','GoogleOdad':'com.google.android.odad',
    'GoogleVelvet_CTS':'com.google.android.googlequicksearchbox',
    'GoogleFeedback':'com.google.android.feedback','AndroidAutoStub':'com.google.android.projection.gearhead',
    'SpeechServicesByGoogle':'com.google.android.tts','LatinImeGoogle':'com.google.android.inputmethod.latin',
    'GoogleCalendarSyncAdapter':'com.google.android.syncadapters.calendar',
}


def permissions(tree, donor):
    # Merge just the newly installed packages' Google allowlists. Respect
    # Xiaomi denials and avoid duplicate grants in its existing product XML.
    old = ET.fromstring(tree['/etc/permissions/privapp-permissions-gms-cn-product.xml'].read())
    seen = {(group.get('package'),p.get('name')) for group in old for p in group}
    grants = ET.Element('permissions')
    for suffix in ('product','system_ext','odad'):
        doc = ET.fromstring(donor['/etc/permissions/privapp-permissions-google-'+suffix+'.xml'].read())
        for group in doc.findall('privapp-permissions'):
            pkg = group.get('package')
            if pkg not in NAMES.values():
                continue
            sub = ET.Element(group.tag, group.attrib)
            for item in group:
                key = (pkg,item.get('name'))
                if key not in seen:
                    sub.append(item)
                    seen.add(key)
            if len(sub):
                grants.append(sub)
    if not {'com.google.android.googlequicksearchbox','com.google.android.projection.gearhead'} <= {g.get('package') for g in grants}:
        raise ValueError('Missing Google permissions')
    ET.indent(grants)
    tpl = tree['/etc/permissions/privapp-permissions-gms-cn-product.xml']
    tree['/etc/permissions/privapp-permissions-ishtar-gms.xml'] = tpl.changed(ET.tostring(grants, encoding='utf-8'))
    cfg = ET.fromstring(tree['/etc/sysconfig/google.xml'].read())
    for package in ('com.google.android.gsf', 'com.android.vending', 'com.google.android.projection.gearhead', 'com.google.android.gms'):
        for tag in ['allow-in-power-save', 'allow-in-data-usage-save', 'bg-restriction-exemption']:
            if not any(g.tag == tag and g.get('package') == package for g in cfg):
                ET.SubElement(cfg,tag,package=package)
    ET.indent(cfg)
    tree['/etc/sysconfig/google.xml'] = tree['/etc/sysconfig/google.xml'].changed(ET.tostring(cfg,encoding='utf-8'))


def build(stage):
    work = stage/'mi'
    tree = Image(work/'product.img')
    donor = Image(stage/'gl/my_product.img')
    if b'OS4.0.2.0.XMACNXM' not in tree['/etc/build.prop'].read():
        raise ValueError('Unexpected Xiaomi build')
    out = work/'packed'
    out.mkdir(exist_ok=True)
    opt = work/'optional'
    opt.mkdir(exist_ok=True)
    for app in EXTRAS:
        key = '/data-app/'+app+'/'+app+'.apk'
        (opt/(app+'.apk')).write_bytes(tree[key].read())
    # Google's CN updater stub uses the same package ID as Play Store.
    remove = ['/data-app/'+n for n in EXTRAS] + ['/priv-app/GooglePlayServicesUpdater', '/etc/permissions/cn.google.services.xml']
    for key in list(tree):
        if under(key,remove):
            del tree[key]
    for name in NAMES:
        paths = [p for p in donor if p.endswith('/'+name+'/'+name+'.apk') and '/cust/' not in p]
        if len(paths) != 1:
            raise ValueError((name,paths))
        src = paths[0].rsplit('/',1)[0]
        target = src.removeprefix('/non_overlay')
        if target in tree or not target.startswith(('/app/','/priv-app/')):
            raise ValueError(target)
        for k,v in donor.items():
            if under(k,[src]) and '/oat' not in k:
                tree[target+k[len(src):]] = v
    permissions(tree,donor)
    for key in ['/apex/com.google.android.gmssystem.prodvic.apex','/priv-app/Phonesky/Phonesky.apk',
                '/priv-app/GmsCore/m/independent/AndroidPlatformServices.apk','/app/WebViewGoogle64/WebViewGoogle64.apk']:
        if key not in tree:
            raise ValueError(key)
    print('Packing HyperOS',len(tree),sum(n.size for n in tree.values()),flush=True)
    pack(tree,out/'product.img','lz4hc,9',16384)
    print('Verified Xiaomi product', (out/'product.img').stat().st_size,flush=True)


if __name__ == '__main__':
    build(Path(sys.argv[1]))
