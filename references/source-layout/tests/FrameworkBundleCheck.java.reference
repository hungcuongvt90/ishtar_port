import android.content.pm.ApplicationInfo;
import java.lang.reflect.Method;

/** Verify the disposable VM actually uses the newly built framework JAR. */
public final class FrameworkBundleCheck {
    public static void main(String[] args) throws Exception {
        String boot=System.getProperty("java.boot.class.path");
        if (!boot.contains(args[0]+"/framework.jar")) throw new AssertionError("Using installed framework");
        Class<?> helper=Class.forName("android.app.IshtarAutoUnlock",false,null);
        if (helper.getClassLoader()!=String.class.getClassLoader())
            throw new AssertionError("Helper is not on boot class path");
        Method category=helper.getMethod("downgradeCategory",ApplicationInfo.class);
        ApplicationInfo info=new ApplicationInfo();info.category=ApplicationInfo.CATEGORY_PRODUCTIVITY;
        if (category.invoke(null,info)!=info || info.category!=ApplicationInfo.CATEGORY_PRODUCTIVITY)
            throw new AssertionError("Category hook altered a non-host caller");
        for (String name:new String[]{"android.app.IshtarPhoneApps","android.app.IshtarParkedApps",
                "android.app.IshtarAppFixes","android.hardware.IshtarSensors","android.hardware.IshtarShake",
                "android.hardware.IshtarMotion","com.android.server.IshtarCharge",
                "com.android.server.IshtarFodEngine","com.android.server.IshtarScreen",
                "com.android.server.display.color.IshtarPanel"}) {
            Class<?> type=Class.forName(name,false,FrameworkBundleCheck.class.getClassLoader());
            System.out.println("Bundle resolved "+name+" methods="+type.getDeclaredMethods().length);
        }
        System.out.println("PASS rebuilt framework boot path, complete helper surface and category isolation");
    }
}
