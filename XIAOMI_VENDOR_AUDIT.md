# Xiaomi stock hardware audit — December 29, 2026

The earlier sensor audit did not establish completeness against Xiaomi stock. This audit compares the actual ishtar OS4.0.2.0 OTA with the verified Global ColorOS V18 package and checks the running phone.

The strongest additional porting opportunity is the **Xiaomi TouchFeature connection**. ColorOS sends touch controls to an absent OPPO HAL. Xiaomi's driver, HAL and documented double-tap protocol are already present. **Mi Remote** is also absent, although the standard IR HAL is registered. **Charging controls** need more integration than the existing read-only battery adapter. These findings do not establish a missing physical driver.

## Porting priorities

| Area | Evidence | Appropriate change | Status in V18 |
| --- | --- | --- | --- |
| Double-tap wake | Stock `TouchWakeUpFeatureManager` uses Xiaomi TouchFeature v2, touch ID 0, mode 14, values 0/1. `ro.vendor.touchfeature.type=183` advertises double-tap support. ColorOS `ColorTouchNodeManagerService` calls `vendor.oplus.hardware.touch.IOplusTouch/default`, which is absent on the phone. | Connect the existing ColorOS control path to Xiaomi's HAL. Preserve the caller permissions, proximity guard, screen state and user selection. Validate a real screen-off double tap and disabling the setting. | No Xiaomi touch adapter found. The ColorOS preference is enabled on the captured phone, which alone does not prove it reaches the controller. |
| Touch game tuning and orientation | Stock ishtar features enable `support_touchfeature_gamemode`; Xiaomi exposes its own game, threshold and direction modes. The OPPO touch endpoint is absent. | Map only controls with verified equivalent meanings and ranges. Keep unsupported nodes unavailable. | Candidate for a separate adapter; a blanket OPPO node-number translation is not justified. |
| IR remote | `android.hardware.ir.IConsumerIr/default` and the framework `consumer_ir` service are registered. Xiaomi's `com.duokan.phone.remotecontroller` is absent. The stock signed APK is available locally. | Add or distribute the original Mi Remote client after launch and physical transmit testing. No replacement IR driver is indicated. | HAL and feature declaration present; stock Mi Remote client absent. |
| Charging controls | Xiaomi MiCharge is running. `IshtarCharge.java` implements health and wired fast-charge status reads only. Stock init assigns access to reverse-charge controls. | Trace each ColorOS control to its Xiaomi equivalent, including state reporting, error handling and thermal policy. Test with the required charger/accessory. | Existing adapter does not implement charge-limit writes or reverse wireless charging. Physical operation of those settings remains unverified. |
| Xiaomi UniPerf | Stock includes an `IUniperf/default` service, client/controller libraries and Mispeed/hint configurations absent from the port. | Evaluate its HyperOS dependencies and any useful ColorOS performance entry points before integrating the complete service/configuration set. | Missing stock software stack; not evidence of a missing CPU/GPU driver. |
| Display-specific controls | Xiaomi displayfeature and panel payloads are present. Stock enables HDR/HBM and screen-enhancement features. Existing `IshtarPanel` applies ColorOS color matrices. | Audit individual displayfeature commands and their ColorOS callers before mapping additional controls. Measure panel behavior. | Further candidate. This audit does not establish that HDR, HBM or panel modes fail. The V18 brightness target increase is not a luminance measurement. |

The stock `TouchService.apk` was investigated. Its small implementation is mainly PencilEngine/stylus software. Copying that APK would not supply the phone's missing ColorOS-to-TouchFeature connection. Likewise, generic MIUI classes mentioning ToF, foldable displays or glove mode are not sufficient evidence that those features belong on ishtar.

## Verified hardware base

All 22 extracted/reused Xiaomi partition images matched the size and SHA-256 recorded in the OTA payload manifest. The OTA archive itself matched the existing input pin. This includes the actual vendor, ODM, module partitions, system companions, boot/device-tree images, DSP and modem images. Bootloader partitions were not part of this audit.

