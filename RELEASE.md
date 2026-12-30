# Global recovery release

ZIP label: **V22**. Production source names remain versionless.

Archive: `ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY_ishtar_SKYWARD_V22.zip`

The archive and its adjacent `.zip.sha256` file are published under the workspace's `patched/` directory. The complete build result is recorded in `.ishtar-work/kernel-release/release-verified.json`, with separate framework, phone-probe, system-image and kernel receipts. Publication requires every required check to succeed. Existing V21 and earlier archives are preserved; the V21 digest remains recorded in [the prior published-build receipt](references/connection-review/published-build.json).

This release target adds the stock Xiaomi OTG Settings connection, the read-only 90 W wired specification, scoped kernel TTL/hop-limit compensation for hotspot and USB tethering, and the existing kernel power-efficient workqueue option. The exact GKI source, compiler, original module certificate and ABI are pinned in [the kernel inputs](kernel/inputs.json). No charging-rate cap, frequency limit or thermal override is introduced.

The consolidated Java bundle retains the display, haptic, touch, charging, Android Auto, Photos, sensor and IR ports. The Find X boot animation, Phone Manager/StdSP relocation, signed App Market, native installer behavior and user-validated OPPO Cloud restore configuration are carried forward. The release pipeline checks every retained filesystem path, byte and attribute and all fourteen recovery images.

Kernel verification requires the original 8,575 kernel symbol CRCs and original module trust certificate, full LTO/CFI and module signature protection. The new root metadata uses the existing local development key while preserving the base flags, rollback levels and unrelated descriptors. The pinned base has disabled-verification flags and a modified invalid OEM signature; this package continues to require an unlocked development device.

Host tests and disposable ART probes do not establish physical operation with a newly flashed kernel. Kernel boot on the phone, captured tethered TTL/hop limit, unplugged idle drain, and physical OTG, charging, touch, haptic and display checks remain pending. Receipts retain explicit false values for the kernel boot, packet-capture and measured battery checks. Prior user confirmation of working OPPO Cloud restore is preserved evidence, rather than a new restore test with this archive.

AOD panel light mode is skipped at the user's request. Custom game sensitivity/smoothness and UniPerf integration remain unmapped. CN has separate donor and tethering APEX contracts; the Global archive does not establish CN support for the new kernel integration. See [the connection review](CONNECTIONS.md) for the verified mappings and remaining limits.

ROM images, input archives, temporary build files and signing keys remain excluded from Git. All production Java helpers and DEX patchers are consolidated in [IshtarPort.java](IshtarPort.java).
