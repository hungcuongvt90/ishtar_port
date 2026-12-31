# Xiaomi 13 Ultra ROM port

See [the current recovery release record](RELEASE.md) for the archive checksum, validation and remaining connections.

The active source and build commands use stable feature names. ZIPs and installer metadata carry release labels; select the output label with `--label` or [release-inputs.json](release-inputs.json). Historical archives and their verified input paths retain their original labels. See [the Global/CN build and Cloud restore history](docs/releases/V20.md).

All runtime helpers and host DEX patchers live in [IshtarPort.java](IshtarPort.java), the only production Java source. The build exports 28 temporary compilation units inside its work directory. Host classes use feature names such as `AppHooks`, `SensorHooks` and `CompatibilityHooks`. The 19 former standalone sources are preserved byte for byte under [references/standalone-java](references/standalone-java/preserved.json). The [source preservation index](references/source-layout/preserved.json) records every original source, the stable replacement path and its checksummed `.reference` copy. No original port code was discarded. The CN IR Remote port and bundled Android Auto 18.2.664664 are carried forward from [the port release history](docs/releases/V19.md).

The [December 29 Xiaomi vendor audit](XIAOMI_VENDOR_AUDIT.md) compares the actual stock OTA with Global V18, records the hardware inventory and identifies additional touch, IR and charging integration work. The [connection review](CONNECTIONS.md) records the subsequent touch, game lifecycle, charging, display and haptic bridges and their validation limits. The [recovery sources](recovery/README.md) include the installer helper and complete Skyward port patch.

To retain the Global ROM's original kernel and root vbmeta, use this build mode.
It writes to `patched/stock-kernel/` and checks the original boot and vbmeta bytes
after auditing all fourteen images. The tethering and idle kernel patches are inactive.

```sh
sh ishtar-port/build.sh --release --label V21 --stock-kernel --serial DEVICE_SERIAL \
    --work "$PWD/.ishtar-work/stock-kernel-release"
```

The Global recovery pipeline accepts the verified kernel output described in
[the kernel build notes](kernel/README.md). Build that output first, then run:

```sh
export ANDROID_HOME="$HOME/Documents/workspace/work/android_sdk_root"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
sh ishtar-port/build.sh --release --label V23 --serial DEVICE_SERIAL \
    --kernel-build NEW_KERNEL_OUTPUT \
    --work "$PWD/.ishtar-work/global-release"
```

Use an unused work directory. The pipeline verifies the pinned prior release and preserved source inventory, runs host tests, rebuilds the framework, runs disposable checks on the connected ishtar, then verifies the filesystem, AVB images and all fourteen recovery payloads before publishing the labelled ZIP and checksum under `patched/`. It does not flash or reboot the phone. The default input paths in `release-inputs.json` identify immutable local build evidence; they do not select a source-code generation. Physical charging, touch, haptic and display checks with the new framework remain pending until the resulting build is flashed.

The original full donor build remains available through `sh ishtar-port/build.sh --base TARGET NEW_WORK_DIRECTORY`; the existing `cn`, `gl`, `mi` and `all` entry points are retained. Historical release notes below describe the corresponding prior archives.

For the Global R8 Skyward update, see [V18 brightness and Xiaomi sensor changes](docs/releases/V18.md), [V17 Cloud, Photos and packing changes](docs/releases/V17.md), [V16 changes and verification](docs/releases/V16.md), [V15 display and fingerprint changes](docs/releases/V15.md) and [V14 build and device checks](docs/releases/V14.md). These installers need both slot maps to be present. The two maps on the test phone share system storage.

Global R7 targets `ishtar` with ColorOS 17 CPH2841 17.0.2.300 EX01. The Malaysia donor provides the system. New users get English and the Vietnam region (`en-VN`). The native panel is 1440 × 3200 at 640 dpi. The zoom control uses the five panel densities 500, 560, 640, 680 and 720. Startup leaves manual display and font choices alone.

CN R7 uses the PMA120 17.0.2.300 donor, English (Vietnam) for new users and the original CN service region. It keeps CN_all, ALLNET, the CN launcher and the dual-ABI runtime. The Global and CN builds share one driver and patch logic. Donor hashes, ARM64 instructions, app checks and framework outputs are verified by region. CN has only been checked offline.

For release checks, on-device results and limits, see [BUILD_REPORT.md](BUILD_REPORT.md). Fingerprint enrollment failed on Global R7. See [the investigation notes](docs/releases/FINGERPRINT_R7.md).

The build scripts use the five ZIPs in `inputs.sha256`. The two ColorOS v1.0 ZIPs provide the ishtar hardware integration. Keep them alongside the three donor ZIPs in the directory above this source folder. The scripts verify all five SHA-256 digests and leave the originals unchanged.

