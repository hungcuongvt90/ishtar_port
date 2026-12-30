from unittest import TestCase
from xml.etree import ElementTree as ET

import color
from images import Node
from verify_build import verify_locale


class GlobalDefaultsTests(TestCase):
    def setUp(self):
        self.xml = (b'<features><app_feature name="com.oplus.bootreg.default_language" args="String:ms_MY"/>'
                    b'<app_feature name="com.android.launcher.REGION_NAME" args="String:MY"/>'
                    b'<app_feature name="unrelated" args="String:MY"/></features>')

    def test_english_vietnam(self):
        result = ET.fromstring(color.setup_language(self.xml, 'gl'))
        self.assertEqual([n.get('args') for n in result], ['String:en_VN', 'String:VN', 'String:MY'])

    def test_setup_feature_must_be_unique(self):
        with self.assertRaises(ValueError):
            color.setup_language(self.xml.replace(b'unrelated', b'com.android.launcher.REGION_NAME'), 'gl')

    def test_unknown_donor_language_is_rejected(self):
        with self.assertRaises(ValueError):
            color.setup_language(self.xml.replace(b'ms_MY', b'en_GB'), 'gl')

    def test_locale_variants_and_mixed_configurations(self):
        for region, wanted in (('gl', b'en-VN'), ('cn', b'en-VN')):
            node = Node(None, 1, 0, 0, 0, 0, {}).changed(b'ro.product.locale=' + wanted + b'\n')
            system = {key:node for key in ('/system/build.prop','/my_product/build.prop','/my_region/build.prop')}
            product = {'/etc/build.prop':node}
            verify_locale(system, product, region)
            for value in (b'en-US', b'zh-CN', b'ms-MY'):
                product['/etc/build.prop'] = node.changed(b'ro.product.locale=' + value + b'\n')
                with self.assertRaisesRegex(ValueError, 'locale'):
                    verify_locale(system, product, region)

    def test_runtime_with_missing_arm32_is_rejected(self):
        stub = Node(None, 1, 0, 0, 0, 0, {}).changed(b'bad APEX')
        with self.assertRaisesRegex(ValueError, 'Global runtime'):
            color.runtime_apex({color.RUNTIME_APEX:stub}, {color.RUNTIME_APEX:stub}, 'gl')
