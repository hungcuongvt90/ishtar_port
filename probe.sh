#!/bin/sh
# Disposable ART VMs using the actual rebuilt JARs; no app install or car session.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export ISHTAR_SOURCE_ROOT="$src"
cd "$src/.."
v=$1
serial=$2
bt=$ANDROID_HOME/build-tools/37.0.0
android=$ANDROID_HOME/platforms/android-37.0/android.jar
p=$v/probe
mkdir -p "$p"
rm -f "$v/probe-verified.json"
[ "$(adb -s "$serial" shell getprop ro.product.odm.device)" = ishtar ]
[ "$(adb -s "$serial" shell getprop ro.build.version.sdk)" = 37 ]
javac --release 8 -Xlint:-options -g:none -cp "$v/build/touch/classes:$v/build/sensors/classes:$v/build/apps/classes:$v/build/display/classes:$android" -d "$p" \
 "$src/tests/FrameworkBundleCheck.java" "$src/tests/FrameworkRuntimeCheck.java" \
 "$src/tests/FodRuntimeCheck.java" "$src/tests/MotionChecks.java" \
 "$src/tests/PanelProfileChecks.java" "$src/tests/IndicatorLayoutCheck.java" \
 "$src/tests/PhoneRowsCheck.java" "$src/tests/ParkedAppsCheck.java" \
 "$src/tests/AppFixesCheck.java" "$src/tests/SensorsCheck.java" \
 "$src/tests/SensorInventoryCheck.java" "$src/tests/SensorFrameworkCheck.java" \
 "$src/tests/IRRuntimeCheck.java" "$src/tests/AutoHookShapeCheck.java" \
 "$src/tests/PhotosEarlyCheck.java" "$src/tests/PhotosEarlyApplication.java" "$src/tests/CloudPropertiesCheck.java" \
 "$src/tests/PhotosClusterCheck.java" "$src/tests/PanelRoutingCheck.java" "$src/tests/PermissionOverlayCheck.java" \
 "$src/tests/CloudRestoreCheck.java" "$src/tests/SettingsUiCheck.java" "$src/tests/HapticsCheck.java" \
 "$src/tests/NativeHardwareCheck.java" "$src/tests/ChargerBridgeCheck.java" "$src/tests/TetheringCheck.java" "$src/tests/ProbeMain.java"
python3 -B - "$p" "$bt/d8" <<'PY'
from pathlib import Path
import subprocess,sys,zipfile
p=Path(sys.argv[1])
files=sorted(p.rglob('*.class'))
boot=[f for f in files if f.relative_to(p).parts[0]=='android']
main=[f for f in files if f not in boot]
for folder,inputs in ((p,main),(p/'boot',boot)):
    folder.mkdir(exist_ok=True)
    subprocess.run([sys.argv[2],'--release','--min-api','28','--no-desugaring','--output',str(folder),
                    *map(str,inputs)],check=True)
with zipfile.ZipFile(p/'boot.jar','w',compression=zipfile.ZIP_STORED) as archive:
    archive.write(p/'boot/classes.dex','classes.dex')
PY
cat > "$p/run.sh" <<'SH'
#!/system/bin/sh
set -eu
d=$1
shift
old_ifs=$IFS
IFS=:
next_boot=
replaced=0
for entry in $BOOTCLASSPATH; do
    if [ "$entry" = /system/framework/framework.jar ]; then
        entry=$d/framework.jar
        replaced=$((replaced+1))
    fi
    if [ -n "$next_boot" ]; then next_boot=$next_boot:$entry; else next_boot=$entry; fi
done
IFS=$old_ifs
[ "$replaced" = 1 ]
export BOOTCLASSPATH=$next_boot:$d/probe-boot.jar
export DEX2OATBOOTCLASSPATH=$(printf %s "$DEX2OATBOOTCLASSPATH" | sed "s|/system/framework/framework.jar|$d/framework.jar|")
export CLASSPATH=$d/classes.dex:$d/services.jar:$d/oplus-services.jar:$d/telephony-common.jar:$SYSTEMSERVERCLASSPATH
cd "$d"
exec app_process -Xverify:all /system/bin ProbeMain "$@"
SH
d=$(adb -s "$serial" shell 'mktemp -d /data/local/tmp/ishtar-probe.XXXXXX')
case "$d" in /data/local/tmp/ishtar-probe.??????) ;; *) exit 1;; esac
cleanup_probe() {
    adb -s "$serial" shell "rm -rf $d"
}
trap cleanup_probe EXIT
adb -s "$serial" shell "mkdir $d/android-auto $d/permission-overlay"
for item in "$p/classes.dex" "$p/run.sh" "$v/build/framework.jar" "$v/build/services.jar" \
 "$v/build/oplus-services.jar" "$v/build/telephony-common.jar" "$v/remote/ConsumerIRApp.apk"; do
    adb -s "$serial" push -Z "$item" "$d/"
