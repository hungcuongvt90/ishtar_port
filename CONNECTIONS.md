# Hardware connection review — December 30, 2026

The canonical production source remains `IshtarPort.java`. All original standalone sources remain byte-for-byte under `references/standalone-java/`, with their original checksums. V19 and both V20 releases remain immutable.

## Added connections

| ColorOS path | Xiaomi/native path | Scope and remaining validation |
| --- | --- | --- |
| Screen-off double tap, touch node 1 | Xiaomi TouchFeature v2, touch 0, mode 14, values 0/1 | Existing Binder permissions, asynchronous queue and proximity guard retained. Exact HIDL protocol tested with a recording backend. Real screen-off gesture requires the flashed build. |
| Touch-panel direction, touch node 5 | Xiaomi TouchFeature mode 8 | OPPO values 0/1/2 become Xiaomi rotations 0/1/3. Upside-down portrait reads as OPPO portrait. Existing rotation lifecycle retained; extra panel remains unavailable. |
| Classified ColorOS game enter/exit | Xiaomi game mode 0 and active mode 1 | Verify HAL ranges are 0–1, then use Xiaomi's stock entry sequence. Exit and partial entry failure request stock mode-0 reset. No polling, all-app game classification, CPU/GPU frequency locks or thermal edits. |
| Reverse wireless enable/status | MiCharge HIDL 21/22/23 | Support is an integer, enable is a HIDL boolean, actual status is a string. Read back actual state; never report accessory charging from an enable request. |
| OPPO charge-protection stop/resume | MiCharge HIDL 32/33, `night_charging` | Translate only the original Battery client's flag 5, caller 2, `4++stop+level+reason+level` protocol. Preserve OPPO's selected threshold, unplug, resume and notification policy. Smart and regular protection keep independent pause votes. A failed/unreadable HAL operation returns failure. Real 80% stop/resume still requires a charging cycle after flashing. |
| ColorOS stepless vibration controls | Native Android vibrator settings/scaler | Actual Settings controllers become available within their own call paths; global OPPO linear-motor capability remains false. Real service scaler tests confirm every slider step, explicit OFF and unrelated usage fallback. Physical motor response requires the flashed build. |
| Standard/Natural/Vivid color selections | Managed compositor gamut/saturation and explicit white point | Avoid unsupported ENHANCE intent; retain user calibration. Verify actual donor route and generated matrices. Panel appearance still requires comparison after flashing. |

The native touch-node class lives in `oplus-services.jar/classes3.dex`; classified game lifecycle and charging live in `classes.dex`. Build patchers check exact signatures/registers and reverse-compare every untouched method and class. Missing endpoints abort the build.

## Charging evidence

The original signed OPPO Battery client is unchanged, SHA-256 `e27e988f8017fe25b7492f3fe20b89db4d8331bd0d89b3cb31602fe721a4f6cd`. Its `j02.p0()` compares the reported battery level with the selected regular-protection limit and calls `Utils.T2(1,1,context)` once reached. Disable, unplug and temporary resume call `T2` with stop 0. `T2` delegates through `zw.K` to the existing permission-protected `setChgConfig` API.

Xiaomi's signed SecurityCenter `NightChargeProtectManager` writes `setNightChargingState(1)` on protection entry and 0 on exit. The stock `miui.util.IMiCharge` DEX establishes HIDL 32 for reading and 33 for writing a string. The actual port's MiCharge implementation writes the dedicated `night_charging` node; it is not a command that sets a numeric 80% threshold. The bridge retains the already implemented OPPO threshold policy.

Existing vendor policy explicitly allows system_server to find/call Xiaomi TouchFeature and MiCharge. Shell access is denied, so shell probes are not physical HAL validation. No UID spoofing, permissive SELinux or policy bypass is introduced.

## Remaining scope

**Custom game sensitivity/smoothness:** COSA writes OPPO nodes 25 and 24. Xiaomi has distinct tolerance/threshold controls and GameTurbo modes 10001/10002 with capability-specific scales. Equivalent scales and reset behavior are not yet verified. These sliders are not advertised as ported by the new bridge. Game enter/exit and orientation are separate, verified mappings.

**UniPerf:** all 11 absent stock vendor files were extracted and hashed for investigation, not added to the ROM. The port lacks UniPerf's SELinux domain and service registrations. Stock UniPerf's Qualcomm controller itself dynamically loads `libqti-perfd-client.so`; the stock qcom hint map forwards launch/scroll identifiers to Qualcomm. ColorOS already has direct `BoostFramework`/Qualcomm launch and scroll callers, and the phone runs Qualcomm's perf HAL, Xiaomi MiPerf, the power HAL and thermal daemon. Missing UniPerf therefore does not establish a missing CPU/GPU driver or prove that adding it improves animation. Complete service-policy compatibility and a concrete unmet caller remain unverified.

Evidence is under `.ishtar-work/v21-development/gap-audit/`, including signed-client pins, original DEX call traces, UniPerf dependencies, host tests and read-only HAL access attempts. Full framework/probe/package receipts belong to the successful final build work directory. No physical charging, touch or performance result should be inferred from a helper test or a compiled ZIP.
