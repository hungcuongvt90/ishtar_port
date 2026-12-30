# Xiaomi 13 Ultra fingerprint enrollment on ColorOS 17 R7

Recorded on 24 December 2026. The tester could not enroll a fingerprint during setup on CPH2841 Global .300 R7. **Open issue. No fingerprint repair has been installed or confirmed.** The CN PMA120 R7 package is for offline verification only. Do not use CN to test this.

## Observations

* The phone reports the Goodix under-display sensor, HIDL provider, zero enrolled prints and zero HAL deaths since boot. The Goodix service identified a center of (720, 2541) and radius 123. The reported top left of (597, 2418) and 246 × 246 size agree at 1440 × 3200. There is no evidence yet for moving the target or changing DPI.
* Android accepted the Settings enrollment request at 253.897 seconds after boot. Goodix entered enrollment at 253.898. SystemUI logged `showUdfpsOverlay` at 253.899, then `Null request when onAcquired for sensorId: 0 acquiredInfo=6` at 253.914. FingerprintManager logged acquired values 6 and 21. The captured interval contains no confirmed finger-down or completed enrollment step. Android began cancelling at 262.961, before Goodix reported error 5. The cancellation alone cannot explain the earlier stall.
* A Goodix config-file open error preceded a successful location read. Its significance is unknown. Do not create a replacement file or reset biometric data based on that message.
* The original CPH2841 and PMA110 17.0.1.200 ports both include the same `/system/etc/ishtar-compat/ishtar-fod.sh` and an optical enrollment helper. The old init bridge launched a root service which dispatched `fod-enrollment.dex` for the current Settings enrollment. The helper checked the request, Xiaomi vendor identity and physical press state and used Xiaomi's fingerprint extension with a cleanup path. The original README describes dual optical workers. It does not describe a setup toggle the user missed.
* R7 carries the helper files, but intentionally removes the legacy init workers, permissive startup and property overrides. The old helper also expects a specific Xiaomi vendor build string. Global R7 reports the OPPO donor string. Restoring a script alone would not be sufficient. The verified enrollment hooks in `IshtarHooks.java` concern face enrollment. Preserving their hashes cannot establish successful fingerprint enrollment.

## Working hypothesis and next session

The missing link is likely between the ColorOS enrollment overlay and the Xiaomi optical sensor's touch and illumination lifecycle. The null request could also be an early callback during setup. A trace during an actual finger press is needed before picking a fix.

1. With the user present on Global, record a short, filtered Android fingerprint and UDFPS trace from opening Settings enrollment through one touch and release. Ask if the target appears and lights up and if progress changes. Keep credentials, auth tokens, biometric samples and templates out of diagnostics.
2. Compare the request lifecycle with .200. Establish where overlay setup, physical press, sensor illumination, acquired callbacks and release stop matching. Check the registered Xiaomi extension and any relevant SELinux denials without changing policy or properties.
3. If confirmed, implement a narrowly scoped event-driven integration using the existing trusted system components. Keep Android authentication, physical-touch requirements and all cancellation and cleanup paths intact. Keep SELinux enforcing. Do not restore root workers, spoof device identity, force success, poll in the background or change user display settings.
4. Verify normal enrollment, cancellation, successful unlock and rejection, app prompts and release of wake locks. Any future installation requires separate authorization. There is no approval for another reboot or flash. Keep the phone on Global R7.

Private working evidence is in `.ishtar-work/cn7/fod-200/` on the build Mac. It includes a filtered enrollment log and original helper material. Keep that directory out of source and ROM archives.
