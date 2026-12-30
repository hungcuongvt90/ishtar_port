# Global recovery release

ZIP label: **V22**. Production source names remain versionless.

Archive: `ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY_ishtar_SKYWARD_V22.zip`

The archive and adjacent `.zip.sha256` file go under `patched/`. The build result is in `.ishtar-work/global-kernel-release/release-verified.json`. The original V21 archives have a stale installer checksum. V21_FIXED repairs that checksum but was reported stuck at the Find X animation. Do not use those builds as a fallback.

The tethering helper now uses ordinary callbacks. The original DEX threw BootstrapMethodError on Android 17 because the runtime's LambdaMetafactory returns null. The build rejects dynamic call sites in the helper, re-renders the installer from the final ZIP, and checks the embedded kernel against the CI Image. The emulator mode below reuses only the pinned framework inputs, replaces classes8.dex, audits the four JARs, and tests the exact repaired DEX on API 37. It records an emulator receipt separately from earlier physical device checks. The system UID network listener and actual Xiaomi boot still require phone testing.

```sh
sh ishtar-port/build.sh --release --label V22 --emulator emulator-5580 \
  --source .ishtar-work/reconstructed-base/*_SKYWARD_V20.zip \
  --kernel-build .ishtar-work/tethering/repository-ci/verified-52857586933 \
  --work .ishtar-work/global-kernel-release
```

This release target adds the stock Xiaomi OTG Settings connection, the read-only 90 W wired specification, scoped kernel TTL/hop-limit compensation for hotspot and USB tethering, and the existing kernel power-efficient workqueue option. The exact GKI source, compiler, original module certificate and ABI are pinned in [the kernel inputs](kernel/inputs.json). No charging-rate cap, frequency limit or thermal override is introduced.

The consolidated Java bundle retains the display, haptic, touch, charging, Android Auto, Photos, sensor and IR ports. The Find X boot animation, Phone Manager/StdSP relocation, signed App Market, native installer behavior and user-validated OPPO Cloud restore configuration are carried forward. The release pipeline checks every retained filesystem path, byte and attribute and all fourteen recovery images.

The GitHub kernel uses ThinLTO and retains CFI, 8,575 kernel symbol CRCs, the original module trust certificate and module signature protection. The new root metadata uses the existing local development key while preserving the base flags, rollback levels and unrelated descriptors. The pinned base has disabled-verification flags and a modified invalid OEM signature; this package continues to require an unlocked development device.

Host tests and disposable ART probes do not establish physical operation with a newly flashed kernel. Kernel boot on the phone, captured tethered TTL/hop limit, unplugged idle drain, and physical OTG, charging, touch, haptic and display checks remain pending. Receipts retain explicit false values for the kernel boot, packet-capture and measured battery checks. Prior user confirmation of working OPPO Cloud restore is preserved evidence, rather than a new restore test with this archive.

AOD panel light mode is skipped at the user's request. Custom game sensitivity/smoothness and UniPerf integration remain unmapped. CN has separate donor and tethering APEX contracts; the Global archive does not establish CN support for the new kernel integration. See [the connection review](CONNECTIONS.md) for the verified mappings and remaining limits.

ROM images, input archives, temporary build files and signing keys remain excluded from Git. All production Java helpers and DEX patchers are consolidated in [IshtarPort.java](IshtarPort.java).
