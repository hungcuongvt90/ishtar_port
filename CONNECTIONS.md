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

## Further endpoint review

This pass inspected 774 regular APK/JAR containers and 1,000 DEX files (3,571,641,204 uncompressed DEX bytes) from the pinned Global base's system, system_ext and product images. Every container was read successfully. The scan looked for the touch, charging and display endpoint names and the stock software interfaces listed in the vendor audit. Positive string matches were followed into actual DEX method bodies. It is a bounded static review; it does not cover all native JNI calls, downloaded code, APEX contents, or physical operation. CN-specific app implementations were not independently rescanned here.

| Endpoint still without a Xiaomi mapping | Exact path and behavior | Remaining work |
| --- | --- | --- |
| Settings OTG switch/status | `com.oplus.settings.hardwarenode.Charger` directly uses the absent OPPO `ICharger` service. `getPsyOtgSwitch()` defaults to 0, `getPsyOtgOnline()` to -1, and `setPsyOtgSwitch(String)` forwards through the null service wrapper. | Establish the stock Xiaomi OTG control and status contract, then preserve the ColorOS switch and timeout semantics. Android USB role negotiation is a separate path. Disabling USB data globally would also affect Android Auto and is not an equivalent OTG control. |
| OEM AOD panel light mode | `OplusWorkShopAODLightController.onAodLightSensorChanged` calls `OplusOSAodManager.setAODLightMode`: bright = 0, dark = 1. The latter sends panel feature 7 through OPPO AIDL or HIDL display-panel services; neither interface is declared in the captured Xiaomi vendor. | Verify the Xiaomi panel/doze equivalent. The implemented lux/sensor adapter does not translate this native panel command. Other standard doze-brightness paths exist; this finding does not establish that every AOD brightness path fails. |
| Charging-spec configuration reads | Settings calls `android.os.OplusBatteryManager.getChgConfig`. The server's `OplusBatteryServiceFeature.getChgConfig` still requires the OPPO charger service and returns `-1` without it. `isWiredChargVisible()` requests flag 2, empty data, caller 0, then requires a value above 30. | Define the Xiaomi value and units for each requested field before translating it. Existing battery-health/fast-charge reads and the new protected pause/resume writes are separate, already bridged paths. The live MiCharge diagnostic returned `power_max_raw=33`; this is not evidence of measured charging power or the phone's rated maximum. |

The previously recorded custom game sensitivity/smoothness controls remain unmapped. The stock UniPerf stack remains absent; a necessary ColorOS consumer and full service-policy integration have not been established. Existing Qualcomm performance and thermal paths remain relevant to that assessment.

The special touch API scan found 21 executable name/call references across 11 matching containers. These belonged to framework Binder wrappers/forwarders; no executable app invocation or exact reflective-name use was found in the scanned containers for `writeNodeFileOneWay`, `writeNodeFileFromBt`, or `notifyTouchNodeChange`. Bundled interface declarations account for additional name-only APK matches. This does not establish that those APIs can never have an external/native caller. No additional node-number mapping is justified by these results.

The fresh framework audit resolved 84,450 classes, 14 runtime helpers, 738 helper references and all ten preserved fingerprint originals. All 178 host tests and 20 recovery-helper tests passed. Disposable checks on the connected phone passed with the rebuilt framework; all 88 sensor entries were retained, comprising 87 registered data sensors and one dynamic-sensor metadata entry. Touch and charging controller tests use recording HAL backends. The new ROM has not been flashed, and physical touch, charging, haptic and display behavior remains unverified with this build. These checks do not close the unmapped endpoints above or establish a new missing physical driver.

The source and evidence for this review are preserved under `references/connection-review/`. Original source and release archives remain intact.
