"""Sample Android's screen-off suspend blockers. Host only, no settings or services."""
import argparse
import re
import subprocess
import time


def parse(dump):
    def one(pattern):
        matches = re.findall(pattern, dump, re.M)
        if len(matches) != 1:
            raise ValueError('Missing or ambiguous power field '+pattern)
        return matches[0]

    state = one(r'^[ \t]*mWakefulness=([A-Za-z]+)[ \t]*$')
    count = int(one(r'^[ \t]*Wake Locks: size=(\d+)[ \t]*$'))
    held = one(r'^[ \t]*mHoldingWakeLockSuspendBlocker=(true|false)[ \t]*$') == 'true'
    display = one(r'^[ \t]*mHoldingDisplaySuspendBlocker=(true|false)[ \t]*$') == 'true'
    refs = int(one(r'^[ \t]*PowerManagerService\.WakeLocks: ref count=(\d+)\b'))
    locks = re.findall(r"^[ \t]*PARTIAL_WAKE_LOCK[ \t]+'([^'\n]+)'([^\n]*)", dump, re.M)
    names = [name for name,_ in locks]
    long = [name for name,detail in locks if re.search(r'\bLONG\b', detail)]
    if len(locks) > count:
        raise ValueError('Inconsistent power report')
    return state, count, held, display, refs, names, long


def check(shell, samples=4, interval=20, pause=time.sleep):
    if samples < 2 or interval < 1:
        raise ValueError('Collect at least two samples, at least one second apart')
    identity = 'getprop ro.product.device; getprop sys.boot_completed; getprop ro.adb.secure; getenforce'
    if shell(identity).splitlines() != ['ishtar', '1', '1', 'Enforcing']:
        raise RuntimeError('Expected booted ishtar with secure ADB and enforcing SELinux')
    clear = 0
    problems = set()
    for i in range(samples):
        if i:
            pause(interval)
        state, count, held, display, refs, names, long = parse(shell('dumpsys power'))
        print(f'{i+1}/{samples} {state} count={count} partial={names} long={long} '
              f'blocked={held} display={display} refs={refs}', flush=True)
        if state != 'Asleep':
            raise RuntimeError('Screen-off test interrupted. Leave the phone asleep.')
        if not held and not refs and not display and count == 0:
            clear += 1
        problems.update(long)
    if problems:
        raise RuntimeError('Long partial wake locks observed '+str(sorted(problems)))
    if clear < 2:
        raise RuntimeError('Insufficient clear samples. Inspect dumpsys power.')
    print(f'{clear}/{samples} clear screen-off samples. This checks Android wake locks only.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial')
    parser.add_argument('--samples', type=int, default=4)
    parser.add_argument('--interval', type=int, default=20)
    args = parser.parse_args()

    def adb(command):
        return subprocess.check_output(['adb','-s',args.serial,'shell',command],
                                       stdin=subprocess.DEVNULL, text=True, timeout=25).strip()

    check(adb, args.samples, args.interval)
