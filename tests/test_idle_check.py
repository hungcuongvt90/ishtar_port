"""Exercise screen-off verification against the observed R4 failure and clean dumps."""
from unittest import TestCase
from contextlib import redirect_stdout
from io import StringIO
from idle_check import check, parse

CLEAN = """  mWakefulness=Asleep
  mHoldingWakeLockSuspendBlocker=false
  mHoldingDisplaySuspendBlocker=false
Wake Locks: size=0
  PowerManagerService.WakeLocks: ref count=0 []
mWakefulness=0
"""
BUSY = CLEAN.replace('Blocker=false','Blocker=true',1).replace('count=0','count=1')
SMS = BUSY.replace('size=0','size=4') + ''.join(
    f"  PARTIAL_WAKE_LOCK  '{tag}InboundSmsHandler' ACQ=-4h2m0s207ms LONG (uid=1001)\n"
    for tag in ['Gsm','Cdma']*2)


def run_samples(*dumps):
    answers = iter(['ishtar\n1\n1\nEnforcing', *dumps])
    with redirect_stdout(StringIO()):
        check(lambda command: next(answers),len(dumps),1,lambda seconds: None)


class IdleTests(TestCase):
    def test_r4_regression(self):
        self.assertEqual(len(parse(SMS)[-1]),4)
        with self.assertRaisesRegex(RuntimeError,'GsmInboundSmsHandler'):
            run_samples(SMS,SMS,SMS)
        with self.assertRaisesRegex(RuntimeError,'Long partial'):
            run_samples(CLEAN,CLEAN,SMS.replace('Gsm','Other'))

    def test_short_work_can_finish(self):
        transient = SMS.replace(' LONG','').replace('4h2m0s207ms','50ms')
        run_samples(CLEAN,transient,CLEAN)

    def test_blockers_and_incomplete_evidence(self):
        for bad in (BUSY,CLEAN.replace('ref count=0','ref count=1'),
                    CLEAN.replace('DisplaySuspendBlocker=false','DisplaySuspendBlocker=true'),
                    CLEAN.replace('Asleep','Awake')):
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                run_samples(CLEAN,bad)
        for bad in ('',CLEAN+CLEAN,SMS.replace('size=4','size=0')):
            with self.assertRaises(ValueError):
                parse(bad)

    def test_requires_checked_android(self):
        with self.assertRaises(RuntimeError):
            check(lambda command:'ishtar\n1\n0\nEnforcing')