## Rebuild

Use macOS or Linux with Python 3.10+, a C compiler, OpenSSL, JDK 21, Android SDK command-line tools, and the development libraries for LZ4 and zlib. Allow about 120 GiB free in addition to the input ZIPs for an all-variant build. The temporary MKFS file can show a 2 TiB logical size before truncation. Check real usage with `du -h`.

Use the Android SDK tool set containing `smali-dexlib2-3.0.9.jar` and `guava-33.4.0-jre.jar` under `cmdline-tools/latest/lib/external`. Point `ANDROID_SDK_ROOT` there and put the JDK's `bin` on PATH. Both ColorOS builds require Android SDK Build Tools 37.0.0 including D8, dexdump and zipalign. Only the ColorOS builds need Java.

Install the pinned extractor. Include its installation folder on PATH.

```sh
GOBIN="$HOME/.local/bin" go install github.com/ssut/payload-dumper-go@v0.0.0-20260923043722-c3a50ba8d784
export PATH="$HOME/.local/bin:$PATH"
```

Build EROFS 1.8.6 from its official tag. The macOS compatibility edit uses the host random API. Use compiler flags for your local library directory if it is outside the default search paths, such as `CPPFLAGS=-I/opt/homebrew/include` and `LDFLAGS=-L/opt/homebrew/lib` on Apple Silicon with Homebrew. Configure with position-independent code so the reader can link against the static archive.

```sh
mkdir -p "$HOME/.local/src/ishtar-tools"
cd "$HOME/.local/src/ishtar-tools"
curl -fL -o erofs.tar.gz https://codeload.github.com/erofs/erofs-utils/tar.gz/refs/tags/v1.8.6
printf '%s  %s\n' 5b221dc3fd6d151425b30534ede46fb7a90dc233a8659cba0372796b0a066547 erofs.tar.gz | shasum -a 256 -c
tar -xf erofs.tar.gz
cd erofs-utils-1.8.6
if [ "$(uname -s)" = Darwin ]; then
    python3 - <<'PY'
from pathlib import Path
p=Path('lib/uuid.c')
s=p.read_text()
assert s.count('r = getrandom(out, size, flags);') == 1
p.write_text(s.replace('r = getrandom(out, size, flags);','arc4random_buf(out, size); r = size;'))
PY
fi
./autogen.sh
CFLAGS="${CFLAGS:--O2} -fPIC" ./configure --disable-fuse --without-selinux --without-uuid \
    --disable-lzma --without-zstd --without-libdeflate --enable-static --disable-shared
make -j8
export ISHTAR_EROFS_SRC="$PWD"
export PATH="$ISHTAR_EROFS_SRC/mkfs:$PATH"
cd ..
curl -fsSL 'https://android.googlesource.com/platform/external/avb/+/761178607206f4cb2af79ed9eec52d8cbd814adb/avbtool.py?format=TEXT' \
    | python3 -c 'import base64,sys;sys.stdout.buffer.write(base64.b64decode(sys.stdin.buffer.read()))' > avbtool.py
export ISHTAR_AVBTOOL="$PWD/avbtool.py"
```

After preparing the dependencies, run the following from the parent directory of `ishtar-port`. The build creates a new staging directory, so the last argument must be an unused path. Use a workspace on the same filesystem as `patched/` for publication.

```sh
export ANDROID_SDK_ROOT="$HOME/Library/Android/sdk"  # adjust for your host
export PATH="$ANDROID_SDK_ROOT/platform-tools:$PATH"
export ISHTAR_EROFS_SRC="$HOME/.local/src/ishtar-tools/erofs-utils-1.8.6"
export ISHTAR_AVBTOOL="$HOME/.local/src/ishtar-tools/avbtool.py"
export PATH="$ISHTAR_EROFS_SRC/mkfs:$PATH"
sh ishtar-port/compile.sh "$ISHTAR_EROFS_SRC"
PYTHONPATH=ishtar-port python3 -m unittest discover -s ishtar-port/tests -v
# Choose the desired target and an unused workspace.
sh ishtar-port/build.sh cn "$PWD/ishtar-rebuild-300-cn-r7"
# Global uses the same driver with gl in place of cn.
```

On the original build Mac, the prebuilt dependencies live in `.ishtar-work/erofs-utils-1.8.6` and `ishtar-debug-2026-12-23/tools/`. The latter contains the pinned AVB tool and payload extractor. The SDK is in `$HOME/Documents/workspace/work/android_sdk_root`.

