# ColorOS 17 v1.0 for Xiaomi 13 Ultra (ishtar)

Reviewed the PMA110 China GMS and CPH2841 Global EX01 ZIPs on December 23, 2026. The reported failures are complete loss of vibration on China and stopping at the Mi logo or restarting before the boot animation on Global after recovery installation and Format Data.

**The vibration service names disagree. The exact Global failure is still open.** No phone or failed-boot log was available during inspection. Both original archives are unchanged.

## 1. Recovery can report success with an unbootable slot

Both packages put all seven populated logical partitions in slot A. Every slot B entry has zero extents. In `vendor_boot.img`, `first_stage_ramdisk/fstab.qcom` lines 38–51 require slot-specific logical partitions including system, vendor and ODM. A boot attempt on B cannot mount this payload.

In both ZIPs, `META-INF/com/google/android/update-binary` lines 303–315 discard errors from slot selection, skip the operation if both tools are absent, and unconditionally report success. I ran just that finalization block with a simulated boot control command. Both installers printed `FLASH COMPLETE` and returned 0 in all three cases, including failure and absence. The five local ishtar recovery images include `bootctl`. Tool presence alone does not prove the slot change succeeded. This defect affects both packages and cannot establish which slot the failed phone used.

The same installer checks only the writer's exit status at lines 217–226. Its header probe at line 95 reads less than 1 GiB into either archive. It never verifies the end of the 9 GiB write or checks the target against the image. The installer also clears 8 KiB of `misc` at line 301 without checking the result.

I tested the fallback `tail | head | dd` path of each package's `write_part` function on the host using temporary files with block operations stubbed out. For a requested 4,096 bytes, the function returned success with 4,096, 4,095 and even zero bytes written. The phone's selected writer and actual byte count are unknown. Both local ZIPs passed their integrity checks.

**Change for the next build** — Require a usable slot control interface before writing, abort on selection failure, and verify the next active slot is 0 and bootable before reporting success. Check the expected source and target sizes, verify the written image, and limit recovery command clearing to the intended fields. Regenerate all embedded offsets whenever the package layout changes. Add failure tests for absent and failing boot control, slot B after a purported successful switch, truncated input, and a bad readback.

### Check Global in recovery before another reboot or wipe

Save the previous boot evidence first. Run these read-only checks from the computer in a fresh directory with one phone connected. The log copies stay on the computer. Review them for private information before sharing.

```sh
adb pull /sys/fs/pstore ./global-pstore
adb pull /tmp/recovery.log ./global-recovery.log
adb shell bootctl get-active-boot-slot
adb shell bootctl get-current-slot
adb shell bootctl is-slot-bootable 0
adb shell getprop ro.boot.bootreason
adb shell blockdev --getsize64 /dev/block/by-name/super
```

The next active slot should be 0. The current slot describes the running recovery. If the phone is already in fastboot, `fastboot getvar current-slot` is a read-only cross-check. If the next active slot is B, it has no system payload to mount. A slot reading taken after several restarts cannot establish which slot failed first.

If recovery uses `/dev/block/bootdevice/by-name/super`, use that path for both size and hash. Missing pstore files or a fresh recovery log may mean the prior failure was not retained.

Both raw images measure **9,663,676,416 bytes**. If Global is still installed, the device size matches, and recovery has the partitions unmounted, `adb shell sha256sum /dev/block/by-name/super` can check the entire write. A matching digest rules out a different or truncated super image at the time of reading. A mismatch can also reflect changed partition metadata or a later installation. Do not compare a reinstalled CN phone to Global.

| Raw super image | SHA-256 |
| --- | --- |
| Global CPH2841 | `60fed9881b5db795c70a0ba7d98a826c42dca4f095b99e4d98bb93f5fd9efedf` |
| China PMA110 | `2b6f7ee3f1458a1b641d7d563ca3c83d0322690d6c6829351220bdc361a586bc` |

## 2. Global has conflicting Zygote settings and a different APEX startup path

| Evidence in the failed build | Consequence to check |
| --- | --- |
| `/vendor/build.prop:68` selects `zygote64_32`. Global imports `/my_manifest/build.prop:77` with `zygote64` via `/system/build.prop:344`. | `/system/etc/init/hw/init.rc:12` imports the file selected by `ro.zygote`. Global has `init.zygote64.rc` but lacks `init.zygote64_32.rc` and `app_process32`. CN includes both. If the vendor value wins, Global cannot load the primary Zygote definition through this import. |
| Global has 30 compressed APEX packages, including ART and Conscrypt. CN has zero. The corresponding `apexd.config.compressed_apex` values agree with those packages. | `/system/etc/init/apexd.rc:8,18` requests reboot on APEX startup failure. `init.rc:1663–1666` waits for APEX activation and the keystore acknowledgment, before ART startup at line 1699. Check the first failure in the boot log. Compression by itself is expected here. |

