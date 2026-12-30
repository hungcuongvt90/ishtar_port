"""Calibrate ColorOS brightness units against the exact Xiaomi display profile."""
from pathlib import Path
import xml.etree.ElementTree as ET
from checks import require
from framework_base import sha
from images import Image

DISPLAY_ID='4630946545580055171'
PANEL='/etc/displayconfig/display_id_'+DISPLAY_ID+'.xml'
PANEL_SHA='b2dbf44f11d8a444dac0ea968f5d2f22b005a609bafbd13fd2405291d438e6c1'
DEFAULT_SHA='0cf4765eddae24ccbb7847635e8b21b26d5bcd9c7915391e4e27852cca8e28c7'
CURVE='/my_product/vendor/etc/multimedia_display_brightness_config.xml'
CURVE_SHA='475459188fdeb159f133c1faabad17c0431dd28879448a30a53cdcd39daba008'
CONFIG='/my_product/vendor/etc/display_brightness_config_ishtar.xml'
BOOST=1.20


def points(panel):
    require(sha(panel)==PANEL_SHA,'Expected exact ishtar panel calibration')
    root=ET.fromstring(panel)
    pairs=[(float(p.findtext('value')),float(p.findtext('nits'))) for p in root.findall('screenBrightnessMap/point')]
    require(pairs==[(0.000854597,2.0),(0.499938,500.0),(1.0,1300.0)],'Xiaomi calibration points')
    return [(0.0,0.0)]+pairs


def nits(value,calibration):
    require(0<=value<=1,'Normalized panel backlight')
    for (a,x),(b,y) in zip(calibration,calibration[1:]):
        if value<=b:return x+(y-x)*(value-a)/(b-a)
    raise ValueError('Incomplete panel calibration')


def brightness(default,panel):
    require(sha(default)==DEFAULT_SHA,'Expected ColorOS extended brightness table')
    calibration=points(panel)
    root=ET.fromstring(default)
    root.find('version').text='20261229'
    table=root.find('brightness_table')
    entries=table.findall('level')
    rows=[[float(v.strip()) for v in node.text.split(',')] for node in entries]
    require(len(rows)==10240 and [r[0] for r in rows]==list(range(10240)),'Extended logical levels')
    require(table.attrib=={'max':'8191','min':'222'},'Original brightness limits')
    # The active exponent model sends logical_level / 10239 to the HWC.
    # Keep that output and all manual values. Correct only the nits estimate.
    for index,(node,row) in enumerate(zip(entries,rows)):
        row[2]=nits(index/10239,calibration)
        node.text=f'{index},{row[1]:g},{row[2]:.7f},{row[3]:.5f}'
    table.set('min',str(round(calibration[1][0]*10239)))
    data=ET.tostring(root,encoding='utf-8',xml_declaration=True)+b'\n'
    verify_brightness(data,panel,default)
    return data


def verify_brightness(data,panel,default):
    calibration=points(panel)
    table=ET.fromstring(data).find('brightness_table')
    original=ET.fromstring(default).find('brightness_table')
    require(table.get('min')=='9' and table.get('max')==original.get('max'),'Calibrated low end and retained upper logical limit')
    rows=[[float(v) for v in x.text.split(',')] for x in table]
    old=[[float(v) for v in x.text.split(',')] for x in original]
    require(len(rows)==len(old)==10240,'Table size')
    require(all(r[0:2]==o[0:2] and abs(r[3]-o[3])<0.000006 for r,o in zip(rows,old)),'Manual drive values and alpha retained')
    require(all(abs(row[2]-nits(i/10239,calibration))<0.0000001 for i,row in enumerate(rows)),'Xiaomi nits interpolation')
    require(all(a[2]<b[2] for a,b in zip(rows,rows[1:])),'Strictly increasing inverse mapping')
    require(rows[-1][2]==1300,'Xiaomi peak ceiling')


def curves(data,panel):
    require(sha(data)==CURVE_SHA,'Expected retained ColorOS automatic curves')
    limit=points(panel)[-1][1]
    root=ET.fromstring(data)
    root.find('version').text='20261229'
    count=0
    for table in list(root.iter('lux_table'))+list(root.iter('hbm_lux_table')):
        for row in table.findall('lux'):
            values=[x.strip() for x in row.text.split(',')]
            require(len(values)==2,'Lux/nits pair')
            row.text=values[0]+','+format(min(limit,float(values[1])*BOOST),'.7g')
            count+=1
    require(count>0,'Automatic curve entries')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)+b'\n'


def prepare(root,out):
    panel=Image(root/'mi/product.img')[PANEL].read()
    default=Image(root/'global-v4/system_ext.img')['/etc/display_brightness_config_default.xml'].read()
    curve=Image(root/'v17/signed/system.img')[CURVE].read()
    out.mkdir(parents=True,exist_ok=True)
    (out/'display_brightness_config_ishtar.xml').write_bytes(brightness(default,panel))
    (out/'multimedia_display_brightness_config.xml').write_bytes(curves(curve,panel))


if __name__=='__main__':
    import sys
    prepare(*map(Path,sys.argv[1:]))
