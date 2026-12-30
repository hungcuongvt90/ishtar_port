import java.lang.reflect.InvocationTargetException;
import java.util.Arrays;

/** Keep disposable VM failures in the build log instead of only in logcat. */
public final class ProbeMain {
    public static void main(String[] args) {
        try {
            Class.forName(args[0]).getMethod("main",String[].class)
                .invoke(null,(Object)Arrays.copyOfRange(args,1,args.length));
        } catch (Throwable failure) {
            if (failure instanceof InvocationTargetException)
                failure=((InvocationTargetException)failure).getCause();
            failure.printStackTrace(System.err);
            System.exit(1);
        }
    }
}
