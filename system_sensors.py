"""Rebuild V18 with the V17 application set and verified sensor adapters."""
from pathlib import Path, PurePosixPath
from unittest.mock import patch
import json,sys
from checks import require
from images import Image,verify
from update import digest
import pack_filesystem
import system_display
from system_apps import prepare_assets,verify_timestamps
import sensor_config

TIMESTAMP=1798502400
BASE='271a010710b067e298981798ee76b129b6b9036c82dcd427212cb2b0f51dffbd'

def compose(root,work):
    tree,files=system_display.compose_original(root,work)
    expected=Image(root/'v17/signed/system.img')
    for name in ('framework','services','oplus-services'):
        path='/system/framework/'+name+'.jar'
        data=(work/'build'/(name+'.jar')).read_bytes()
        require(digest(work/'build'/(name+'.jar'))==json.loads((work/'build/verified.json').read_text())[name],name+' pin')
        tree[path]=files[path]=tree[path].changed(data)
        expected[path]=expected[path].changed(data)
    for path in (sensor_config.CONFIG,sensor_config.CURVE):
        data=(work/'config'/PurePosixPath(path).name).read_bytes()
        template=tree.get(path,tree[sensor_config.CURVE])
        tree[path]=files[path]=template.changed(data)
        expected[path]=expected.get(path,expected[sensor_config.CURVE]).changed(data)
        for parent in PurePosixPath(path).parents:files[str(parent)]=tree[str(parent)]
    verify(expected,tree)
    (work/'delta-v18.txt').write_text(chr(10).join(sorted(files))+chr(10))
    return tree,files

def build(root,work):
    require(digest(root/'v17/signed/system.img')==BASE,'Expected verified V17 system')
    prepare_assets(root,work)
    tool=work/'erofs-v16'
    require(tool.is_symlink(),'Expected temporary retained mkfs link')
    tool.unlink()
    # Reused extents belong to the pinned V13 base cloned by the writer.
    with patch.object(pack_filesystem,'FILES',pack_filesystem.FILES+['/system/framework/oplus-services.jar']):
        pack_filesystem.prepare(root,work)
    pins=json.loads((work/'build/verified.json').read_text())
    (work/'build/verified').write_text(pins['framework']+' '+pins['services']+chr(10))
    original=system_display.compose
    with patch.object(system_display,'compose_original',original,create=True),patch.object(system_display,'compose',compose):
        system_display.build(root,work,TIMESTAMP)
    verify_timestamps(root,work)
    final=Image(work/'signed/system.img')
    for path in (sensor_config.CONFIG,sensor_config.CURVE):
        require(final[path].read()==(work/'config'/PurePosixPath(path).name).read_bytes(),path)
    require(final['/system/framework/oplus-services.jar'].read()==(work/'build/oplus-services.jar').read_bytes(),'Final sensor services')
    print('V18 image retains every V17 file except the declared framework/configuration changes',flush=True)

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
