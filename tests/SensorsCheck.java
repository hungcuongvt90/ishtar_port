package android.hardware;

import android.content.Context;
import android.os.*;
import java.lang.reflect.Field;
import java.util.Map;

/** Disposable shell-process integration test. No settings or calibration writes. */
public final class SensorsCheck {
    private static int lightEvents, colorEvents;
    static void need(boolean value,String message) { if(!value)throw new AssertionError(message); }
    public static void pure() {
        need(IshtarSensors.requestedType(33171032)==33171032,"Unrelated Xiaomi type retained");
        need(!IshtarSensors.requestedWake(33171032,false),"Unrelated wake flag retained");
        need(IshtarSensors.scopedType(33171058,"u9.a","com.oplus.exsystemservice")==-2,"Reject earpiece/CCT collision");
        need(IshtarSensors.scopedType(33171058,"u9.a","com.android.camera")==33171058,"Preserve Xiaomi CCT request");
        need(IshtarSensors.scopedType(33171056,"com.oplus.gesture.util.GestureUtil","com.oplus.gesture")==-2,"Reject tap/flicker collision");
        need(IshtarSensors.scopedType(65611,"com.oplus.systemui.sensor.OplusCommonSensorExImpl","com.android.systemui")==22,"Use Xiaomi's Android tilt detector");
        need(IshtarSensors.combineLux(8,40)==40,"Rear bright-light input");
        need(IshtarSensors.combineLux(8,0)==8,"Covered rear retains front input");
        need(IshtarSensors.combineLux(0,0)==0,"Dark room");
        need(IshtarSensors.combineLux(Float.NaN,9)==9,"Missing front");
        need(IshtarSensors.combineLux(9,Float.POSITIVE_INFINITY)==9,"Invalid rear");
        need(Float.isNaN(IshtarSensors.combineLux(-1,Float.NaN)),"Both inputs invalid");
        need(IshtarSensors.aodState(20,-1)==1 && IshtarSensors.aodState(10,1)==0,"AOD state translation");
        need(IshtarSensors.aodState(15,0)==0 && IshtarSensors.aodState(15,1)==1,"AOD hysteresis");
        need(IshtarSensors.aodState(Float.NaN,1)==1,"Invalid AOD sample");
        need(IshtarSensors.validCct(6500) && !IshtarSensors.validCct(0),"CCT units");
        System.out.println("PASS scalar sensor validation, fallback and AOD translation");
    }
    public static void main(String[] args) {
        try {
            pure();
            Looper.prepareMainLooper();
            Class<?> memory=Class.forName("com.android.internal.os.ApplicationSharedMemory");
            memory.getMethod("setInstance",memory).invoke(null,memory.getMethod("create").invoke(null));
            Class<?> at=Class.forName("android.app.ActivityThread");
            Object thread=at.getMethod("systemMain").invoke(null);
            Context base=(Context)at.getMethod("getSystemContext").invoke(thread);
            Context context=base.createPackageContext("com.android.shell",0);
            final SensorManager manager=(SensorManager)context.getSystemService(Context.SENSOR_SERVICE);
            final int count=manager.getSensorList(Sensor.TYPE_ALL).size();
            Handler handler=new Handler(Looper.getMainLooper());
            final SensorEventListener light=new SensorEventListener() {
                public void onAccuracyChanged(Sensor s,int accuracy) {}
                public void onSensorChanged(SensorEvent e) {
                    need("android.sensor.light".equals(e.sensor.getStringType()),"Light consumer identity");
                    need(e.values.length>0 && IshtarSensors.validLux(e.values[0]),"Valid combined lux");
                    lightEvents++;
                    if(lightEvents<=3)System.out.println("LIGHT "+e.values[0]);
                }
            };
            final SensorEventListener color=new SensorEventListener() {
                public void onAccuracyChanged(Sensor s,int accuracy) {}
                public void onSensorChanged(SensorEvent e) {
                    need(IshtarSensors.colorType(e.sensor)==33171001,"Local CCT dispatch");
                    need(e.values.length==11 && IshtarSensors.validCct(e.values[0]) && IshtarSensors.validLux(e.values[9]) && e.values[10]==-1,"Translated CCT payload");
                    colorEvents++;
                }
            };
            final SensorEventListener stationary=new SensorEventListener() {
                public void onAccuracyChanged(Sensor s,int accuracy) {}
                public void onSensorChanged(SensorEvent e) {
                    need(e.values.length==4 && (e.values[3]==0 || e.values[3]==3),"HANS still/moving payload");
                    System.out.println("MOTION "+e.values[3]);
                }
            };
            need(IshtarSensors.registerLux(manager,light,manager.getDefaultSensor(5),3,handler),"Light registration");
            need(IshtarSensors.registerColor(manager,color,33171001,3),"CCT registration");
            need(IshtarSensors.registerStationary(manager,stationary),"One-shot stationary registration");
            handler.postDelayed(new Runnable() { public void run() {
                try {
                    IshtarSensors.remove(light);IshtarSensors.remove(color);IshtarSensors.remove(stationary);
                    Field field=IshtarSensors.class.getDeclaredField("ACTIVE");field.setAccessible(true);
                    need(((Map<?,?>)field.get(null)).isEmpty(),"No retained listeners");
                    need(manager.getSensorList(Sensor.TYPE_ALL).size()==count,"Hardware inventory unchanged");
                    need(lightEvents>0 && colorEvents>0,"Live light and CCT callbacks");
                    System.out.println("PASS live front/rear subscriptions, CCT payload, stationary API and complete cleanup "+lightEvents+" "+colorEvents);
                    System.exit(0);
                } catch(Throwable error){error.printStackTrace();System.exit(1);}
            }},12000);
            Looper.loop();
        } catch(Throwable error){error.printStackTrace();System.exit(1);}
    }
}
