# Xiaomi 13 Ultra Global .300 test record

## Global R7 release on 24 December 2026

[ColorOS17_CPH2841_17.0.2.300_EX01_VN_R7_ishtar_TEST.zip](../patched/ColorOS17_CPH2841_17.0.2.300_EX01_VN_R7_ishtar_TEST.zip) is 9,890,210,616 bytes.

| Artifact | SHA-256 |
| --- | --- |
| R7 ZIP | `69859442c2388e6c6f9b0a25f93811668d760305c7acf0e216a5d5f3af838b5a` |
| Manifest | `65a9969fe9ac11ee29eb3d99f270a395c2b48af6033dc769736ee84c336ad338` |
| super | `f23fad25b5258fa8671507b8a9a08ec27e36f4dd4895c3881b87a9fab2dd415b` |
| vbmeta_system_a | `f0ea3a9f60fcf775d8a56a6208d6138c9535ae8760712c8b73462a63f1a9c033` |
| oplus-services.jar | `29721cb1a725d649e0977296cd0b55af5bdb530c9dbc6b81baba4e28b7d6b033` |

The 80% recommendation was triggered when the OPPO service was absent. Its −1 notification sentinel has every alert bit set. R7 clears that sentinel only in the additional battery event when the service is confirmed absent. The original value passes through when the service is present or access is denied. Real flags, the ordinary and UI battery events, charging controls and thermal limits are unchanged.

All 64 host tests passed, including coverage of each flag bit. Six donor and tool checks, 32 packing checks, 24 release checks and eight image checks passed. Of 12,186 system entries, only `/system/framework/oplus-services.jar` changed from R6. All seven image readbacks matched before and after writing `super` and `vbmeta_system_a`. Android reached boot complete in 44 seconds on unlocked slot A with authenticated ADB, enforcing SELinux and successful odsign verification. No data wipe was performed.

After unlock and a physical wake, the additional event reported `notifycode=0`. The ordinary and UI events both reported −1. The enabled 90% preference and the other sampled preferences matched their pre-update values. Captured logs showed no charging recommendation window. This was an in-place upgrade. A fresh setup, visible popup behavior on subsequent boots and physical cutoff at the selected charge level remain unverified.

The physical power wake took 315 ms. The active mode was 1440 × 3200 at 120 Hz with 640 logical dpi, no forced density and locale en-VN. MobiFone LTE registered voice and data with level 4. SystemUI received the carrier name. Ring vibration stayed enabled and both pattern overrides were absent. The last user-confirmed incoming call was on R6. Four screen-off samples over one minute showed zero locks, zero references and both suspend blockers released. The one earlier Contacts CloudKit exception occurred 34 seconds into boot and did not recur during the unlocked checks.

The temporary codec probe enumerated 116 codecs in 43 ms with hardware AVC and HEVC decode, then was removed. Xiaomi Camera passed its installation, APK digest and privilege checks. No pictures were taken.

Older Global ZIPs were retired to free space. The records below retain their historical measurements and hashes.

## R6 scope

The active target is ColorOS 17 CPH2841 17.0.2.300 EX01 Global on unlocked ishtar hardware. Existing user data, the original firmware and recovery, and the physical slot B boot partitions stay in place. The full 9 GiB super image contains the seven populated A logical partitions. Its B logical partitions are empty. Keep the bootloader unlocked.

### Global R6 release on 24 December 2026

`ColorOS17_CPH2841_17.0.2.300_EX01_VN_R6_ishtar_TEST.zip` was 9,890,210,539 bytes. Its super layout has 169,521,152 bytes free after the last partition.

| Artifact | SHA-256 |
| --- | --- |
| R6 ZIP | `3a8c86e75bf5669878ad6ae5f73b0ddff9003d1eeb48c8d1e78ccafeca6adc11` |
| Manifest | `29b6060746c564685813faf6ed26ca4080574fbb6606b26c6388406e1a59c939` |
| super | `b76088ec9cb9976a5e81927d0fe98792527b95006d6acd112fb7e5c437a11849` |
| vbmeta_system_a | `c5ffb5b2e7f6c169ea5e4e7a517b2d9eeddea27a59a99939fef0b0c639bd2e38` |
| vbmeta_a (unchanged) | `68a00c1f8b452e67d5eb9060c72b7a1998cdec618a8528feaaf55a8112c2fd95` |

The build passed 63 host tests, five donor hashes, 32 packing checks, 24 checks before packaging and eight image checks. No required step failed or was blocked. The system comparison covered paths and metadata for 12,186 entries. Only these two files differed from R5.

| File | SHA-256 |
| --- | --- |
| `/system/framework/telephony-common.jar` | `11df48f87f668435db90f0333f2d72310c60352fbd8c268e1cf91609851028b7` |
| `/my_product/etc/permissions/oplus.product.feature_multimedia_unique.xml` | `79bda2d7ce51a11a1289111f73ed1878455cc46ec5abedc1aef83e09b22ad2a3` |

### Carrier name and call vibration

R5 showed full bars on a registered LTE SIM and a false “No network coverage” label. The modem reported voice and data in service, and SystemUI received Android's level 4. The subscription carrier name was empty. The default OPPO service-state interface suppressed Android's carrier-name update, and the two default name overrides returned null. R6 lets the update run and passes the original network and service provider names through those stub methods. Android still evaluates display rules, roaming, emergency service and actual loss of coverage. The build contains no operator or signal-level constants for a particular SIM.

