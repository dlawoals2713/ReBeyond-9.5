# Keep ReBeyond Settings activities & fragments
-keep public class com.beyondx.romsettings.** { *; }

# Keep XML-inflated One UI / SESL9 views & preferences
-keep public class dev.oneuiproject.oneui.layout.ToolbarLayout { public <init>(...); }
-keep public class dev.oneuiproject.oneui.widget.RoundedFrameLayout { public <init>(...); }
-keep public class dev.oneuiproject.oneui.widget.RoundedLinearLayout { public <init>(...); }
-keep public class dev.oneuiproject.oneui.widget.Separator { public <init>(...); }
-keep public class dev.oneuiproject.oneui.widget.CardItemView { public <init>(...); }
-keep public class dev.oneuiproject.oneui.preference.InsetPreferenceCategory { public <init>(...); }
-keep public class * extends androidx.preference.Preference { public <init>(...); }
-keep public class * extends androidx.preference.PreferenceGroup { public <init>(...); }
-keep public class * extends androidx.fragment.app.Fragment { public <init>(); }

# Suppress optional reflection / zxing / QR / Samsung hidden API warnings
-dontwarn com.google.zxing.**
-dontwarn dev.oneuiproject.oneui.qr.**
-dontwarn android.os.SystemProperties
-dontwarn android.app.ActivityManager
-dontwarn androidx.reflect.**
-dontwarn com.samsung.**
-dontwarn com.google.android.material.appbar.SeslImmersiveScrollBehavior
