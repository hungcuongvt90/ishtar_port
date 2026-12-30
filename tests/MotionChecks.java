package android.hardware;

public final class MotionChecks {
    static void require(boolean ok) { if (!ok) throw new AssertionError(); }
    static boolean sample(IshtarMotion detector, long ms, float a) {
        return detector.sample(ms*1000000L,new float[]{a,0f,0f});
    }
    public static void main(String[] args) {
        IshtarMotion motion = new IshtarMotion();
        require(!motion.sample(0,null) && !motion.sample(1,new float[]{1,2}));
        require(!sample(motion,10,Float.NaN) && !sample(motion,20,Float.POSITIVE_INFINITY));
        for(int i=0;i<150;i++) require(!sample(motion,100+i*20,i%2==0?10:-10));
        require(!sample(motion,4000,19) && !sample(motion,4040,-18) && !sample(motion,4080,20));
        require(!sample(motion,4200,-17) && sample(motion,4350,16));
        for(int i=1;i<16;i++) require(!sample(motion,4350+i*100,i%2==0?17:-17));
        require(!sample(motion,5950,20) && !sample(motion,6050,-17) && sample(motion,6150,21));
        for(int i=0;i<50;i++) require(!sample(motion,9000+i*100,-20));
        require(!sample(motion,15000,16) && !sample(motion,15400,-17) && !sample(motion,15800,19));
        require(!motion.sample(16000000000L,new float[]{0,18,0}));
        require(!motion.sample(17000000000L,new float[]{9,9,9}));
        require(!motion.sample(17100000000L,new float[]{-9,-9,-9}));
        require(motion.sample(17200000000L,new float[]{9,9,9}));
        System.out.println("Shake timing, cooldown, direction, noise and invalid samples passed");
    }
}
