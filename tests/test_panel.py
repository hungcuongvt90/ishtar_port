"""Build the panel mapper against the same SDK as the Global firmware."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from framework import android_jar
from java_sources import source_path


class PanelTests(TestCase):
    def test_profile_transform(self):
        root = Path(__file__).resolve().parent
        with TemporaryDirectory() as tmp:
            stub = Path(tmp)/'DisplayTransformManager.java'
            stub.write_text('package com.android.server.display.color; class DisplayTransformManager {'
                            'public void setColorMatrix(int level, float[] matrix) {} public boolean setColorMode(int mode,float[] night,float[] dim,int gamut) {return true;} }')
            subprocess.run(['javac', '--release', '8', '-Xlint:-options', '-cp', android_jar(), '-d', tmp,
                            stub, source_path('IshtarPanel.java', tmp), root/'PanelChecks.java'], check=True)
            subprocess.run(['java', '-cp', tmp, 'com.android.server.display.color.PanelChecks'], check=True)
