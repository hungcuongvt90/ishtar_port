#!/bin/sh
# The test changes only its own process identity and disposable routing preferences.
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
javac --release 8 -g:none -Xlint:-options -cp "$android:$v/build/classes" -d "$p" "$src/tests/AppFixesCheck.java"
"$bt/d8" --release --min-api 28 --no-desugaring --output "$p" "$p"/android/app/AppFixesCheck*.class
d=$(adb -s "$serial" shell 'mktemp -d /data/local/tmp/ishtar-v17.XXXXXX')
case "$d" in /data/local/tmp/ishtar-v17.??????) ;; *) exit 1;; esac
cleanup_v17_probe() {
  adb -s "$serial" shell "cd $d && rm -f classes.dex helpers.dex router-test.xml router-test.xml.bak && rmdir $d"
}
trap cleanup_v17_probe EXIT
adb -s "$serial" push "$p/classes.dex" "$d/"
adb -s "$serial" push "$v/build/boot/classes.dex" "$d/helpers.dex"
adb -s "$serial" shell "cd $d && chmod 444 *.dex && CLASSPATH=$d/classes.dex:$d/helpers.dex app_process /system/bin android.app.AppFixesCheck $d"
[ "$(adb -s "$serial" shell getprop ro.product.odm.device)" = ishtar ]
python3 -B - "$v" <<'PY'
import hashlib,json,sys
from pathlib import Path
v=Path(sys.argv[1])
paths=['build/framework.jar','build/services.jar','build/boot/classes.dex','build/source-sha256.json','probe/classes.dex']
with __import__('zipfile').ZipFile(v/'build/framework.jar') as z:
    assert z.read('classes8.dex')==(v/'build/boot/classes.dex').read_bytes()
(v/'probe-verified.json').write_text(json.dumps({p:hashlib.sha256((v/p).read_bytes()).hexdigest() for p in paths},sort_keys=True,indent=2)+chr(10))
PY
echo 'PASS V17 probe receipt and unchanged system device identity'