The inventory reads file contents, symlinks, ownership, modes, SELinux labels, ELF dependencies, init service definitions and VINTF declarations across nine stock filesystem images and seven ColorOS filesystem images. The comparison uses the release ZIP directly for ColorOS.

| Partition | Stock files/symlinks | Port files/symlinks | Stock paths absent from port |
| --- | ---: | ---: | ---: |
| vendor | 3,623 | 3,623 | 16 |
| odm | 2,005 | 2,009 | 4 |
| vendor_dlkm | 302 | 305 | 0 |
| system_dlkm | 19 | 19 | Versioned paths differ; both contain zram and zsmalloc |

Counts exclude directories. A matching path does not imply matching contents: vendor has 158 changed common file contents and ODM has 198. The newer stock module binaries also differ from the port's binaries. These differences are retained in the inventories rather than treated as missing hardware.

- **Modules:** all 292 stock vendor module filenames are present in ColorOS, with three additional port modules. Both core module functions are present under the port's kernel version directory. No stock `modules.load` entry was removed. Matching module-internal names against `/proc/modules` leaves only `llcc_perfmon` and `mmrm_test_module` unloaded in the capture. This is a presence/loading check, not a functional test of every driver.
- **Kernel versions:** stock core modules identify 5.15.197; the running port identifies 5.15.194. Vendor modules identify a separate 5.15.78 build baseline. Matching filenames or vendor vermagic strings do not establish that arbitrary replacement modules can be mixed safely.
- **Device trees:** parsed all 57 overlays and eight vendor-boot base trees. Paired overlays by model and SoC/board identifiers, then normalized fragment targets through their fixup symbols. No overlay hardware nodes were missing, including the three ishtar variants. Overlay `compatible`, `reg`, `status` and `firmware-name` properties matched. Base-tree node paths also matched; other properties differ between builds. Raw fragment numbers and overlay table order are not stable identities.
- **Native dependencies:** no additional missing ARM/ARM64 `DT_NEEDED` library names remained after accounting for the captured APEX libraries. Hexagon dependencies are recorded separately. This does not prove symbol/version compatibility, linker-namespace access or every dynamic `dlopen` path.
- **Runtime:** Xiaomi touch, MiCharge, thermal, SSC/sensor communication and sensor calibration processes are running. Camera, GNSS, Bluetooth audio, standard sensors, IR and vibrator services are registered. ThermalService reports a connected HAL with live temperatures and cooling-device data. Presence is not a complete physical test.

The previous V18 sensor probes established registration of all 87 data sensors. They do not prove camera autofocus/ToF, SAR/modem behavior, touch gestures, charging controls or other native hardware paths.

## Actual stock omissions and declaration differences

The 16 absent vendor files consist of 11 UniPerf service/library/configuration-registration files, two legacy face init/manifest files, and three diagnostic/storage-init files. The four absent ODM files are `MispeedDeviceConfig.json`, `MispeedMapConfig.json`, `UniperfHintMapsConfig.xml`, and `/odm/mount/camera/lib/rfsa/adsp/libcalculator_skel.so`. The latter remains a recorded DSP-library omission; this audit found no evidence establishing it as a required camera runtime component.

Normalizing VINTF entries into individual interface instances avoids counting an expanded manifest element as a missing HAL. Stock has 245 distinct instances and the port has 246. Nine exact stock declarations are absent:

| Stock declaration | Assessment |
| --- | --- |
| Xiaomi `IVibrator/vibratorfeature` | The port publishes `IVibrator/default`; the existing haptics adaptation deliberately changed this connection. Stock now declares both names. A second manifest entry alone would not register another Binder instance. |
| Legacy `IBiometricsFace/default` HIDL | ColorOS declares an AIDL face implementation. Enabling the old example service alongside it is not a verified upgrade. |
| HIDL `IAtCmdFwd/AtCmdFwdService` | ColorOS declares the AIDL AtCmdFwd endpoint. This is a format/instance replacement requiring interoperability checks, not an absent radio driver. |
| `IUniperf/default` | Confirmed absent stock performance service. See priorities above. |
| `IAppLauncherService/default` | Qualcomm system software endpoint; no missing physical hardware identified. |
| `ISystemEvent/default`, `ISystemResource/default` | Stock system-helper endpoints absent; useful consumers and dependencies need verification. |
| `IHypSysSsi/default`, `IHypSysSsiIntl/default` | HyperOS system software endpoints absent; not standalone device drivers. |

