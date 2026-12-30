"""V18 calibration, scoped adapters, lifecycle and packaging regression tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import hashlib,json,subprocess,xml.etree.ElementTree as ET
import sensor_config as config
import recovery_sensors as archive
import test_recovery_verified
from java_sources import source_path

SRC=Path(__file__).resolve().parents[1]
PANEL=b'<displayConfiguration><screenBrightnessMap><point><value>0.000854597</value><nits>2</nits></point><point><value>0.499938</value><nits>500</nits></point><point><value>1</value><nits>1300</nits></point></screenBrightnessMap></displayConfiguration>'

class SensorReleaseTests(test_recovery_verified.RecoveryVerifiedTests):
    def simulate(self,*args,**kwargs):
        with patch('recovery_verified.render',side_effect=lambda *a:archive.installer(*a).replace(b'/tmp/ishtar-v18.',b'/tmp/ishtar-v14.')):
            return super().simulate(*args,**kwargs)

class SensorIntegrationTests(TestCase):
    def test_panel_mapping_and_brightness_retains_manual_drive(self):
        default=('<root><version>1</version><brightness_table max="8191" min="222">'+''.join('<level>%d,%d,%g,1</level>'%(i,i//3,i/10) for i in range(10240))+'</brightness_table></root>').encode()
        with patch.object(config,'PANEL_SHA',hashlib.sha256(PANEL).hexdigest()),patch.object(config,'DEFAULT_SHA',hashlib.sha256(default).hexdigest()):
            points=config.points(PANEL)
            self.assertEqual(config.nits(0,points),0)
            self.assertEqual(config.nits(0.499938,points),500)
            self.assertEqual(config.nits(1,points),1300)
            result=config.brightness(default,PANEL)
            config.verify_brightness(result,PANEL,default)
            self.assertEqual(ET.fromstring(result).find('brightness_table').get('min'),'9')
            with self.assertRaises(ValueError):config.nits(1.1,points)

    def test_all_auto_profiles_receive_twenty_percent_with_xiaomi_ceiling(self):
        original=b'<root><version>1</version><lux_table name="expressiveness"><lux>0,2.5</lux><lux>8,30</lux></lux_table><hbm_lux_table><lux enter="9000" exit="5000">10000,1200</lux></hbm_lux_table></root>'
        with patch.object(config,'PANEL_SHA',hashlib.sha256(PANEL).hexdigest()),patch.object(config,'CURVE_SHA',hashlib.sha256(original).hexdigest()):
            result=ET.fromstring(config.curves(original,PANEL))
        self.assertEqual([node.text for node in result.iter('lux')],['0,3','8,36','10000,1300'])
        self.assertEqual(result.find('hbm_lux_table/lux').attrib,{'enter':'9000','exit':'5000'})

    def test_receipt_rejects_stale_or_missing_artifacts_and_source(self):
        with TemporaryDirectory() as td:
            work=Path(td);receipt={}
            for name in archive.PROBE_PATHS:
                p=work/name;p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(json.dumps(archive.source_pins()).encode() if name.endswith('source-sha256.json') else name.encode())
                receipt[name]=hashlib.sha256(p.read_bytes()).hexdigest()
            p=work/'probe-verified.json';p.write_text(json.dumps(receipt))
            archive.check_probe(work)
            with patch.object(archive,'source_pins',return_value={}):
                with self.assertRaisesRegex(ValueError,'Source differs'):archive.check_probe(work)
            (work/'config/display_brightness_config_ishtar.xml').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'Build differs'):archive.check_probe(work)
            receipt.pop('probe/classes.dex');p.write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError,'Build differs'):archive.check_probe(work)

    def test_sensor_lifecycle_with_mock_hardware(self):
        sources={
          'android/app/Application.java':'package android.app; public class Application {public static String getProcessName(){return "host";}}',
          'android/os/Handler.java':'package android.os; public class Handler {}',
          'android/util/Log.java':'package android.util; public class Log {public static int w(String a,String b){return 0;}}',
          'android/hardware/Sensor.java':r'''package android.hardware; public class Sensor {
             public static final int TYPE_LIGHT=5,TYPE_STATIONARY_DETECT=29,TYPE_MOTION_DETECT=30,REPORTING_MODE_ON_CHANGE=1,REPORTING_MODE_ONE_SHOT=2;
             final int type,mode;final String name;final boolean wake;
             public Sensor(int t,String n,boolean w,int m){type=t;name=n;wake=w;mode=m;}
             public int getType(){return type;}public String getStringType(){return name;}public boolean isWakeUpSensor(){return wake;}public int getReportingMode(){return mode;}}
          ''',
          'android/hardware/SensorEvent.java':'package android.hardware; public class SensorEvent {public Sensor sensor;public int accuracy;public long timestamp;public float[] values;public SensorEvent(Sensor s,int a,long t,float[] v){sensor=s;accuracy=a;timestamp=t;values=v;}}',
          'android/hardware/SensorEventListener.java':'package android.hardware; public interface SensorEventListener {void onAccuracyChanged(Sensor s,int a);void onSensorChanged(SensorEvent e);}',
          'android/hardware/TriggerEvent.java':'package android.hardware; public class TriggerEvent {public Sensor sensor;public long timestamp;}',
          'android/hardware/TriggerEventListener.java':'package android.hardware; public abstract class TriggerEventListener {public abstract void onTrigger(TriggerEvent e);}',
          'android/hardware/IshtarShake.java':'package android.hardware; class IshtarShake {static boolean register(SensorManager m,SensorEventListener l,Sensor s,int r){return m.registerListener(l,s,r,(android.os.Handler)null);}static SensorEventListener remove(SensorEventListener l){return l;}}',
          'android/hardware/SensorManager.java':r'''package android.hardware; import java.util.*; public class SensorManager {
             public final List<Sensor> sensors=new ArrayList<>();public boolean failTrigger;
             public final Map<SensorEventListener,List<Sensor>> active=new IdentityHashMap<>();public final Map<Sensor,TriggerEventListener> triggers=new IdentityHashMap<>();
             public List<Sensor> getSensorList(int type){List<Sensor> a=new ArrayList<>();for(Sensor s:sensors)if(s.type==type)a.add(s);return a;}
             public Sensor getDefaultSensor(int type){return getDefaultSensor(type,false);}public Sensor getDefaultSensor(int t,boolean wake){wake=IshtarSensors.requestedWake(t,wake);t=IshtarSensors.requestedType(t);for(Sensor s:sensors)if(s.type==t && s.wake==wake)return s;return null;}
             public boolean registerListener(SensorEventListener l,Sensor s,int r){return registerListener(l,s,r,null);}
             public boolean registerListener(SensorEventListener l,Sensor s,int r,android.os.Handler h){if(s==null)return false;active.computeIfAbsent(l,k->new ArrayList<>()).add(s);return true;}
             public void unregisterListener(SensorEventListener l){active.remove(l);}
             public boolean requestTriggerSensor(TriggerEventListener l,Sensor s){if(failTrigger)return false;triggers.put(s,l);return true;}
             public boolean cancelTriggerSensor(TriggerEventListener l,Sensor s){return triggers.remove(s,l);}
             public void emit(Sensor s,float value,long time){for(Map.Entry<SensorEventListener,List<Sensor>> entry:new ArrayList<>(active.entrySet()))if(entry.getValue().contains(s))entry.getKey().onSensorChanged(new SensorEvent(s,3,time,new float[]{value}));}
             public void fire(Sensor s,long time){TriggerEventListener l=triggers.remove(s);TriggerEvent e=new TriggerEvent();e.sensor=s;e.timestamp=time;l.onTrigger(e);}}
          ''',
          'com/oplus/systemui/aod/sensor/backlight/OplusAODLightController.java':r'''package com.oplus.systemui.aod.sensor.backlight;import android.hardware.*;public class OplusAODLightController {
             public static Sensor select(SensorManager m){return m.getDefaultSensor(33171032);}
             public static class aodLuxSensorEventListener$1 implements SensorEventListener {public int count;public float value;public void onAccuracyChanged(Sensor s,int a){} public void onSensorChanged(SensorEvent e){count++;value=e.values[0];}}}
          ''',
          'android/hardware/HostSensorsCheck.java':r'''package android.hardware;import java.util.*;import com.oplus.systemui.aod.sensor.backlight.OplusAODLightController;
          public class HostSensorsCheck {
            static void check(boolean v){if(!v)throw new AssertionError();}
            static Sensor add(SensorManager m,int t,String n,boolean w,int mode){Sensor s=new Sensor(t,n,w,mode);m.sensors.add(s);return s;}
            static class Target implements SensorEventListener {List<SensorEvent> events=new ArrayList<>();public void onAccuracyChanged(Sensor s,int a){} public void onSensorChanged(SensorEvent e){events.add(e);}float value(){return events.get(events.size()-1).values[0];}}
            public static void main(String[] args){
              for(int t:new int[]{33171032,33171034,33171037,33171038,33171056,33171058,33171085,33171094,33171099})
                check(IshtarSensors.scopedType(t,"com.android.camera.Camera","com.android.camera")==t);
              check(IshtarSensors.scopedType(65611,"com.oplus.systemui.sensor.OplusCommonSensorExImpl","com.android.systemui")==22);
              check(IshtarSensors.scopedType(65611,"other.Client","other")==65611);
              check(IshtarSensors.scopedType(33171034,"com.oplus.sceneservice.health.provider.HealthDataProvider","other")==-2);
              check(IshtarSensors.scopedType(33171037,"com.oplus.scene.SceneService","system")==-2);
              check(IshtarSensors.scopedType(33171038,"com.oplus.fold.FoldStateTracker$FoldAngelEventListener","system")==-2);
              check(IshtarSensors.scopedType(33171056,"com.oplus.gesture.util.GestureUtil","com.oplus.gesture")==-2);
              check(IshtarSensors.scopedType(33171058,"u9.a","com.oplus.exsystemservice:remote")==-2);
              check(IshtarSensors.scopedType(33171058,"u9.a","com.android.camera")==33171058);
              check(IshtarSensors.scopedType(33171094,"com.android.server.lights.controlsignal.BackSideDownMonitor","system")==-2);
              SensorManager m=new SensorManager();Sensor front=add(m,5,"android.sensor.light",false,1),rear=add(m,33171055,"xiaomi.sensor.back_lux",false,1);
              Sensor frontW=add(m,5,"android.sensor.light",true,1),rearW=add(m,33171055,"xiaomi.sensor.back_lux",true,1);
              Sensor cct=add(m,33171088,"xiaomi.sensor.front_cct",false,1),backCct=add(m,33171058,"xiaomi.sensor.back_cct",false,1);
              Sensor still=add(m,29,"android.sensor.stationary_detect",true,2),moving=add(m,30,"android.sensor.motion_detect",true,2);
              Sensor collision=add(m,33171032,"xiaomi.sensor.3d_signature",false,3);
              check(m.getDefaultSensor(33171032)==collision && OplusAODLightController.select(m)==frontW);
              Target light=new Target();check(IshtarSensors.registerLux(m,light,front,3,null));check(IshtarSensors.registerLux(m,light,front,3,null));check(m.active.size()==1);
              m.emit(rear,40,1);m.emit(front,8,2);check(light.value()==40);m.emit(rear,0,3);check(light.value()==8);m.emit(front,0,4);check(light.value()==0);
              int count=light.events.size();m.emit(front,Float.NaN,5);m.emit(front,90,3);check(light.events.size()==count);IshtarSensors.remove(light);check(m.active.isEmpty());
              OplusAODLightController.aodLuxSensorEventListener$1 aod=new OplusAODLightController.aodLuxSensorEventListener$1();check(IshtarSensors.register(m,aod,frontW,2));m.emit(frontW,0,10);check(aod.value==0);m.emit(frontW,25,11);check(aod.value==1);count=aod.count;m.emit(frontW,15,12);check(aod.count==count);m.emit(frontW,10,13);check(aod.value==0);IshtarSensors.remove(aod);check(m.active.isEmpty());
              Target motion=new Target();check(IshtarSensors.registerStationary(m,motion));check(m.triggers.containsKey(still));m.fire(still,20);check(motion.events.get(0).values[3]==3 && m.triggers.containsKey(moving));m.fire(moving,21);check(motion.events.get(1).values[3]==0 && m.triggers.containsKey(still));IshtarSensors.remove(motion);check(m.triggers.isEmpty());
              check(IshtarSensors.registerStationary(m,motion));m.failTrigger=true;m.fire(still,22);check(motion.events.get(2).values[3]==0);m.failTrigger=false;IshtarSensors.remove(motion);check(m.triggers.isEmpty());
              Target color=new Target();check(IshtarSensors.registerColor(m,color,33171001,3));m.emit(front,8,30);m.emit(cct,6500,31);check(color.value()==6500);m.emit(rear,40,32);m.emit(backCct,4000,33);check(color.value()==4000);SensorEvent e=color.events.get(color.events.size()-1);check(e.values.length==11 && e.values[9]==40 && e.values[10]==-1 && e.sensor==cct);IshtarSensors.remove(color);check(m.active.isEmpty());
              System.out.println("PASS scoped requests, light fusion, AOD states, trigger rearming, failure handling, CCT translation and cleanup");
            }}'''
        }
        with TemporaryDirectory() as td:
            root=Path(td);files=[]
            for name,text in sources.items():
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);files.append(str(p))
            subprocess.run(['javac','--release','8','-d',str(root),str(source_path('IshtarSensors.java', root)),*files],check=True,capture_output=True)
            result=subprocess.run(['java','-cp',str(root),'android.hardware.HostSensorsCheck'],text=True,capture_output=True,check=True)
            self.assertIn('PASS scoped requests',result.stdout)
