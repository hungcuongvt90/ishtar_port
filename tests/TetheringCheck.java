package android.app;

import java.util.Arrays;
import java.util.HashSet;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;

public final class TetheringCheck {
    static Set<Integer> set(Integer... values) { return new HashSet<>(Arrays.asList(values)); }
    static void check(boolean value) { if (!value) throw new AssertionError(); }

    // Only in the isolated API 37 emulator, with no kernel policy writes.
    private static void startup() throws Exception {
        Looper.prepareMainLooper();
        Class<?> thread=Class.forName("android.app.ActivityThread");
        Context context=(Context)thread.getMethod("getSystemContext").invoke(thread.getMethod("systemMain").invoke(null));
        // Use the shell's own package. The system network listener needs the
        // real system_server UID, so only register the tether event callback.
        context=context.createPackageContext("com.android.shell",0);
        check(context.getApplicationInfo().uid==android.os.Process.myUid());
        Runnable task=IshtarTethering.bootTask(context);
        Class<?> type=IshtarTethering.class;
        java.lang.reflect.Field worker=type.getDeclaredField("worker");
        worker.setAccessible(true);
        java.lang.reflect.Field instance=type.getDeclaredField("instance");
        instance.setAccessible(true);
        check(worker.get(null)==null && instance.get(null)==null);
        // A denied netd read must not publish a working instance or leave a
        // second observer when both boot signals arrive together.
        Handler pending;
        synchronized (type) {
            task.run();
            pending=(Handler)worker.get(null);
            task.run();
            check(pending!=null && pending==worker.get(null));
        }
        java.util.concurrent.CountDownLatch first=new java.util.concurrent.CountDownLatch(1);
        pending.post(new Runnable() { public void run() { first.countDown(); } });
        check(first.await(5,java.util.concurrent.TimeUnit.SECONDS) || !pending.getLooper().getThread().isAlive());
        check(instance.get(null)==null);
        pending.getLooper().quit();
        java.lang.reflect.Constructor<?> ctor=type.getDeclaredConstructor(Context.class,Handler.class,IshtarTethering.Kernel.class);
        ctor.setAccessible(true);
        Recording mock=new Recording();
        Handler main=new Handler(Looper.getMainLooper());
        IshtarTethering target=(IshtarTethering)ctor.newInstance(context,main,mock);
        target.registerTethering();
        java.lang.reflect.Field callback=type.getDeclaredField("callback");
        callback.setAccessible(true);
        check("IshtarTethering".equals(String.valueOf(callback.get(target))));
        Class<?> api=Class.forName("android.net.TetheringManager$TetheringEventCallback");
        java.lang.reflect.Method changed=api.getMethod("onTetheredInterfacesChanged",Set.class);
        // Exercise the actual proxy and the emulator's active network. lo is a
        // stand-in for an already up interface; no real policy is ever written.
        android.net.ConnectivityManager cm=context.getSystemService(android.net.ConnectivityManager.class);
        android.net.Network active=cm.getActiveNetwork();
        check(active!=null);
        api.getMethod("onUpstreamChanged",android.net.Network.class).invoke(callback.get(target),active);
        changed.invoke(callback.get(target),new HashSet<>(Arrays.asList(new NativeLink(0,"lo"),new NativeLink(1,"rndis_missing"))));
        check(mock.value.startsWith(java.net.NetworkInterface.getByName("lo").getIndex()+";") && !mock.value.endsWith(";"));
        java.lang.reflect.Field retry=type.getDeclaredField("refresh");retry.setAccessible(true);
        Runnable retryTask=(Runnable)retry.get(target);
        check(main.hasCallbacks(retryTask));
        changed.invoke(callback.get(target),java.util.Collections.emptySet());
        check(mock.value.equals(";") && !main.hasCallbacks(retryTask));
        retryTask.run();check(mock.value.equals(";"));
        System.out.println("PASS partial USB readiness, active peer, stop and stale retry");
        System.out.println("PASS Android boot task and tether callback registration");
    }
    public static final class NativeRegexApi {
        public String[] getTetherableWifiRegexs() { return new String[]{"wlan[0-9]+"}; }
        public String[] getTetherableUsbRegexs() { return new String[]{"rndis[0-9]+"}; }
    }
    public static final class NativeLink {
        final int type;final String name;
        NativeLink(int type,String name) { this.type=type;this.name=name; }
        public int getType() { return type; }
        public String getInterface() { return name; }
    }
    static final class Recording implements IshtarTethering.Kernel {
        final List<String> writes=new ArrayList<>();
        String value=";";
        boolean refuseReadback,failWrite;
        public void write(String next) throws Exception {
            writes.add(next);
            if (failWrite && !next.equals(";")) throw new java.io.IOException("write failed");
            value=next;
        }
        public String read() { return refuseReadback ? "different" : value; }
    }
    static final class NetdRecording extends android.os.Binder {
        String value=";";
        int writes,reads;
        NetdRecording() { attachInterface(null,IshtarTethering.Netd.DESCRIPTOR); }
        protected boolean onTransact(int code,android.os.Parcel data,android.os.Parcel reply,int flags) {
            check(flags==0);data.enforceInterface(IshtarTethering.Netd.DESCRIPTOR);
            check(data.readInt()==4&&data.readInt()==1);
            String iface=data.readString();
            if ("all".equals(iface) || "default".equals(iface)) {
                reply.writeException(new IllegalArgumentException("netd: reserved interface"));
                return true;
            }
            check("lo".equals(iface));
            check(data.readString().equals(IshtarTethering.PARAMETER));
            if(code==IshtarTethering.Netd.SET) { value=data.readString();writes++; }
            else { check(code==IshtarTethering.Netd.GET);reads++; }
            check(data.dataAvail()==0);reply.writeNoException();
            if(code==IshtarTethering.Netd.GET)reply.writeString(value+"\n");
            return true;
        }
    }
    public static void main(String[] args) throws Exception {
        check(IshtarTethering.policy(set(12,7),set(25,24)).equals("7,12;24,25"));
        check(IshtarTethering.policy(set(),set(24)).equals(";"));
        check(IshtarTethering.policy(set(7),set()).equals(";"));
        for (Set<Integer> bad:Arrays.asList(set(0),set(-1),set(24))) {
            try { IshtarTethering.policy(bad,set(24));throw new AssertionError("invalid link accepted"); }
            catch (IllegalArgumentException expected) {}
        }
        Set<Integer> tooMany=new HashSet<>();for(int i=1;i<=17;i++)tooMany.add(i);
        try { IshtarTethering.policy(tooMany,set(100));throw new AssertionError("too many links"); }
        catch (IllegalArgumentException expected) {}
        for(int i=0;i<20;i++)check(IshtarTethering.tetherType(i)==(i==0||i==1||i==4));
        NativeRegexApi regexApi=new NativeRegexApi();
        check(IshtarTethering.downstreamNames(regexApi,Arrays.asList("wlan1","rndis0","eth0"))
            .equals(new HashSet<>(Arrays.asList("wlan1","rndis0"))));
        check(IshtarTethering.downstreamNames(regexApi,Arrays.asList(new NativeLink(0,"wlan1"),
            new NativeLink(1,"rndis0"),new NativeLink(4,"ncm0"),new NativeLink(2,"bt-pan")))
            .equals(new HashSet<>(Arrays.asList("wlan1","rndis0","ncm0"))));
        Recording kernel=new Recording();
        IshtarTethering.apply(kernel,"7;24");
        IshtarTethering.apply(kernel,"12;25");
        IshtarTethering.apply(kernel,";");
        check(kernel.writes.equals(Arrays.asList("7;24","12;25",";")));
        for(boolean refused:new boolean[]{false,true}) {
            kernel=new Recording();kernel.refuseReadback=refused;kernel.failWrite=!refused;
            try { IshtarTethering.apply(kernel,"7;24");throw new AssertionError("failure ignored"); }
            catch (Exception expected) {}
            check(kernel.writes.equals(Arrays.asList("7;24",";")));
        }
        check(IshtarTethering.bootTask(null)!=null);
        if(args.length==0 || !"host".equals(args[0])) {
            NetdRecording binder=new NetdRecording();
            IshtarTethering.Netd client=new IshtarTethering.Netd(binder);
            check(client.read().equals(";"));client.write("7;24");check(client.read().equals("7;24"));
            client.write(";");check(binder.writes==2&&binder.reads==2);
            ClassLoader loader=ClassLoader.getSystemClassLoader();
            Class<?> api=Class.forName("android.net.INetd",false,loader);
            api.getMethod("setProcSysNet",int.class,int.class,String.class,String.class,String.class);
            api.getMethod("getProcSysNet",int.class,int.class,String.class,String.class);
            check(api.getField("IPV4").getInt(null)==4&&api.getField("CONF").getInt(null)==1);
            Class<?> stub=Class.forName("android.net.INetd$Stub",false,loader);
            for(String name:new String[]{"getProcSysNet","setProcSysNet"}) {
                java.lang.reflect.Field field=stub.getDeclaredField("TRANSACTION_"+name);field.setAccessible(true);
                check(field.getInt(null)==(name.startsWith("get")?IshtarTethering.Netd.GET:IshtarTethering.Netd.SET));
            }
            Class<?> manager=Class.forName("android.net.TetheringManager");
            manager.getMethod("getTetherableWifiRegexs");manager.getMethod("getTetherableUsbRegexs");
            int ncm=manager.getField("TETHERING_NCM").getInt(null);
            System.out.println("Native tether kinds: NCM="+ncm);check(ncm==4);
            Class<?> callback=Class.forName("android.net.TetheringManager$TetheringEventCallback");
            check(callback.isInterface());
            callback.getMethod("onUpstreamChanged",Class.forName("android.net.Network"));
            callback.getMethod("onTetheredInterfacesChanged",Set.class);
            Class<?> link=Class.forName("android.net.TetheringInterface");
            link.getMethod("getType");link.getMethod("getInterface");
            Class.forName("android.net.LinkProperties").getMethod("getAllInterfaceNames");
            IshtarTethering.attach(null);
            if(args.length==1 && "emulator".equals(args[0])) startup();
        }
        System.out.println("PASS tether link transitions, Wi-Fi/USB/NCM scope, upstream changes, stop, bounds and kernel readback failure cleanup; no live writes");
    }
}