done
adb -s "$serial" push -Z "$p/boot.jar" "$d/probe-boot.jar"
adb -s "$serial" push -Z "$v/android-auto/base.apk" "$d/android-auto/AndroidAutoStub.apk"
for item in "$v/android-auto"/split_*.apk "$v/android-auto/AndroidAutoStub.apk.reference" "$v/android-auto/permissions.json"; do
    adb -s "$serial" push -Z "$item" "$d/android-auto/"
done
adb -s "$serial" push -Z "$v/photos" "$d/"
for item in "$v/permission-overlay/IshtarPermissionControllerOverlay.apk" "$v/permission-overlay/GooglePermissionController.apk"; do
    adb -s "$serial" push -Z "$item" "$d/permission-overlay/"
done
adb -s "$serial" shell "cd $d && chmod 444 *.dex *.jar *.apk run.sh android-auto/*"
for test in android.app.TetheringCheck android.os.ChargerBridgeCheck android.app.HapticsCheck com.android.server.NativeHardwareCheck android.app.CloudRestoreCheck android.app.SettingsUiCheck \
 com.android.server.display.color.PanelRoutingCheck FrameworkBundleCheck FrameworkRuntimeCheck FodRuntimeCheck \
 com.android.server.display.color.PanelProfileChecks android.hardware.MotionChecks \
 com.android.server.IndicatorLayoutCheck android.app.PhoneRowsCheck android.app.ParkedAppsCheck \
 android.app.AppFixesCheck android.hardware.SensorsCheck SensorFrameworkCheck android.app.PhotosEarlyCheck \
 android.app.CloudPropertiesCheck; do
    label=$(printf %s "$test" | tr . _)
    if ! adb -s "$serial" shell "sh $d/run.sh $d $test $d" > "$p/$label.log" 2>&1; then
        cat "$p/$label.log"
        exit 1
    fi
    cat "$p/$label.log"
done
adb -s "$serial" shell "sh $d/run.sh $d android.hardware.SensorInventoryCheck" > "$p/inventory.log"
adb -s "$serial" shell "sh $d/run.sh $d IRRuntimeCheck $d/ConsumerIRApp.apk"
adb -s "$serial" shell "sh $d/run.sh $d AutoHookShapeCheck $d/android-auto"
adb -s "$serial" shell "sh $d/run.sh $d PhotosClusterCheck $d/photos"
adb -s "$serial" shell "sh $d/run.sh $d PermissionOverlayCheck $d/permission-overlay/GooglePermissionController.apk $d/permission-overlay/IshtarPermissionControllerOverlay.apk $d/permission.idmap $d"
for item in permission-day.png permission-night.png permission-idmap.txt; do adb -s "$serial" pull "$d/$item" "$p/"; done
for size in 185 246; do
    for i in 0 1 2; do adb -s "$serial" pull "$d/frame$size-$i.png" "$p/"; done
    cmp "$p/frame$size-0.png" "$p/frame$size-2.png"
done
python3 -B - "$v" <<'PY'
from pathlib import Path
import json,sys,os
from update import digest
from verify_native import probe_paths
v=Path(sys.argv[1])
rows=[line.split('|',1)[1] for line in (v/'probe/inventory.log').read_text().splitlines() if line.startswith('INVENTORY|')]
assert len(rows)==1,'One complete inventory is required'
inventory=json.loads(rows[0]);expected=json.loads((Path(os.environ['ISHTAR_SOURCE_ROOT'])/'ishtar_sensors.json').read_text())
keys=('type','string_type','name','wakeup','mode')
normalize=lambda rows:sorted(tuple(row[k] for k in keys) for row in rows)
assert normalize(inventory)==normalize(expected),'Xiaomi sensor inventory changed'
assert all(r['registration'] is True or r['string_type']=='android.sensor.dynamic_sensor_meta' and r['registration']=='metadata' for r in inventory),'Sensor registration failed'
(v/'probe/inventory.json').write_text(json.dumps(inventory,indent=2)+chr(10))
(v/'probe-verified.json').write_text(json.dumps({p:digest(v/p) for p in sorted(probe_paths(v))},sort_keys=True,indent=2)+chr(10))
print('PASS all '+str(len(inventory))+' Xiaomi sensors retained and all data sensors registered')
PY
echo 'PASS rebuilt JARs, real Photos and Cloud entry points, native display routing, IR, sensors, bundled apps and permission styling'
