#!/bin/sh
# Isolated ART checks. No APK installation, HAL operation, car session or writes to app data.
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
python3 -B - "$v" <<'PY'
import sys, hashlib, zipfile
from pathlib import Path
base=Path(sys.argv[1])/'build'
for name,pin in zip(['framework','services'],(base/'verified').read_text().split(),strict=True):
    assert hashlib.sha256((base/(name+'.jar')).read_bytes()).hexdigest()==pin
with zipfile.ZipFile(base/'framework.jar') as z:
    assert z.read('classes7.dex')==(base/'boot/classes.dex').read_bytes()
PY
javac --release 8 -Xlint:-options -g:none -cp "$android:$v/build/classes" -d "$p"  "$src/tests/FrameworkRuntimeCheck.java" "$src/tests/FodRuntimeCheck.java"  "$src/tests/MotionChecks.java" "$src/tests/PanelProfileChecks.java"  "$src/tests/IndicatorLayoutCheck.java" "$src/tests/PhoneRowsCheck.java" "$src/tests/ParkedAppsCheck.java"
java -cp "$p:$v/build/classes:$android" com.android.server.display.color.PanelProfileChecks
java -cp "$p:$v/build/classes:$android" android.hardware.MotionChecks
"$bt/d8" --release --min-api 28 --no-desugaring --output "$p" "$p"/*.class "$p"/android/hardware/MotionChecks.class  "$p"/android/app/PhoneRowsCheck.class "$p"/android/app/ParkedAppsCheck.class "$p"/com/android/server/IndicatorLayoutCheck.class "$p"/com/android/server/display/color/PanelProfileChecks.class
d=$(adb -s "$serial" shell 'mktemp -d /data/local/tmp/ishtar-v16.XXXXXX')
case "$d" in /data/local/tmp/ishtar-v16.??????) ;; *) exit 1;; esac
cleanup_probe() {
 adb -s "$serial" shell "cd $d && rm -f classes.dex helpers.dex services.jar frame185-?.png frame246-?.png && rmdir $d"
}
trap cleanup_probe EXIT
adb -s "$serial" push "$p/classes.dex" "$v/build/services.jar" "$d/"
adb -s "$serial" push "$v/build/boot/classes.dex" "$d/helpers.dex"
adb -s "$serial" shell "cd $d && chmod 444 services.jar *.dex && sha256sum services.jar helpers.dex"
for test in FrameworkRuntimeCheck FodRuntimeCheck com.android.server.display.color.PanelProfileChecks android.hardware.MotionChecks com.android.server.IndicatorLayoutCheck android.app.PhoneRowsCheck android.app.ParkedAppsCheck; do
 adb -s "$serial" shell "cd $d && CLASSPATH=$d/classes.dex:$d/helpers.dex:$d/services.jar app_process /system/bin $test $d"
done
for size in 185 246; do
 for i in 0 1 2; do adb -s "$serial" pull "$d/frame$size-$i.png" "$p/"; done
 cmp "$p/frame$size-0.png" "$p/frame$size-2.png"
done
echo 'PASS original idle frame restored at both resolutions'
python3 -B - "$v" <<'PY'
import hashlib, json, sys
from pathlib import Path
base=Path(sys.argv[1])
paths=['build/framework.jar','build/services.jar','build/boot/classes.dex',
       'probe/classes.dex']
receipt={p:hashlib.sha256((base/p).read_bytes()).hexdigest() for p in paths}
(base/'probe-verified.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+chr(10))
PY
