package com.android.server;

import java.lang.reflect.*;
import java.util.*;

/** Exercises native adapters without sending a hardware write. */
public final class NativeHardwareCheck {
    static void check(boolean value,String message){if(!value)throw new AssertionError(message);}
    static IshtarTouch.Guard guard(final boolean blockEnable){
        return new IshtarTouch.Guard(){public boolean blocked(int node,String value){return blockEnable&&"1".equals(value);}};
    }
    static final class Touch implements IshtarTouch.Backend {
        boolean available=true,fail,failActive;int writes,code,state,response,game,active,maximum=1;int[] values;
        public boolean available(int node){return available;}
        public int transact(int code,int... values)throws Exception{
            if(fail)throw new Exception("expected");this.code=code;this.values=values;
            if(code==4)return 0;if(code==3)return maximum;
            if(code==6){writes++;game=active=0;return 0;}
            if(code==2)return state;writes++;
            if(values[1]==1&&failActive)return -1;
            if(response==0){if(values[1]==0)game=values[2];else if(values[1]==1)active=values[2];else state=values[2];}
            return response;
        }
    }
    static final class Reverse implements IshtarReverse.Backend {
        int support=1,writes,response;String state="0";boolean last,fail;
        public int supported(){return support;}
        public String state(){return state;}
        public int set(boolean enabled)throws Exception{
            writes++;last=enabled;if(fail)throw new Exception("expected");
            if(response==0)state=enabled?"1":"0";return response;
        }
    }
    static final class Limit implements IshtarReverse.LimitBackend {
        String state="0";int writes,response;boolean fail;
        public String state(){return state;}
        public int set(String value)throws Exception {
            writes++;if(fail)throw new Exception("expected");
            if(response==0)state=value;return response;
        }
    }
    static void faceHints()throws Exception {
        Class<?> handler=Class.forName("com.android.server.biometrics.sensors.face.aidl.AidlResponseHandler");
        Class<?> frame=Class.forName("android.hardware.biometrics.face.EnrollmentFrame");
        Class<?> data=Class.forName("android.hardware.biometrics.face.BaseFrame");
        Object target=handler.getConstructors()[0].newInstance(null,null,0,0,null,null,null,null,null);
        Method convert=handler.getDeclaredMethod("handleIshtarEnrollFrame",frame);convert.setAccessible(true);
        Object input=frame.getConstructor().newInstance(),base=data.getConstructor().newInstance();
        frame.getField("data").set(input,base);
        Field acquired=data.getField("acquiredInfo"),vendor=data.getField("vendorCode");
        int[][] hints={{9,6},{11,7},{8,9},{10,8},{6,5},{7,4},{30,3},{31,2},{4,1},{5,11}};
        for(int[] pair:hints) {
            acquired.setByte(base,(byte)23);vendor.setInt(base,1001);
            check(Boolean.TRUE.equals(convert.invoke(target,input)),"camera opened");
            vendor.setInt(base,pair[0]);check(Boolean.FALSE.equals(convert.invoke(target,input)),"deliver hint");
            check(acquired.getByte(base)==pair[1]+1 && vendor.getInt(base)==0,"translated acquisition "+pair[0]);
            acquired.setByte(base,(byte)23);vendor.setInt(base,pair[0]);
            check(Boolean.TRUE.equals(convert.invoke(target,input)),"debounce repeated frame");
        }
        acquired.setByte(base,(byte)6);vendor.setInt(base,9);
        check(Boolean.FALSE.equals(convert.invoke(target,input)) && acquired.getByte(base)==6 && vendor.getInt(base)==9,
              "retain non-vendor frame");
        System.out.println("PASS Xiaomi enrollment directions, distance, light, debounce and non-vendor frames");
    }
    public static void main(String[] args)throws Exception{
        // probe.sh supplies the framework directory; host-only mocks have no services.jar.
        if (args.length>0) faceHints();
        IshtarTouch.Backend oldTouch=IshtarTouch.backend;IshtarTouch.Guard oldGuard=IshtarTouch.guard;
        IshtarReverse.Backend oldReverse=IshtarReverse.backend;
        IshtarReverse.LimitBackend oldLimit=IshtarReverse.limitBackend;int oldVotes=IshtarReverse.pauseVotes;
        Touch touch=new Touch();Reverse reverse=new Reverse();Limit limit=new Limit();
        try{
            IshtarTouch.backend=touch;IshtarTouch.guard=guard(false);IshtarReverse.backend=reverse;
            check(IshtarTouch.support(0,1)==1&&IshtarTouch.support(1,1)==0,"single panel support");
            for(int node:new int[]{-1,0,2,14,100}){
                check(IshtarTouch.support(0,node)==-1&&IshtarTouch.write(0,node,"1")==-1&&IshtarTouch.read(0,node)==null,"unknown node deferred");
            }
            for(String value:new String[]{null,"","2","-1","1\n","01"})check(IshtarTouch.write(0,1,value)==0,"invalid double-tap value");
            check(touch.writes==0,"invalid controls never reach hardware");
            check(IshtarTouch.write(0,1,"1")==1&&touch.code==1&&Arrays.equals(touch.values,new int[]{0,14,1}),"stock enable protocol");
            check("1".equals(IshtarTouch.read(0,1))&&touch.code==2&&Arrays.equals(touch.values,new int[]{0,14}),"stock read protocol");
            check(IshtarTouch.write(0,1,"0")==1&&Arrays.equals(touch.values,new int[]{0,14,0}),"stock disable protocol");
            check(IshtarTouch.support(0,5)==1&&IshtarTouch.support(1,5)==0,"single-panel orientation supported");
            for(String value:new String[]{null,"","3","-1","1\n","01"})check(IshtarTouch.write(0,5,value)==0,"invalid direction value");
            for(int rotation=0;rotation<3;rotation++){
                int nativeRotation=rotation==2?3:rotation;
                check(IshtarTouch.write(0,5,Integer.toString(rotation))==1
                    &&Arrays.equals(touch.values,new int[]{0,8,nativeRotation}),"native orientation mapping");
                check(Integer.toString(rotation).equals(IshtarTouch.read(0,5)),"orientation readback mapping");
            }
            touch.state=2;check("0".equals(IshtarTouch.read(0,5)),"upside-down portrait remains portrait in OPPO's protocol");
            touch.state=4;check(IshtarTouch.read(0,5)==null,"unknown native direction is unavailable");
            int gameWrites=touch.writes;touch.maximum=2;IshtarTouch.game(true);
            check(touch.writes==gameWrites,"unverified game range never written");
            touch.maximum=1;IshtarTouch.game(true);
            check(touch.writes==gameWrites+2&&touch.game==1&&touch.active==1&&Arrays.equals(touch.values,new int[]{0,1,1}),"stock game entry sets game and active modes");
            IshtarTouch.game(false);
            check(touch.writes==gameWrites+3&&touch.code==6&&Arrays.equals(touch.values,new int[]{0,0}),"stock game exit resets mode zero");
            touch.response=-1;IshtarTouch.game(true);
            check(touch.code==6,"rejected game entry requests stock reset");touch.response=0;
            touch.failActive=true;IshtarTouch.game(true);
            check(touch.code==6&&touch.game==0&&touch.active==0,"partial game entry resets both modes");touch.failActive=false;
            int writes=touch.writes;IshtarTouch.guard=guard(true);
            check(IshtarTouch.write(0,1,"1")==0&&touch.writes==writes,"proximity lock blocks queued enable");
            check(IshtarTouch.write(0,1,"0")==1,"proximity permits disable");
            IshtarTouch.guard=oldGuard;
            try{
                Class<?> type=Class.forName("com.android.server.input.ColorTouchNodeController");
                Object controller=type.getMethod("getInstance").invoke(null);
                Method request=type.getDeclaredMethod("handleRequestType",int.class,boolean.class);request.setAccessible(true);
                request.invoke(controller,1,false);writes=touch.writes;
                check(IshtarTouch.write(0,1,"1")==0&&touch.writes==writes,"actual ColorOS proximity guard retained");
                request.invoke(controller,2,true);check(IshtarTouch.write(0,1,"1")==1,"actual ColorOS screen transition unlocks native request");
                System.out.println("PASS real ColorOS proximity and screen-state controller against the native touch adapter");
            }catch(ClassNotFoundException host){IshtarTouch.guard=guard(false);}
            touch.available=false;writes=touch.writes;
            check(IshtarTouch.support(0,1)==0&&IshtarTouch.write(0,1,"1")==0&&touch.writes==writes,"absent HAL is not success");
            IshtarTouch.game(true);check(touch.writes==writes,"absent game HAL never written");
            touch.available=true;touch.fail=true;check(IshtarTouch.read(0,1)==null&&IshtarTouch.write(0,1,"1")==0,"HAL failures contained");
            check("disable".equals(IshtarReverse.get()),"hardware disabled state");
            check(IshtarReverse.set("1")&&reverse.last&&"enable".equals(IshtarReverse.get()),"native reverse enable and readback");
            check(IshtarReverse.set("0")&&!reverse.last&&"disable".equals(IshtarReverse.get()),"native reverse disable and readback");
            writes=reverse.writes;
            for(String value:new String[]{null,"enable","2","1\n"})check(!IshtarReverse.set(value),"invalid charge request deferred");
            check(reverse.writes==writes,"invalid charge commands never sent");
            reverse.response=-1;check(IshtarReverse.set("1")&&"disable".equals(IshtarReverse.get()),"failed write does not fabricate enabled state");
            reverse.support=0;check(IshtarReverse.get()==null&&!IshtarReverse.set("1"),"unsupported charging falls back");
            IshtarReverse.limitBackend=limit;IshtarReverse.pauseVotes=0;
            for(String value:new String[]{null,"","4++2+80+1+80","4++1+79+1+79","4++1+101+1+101",
                    "4++1+80+2+80","4++1+80+1+90","4++1+080+1+080","4++1+80+1+80+","2++1+80"})
                check(IshtarReverse.setConfig(5,value,2)==IshtarReverse.UNHANDLED,"unmapped charging control deferred");
            check(IshtarReverse.setConfig(14,"4++1+80+1+80",2)==IshtarReverse.UNHANDLED
                &&IshtarReverse.setConfig(5,"4++1+80+1+80",1)==IshtarReverse.UNHANDLED&&limit.writes==0,"unrelated flags and callers untouched");
            check(IshtarReverse.setConfig(5,"4++1+80+0+80",2)==0&&"1".equals(limit.state),"smart protection pause");
            check(IshtarReverse.setConfig(5,"4++1+80+1+80",2)==0&&"1".equals(limit.state),"regular 80 percent pause");
            check(IshtarReverse.setConfig(5,"4++0+80+0+80",2)==0&&"1".equals(limit.state),"smart resume retains regular protection");
            check(IshtarReverse.setConfig(5,"4++0+80+1+80",2)==0&&"0".equals(limit.state),"all votes released resumes charging");
            limit.response=-1;check(IshtarReverse.setConfig(5,"4++1+80+1+80",2)==-1&&"0".equals(limit.state),"failed pause never reports success");
            limit.response=0;limit.state="error";writes=limit.writes;
            check(IshtarReverse.setConfig(5,"4++1+80+1+80",2)==-1&&limit.writes==writes,"unreadable Xiaomi control is not written");
            limit.state="0";limit.fail=true;check(IshtarReverse.setConfig(5,"4++1+80+1+80",2)==-1,"protection HAL exception contained");
            limit.fail=false;IshtarReverse.pauseVotes=0;reverse.support=1;reverse.response=0;
            try{
                Class<?> type=Class.forName("com.android.server.OplusBatteryServiceFeature",true,ClassLoader.getSystemClassLoader());
                Object feature=type.getConstructor().newInstance();
                Method config=type.getMethod("setChgConfig",int.class,String.class,int.class);
                check(Integer.valueOf(0).equals(config.invoke(feature,5,"4++1+80+1+80",2))&&"1".equals(limit.state),"actual ColorOS protection write entry reaches Xiaomi bridge");
                check(Integer.valueOf(0).equals(config.invoke(feature,5,"4++0+80+1+80",2))&&"0".equals(limit.state),"actual ColorOS protection resume entry");
                type.getMethod("setWirelessTXEnable",String.class).invoke(feature,"1");
                check("enable".equals(type.getMethod("getWirelessTXEnable").invoke(feature)),"actual reverse-charge feature entry and readback");
                type.getMethod("setWirelessTXEnable",String.class).invoke(feature,"0");
                check("disable".equals(type.getMethod("getWirelessTXEnable").invoke(feature)),"actual reverse-charge feature disable");
                System.out.println("PASS actual ColorOS reverse-charge and charge-limit pause/resume service entry points with fake HAL backends");
            }catch(ClassNotFoundException host){}
            System.out.println("PASS protection pause/resume, independent smart/regular votes, exact caller protocol, rejected commands, failed writes and unavailable hardware");
            System.out.println("PASS native double-tap, portrait/landscape direction, stock game start/reset, invalid devices and values, proximity, HAL errors, and reverse-charge enable/disable/readback without hardware writes");
        }finally{IshtarTouch.backend=oldTouch;IshtarTouch.guard=oldGuard;IshtarReverse.backend=oldReverse;IshtarReverse.limitBackend=oldLimit;IshtarReverse.pauseVotes=oldVotes;}
    }
}