Init parsing found 475 distinct stock service names and 807 port service names. Missing-service and missing-executable lists include optional factory services, generic board configurations, alternative startup files and mount-path aliases. They are investigation lists. They must not be used to auto-enable every stock service.

## Inputs, evidence and reproduction

Evidence directory: [`../.ishtar-work/vendor-audit-20261229/`](../.ishtar-work/vendor-audit-20261229/).

| Input | SHA-256 |
| --- | --- |
| Xiaomi `ishtar-ota_full-OS4.0.2.0.XMACNXM-user-17.0-cc3b903381.zip` | `54d80e47ab6077ea6ac735faf1d8cdbf59bdeb9b504c0602391e7946f797b94a` |
| ColorOS `ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY_ishtar_SKYWARD_V18.zip` | `6b923d86e1d64fb30776b402b939df8e8ef168f7ca6f87e9f223586d06ac73ea` |

Important artifacts:

- `stock-verified.json`, `ota-partitions.json`: stock image provenance and verified partition digests.
- `stock-inventory.json`, `port-inventory.json`, `comparison.json`: complete merged inventories, raw differences and refined declaration/dependency checks. Partition mount roots can hide same-named system-root aliases in the merged view.
- `module-loading.json`: stock/port load lists, module-internal names and the captured loaded-module set.
- `parser-checks.json`: independent LLVM checks of ARM32/ARM64 dependency parsing and the camera module's `.modinfo` section.
- `devicetree-comparison.json`: raw parsed trees and raw property differences; use `devicetree-hardware.json` for the normalized overlay hardware comparison. Raw fragment-path differences are not hardware omissions.
- `candidates/source-pins.json`, `candidates/XMRemoteController.apk`, `candidates/remote-manifest.txt`, `candidates/remote-libraries.json`: original stock candidate files and static checks. Mi Remote is version 7.2.5M, ARM64, with no required Xiaomi shared Java library in its manifest. Launch and physical transmission are untested.
- `decompile/`: the stock TouchFeature protocol and wake manager, ColorOS touch service/controller, and the investigated TouchService implementation. Decompiler output is supporting evidence; edits must also verify the underlying DEX.
- `device/`: read-only service, process, module, input, property, linker, thermal and hardware-node captures. These local logs can contain device details.

With the extracted images and existing EROFS reader available, run from the project root:

```sh
PYTHONPATH=ishtar-port PYTHONDONTWRITEBYTECODE=1 python3 .ishtar-work/vendor-audit-20261229/verify_stock.py
PYTHONPATH=ishtar-port PYTHONDONTWRITEBYTECODE=1 python3 .ishtar-work/vendor-audit-20261229/audit.py
PYTHONPATH=ishtar-port PYTHONDONTWRITEBYTECODE=1 python3 .ishtar-work/vendor-audit-20261229/refine.py
python3 .ishtar-work/vendor-audit-20261229/dt_audit.py
python3 .ishtar-work/vendor-audit-20261229/dt_normalize.py
```

This pass adds an audit and prepares stock candidates. It does not change V18's hardware payload or claim the additional adapters are implemented. The phone remains in SELinux enforcing mode. Shell access could not inspect the reverse-charge nodes, and `lshal` returned partial results with status 200; neither result proves a HAL or device node is absent. No settings, charging state, firmware, installed packages or boot state were changed. Physical feature tests and a readback of the phone's standalone DSP/modem firmware remain outside these results.
