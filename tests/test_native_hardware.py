"""Exercise adapter decisions and serialized native HIDL request types."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import subprocess
from java_sources import source_path


class NativeHardwareTests(TestCase):
    def test_protocol_and_guardrails(self):
        files = {
            'android/util/Log.java': 'package android.util; public final class Log {public static int w(String t,String m){return 0;}}',
            'android/os/SystemProperties.java': 'package android.os; public final class SystemProperties {public static int getInt(String k,int d){return 183;}}',
            'android/os/IHwBinder.java': 'package android.os; public interface IHwBinder {void transact(int code,HwParcel request,HwParcel reply,int flags);}',
            'android/os/HwParcel.java': '''package android.os; import java.util.*;public class HwParcel {
public String token; public ArrayList<Object> values=new ArrayList<>();public Object result;public boolean freed;
public void writeInterfaceToken(String value){token=value;} public void writeInt32(int value){values.add(value);}
public void writeString(String value){values.add(value);}
public void writeBool(boolean value){values.add(value);}public void verifySuccess(){}public void releaseTemporaryStorage(){}
public int readInt32(){return (Integer)result;}public String readString(){return (String)result;}public void release(){freed=true;} }''',
            'android/os/HwBinder.java': '''package android.os; import java.util.*;public class HwBinder {
public static int touch,direction,game,active;public static boolean reverse;public static String pause="0";public static int writes;
public static IHwBinder getService(String iface,String instance,boolean retry) {
 if(!instance.equals("default")||retry)throw new AssertionError("Blocking/unknown service lookup");
 return new IHwBinder(){public void transact(int code,HwParcel q,HwParcel r,int flags){
  if(flags!=0||!iface.equals(q.token))throw new AssertionError("HIDL header");
  if(iface.equals("vendor.xiaomi.hw.touchfeature@1.0::ITouchFeature")){
   if(q.values.size()<2||!q.values.get(0).equals(0))throw new AssertionError(q.values);
   int mode=(Integer)q.values.get(1);if(mode!=14&&mode!=8&&mode!=0&&mode!=1)throw new AssertionError(q.values);
   if(code==1){if(q.values.size()!=3)throw new AssertionError(q.values);int value=(Integer)q.values.get(2);
    if(mode==14){if(value<0||value>1)throw new AssertionError(q.values);touch=value;}
    else if(mode==8){if(value<0||value>3)throw new AssertionError(q.values);direction=value;}
    else{if(value!=0&&value!=1)throw new AssertionError(q.values);if(mode==0)game=value;else active=value;}writes++;r.result=0;}
   else if(code==2){if(q.values.size()!=2)throw new AssertionError(q.values);r.result=mode==14?touch:mode==8?direction:mode==0?game:active;}
   else if(code==3||code==4){if(mode>1||q.values.size()!=2)throw new AssertionError(q.values);r.result=code==3?1:0;}
   else if(code==6){if(mode!=0||q.values.size()!=2)throw new AssertionError(q.values);game=active=0;writes++;r.result=0;}
   else throw new AssertionError("Unknown touch opcode");
  }else if(iface.equals("vendor.xiaomi.hardware.micharge@1.0::IMiCharge")){
   if(code==21){if(!q.values.isEmpty())throw new AssertionError();r.result=1;}
   else if(code==23){if(!q.values.isEmpty())throw new AssertionError();r.result=reverse?"1":"0";}
   else if(code==22){if(q.values.size()!=1||!(q.values.get(0) instanceof Boolean))throw new AssertionError("Expected HIDL bool");reverse=(Boolean)q.values.get(0);writes++;r.result=0;}
   else if(code==32){if(!q.values.isEmpty())throw new AssertionError();r.result=pause;}
   else if(code==33){if(q.values.size()!=1||!(q.values.get(0) instanceof String)||!(q.values.get(0).equals("0")||q.values.get(0).equals("1")))throw new AssertionError("Expected HIDL string pause vote");pause=(String)q.values.get(0);writes++;r.result=0;}
   else throw new AssertionError("Unknown charge opcode");
  }else throw new AssertionError(iface);
 }};
}}''',
            'com/android/server/NativeProtocolCheck.java': '''package com.android.server;
public class NativeProtocolCheck {public static void main(String[] args)throws Exception {
 IshtarTouch.guard=(node,value)->false;
 if(IshtarTouch.support(0,1)!=1||IshtarTouch.write(0,1,"1")!=1||!"1".equals(IshtarTouch.read(0,1))||IshtarTouch.write(0,1,"0")!=1)throw new AssertionError("Touch protocol");
 if(!"disable".equals(IshtarReverse.get())||!IshtarReverse.set("1")||!"enable".equals(IshtarReverse.get())||!IshtarReverse.set("0")||!"disable".equals(IshtarReverse.get()))throw new AssertionError("Charge protocol");
 if(android.os.HwBinder.writes!=4)throw new AssertionError("Unexpected writes");
 for(int rotation=0;rotation<3;rotation++){String value=Integer.toString(rotation);
  if(IshtarTouch.support(0,5)!=1||IshtarTouch.write(0,5,value)!=1||!value.equals(IshtarTouch.read(0,5))
    ||android.os.HwBinder.direction!=(rotation==2?3:rotation))throw new AssertionError("Direction protocol");}
 if(android.os.HwBinder.writes!=7)throw new AssertionError("Unexpected orientation writes");
 if(IshtarReverse.setConfig(5,"4++1+80+1+80",2)!=0||!android.os.HwBinder.pause.equals("1")
    ||IshtarReverse.setConfig(5,"4++0+80+1+80",2)!=0||!android.os.HwBinder.pause.equals("0"))throw new AssertionError("Pause protocol");
 if(android.os.HwBinder.writes!=9)throw new AssertionError("Unexpected pause writes");
 IshtarTouch.game(true);if(android.os.HwBinder.game!=1||android.os.HwBinder.active!=1)throw new AssertionError("Stock game modes");
 IshtarTouch.game(false);if(android.os.HwBinder.game!=0||android.os.HwBinder.active!=0||android.os.HwBinder.writes!=12)throw new AssertionError("Stock exit reset");
 System.out.println("PASS exact HIDL interface tokens, modes, opcodes, integer/bool payloads and readback");
}}''',
        }
        with TemporaryDirectory() as td:
            work = Path(td)
            paths = []
            for name, body in files.items():
                path = work / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(body)
                paths.append(path)
            subprocess.run(['javac', '--release', '8', '-Xlint:-options', '-d', work,
                *paths, source_path('IshtarTouch.java', work), source_path('IshtarReverse.java', work),
                Path(__file__).with_name('NativeHardwareCheck.java')], check=True, capture_output=True)
            for test in ('com.android.server.NativeHardwareCheck', 'com.android.server.NativeProtocolCheck'):
                result = subprocess.check_output(['java', '-cp', td, test], text=True)
                self.assertIn('PASS ', result)
