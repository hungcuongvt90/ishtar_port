from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from color import BASE
from images import Image, Node, pack
from package import REC, RESERVE, info, recovery
from superimg import MIB, COPIES, SLOT, SUPER, Original, copy_range, layout, validate, zip_offset


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Original(BASE['cn']).head

    def test_geometry(self):
        head=layout(self.base,{'system':4096,'vendor':8192})
        self.assertEqual(validate(head),{'system':(MIB,4096),'vendor':(2*MIB,8192)})

    def test_metadata_damage(self):
        head=layout(self.base,{'system':4096})
        for pos in [4096+9,8192+9,12288+SLOT+12]:
            damaged=bytearray(head)
            damaged[pos]^=1
            with self.assertRaises(ValueError):
                validate(damaged)
        for pos in [12,257]:
            damaged=bytearray(head)
            for i in range(COPIES):
                damaged[12288+i*SLOT+pos]^=1
            with self.assertRaisesRegex(ValueError,'checksum'):
                validate(damaged)

    def test_partition_overflow(self):
        for sizes in ({'system':SUPER},{'system':SUPER-MIB,'vendor':4096},
                      {'system':0},{'vendor':8},{'/path':4096}):
            with self.subTest(sizes=sizes), self.assertRaises(ValueError):
                layout(self.base,sizes)

    def test_short_source(self):
        from io import BytesIO
        with self.assertRaises(EOFError):
            copy_range(BytesIO(b'short'), BytesIO(),100)

    def test_offset_zip64(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'small.zip'
            with zipfile.ZipFile(p,'w',allowZip64=True) as z:
                z.writestr(info(REC),bytes(RESERVE))
                with z.open(info('images/super.img'),'w',force_zip64=True) as f:
                    f.write(b'example')
            with zipfile.ZipFile(p) as z:
                z.fp.seek(zip_offset(z,'images/super.img'))
                self.assertEqual(z.fp.read(7),b'example')
                self.assertEqual(z.read(REC),bytes(RESERVE))
            s=recovery('TEST',{'super':{'offset':123,'size':7,'sha256':'a'*64}},1000)
            self.assertEqual(len(s),RESERVE)
            self.assertIn(b'process super 123 7 ',s)


class ErofsTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'tree.img'
            origin=object()
            attrs={'security.selinux':b'u:object_r:system_file:s0', 'user.raw':b'\x00\xff\x02'}
            long='x'*130
            folder=Node(origin,1,0,stat.S_IFDIR|0o751,1000,1001,attrs)
            payload=(b'abcdef123x'*500)+bytes(range(256))
            file=Node(origin,2,len(payload),stat.S_IFREG|0o640,1001,1002,attrs)
            alias=Node(origin,3,0,stat.S_IFLNK|0o777,1000,1000,{}).changed(long.encode())
            tree={'/':folder,'/d':folder,'/d/'+long:file,'/d/hardcopy':file,'/d/link':alias}
            original=Node.read
            with patch.object(Node,'read',lambda n: payload if n is file else original(n)):
                pack(tree,p)
            out=Image(p)
            self.assertEqual(out['/d/'+long].nid,out['/d/hardcopy'].nid)
            self.assertEqual(out['/d/link'].read(),long.encode())
            self.assertEqual(out['/d/'+long].read(),payload)
            self.assertEqual(out['/d/'+long].attrs,attrs)