The build runs independent checks even if another patch fails. The report in `WORK/build-report.json` lists successes, failures and blocked steps. A failed required patch or failed verification blocks publication. The driver never replaces an existing ZIP or checksum. Preserve existing releases and use an isolated project copy when rebuilding the same version.

### Skyward recovery repack

Use Global R8 Skyward V9 for the unlocked Xiaomi 13 Ultra (ishtar) running the tested Skyward 0.5.2 legacy LZ4 fix. The ZIP uses the same API 3 script through Skyward Install from local storage or ADB sideload. The archive contains development images and has no Xiaomi OTA signature. Verify the SHA-256 against the release table before installation. Confirm matching firmware and an accessible backup of important user data first.

**Installing writes the slot opposite the recovery slot.** Start the install from the slot you want to preserve. Slot A shares storage with B on the captured device. The package leaves userdata, partition sizes, logical partition metadata, boot selection and reboot alone. Switching systems may still make encrypted data inaccessible. The saved partition images do not include personal data.

1. In Skyward, open Install and choose the V9 ZIP from local storage, or choose ADB sideload and send the same ZIP. Keep the USB connection stable until Skyward finishes.
2. Wait for the installer to report that the images verified. On any error, stay in recovery and save `/skyward/run/install-script.log` and `/skyward/run/recovery.log`. Do not switch slots or reboot after an error.
3. Only after success, open Reboot, choose Next boot, select the slot you just wrote, and slide to switch. Check the selected letter before starting System. If it cannot be confirmed, stay in recovery.

Global V9 uses the same 13 image payloads as V4. Files by Google and ColorOS Videos are removed. My Files, Photos and the Android document picker remain. The signed system image fills the existing 5,366,452,224-byte extent. Boot, init_boot, vendor_boot, dtbo and recovery images occupy their complete physical partitions so their AVB footers remain at the locations the bootloader reads. `vbmeta_system` uses the device's existing 2026-11-01 rollback level. The helper checks the seven logical image lengths, physical capacities, AVB-footer image sizes, OTA state and source hashes before writing. It reads back each write and then verifies the image set again.

V4 rejected every B mapping. During an API 3 install, Skyward detaches the previous filesystems and keeps service files locked in RAM. V5 checks the running recovery binary, both slot layouts, the exact live linear tables, device dependencies, mount namespaces, open users and file coverage in locked resident memory. It leaves the recovery's B mappings in place. The helper creates temporary A mappings as needed and removes only the mappings it created. Never force an unmount or a mapping change to pass these checks.

The packaged preflight ran on the connected phone from a copy of the installer and the ZIP prefix in recovery RAM. It checked four detached B mappings. Skyward can create further mappings during installation. Actual writes, complete local and sideload transfers, slot selection, boot and data decryption remain untested with V5.

Run `python3 ishtar-port/recovery_pack.py --audit --hashes ZIP` for the full host audit. To rebuild the V5 installer with a replacement Android helper, run `python3 ishtar-port/recovery_layout.py V4_ZIP ARM64_HELPER NEW_ZIP`. The pinned V4 input is stored under `.ishtar-work/global-v4/`. It is retained for rebuilds only.

Skyward 0.5.2 rejected the ishtar recovery partition because its Android v4 boot header declares 1580 bytes, while the standard parser expects 1584 for v4. The source in `skyward-src/skyward-src` now recognizes that exact ishtar form while keeping other header checks intact. The install log later exposed a second issue. Recovery preservation read a stock recovery ramdisk in Android's legacy LZ4 framing with the standard LZ4 frame decoder, which fails on large compressed blocks. A bounded legacy decoder now handles those blocks in both recovery detection and the recovery packer. The rebuilt image is `skyward-src/recovery/skyward-v0.5.2-ishtar-coloros17-legacy-lz4fix.img`; its extracted `system/bin/recovery` matches the cross-compiled binary and it has an AVB footer. The Global recovery ZIP does not depend on `bootctl` or pre-existing slot-A mapper nodes. It does not switch slots or reboot.

Select `gl`, `cn`, `mi` or `all` as the first argument. Supply a new directory for each build. ZIPs and SHA-256 files go under `patched/`. This is a repeatable build procedure. A different development key or newly generated AVB salts will produce different checksums.

The two ColorOS builds install the Xiaomi-signed camera from ishtar OS4.0.2.0 under `/system/priv-app/XiaomiCamera/`, retaining the port's compatible ARM64 libraries and launcher routing. Earlier ports used a different signing certificate. Compatibility with those installations needs a separate check. CN retains its China service region alongside the en-VN locale.

