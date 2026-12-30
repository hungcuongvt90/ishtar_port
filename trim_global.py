"""Keep the Global R8 overlays and file picker while dropping two bundled apps."""
from hashlib import sha256
from xml.etree import ElementTree as ET
import re

# Only these two complete preinstall directories and their own dex sidecars.
APPS = {
    '/my_product/priv-app/GoogleFiles': ('com.google.android.apps.nbu.files',
        '861c1df8561881c45d42c0380c586569c33a26fc2ac6a7cb69032c8b646c02a0'),
    '/my_stock/priv-app/VideoGallery': ('com.coloros.video',
        '94d4d08f946b0691677a5ad0e6ffa1dce5aab5a36dc646ec8d8cb2c1d45b4475')
}
KEEP = ('/my_stock/app/FileManager/FileManager.apk',
        '/system/priv-app/DocumentsUIGoogle/DocumentsUIGoogle.apk',
        '/my_stock/priv-app/OppoGallery2/OppoGallery2.apk')
def excluded(path):
    return any(path == root or path.startswith(root+'/') for root in APPS)

def trim(tree, region):
    if region != 'gl':
        return
    for root, (_, expected) in APPS.items():
        apk = root + '/' + root.rsplit('/',1)[1] + '.apk'
        if apk not in tree or sha256(tree[apk].read()).hexdigest() != expected:
            raise ValueError('Unexpected Global APK '+apk)
    for name in KEEP:
        if name not in tree:
            raise ValueError('Missing retained app '+name)
    for name in list(tree):
        if excluded(name):
            del tree[name]
        elif '/launcher/' in name and name.endswith('.xml') and 'default_workspace' in name:
            data=tree[name].read()
            # Preserve the rest of each launcher XML byte for byte.
            for package,_ in APPS.values():
                expr=rb'<(?:favorite|appicon|appwidget|shortcut)\b[^<>]*\b(?:launcher:)?packageName="'+re.escape(package.encode())+rb'"[^<>]*/>'
                data=re.sub(expr,b'',data)
            if data!=tree[name].read():
                ET.fromstring(data)
                tree[name]=tree[name].changed(data)
