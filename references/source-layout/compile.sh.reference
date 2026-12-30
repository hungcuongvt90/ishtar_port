#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
lib=$1
zstd=
if grep -q '^#define HAVE_LIBZSTD 1$' "$lib/config.h"; then
    zstd=-lzstd
fi
# Word splitting allows the conventional space-separated compiler flags.
"${CC:-cc}" ${CPPFLAGS:-} ${CFLAGS:--O2} -DNDEBUG -DHAVE_CONFIG_H -D_FILE_OFFSET_BITS=64 -fPIC -shared \
    -I"$lib" -I"$lib/include" "$root/reader.c" "$lib/lib/.libs/liberofs.a" \
    ${LDFLAGS:-} -llz4 -lz $zstd -o "$root/reader.so"
