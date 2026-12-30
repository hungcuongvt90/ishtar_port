import hashlib
import stat
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import camera_check
import color
from images import Node
from superimg import Original
import verify_build


def file(data):
    return Node(None, 1, 0, stat.S_IFREG | 0o644, 0, 0, {}).changed(data)


class PhoneTests(unittest.TestCase):
    def test_install_requires_active_privileged_system_apk(self):
        dump = ('pkgFlags=[ SYSTEM HAS_CODE ]\nprivateFlags=[ PRIVILEGED ]\n'
                'android.permission.SYSTEM_CAMERA: granted=true')
        commands = {'getprop sys.boot_completed': '1', 'getprop ro.product.device': 'ishtar',
                    'pm path com.android.camera': 'package:'+color.CAMERA_APK,
                    'sha256sum '+color.CAMERA_APK: color.CAMERA_SHA256+'  '+color.CAMERA_APK,
                    'dumpsys package com.android.camera': dump}
        with patch('builtins.print'):
            camera_check.check_install(commands.__getitem__)
        for key, value in [('getprop sys.boot_completed', '0'),
                           ('pm path com.android.camera', 'package:/data/app/camera/base.apk'),
                           ('sha256sum '+color.CAMERA_APK, 'bad'),
                           ('dumpsys package com.android.camera', dump.replace('PRIVILEGED', '')),
                           ('dumpsys package com.android.camera', dump.replace('true', 'false'))]:
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                camera_check.check_install({**commands, key: value}.__getitem__)

    @patch('builtins.print')
    @patch('camera_check.time.sleep')
    def test_live_session_excludes_crashes_and_history(self, sleep, output):
        live = 'Active Camera Clients:\n[(Client Package Name: com.android.camera, PID: 12)]'
        history = 'Active Camera Clients:\n[]\n== Camera service events log ==\n'+live
        self.assertFalse(camera_check.active_client(history))
        self.assertFalse(camera_check.active_client(live.replace('camera,', 'camera.other,')))
        for samples in [[live, live, history]+[history]*17, [live, history, live, live, live]]:
            replies = iter(['Status: ok', *samples])
            if len(samples) == 20:
                with self.assertRaisesRegex(RuntimeError, 'sustained'):
                    camera_check.check_preview(lambda cmd: next(replies))
            else:
                camera_check.check_preview(lambda cmd: next(replies))
            self.assertIsNone(next(replies, None))


class CameraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Original(color.BASE['gl'])
        cls.old = cls.base.image('system')
        cls.product = cls.base.image('product')

    def setUp(self):
        self.apk = b'original camera test bytes'
        self.sha = hashlib.sha256(self.apk).hexdigest()
        xml = ET.fromstring(self.old[color.CAMERA_XML].read())
        for name in ('START_TASKS_FROM_RECENTS', 'READ_PHONE_STATE'):
            ET.SubElement(xml[0], 'permission', name='android.permission.' + name)
        ET.SubElement(xml[0], 'permission', name='mediatek.permission.ACCESS_APU_SYS')
        features = '/etc/device_features/ishtar.xml'
        self.donor = {color.CAMERA_SOURCE: file(self.apk), features: self.product[features],
                      '/etc/permissions/privapp-permissions-product.xml': file(ET.tostring(xml))}
        self.system = dict(self.old)
        for module in (color, verify_build):
            mock = patch.object(module, 'CAMERA_SHA256', self.sha)
            mock.start()
            self.addCleanup(mock.stop)

    def verify(self):
        verify_build.verify_camera(self.system, self.product, self.old, self.donor)

    def test_original_apk_system_metadata_and_permissions(self):
        color.install_camera(self.system, self.old, self.donor)
        self.verify()
        self.assertEqual(self.system[color.CAMERA_APK].read(), self.apk)
        self.assertEqual(self.system[color.CAMERA_APK].metadata(), self.old[color.CAMERA_APK].metadata())
        xml = self.system[color.CAMERA_XML].read()
        self.assertIn(b'START_TASKS_FROM_RECENTS', xml)
        self.assertNotIn(b'READ_PHONE_STATE', xml)
        self.assertNotIn(b'mediatek.', xml)

    def test_wrong_donor_does_not_replace_camera(self):
        self.donor[color.CAMERA_SOURCE] = file(b'other release')
        with self.assertRaisesRegex(ValueError, 'camera'):
            color.install_camera(self.system, self.old, self.donor)
        self.assertIs(self.system[color.CAMERA_APK], self.old[color.CAMERA_APK])

    def test_detect_stale_or_changed_camera_files(self):
        color.install_camera(self.system, self.old, self.donor)
        for name, detail in [(color.CAMERA_APK, 'APK digest'),
                             (color.CAMERA_DIR+'/oat/arm64/base.odex', 'sidecars'),
                             (color.CAMERA_DIR+'/lib/arm64/'+color.CAMERA_JNI[0], 'JNI')]:
            with self.subTest(name=name), patch.dict(self.system, {name: self.old[color.CAMERA_APK].changed(b'wrong')}):
                with self.assertRaisesRegex(ValueError, detail):
                    self.verify()
        self.system[color.CAMERA_XML] = self.old[color.CAMERA_XML]
        with self.assertRaisesRegex(ValueError, 'permission'):
            self.verify()

    def test_product_locale_and_conflicts(self):
        product = dict(self.product)
        color.product(product, self.product, False)
        en = b'ro.product.locale=en-VN\n'
        system = {k: file(en) for k in ['/system/build.prop', '/my_product/build.prop', '/my_region/build.prop']}
        verify_build.verify_locale(system, product, 'gl')
        for bad in (b'', en + en, b'ro.product.locale=zh-CN\n'):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'locale'):
                verify_build.verify_locale(system, {'/etc/build.prop': file(bad)}, 'gl')