R5 removed the proprietary LM vibration declaration. A real incoming call still took an audio-haptics branch and skipped the vibrator even with vibration enabled. Choosing a separate pattern for one test call produced a 4,235 ms Telecom ringtone vibration and the tester felt the motor. R6 removes the unsupported audio haptic-channel declaration from the Global multimedia feature XML. It keeps the ringtone, the vibration toggle, the other haptic capabilities and Telecom's stop behavior. No boot-time settings changes are needed.

### R6 device results

Both archives and all seven R5 readbacks matched before the update. Only `super` and `vbmeta_system_a` were written. All seven R6 readbacks matched in recovery. Android reached boot complete in 55 seconds. ADB authentication, enforcing SELinux and successful odsign verification were confirmed after boot.

* Android registered voice and data on Mobifone LTE. The subscription, SystemUI carrier controller and lock screen all received Mobifone. The user confirmed the name. The modem reported −85 dBm RSRP, and Android and SystemUI both showed level 4. No mobile-only data transfer was tested.
* The temporary SIM 1 pattern was removed before reboot. Both pattern settings were absent and ringing vibration remained enabled at intensity 2. Telecom logged a 4,350 ms ringtone vibration. The user felt it.
* After startup work settled, all four screen-off samples over one minute had zero wake locks, zero references and no display or wake-lock blocker. The same was true after the call. Physical power wakes took 480 ms and 206 ms. SurfaceFlinger reported 120 Hz at 1440 × 3200. Logical density stayed at 640 dpi without an override. The locale remained en-VN.
* The codec check enumerated 116 codecs in 96 ms with hardware AVC and HEVC decoding. The camera installation, privilege and APK digest checks passed. The single pre-unlock Contacts CloudKit exception also occurred on R6. No recurring crash was observed after unlock.
* The OPPO Battery app displayed a spurious recommendation to set an 80% limit on startup. The user's 90% preference was still saved. On this hardware an unavailable OPPO notification code of −1 reached the app as a bitmask with every bit set. R6 does not correct that interpretation. The saved setting alone does not establish hardware cutoff behavior.

### Retained changes and device evidence

* **Wake locks.** R4 held two GSM and two CDMA inbound SMS partial locks for more than four hours. The OPPO default SMS object did no initialization. R5 and R6 use Android raw-table processing and the normal start event when that object or null is returned. An actual implementation still handles its own startup. Four R5 screen-off checks over one minute found zero wake locks, zero wake-lock references and both blockers clear. A call interrupted an earlier sample and the phone released its call lock afterward.
* **Display.** English and Vietnam remained selected. On R5 the display stayed at 1440 × 3200, 640 dpi, with font scale 1.0 and no forced-density value. Settings no longer advertises the OPPO resolution switch. Both zoom arrays contain 500, 560, 640, 680 and 720. User selections stay under Android's control.
* **Power and volume.** The R4 change removed a five-second wait for an unavailable OPPO project service from the power input path. R5 recorded physical power wakes of 206, 251 and 213 ms. Volume keys kept the original dispatch path. Gesture and keyboard haptics were previously confirmed.
* **Charging.** The Xiaomi MiCharge service returned a battery health value of 82% on the test device. The tester confirmed the health page displayed a value. Read-only calls expose real health and wired charge status without a polling worker. USB to the Mac reported quick type 0, fast mode 0 and raw capability 33. These fields do not measure charging wattage. Xiaomi charger negotiation and any high-power indicator require a compatible charger and cable. No charging limits, current targets or thermal controls are changed.
* **Media and camera.** R5 enumerated 116 codecs in 67 ms, including Qualcomm hardware AVC and HEVC decoders. The Xiaomi Camera 6.7.000710.0 APK matched its expected digest and was privileged. The checker did not capture a photo or video. The Global build retains the enrollment callbacks and the dual-ABI media runtime.
* **First boot.** Old boot-image components and obsolete telephony metadata are removed by exact input hash. Boot profiles and odsign remain available for Android's normal compilation. R5 reached boot complete in about 56 seconds with odsign verification successful, SELinux enforcing and authenticated ADB. Contacts logged a single pre-unlock CloudKit exception accessing encrypted preferences. It did not recur in the R5 observation window.

### Verification procedure

The build verifies the five input archives and the AVB tool. The DEX editor checks the expected original method shapes, reverses the edits in memory and compares canonical output, including class and member order. Android 17 hidden API flags are preserved exactly. The release verifies the rebuilt files, metadata, AVB chains, partition bounds and complete archive. A failure in an independent required patch appears alongside other errors, and dependent operations remain blocked. Safety checks and physical writes stop on the first failure.

R5 ZIP SHA-256 is `5626bb5b6b18ee533b38ff3cd5a60c8785fcb51e5a6db29fee41cb302b49535a`. R4 ZIP SHA-256 is `54f3273f5f6a7e738f199fa8ffefb7b991d0326e990ea9068e2aef061f4d4b02`. These builds predate R6.

The [build instructions](README.md) describe the Global, CN and HyperOS targets and read-only checks. This record covers the Global updates. Initial experimental builds with startup failures predate R4 and have different checksums. Do not apply their test results to this release.
