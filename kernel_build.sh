#!/bin/sh
# Exact GKI source/toolchain; original module trust remains enabled.
set -eu
umask 077
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -ne 3 ]; then
    echo 'Usage: sh kernel_build.sh COMMON_TAR_GZ CLANG_TAR_GZ NEW_OUTPUT_DIRECTORY' >&2
    exit 2
fi
source_archive=$1
compiler_archive=$2
output=$3
[ ! -e "$output" ]
python3 -B - "$src" "$source_archive" "$compiler_archive" <<'PY'
import json,sys,hashlib
from pathlib import Path
pins=json.loads((Path(sys.argv[1])/'kernel/inputs.json').read_text())
for name,key in zip(sys.argv[2:],('source_archive_sha256','clang_archive_sha256')):
    h=hashlib.sha256()
    with open(name,'rb') as stream:
        while data:=stream.read(4*1024*1024):h.update(data)
    if h.hexdigest()!=pins[key]:raise SystemExit('Kernel input differs: '+name)
PY
mkdir -p "$output"
output=$(CDPATH= cd -- "$output" && pwd)
container=ishtar-kernel-$$
docker run -d --platform linux/amd64 --name "$container" --mount "type=volume,src=$container,dst=/work" debian:trixie-slim sleep infinity > "$output/container-id"
finish() { docker stop "$container" > /dev/null; }
trap finish EXIT
docker exec "$container" sh -c 'apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ca-certificates python3 make gcc libc6-dev bison flex libelf-dev libssl-dev bc dwarves cpio kmod lz4 xz-utils file patch git' > "$output/setup.log" 2>&1
docker cp "$source_archive" "$container:/work/common.tar.gz"
docker cp "$compiler_archive" "$container:/work/clang.tar.gz"
for file in kernel_prepare.py checks.py update.py; do docker cp "$src/$file" "$container:/work/$file"; done
docker cp "$src/kernel" "$container:/work/kernel"
docker exec "$container" sh -c 'mkdir /work/common /work/clang && tar -xzf /work/common.tar.gz -C /work/common && tar -xzf /work/clang.tar.gz -C /work/clang && rm /work/common.tar.gz /work/clang.tar.gz && python3 /work/kernel_prepare.py /work/common --configure /work/out > /work/patches.json'
docker exec "$container" sh -c 'PATH=/work/clang/bin:$PATH KBUILD_BUILD_USER=build-user KBUILD_BUILD_HOST=build-host KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP="Wed Apr 15 01:39:41 UTC 2026" make -C /work/common O=/work/out ARCH=arm64 LLVM=1 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-android13-8-00019-gf4321180a397-ab15212794 KCFLAGS=-D__ANDROID_COMMON_KERNEL__ "LD=ld.lld --threads=1 --lto-partitions=8" -j2 Image modules' > "$output/build.log" 2>&1
for item in arch/arm64/boot/Image Module.symvers System.map .config; do
    docker cp "$container:/work/out/$item" "$output/$(basename "$item")"
done
docker cp "$container:/work/patches.json" "$output/patches.json"
PYTHONPATH="$src" python3 -B "$src/kernel_verify.py" "$output"
