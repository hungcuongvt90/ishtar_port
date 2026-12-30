# Global recovery release

ZIP label: **V21**. Active source files and the `main` branch use stable names.

Archive: `ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8_RECOVERY_ishtar_SKYWARD_V21.zip`

Size: 9,932,336,783 bytes.

SHA-256: `fab8a26959ddacc8972de0e98b3c0e2253a0788a1c942b207f29e572e5c8bfb5`

Runtime/build code commit: `18b2daf71e7ad415503818ea9621261e976015c1`. Subsequent source changes record review evidence and release documentation.

This build contains the consolidated display, haptic, touch-direction/game lifecycle and charging bridges, the trimmed Find X boot animation, and the audited Phone Manager/StdSP relocation. Existing Android Auto edits, Photos hooks/assets, sensor adapters, signed App Market, installer behavior and user-validated OPPO Cloud restore configuration are preserved. Both removed package trees remain outside APK scan roots as references.

Validation passed: 178 host tests, 20 recovery-helper tests, full rebuilt-framework disposable phone probes, 87 registered data sensors plus the dynamic-sensor metadata entry, every byte/attribute/path in the intended 12,203-path system tree, AVB, EROFS checks and all fourteen recovery images. The rebuilt hook graph resolves 14 helpers and 738 references with ten retained fingerprint originals.

The additional review found unmapped OTG controls, the OEM AOD panel light-mode command and charging-spec configuration reads. Custom game sensitivity/smoothness and UniPerf integration also remain unresolved. See [the connection review](CONNECTIONS.md#further-endpoint-review) for exact callers and limits. These endpoints are not represented as completed ports by the successful build checks.

The new ROM has not been flashed. Touch, charging, haptic and display behavior with the new framework still requires physical validation after flashing. Prior user confirmation of working OPPO Cloud restore is preserved evidence; it is not a new restore test with this archive.

The ZIP and checksum are under the workspace's `patched/` directory. ROM images, input archives, temporary build files and signing keys are excluded from Git. [The machine-readable release record](references/connection-review/published-build.json) records the image and probe/source receipt hashes.
