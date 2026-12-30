package com.android.server;

/** Host-only tests. Any accidental call into an Android native method fails this test. */
final class ChargeChecks {
    private static void equal(int a, int b) {
        if (a != b) throw new AssertionError(a + " != " + b);
    }
    private static void checkNotifyFlags() throws ReflectiveOperationException {
        // Supply the two cached VINTF outcomes in a host JVM. The native
        // method stubs are intentionally not callable here.
        java.lang.reflect.Field state = IshtarCharge.class.getDeclaredField("oplusDeclared");
        state.setAccessible(true);
        equal(state.getInt(null),0);
        int recommend = 1 << 28;
        int forceLimit = 1 << 29;
        for (int bit=0; bit<32; bit++) {
            equal(IshtarCharge.additionalNotifyFlags(1 << bit), 1 << bit);
        }
        equal(state.getInt(null),0);
        try {
            for (int declared : new int[]{-1,1}) {
                state.setInt(null, declared);
                for (int code : new int[]{0, 1, recommend, forceLimit, recommend | forceLimit,
                        forceLimit | 7, Integer.MAX_VALUE, Integer.MIN_VALUE, -2}) {
                    equal(IshtarCharge.additionalNotifyFlags(code),code);
                }
                int flags = IshtarCharge.additionalNotifyFlags(-1);
                equal(flags,declared == -1 ? 0 : -1);
                if (declared == -1) equal(flags & (recommend | forceLimit),0);
            }
        } finally {
            state.setInt(null,0);
        }
    }

    public static void main(String[] args) throws ReflectiveOperationException {
        checkNotifyFlags();
        for (String bad : new String[]{null, "", " ", "1 0", "-1", "+50", "100%", "0x10", "12.5",
                "101", "500000000000", "error", "０", "1\u0000", "1\n2"}) {
            equal(IshtarCharge.number(bad, 100), -1);
        }
        for (int value=0; value<=100; value++) {
            equal(IshtarCharge.number(" \t"+value+"\r\n", 100), value);
        }
        equal(IshtarCharge.number("5",4),-1);
        equal(IshtarCharge.number("4",4),4);
        for (int[] event:new int[][]{{0,2},{0,3},{4,2},{8,2},{1,4},{2,5},{1,1}}) {
            IshtarCharge.onHealth(event[0],event[1]);
            equal(IshtarCharge.fastCharge(),0);
        }
    }
}
