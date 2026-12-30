"""Exercise the actual runtime policy on the host; Android contracts run on ART."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase

from framework import android_jar
from java_sources import source_path


class TetheringTests(TestCase):
    def test_link_lifecycle_and_failed_kernel_write(self):
        with TemporaryDirectory() as td:
            work = Path(td)
            subprocess.run(['javac', '--release', '8', '-Xlint:-options', '-g:none',
                            '-cp', android_jar(), '-d', work,
                            source_path('IshtarTethering.java', work),
                            Path(__file__).with_name('TetheringCheck.java')], check=True)
            result = subprocess.check_output(['java', '-cp', str(work) + ':' + str(android_jar()),
                                              'android.app.TetheringCheck', 'host'], text=True)
            self.assertIn('PASS ', result)
