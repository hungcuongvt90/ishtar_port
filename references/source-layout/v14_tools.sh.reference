#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export ANDROID_NDK_HOME="$ANDROID_SDK_ROOT/ndk/29.0.14206865"
export RUSTUP_TOOLCHAIN=1.100.0
out=$(cd "$1" && pwd)
stripper=$(find "$ANDROID_NDK_HOME/toolchains/llvm/prebuilt" -name llvm-strip | head -1)
(cd r8-recovery-build/bootctl && cargo ndk -t arm64-v8a --platform 29 build --offline --locked --release &&
 cp target/aarch64-linux-android/release/ishtar-bootctl "$out/bootctl")
(cd r8-recovery-build/helper && cargo test --offline --locked && cargo build --offline --locked &&
 cargo ndk -t arm64-v8a --platform 29 build --release --offline --locked &&
 "$stripper" -o "$out/helper" target/aarch64-linux-android/release/ishtar-recovery-helper)
file "$out/bootctl" "$out/helper"
