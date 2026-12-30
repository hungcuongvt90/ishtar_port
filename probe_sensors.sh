#!/bin/sh
# Exercise the new helper in an isolated shell process. No install or settings writes.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export ISHTAR_SOURCE_ROOT="$src"
cd "$src/.."
v=$1
serial=$2
bt=$ANDROID_HOME/build-tools/37.0.0
p=$v/probe
mkdir -p "$p"
rm -f "$v/probe-verified.json"
[ "$(adb -s "$serial" shell getprop ro.product.odm.device)" = ishtar ]
javac --release 8 -g:none -Xlint:-options -cp "$v/build/classes:$ANDROID_HOME/platforms/android-37.0/android.jar" -d "$p" "$src/tests/SensorsCheck.java" "$src/tests/SensorInventoryCheck.java" "$src/tests/SensorFrameworkCheck.java"
"$bt/d8" --release --min-api 28 --no-desugaring --output "$p" "$p"/android/hardware/SensorsCheck*.class "$p"/android/hardware/SensorInventoryCheck*.class "$p/SensorFrameworkCheck.class"
d=$(adb -s "$serial" shell 'mktemp -d /data/local/tmp/ishtar-v18.XXXXXX')
case "$d" in /data/local/tmp/ishtar-v18.??????) ;; *) exit 1;; esac
cleanup_v18_probe() {
    adb -s "$serial" shell "rm -f $d/classes.dex $d/helpers.dex $d/oplus-services.jar; rmdir $d"
}
trap cleanup_v18_probe EXIT
adb -s "$serial" push "$p/classes.dex" "$d/"
adb -s "$serial" push "$v/build/boot/classes.dex" "$d/helpers.dex"
adb -s "$serial" push "$v/build/oplus-services.jar" "$d/oplus-services.jar"
# The installed helper shares the boot loader with package-private IshtarShake.
# Append both probe and helper to this disposable VM's boot path to match it.
adb -s "$serial" shell "cd $d && chmod 444 *.dex && BOOTCLASSPATH=\$BOOTCLASSPATH:$d/classes.dex:$d/helpers.dex CLASSPATH=$d/classes.dex:$d/helpers.dex app_process /system/bin android.hardware.SensorsCheck"
adb -s "$serial" shell "cd $d && BOOTCLASSPATH=\$BOOTCLASSPATH:$d/classes.dex:$d/helpers.dex CLASSPATH=$d/classes.dex:$d/helpers.dex app_process /system/bin android.hardware.SensorInventoryCheck" > "$p/inventory.log"
adb -s "$serial" shell "cd $d && chmod 444 *.jar && BOOTCLASSPATH=\$BOOTCLASSPATH:$d/helpers.dex CLASSPATH=$d/classes.dex:$d/oplus-services.jar:\$SYSTEMSERVERCLASSPATH app_process -Xverify:all /system/bin SensorFrameworkCheck"
python3 -B - "$v" <<'PY'
from pathlib import Path
import hashlib,json,sys,os,zipfile
v=Path(sys.argv[1])
lines=[line.split('|',1)[1] for line in (v/'probe/inventory.log').read_text().splitlines() if line.startswith('INVENTORY|')]
assert len(lines)==1,'Expected one complete hardware inventory'
inventory=json.loads(lines[0])
expected=json.loads((Path(os.environ['ISHTAR_SOURCE_ROOT'])/'ishtar_sensors.json').read_text())
keys=('type','string_type','name','wakeup','mode')
normalize=lambda rows: sorted(tuple(row[key] for key in keys) for row in rows)
assert normalize(inventory)==normalize(expected),'Xiaomi sensor inventory changed'
assert all(row['registration'] is True or row['string_type']=='android.sensor.dynamic_sensor_meta' and row['registration']=='metadata' for row in inventory),'Sensor registration failed'
(v/'probe/inventory.json').write_text(json.dumps(inventory,indent=2)+chr(10))
print('PASS all '+str(len(inventory))+' Xiaomi sensors retained; all data sensors accepted registration')
paths=['build/'+name+'.jar' for name in ['framework','services','oplus-services']]
paths+=['build/boot/classes.dex','build/source-sha256.json','probe/classes.dex','probe/inventory.json']
paths+=['config/'+name for name in ['display_brightness_config_ishtar.xml','multimedia_display_brightness_config.xml']]
with zipfile.ZipFile(v/'build/framework.jar') as archive:
    assert archive.read('classes9.dex')==(v/'build/boot/classes.dex').read_bytes()
(v/'probe-verified.json').write_text(json.dumps({p:hashlib.sha256((v/p).read_bytes()).hexdigest() for p in paths},sort_keys=True,indent=2)+chr(10))
PY
echo 'PASS V18 isolated runtime probe and source/artifact receipt'
