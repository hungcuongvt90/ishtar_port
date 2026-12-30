"""Check the installed ishtar system camera over authorized Android ADB."""
import argparse
import re
import subprocess
import time

CAMERA_DIR = '/system/priv-app/XiaomiCamera'
CAMERA_APK = CAMERA_DIR + '/XiaomiCamera.apk'
CAMERA_SHA256 = 'f9cd53750094cee9ccfb955531f4e0a3af557f4035b4a4b39726281b071c67ae'
PACKAGE = 'com.android.camera'


def check_install(shell):
    if shell('getprop sys.boot_completed') != '1' or shell('getprop ro.product.device') != 'ishtar':
        raise RuntimeError('Expected a fully booted ishtar in Android')
    if shell('pm path '+PACKAGE) != 'package:'+CAMERA_APK:
        raise RuntimeError('System APK missing or hidden by a data update')
    if shell('sha256sum '+CAMERA_APK).split() != [CAMERA_SHA256, CAMERA_APK]:
        raise RuntimeError('Unexpected Xiaomi camera APK')
    dump = shell('dumpsys package '+PACKAGE)
    if not re.search(r'(?m)^\s*(?:pkgFlags|flags)=\[.*\bSYSTEM\b', dump) or not re.search(
            r'(?m)^\s*privateFlags=\[.*\b(?:PRIVATE_FLAG_)?PRIVILEGED\b', dump):
        raise RuntimeError('Cannot confirm SYSTEM and PRIVILEGED package flags')
    if 'android.permission.SYSTEM_CAMERA: granted=true' not in dump:
        raise RuntimeError('SYSTEM_CAMERA grant missing')
    print('Xiaomi Camera 6.7.000710.0 is installed and privileged. APK digest matched.')


def active_client(dump):
    # The history section can contain this package long after a crash.
    clients = dump.partition('Active Camera Clients:')[2].split('==', 1)[0]
    return bool(re.search(r'Client Package Name:\s*com\.android\.camera(?![\w.])', clients))


def check_preview(shell):
    result = shell('am start -W -n com.android.camera/.Camera')
    if 'Status: ok' not in result or 'Error:' in result:
        raise RuntimeError('Camera activity launch failed')
    print('Waiting for camera access. Complete any prompts on the phone.', flush=True)
    consecutive = 0
    for _ in range(20):
        time.sleep(2)
        clients = shell("dumpsys media.camera | sed -n '/Active Camera Clients:/,/^==/p'")
        consecutive = consecutive + 1 if active_client(clients) else 0
        if consecutive == 3:
            print('Xiaomi Camera held a live camera session across three checks. Check the preview and capture separately.')
            return
    raise RuntimeError('Unable to confirm a sustained Xiaomi camera session')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial')
    parser.add_argument('--preview', action='store_true', help='Open the camera without taking a photo')
    args = parser.parse_args()

    def adb(command):
        return subprocess.check_output(['adb', '-s', args.serial, 'shell', command],
                                       text=True, timeout=35).strip()

    check_install(adb)
    if args.preview:
        check_preview(adb)
