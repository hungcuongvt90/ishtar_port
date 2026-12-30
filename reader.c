/* Read-only erofs-utils 1.8.6 adapter. Reads Android metadata without mounting. */
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include "erofs/dir.h"
#include "erofs/config.h"
#include "erofs/xattr.h"

typedef int (*entry_fn)(const char *, uint64_t, uint64_t, unsigned int,
                        unsigned int, unsigned int, const void *, unsigned int);
struct walk {
    struct erofs_dir_context ctx;
    entry_fn visit;
    const char *path;
    int depth;
};
static int scan(struct erofs_sb_info *, erofs_nid_t, const char *, int, entry_fn);
static int child(struct erofs_dir_context *ctx) {
    struct walk *w = (struct walk *)ctx;
    if (ctx->dot_dotdot) return 0;
    char path[4096];
    int n = snprintf(path, sizeof path, "%s/%.*s", w->path, ctx->de_namelen, ctx->dname);
    if (n < 0 || n >= sizeof path || w->depth > 60) return -1;
    return scan(ctx->dir->sbi, ctx->de_nid, path, w->depth + 1, w->visit);
}
static int scan(struct erofs_sb_info *sb, erofs_nid_t id, const char *path,
                int depth, entry_fn visit) {
    struct erofs_inode i = {.sbi=sb, .nid=id};
    int rc = erofs_read_inode_from_disk(&i);
    if (rc) return rc;
    char names[2048], attrs[8192];
    int size = erofs_listxattr(&i, names, sizeof names), used = 0;
    if (size < 0 && i.xattr_isize) return size;
    for (int off = 0; off < size;) {
        char *key = names + off;
        int len = strlen(key) + 1;
        if (used + len + 4 > sizeof attrs) return -1;
        memcpy(attrs + used, key, len);
        used += len;
        int bytes = erofs_getxattr(&i, key, attrs + used + 4, sizeof attrs - used - 4);
        if (bytes < 0 || bytes > sizeof attrs - used - 4) return -1;
        memcpy(attrs + used, &bytes, 4);
        used += bytes + 4;
        off += len;
    }
    rc = visit(path, id, i.i_size, i.i_mode, i.i_uid, i.i_gid, attrs, used);
    free(i.xattr_shared_xattrs);
    if (rc || !S_ISDIR(i.i_mode)) return rc;
    struct walk w = {.ctx={.dir=&i,.cb=child}, .visit=visit, .path=path, .depth=depth};
    return erofs_iterate_dir(&w.ctx, false);
}
void *open_image(const char *file, uint64_t offset, entry_fn visit) {
    static int initialized;
    if (!initialized++) erofs_init_configure();
    struct erofs_sb_info *sb = calloc(1, sizeof *sb);
    if (!sb) return NULL;
    sb->bdev.offset = offset;
    if (erofs_dev_open(sb, file, O_RDONLY) || erofs_read_superblock(sb) ||
        scan(sb, sb->root_nid, "", 0, visit)) return NULL;
    return sb;
}
int read_node(struct erofs_sb_info *sb, uint64_t id, void *data, uint64_t len) {
    struct erofs_inode i = {.sbi=sb, .nid=id};
    int rc = erofs_read_inode_from_disk(&i);
    if (rc || i.i_size != len) return -1;
    return erofs_pread(&i, data, len, 0);
}
void close_image(struct erofs_sb_info *sb) {
    erofs_put_super(sb);
    erofs_dev_close(sb);
    free(sb);
}
