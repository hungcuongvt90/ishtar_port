"""Build a private mkfs for fixed-space V16. Read original, private extents from dump.erofs.
No raw writes are made to the source image or a block device.
"""
from pathlib import Path
import re, subprocess, shutil, sys, json
from update import digest
from checks import require
from system_base import BASE

FILES=['/system/framework/services.jar','/system/framework/framework.jar',
       '/my_stock/app/CloudService/CloudService.apk',
       *['/my_stock/priv-app/'+x+'/'+x+'.apk' for x in ('OppoGallery2','AIUnit','BlackListApp')]]


def bounds(tool, image, path):
    text = subprocess.check_output([tool,'-e','--path='+path,image],text=True)
    require('Links: 1 ' in text and 'Layout: 3 ' in text and 'regular file' in text,path)
    spans = re.findall(r'[|] *[0-9]+ *: *([0-9]+)[.][.] *([0-9]+) *[|] *([0-9]+)',text)
    length=int(re.search(r'On-disk size: *([0-9]+)',text)[1])
    require(len(spans)*4096==length and length>0,path+' size')
    first=int(spans[0][0]); require(first%4096==0 and first>0,path)
    for idx, (a,b,n) in enumerate(spans):
        require(int(a)==first+4096*idx and int(b)==int(a)+4096 and int(n)==4096,path+' extent')
    return first,length


# mkfs writes one new compressed file at the end of the scratch image. Relocate
# its tail to the old file's private blocks before writing full EROFS indexes.
# Only the excess prefix needs an appended allocation. All other compressed
# files, metadata, xattrs and directory entries use the standard writer.
RELOCATE = r'''
    erofs_off_t reused = 0, old_start = 0, old_length = 0;
    const char *path = inode->i_srcpath;
    if (path && path[0] == '.' && path[1] == '/') ++path;
    if (path) {
        @RANGES@
    }
    if (old_length) {
        struct z_erofs_extent_item *it;
        erofs_off_t idx = 0;
        char block[4096];
        if (bbits != 12 || inode->idata_size || inode->fragment_size ||
            cfg.c_dedupe || !ptotal || (ptotal & 4095) || old_start + old_length > pstart)
            abort();
        reused = ptotal < old_length ? ptotal : old_length;
        list_for_each_entry(it, &ictx->extents, list) {
            if (it->e.plen != sizeof(block) || it->e.pstart != pstart + idx) abort();
            if (idx >= ptotal - reused) {
                erofs_off_t dst = old_start + (idx - (ptotal - reused));
                if (dst + sizeof(block) > old_start + old_length ||
                    erofs_dev_read(sbi, 0, block, it->e.pstart, sizeof(block)) ||
                    erofs_dev_write(sbi, block, dst, sizeof(block))) abort();
                it->e.pstart = dst;
            }
            idx += sizeof(block);
        }
        if (idx != ptotal) abort();
        fprintf(stderr, "V16 reused %llu bytes for %s, appended %llu", reused | 0ULL, path, (ptotal-reused) | 0ULL);
        fputc(10,stderr);
    }
'''


def prepare(work,out):
    donor=work/'fpfix-manual/fixed-global/system.img';src=work/'erofs-utils-1.8.6'
    require(digest(donor)==BASE['system'],'Expected verified V13 data tree')
    tree=out/'erofs-v16'
    require(not tree.exists(),'Use a fresh tool directory')
    require(digest(src/'lib/compress.c')=='e3cb27cbccec2beac9cbb8c758cb00c710ff252e16b02ea4c7362f9270efbad4','erofs-utils 1.8.6 source')
    ranges={p:bounds(src/'dump/dump.erofs',donor,p) for p in FILES}
    print(ranges,flush=True)
    for p,(a,l) in ranges.items():
        for q,(b,n) in ranges.items():require(p==q or a+l<=b or b+n<=a,'Overlapping regions')
    specs=chr(10).join('if (!strcmp(path, "%s")) {old_start = %dULL; old_length = %dULL;}'%(p,a,l) for p,(a,l) in ranges.items())
    shutil.copytree(src,tree,symlinks=True)
    f=tree/'lib/compress.c'; s=f.read_text()
    def once(old,new):
        nonlocal s
        require(s.count(old)==1,old);s=s.replace(old,new)
    anchor='compressmeta = z_erofs_write_indexes(ictx);'
    once(anchor,RELOCATE.replace('@RANGES@',specs)+anchor)
    once('} else if (!cfg.c_legacy_compress && !ctx->dedupe &&','} else if (false && !cfg.c_legacy_compress && !ctx->dedupe &&')
    once('(void)erofs_bh_balloon(bh, ptotal);','if (ptotal > reused && erofs_bh_balloon(bh, ptotal - reused) < 0) abort();')
    f.write_text(s)
    subprocess.run(['make','-j2','-C',tree/'lib'],check=True)
    subprocess.run(['make','-j2','-C',tree/'mkfs'],check=True)
    (tree/'ranges.json').write_text(json.dumps(ranges,indent=2))
    print('Verified the source extents and built a private mkfs')

if __name__=='__main__': prepare(*map(Path,sys.argv[1:]))
