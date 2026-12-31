# Global and CN full GMS recovery builds

From the directory containing this repo, supply the matching verified regional base and a fresh work directory:

~~~sh
sh ishtar-port/build.sh --release --region cn --label V24 --serial DEVICE_SERIAL \
  --source .ishtar-work/reconstructed-base/*_CN_GMS_*_SKYWARD_V20.zip \
  --kernel-build .ishtar-work/tethering/repository-ci/verified-52874246742 \
  --work .ishtar-work/cn-face-release
~~~

For Global use `--region gl`, the `*_EX01_*_SKYWARD_V20.zip` source and a different work directory. CN keeps its own product, Settings, recovery and AVB chains. Both builds center the Xiaomi portrait feed inside the round ColorOS mask and translate enrollment help before the native progress animation. Device probes use unshown views and synthetic events; test real camera enrollment after flashing.

Screenshots of secure app windows are off by default. To opt in on the new ROM, use `adb shell settings --user current put secure ishtar_screenshots com.android.settings` for Settings, or `adb shell 'settings --user current put secure ishtar_screenshots "*"'` for all normal app windows. Restore the default with `adb shell settings --user current delete secure ishtar_screenshots`. Close and reopen the affected apps after each change. This affects window visibility to recording and mirroring too; device policy and separately protected surfaces still apply.

## Previous Global recovery release

ZIP label: **V23**. Production source names remain versionless.

Archive: `ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY_ishtar_SKYWARD_V23.zip`

The archive and adjacent `.zip.sha256` file go under `patched/`. The build result is in `.ishtar-work/global-tether-release/release-verified.json`. The original V21 archives have a stale installer checksum. V21_FIXED repairs that checksum but was reported stuck at the Find X animation. Do not use those builds as a fallback.

On the V22 Xiaomi, both hotspot (wlan2) and USB RNDIS (rndis0) reported TetheredState with no error, but the kernel policy stayed empty. Android netd rejects the pseudo-interface all. The kernel and framework now use the permanent lo interface for the control file. Downstream and upstream indices still come from the actual tethering and network callbacks. Delayed interfaces get bounded retries, and disconnects cancel pending selections. Setup failures are logged and cannot mark the service ready. The helper retains the Android 17 boot fix: no dynamic callback call sites.

The full Global ZIP installs the kernel and framework together. The separate AnyKernel3 ZIP is an optional kernel-only test for an unmodified V22 boot and root vbmeta on the active Skyward slot. It cannot fix the V22 framework by itself. Do not install it on top of V23. Both commands require the verified CI import described in [the kernel notes](kernel/README.md).

```sh
python3 -B ishtar-port/anykernel.py --source .ishtar-work/reconstructed-base/*_EX01_*_SKYWARD_V20.zip \
  --kernel-build .ishtar-work/tethering/repository-ci/verified-52874246742 \
  --work .ishtar-work/anykernel-release --output patched/AnyKernel3_ishtar_V23.zip
sh ishtar-port/build.sh --release --label V23 --serial DEVICE_SERIAL \
  --source .ishtar-work/reconstructed-base/*_EX01_*_SKYWARD_V20.zip \
  --kernel-build .ishtar-work/tethering/repository-ci/verified-52874246742 \
  --work .ishtar-work/global-tether-release
```

This release target includes the stock Xiaomi OTG Settings connection, the read-only 90 W wired specification, scoped kernel TTL/hop-limit compensation for hotspot and USB tethering, and the existing kernel power-efficient workqueue option. The exact GKI source, compiler, original module certificate and ABI are pinned in [the kernel inputs](kernel/inputs.json). No charging-rate cap, frequency limit or thermal override is introduced.

The consolidated Java bundle retains the display, haptic, touch, charging, Android Auto, Photos, sensor and IR ports. The Find X boot animation, Phone Manager/StdSP relocation, signed App Market, native installer behavior and user-validated OPPO Cloud restore configuration are carried forward. The release pipeline checks every retained filesystem path, byte and attribute and all fourteen recovery images.

The GitHub kernel uses ThinLTO and retains CFI, 8,575 kernel symbol CRCs, the original module trust certificate and module signature protection. The new root metadata uses the existing local development key while preserving the base flags, rollback levels and unrelated descriptors. The pinned base has disabled-verification flags and a modified invalid OEM signature; this package continues to require an unlocked development device.

Host tests and disposable ART probes do not establish physical operation with a newly flashed kernel. Kernel boot on the phone, captured tethered TTL/hop limit, unplugged idle drain, and physical OTG, charging, touch, haptic and display checks remain pending. Receipts retain explicit false values for the kernel boot, packet-capture and measured battery checks. Prior user confirmation of working OPPO Cloud restore is preserved evidence, rather than a new restore test with this archive.

AOD panel light mode is skipped at the user's request. Custom game sensitivity/smoothness and UniPerf integration remain unmapped. CN has separate donor and tethering APEX contracts; the Global archive does not establish CN support for the new kernel integration. See [the connection review](CONNECTIONS.md) for the verified mappings and remaining limits.

ROM images, input archives, temporary build files and signing keys remain excluded from Git. All production Java helpers and DEX patchers are consolidated in [IshtarPort.java](IshtarPort.java).