The key defaults to `~/.config/ishtar-port/development.pem`. To use your own RSA-2048 AVB development key, set `ISHTAR_AVB_KEY` to its path and restrict the file to owner-only access. Keep the private key out of any source bundle or release. The public key is included with each ZIP. The build does not unlock, flash, format or reboot a phone.

## Standard host packages

These instructions apply to full super archives. For Skyward V5 use the recovery instructions above.

Read the ZIP's `README.txt` before using the updater. These are development builds for unlocked ishtar devices with the matching Xiaomi firmware. The updater replaces the entire logical super layout and installs the boot images to A. Physical slot B, modem and bootloader firmware, recovery, and user data are left alone. Slot B will have no populated logical partitions after installation. Switching OS families may require a separate data format. Never relock the bootloader with these images installed.

The standard host updater runs in bootloader fastboot. It defaults to verifying extracted images only. Its `--check SERIAL` option adds read-only preflight in bootloader fastboot. It refuses to write if bootloader identity, lock, slot, snapshot or partition size checks are unavailable or fail. The included updater covers all seven image targets. The checked R6 to R7 installation uses a narrower set after matching every current partition to the previous release. Never assume another device has the same baseline.

### Check screen-off wake locks

Let the phone settle with its screen off before running the following command on the host.

```sh
python3 ishtar-port/idle_check.py SERIAL
```

This reads Android power state four times over one minute. It fails for long partial locks, an interrupted screen-off test, missing fields or fewer than two clear samples. A clear sample has zero locks, zero PowerManager wake-lock references and both suspend blockers released. The check installs nothing and changes no settings. It measures Android wake locks. It cannot establish overnight drain, modem power or kernel sleep residency.

### Check phone calls and cellular display

On an active SIM, compare the lock-screen name with the carrier in Android's registered service state. Use a real incoming call with vibration enabled, allow it to ring, then confirm vibration stops when ringing ends. Inspect `dumpsys vibrator_manager` for a Telecom ringtone event. No carrier label or signal level is hard-coded. A real loss of service must still appear on the phone.

### Check the system camera after first boot

Use an unlocked screen and an authorized Android ADB connection. Both ColorOS ZIPs include the standalone checker. It reads the active APK path, checksum, system and privileged package flags and the system camera grant. With `--preview` it also opens the camera and looks for a live camera service client across three samples. Complete first-run prompts on the phone. The tool does not grant permissions, take photos or record video.

```sh
python3 camera_check.py SERIAL
python3 camera_check.py SERIAL --preview
```

Check the actual preview, autofocus and saved images on the four rear lenses and the front camera. Check video, audio, lens switching, review from the thumbnail, the lock-screen shortcut and relaunch after a reboot. A live camera client alone cannot establish image quality or successful saving.

### Verify a flash from recovery

Run the companion tool from the source tree with the trusted ZIP and its adjacent checksum file. Use the device serial from `adb devices`. This requires slot A recovery with shell access to the block devices and no install or update running.

```sh
python3 ishtar-port/readback.py SERIAL patched/ColorOS17_CPH2841_17.0.2.300_EX01_VN_R6_ishtar_TEST.zip
```

For a private test image, the second argument can also be a trusted local build directory containing `manifest.json` and `images/`. The tool verifies every local image against the manifest before using ADB. Keep an independent copy of the expected hashes. A local manifest alone cannot establish the source of the files.

For ZIP input the tool checks the ZIP digest. Both modes compare the manifest hashes with all of `super` and the written length of each boot image. The tool reads only, leaves the recovery mounts intact and does not switch slots. A match confirms the bytes at the time of the check. A later update can change super metadata. Check Android boot and hardware separately.

Use [BUILD_REPORT.md](BUILD_REPORT.md) for the ROM changes, audit results and device test plan.


### Verified R8 build files

| Build | Archive in patched/ | SHA-256 |
| --- | --- | --- |
| Global Skyward V9, full physical AVB images and rollback match | `ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY_ishtar_SKYWARD_V9_FIXED.zip` | `bd4e4daab8b678ac60705da03e209bb8b2fc6944e10590832c8cad2e3aacae44` |
| CN GMS, standard host package | `ColorOS17_PMA120_17.0.2.300_CN_GMS_R8_ishtar_TEST.zip` | `07785eb6ad84ee3b4ab4d45c20d833025d581c0f1c093880cab67be3f2443fb7` |

Global V5 leaves about 59.2 MiB of internal padding after the verified filesystem and its hash tree. This padding belongs to the image and does not add user storage. CN uses a full super image with a different layout. Use the CN host updater only. Keep CN separate from the Global recovery installer. The separate hash files can be checked from within the patched directory. CN was verified offline. Global V5 also passed a read-only preflight in the tested recovery.
