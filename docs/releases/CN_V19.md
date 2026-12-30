# PMA120 CN GMS V19 Skyward recovery package

This package uses the supplied PMA120 17.0.2.300 CN payload and the Xiaomi ishtar hardware donor. It rebuilds CN's own framework archives. It keeps the CN face and ActivityManager/Circle to Search changes, adds the fingerprint engine and ten wrappers with their original methods retained, and adds the V16–V19 application, display and sensor adapters from IshtarPort.java. The nineteen original standalone Java references remain available.

CN keeps its dual-ABI runtime and zygote64_32 vendor configuration. The native Xiaomi vendor, ODM, calibration, vibrator, IR, boot and module inputs remain CN-specific. The brightness table uses the Xiaomi panel calibration, the automatic curves receive the 20% boost with a 1300-nit ceiling, and the default display profiles use 420 FHD / 560 QHD without changing persisted live user settings.

Android Auto 18.2.664664-release is included with its ARM64, English and xxxhdpi APK splits and the original Google signatures. Its platform privileged requests are checked against CN's framework-res and product permission lists; GET_ROLE_HOLDERS is added separately. The original Android Auto stub is retained as an inactive .reference file. Full Google Play services remains in the original signed CN GMS APEX. The build inspects its embedded Play services APK, verifies Play Store and Google Services Framework, checks for duplicate package locations and conflicting CN GMS-disable policy, and retains the Google setup and configuration files. No Google account or pairing data is packaged.

CN's signed IR Remote stays at /my_product/del-app/ConsumerIRApp. Its four ARM64 libraries are supplied there. No second installed IR package location is created. Stale framework fs-verity metadata is preserved with a .reference suffix and its relocation is recorded.

The recovery archive uses the same fourteen targets, image lengths, helper and boot control program as the audited Global V18/V19 Skyward layout. All fourteen payloads come from the concrete CN staging set. CN filesystems use LZ4HC9 with 16 KiB physical compression clusters, supported by the ishtar kernel's advertised big_pcluster capability. File contents, paths, ownership, modes, labels and symlink targets are compared after compaction. Native partitions and APKs are not removed to meet capacity.

Each AVB footer sits at the required target boundary. CN signs system, system_ext, product, vendor and ODM, retains the original boot/module payloads, and signs the unchanged Skyward recovery payload with the same development key used for the CN chain. The complete AVB chain is verified with flags zero and the donor rollback values retained. The installer checks all image hashes and capacities before writes, verifies all fourteen readbacks, and selects the target boot slot only after success. Existing releases are never overwritten.

The current prepared R8 baseline is .ishtar-work/cn-v19-base/work. All five source ZIP hashes and nineteen extracted/prepared input hashes are checked before building; the latter are in cn-inputs.json. The original baseline pipeline is build.sh cn NEW_BASE_WORK with the documented extractor, EROFS and SDK environment. Its host full-super package is separate from the Skyward output.

With the prepared baseline, JDK 21, Android SDK 37, the pinned EROFS tools and the authorized ishtar ADB connection:

    python3 -Bu ishtar-port/build_cn.py \
      --base-work .ishtar-work/cn-v19-base/work \
      --work .ishtar-work/cn-v19-rebuild \
      --serial 41da8b44

The driver runs host tests, creates and verifies all auxiliary filesystems, composes and probes the actual CN framework, audits full GMS, signs the fourteen images and publishes the audited archive. It does not install, flash or reboot. Fresh system/build/output paths are required; a complete auxiliary image receipt can be reused when its inputs and outputs still match.

Output: patched/ColorOS17_PMA120_17.0.2.300_CN_GMS_R8_RECOVERY_ishtar_SKYWARD_V19.zip and its .sha256 file.

Build evidence includes build/hooks.tsv, build/cn-inputs.json, build/source-sha256.json, probe-verified.json, gms-verified.json, delta-cn-v19.json, expected-system.json, raw-system-verified.json, auxiliary-verified.json, system-verified.json and release-verified.json. The temporary ART probes use CN's rebuilt framework JARs on the connected Global phone. They verify wiring and class resolution; they are not a CN first-boot test. An actual CN boot, head-unit connection, IR transmission and account setup require separate functional checks.
