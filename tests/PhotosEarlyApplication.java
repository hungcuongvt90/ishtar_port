package android.app;

public final class PhotosEarlyApplication extends Application {
    public static final String initializedModel=android.os.Build.MODEL;
    public static final String initializedFingerprint=android.os.Build.FINGERPRINT;
    public final String constructedDevice;
    public PhotosEarlyApplication(){constructedDevice=android.os.Build.DEVICE;}
}