The Global init binary reads the system properties before vendor properties, then calls an OPPO extension. `/system_ext/lib64/liboplusextproperty.so` can load `/my_manifest/build.prop` again. This is why file order alone cannot prove the final Zygote value. If the failing Android boot exposes ADB, capture `getprop ro.zygote`, `getprop init.svc.zygote`, `getprop apexd.status` and `getprop keystore.module_hash.sent` through `adb shell`. The recovery environment has its own properties.

Look for `FirstStageMount`, `fs_mgr`, `Failed to mount`, `apexd-failed`, `bootstrap-apexd-failed`, `init.zygote64_32.rc`, `CANNOT LINK EXECUTABLE` and the first fatal init or kernel error. If the missing import is confirmed, align Global's vendor Zygote setting with the actual 64-bit app runtime before init parses its files. Retain the 32-bit libraries needed by native vendor services. If Android already selects `zygote64`, use the earliest failing service or mount as the next lead.

## 3. Xiaomi and ColorOS use different vibrator service names

The only vibrator HAL declaration in the Xiaomi vendor and ODM manifests is `IVibrator/vibratorfeature` in `/odm/etc/vintf/manifest/vendor.xiaomi.hardware.vibratorfeature.service.xml:31`. The executable started by `/odm/etc/init/vendor.xiaomi.hardware.vibratorfeature.service.rc:43` appends `/vibratorfeature` to the IVibrator descriptor and registers that name. The compiled registration call is at `0x1074c` in this build. The vendor service context at `/vendor/etc/selinux/vendor_service_contexts:154` agrees.

ColorOS checks `IVibratorManager/default` and `IVibrator/default`. In CN, `/system/lib64/libandroid_servers.so` checks the default vibrator at `0xb71bc` and looks it up at `0xb7b10`. The `connectHal` code in `libvibratorservice.so` appends `/default` in both variants. I found no matching default device declaration or bridge. The Qualcomm haptics module exists and is listed at `/vendor_dlkm/lib/modules/modules.load:107`. The mismatch explains how the framework can lose every vibration even with a working motor. Runtime service and driver health still need checking.

**Change for the next build** — Publish the working Xiaomi IVibrator implementation as `android.hardware.vibrator.IVibrator/default` and match its VINTF declaration and service context. Preserve the Xiaomi instance for existing clients where needed. A manifest edit alone leaves the running Binder service under the original name. Verify the service can start and use its device node before adjusting effect profiles. The init file names `/odm/etc/aac_richtap.config` at line 49, which is absent. Its necessity for the selected motor is unverified.

### Check China while Android is running

```sh
adb shell getprop init.svc.vibratorfeature-hal-service
adb shell service check android.hardware.vibrator.IVibrator/vibratorfeature
adb shell service check android.hardware.vibrator.IVibrator/default
adb shell service check android.hardware.vibrator.IVibratorManager/default
adb shell dumpsys vibrator_manager
adb shell ls -l /dev/qcom_haptic /sys/class/qcom-haptics
```

If only the Xiaomi instance responds and the framework lists no vibrator, fix the instance mapping first. If the HAL crashes or no instance responds, inspect its startup log, library loading, and device access. Shell permissions can also limit these checks. Retest a timed vibration, a call, a notification, and touch feedback after a cold boot.

## Other release concern

Both builds try to make SELinux permissive in `/system/etc/init/ishtar-global.rc:5` and `/system/etc/ishtar-compat/ishtar-early.sh:3`. Check `adb shell getenforce` on Android. Replace the broad change with narrowly scoped policy and test in enforcing mode before release. This shared behavior does not identify a Global-only failure.

## Checks completed offline

- Both 50-entry ZIPs passed full CRC reads. Every one of the 34 recovery offset and length pairs per ZIP matched its intended stored payload. The two embedded vbmeta copies matched their corresponding images.
- The two super geometry copies, six logical metadata copies per package, header and table digests, extent bounds and group capacities checked out. All distinct populated EROFS images extracted successfully.
- SHA-256 matched across variants for boot, vendor_boot, both init_boot choices, dtbo, both vbmeta images, vendor, ODM and both kernel module partitions. Only system, system_ext and product changed among populated logical partitions.
- The 43 CN and 44 Global APEX packages had unique module names per build. Their inner ZIP checks passed. These checks cannot establish successful on-device activation.
- The split SELinux policy inputs compiled to identical output using the host compiler with the vendor 33.0 mappings. This checks policy compatibility offline, without simulating the full phone boot.
