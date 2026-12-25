package com.beyondx.hooks;

import android.app.ActivityManager;
import android.app.NotificationManager;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.content.ComponentName;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.ContentObserver;
import android.hardware.camera2.CameraManager;
import android.hardware.input.InputManager;
import android.media.AudioManager;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.MediaStore;
import android.provider.Settings;
import android.util.Log;
import android.view.InputEvent;
import android.view.KeyEvent;
import java.lang.reflect.Method;
import java.util.List;

public final class BeyondXHooks {
    private static final String TAG = "BeyondXHooks";

    // Settings.Global keys synced from BeyondXRomSettings
    private static final String KEY_SECURE_SS       = "beyondx_allow_secure_ss";
    private static final String KEY_ALLOW_DOWNGRADE = "beyondx_allow_downgrade";
    private static final String KEY_ALLOW_SIG       = "beyondx_allow_sig_mismatch";
    private static final String KEY_PERF_MODE       = "beyondx_perf_mode";
    private static final String KEY_KEEP_APPS       = "beyondx_keep_apps";
    private static final String KEY_CHARGE_LIMIT    = "beyondx_charge_limit";
    private static final String KEY_CHARGE_BYPASS   = "beyondx_charge_bypass";
    private static final String KEY_SDHMS_RELAX     = "beyondx_sdhms_relax";
    private static final String KEY_PUNCHHOLE_VI    = "beyondx_punchhole_vi";
    private static final String KEY_HBM_BOOST       = "beyondx_hbm_boost";
    private static final String KEY_FORCE_DARK      = "beyondx_force_dark";
    private static final String KEY_SPOOF_GPHOTOS   = "beyondx_spoof_gphotos";
    private static final String KEY_SPOOF_GAMES     = "beyondx_spoof_games";
    private static final String KEY_BIXBY_ACT       = "beyondx_bixby_action";
    private static final String KEY_BIXBY_APP       = "beyondx_bixby_app";
    private static final String KEY_BIXBY_QS        = "beyondx_bixby_qs";
    private static final String KEY_POWER_CMD       = "beyondx_power_cmd";

    private static final int KEYCODE_VOICE_ASSIST = 231;
    private static final int KEYCODE_WINK = 1082;

    private static volatile boolean sInitialized = false;
    private static volatile boolean sAllowSecureSs = false;
    private static volatile boolean sAllowDowngrade = false;
    private static volatile boolean sAllowSigMismatch = false;
    private static volatile int sBixbyAction = 0;
    private static volatile String sBixbyApp = "";
    private static volatile int sBixbyQs = 0;
    private static volatile boolean sTorchOn = false;

    private static void setProp(String key, String val) {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Method m = sp.getMethod("set", String.class, String.class);
            m.invoke(null, key, val);
        } catch (Throwable t) {
            Log.w(TAG, "setProp " + key + "=" + val + " failed", t);
        }
    }

    private static String getProp(String key, String def) {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Method m = sp.getMethod("get", String.class, String.class);
            String v = (String) m.invoke(null, key, def);
            return (v == null || v.isEmpty()) ? def : v;
        } catch (Throwable t) {
            return def;
        }
    }

    private static void syncPropIfChanged(String prop, String val) {
        if (val == null || val.isEmpty()) return;
        String cur = getProp(prop, "");
        if (!val.equals(cur)) {
            setProp(prop, val);
        }
    }

    public static void ensureInit(final Context ctx) {
        if (sInitialized || ctx == null) return;
        synchronized (BeyondXHooks.class) {
            if (sInitialized) return;
            try {
                final Context appCtx = ctx.getApplicationContext() != null ? ctx.getApplicationContext() : ctx;
                final ContentResolver cr = appCtx.getContentResolver();
                if (cr == null) return;
                syncFromSettings(appCtx, cr);
                ContentObserver obs = new ContentObserver(new Handler(Looper.getMainLooper())) {
                    @Override
                    public void onChange(boolean selfChange, Uri uri) {
                        syncFromSettings(appCtx, cr);
                    }
                };
                String[] keys = new String[]{
                    KEY_SECURE_SS, KEY_ALLOW_DOWNGRADE, KEY_ALLOW_SIG,
                    KEY_PERF_MODE, KEY_KEEP_APPS, KEY_CHARGE_LIMIT, KEY_CHARGE_BYPASS,
                    KEY_SDHMS_RELAX, KEY_PUNCHHOLE_VI, KEY_HBM_BOOST, KEY_FORCE_DARK,
                    KEY_SPOOF_GPHOTOS, KEY_SPOOF_GAMES,
                    KEY_BIXBY_ACT, KEY_BIXBY_APP, KEY_BIXBY_QS, KEY_POWER_CMD
                };
                for (String k : keys) {
                    cr.registerContentObserver(Settings.Global.getUriFor(k), false, obs);
                }
                sInitialized = true;
                Log.i(TAG, "BeyondXHooks Phase-2 ContentObserver registered (secureSs=" + sAllowSecureSs
                    + ", downgrade=" + sAllowDowngrade + ", sig=" + sAllowSigMismatch + ", bixby=" + sBixbyAction + ")");
            } catch (Throwable t) {
                Log.w(TAG, "ensureInit deferred: " + t.getMessage());
            }
        }
    }

    private static void syncFromSettings(Context ctx, ContentResolver cr) {
        try {
            // Security & APK install flags
            int secInt = Settings.Global.getInt(cr, KEY_SECURE_SS, -1);
            if (secInt != -1) {
                sAllowSecureSs = (secInt == 1);
                syncPropIfChanged("persist.sys.beyondx.allow_secure_ss", sAllowSecureSs ? "true" : "false");
            } else {
                sAllowSecureSs = "true".equals(getProp("persist.sys.beyondx.allow_secure_ss", "false"));
            }

            int dgInt = Settings.Global.getInt(cr, KEY_ALLOW_DOWNGRADE, -1);
            if (dgInt != -1) {
                sAllowDowngrade = (dgInt == 1);
                syncPropIfChanged("persist.sys.beyondx.allow_downgrade", sAllowDowngrade ? "1" : "0");
            } else {
                sAllowDowngrade = "1".equals(getProp("persist.sys.beyondx.allow_downgrade", "0"));
            }

            int sigInt = Settings.Global.getInt(cr, KEY_ALLOW_SIG, -1);
            if (sigInt != -1) {
                sAllowSigMismatch = (sigInt == 1);
                syncPropIfChanged("persist.sys.beyondx.allow_sig_mismatch", sAllowSigMismatch ? "1" : "0");
            } else {
                sAllowSigMismatch = "1".equals(getProp("persist.sys.beyondx.allow_sig_mismatch", "0"));
            }

            // Performance / RAM / Battery / Thermal / Display / Spoofing props (init rc triggers on these)
            syncPropIfChanged("persist.sys.beyondx.perf_mode", Settings.Global.getString(cr, KEY_PERF_MODE));
            syncPropIfChanged("persist.sys.beyondx.keep_apps", Settings.Global.getString(cr, KEY_KEEP_APPS));
            syncPropIfChanged("persist.sys.beyondx.charge_limit", Settings.Global.getString(cr, KEY_CHARGE_LIMIT));
            syncPropIfChanged("persist.sys.beyondx.charge_bypass", Settings.Global.getString(cr, KEY_CHARGE_BYPASS));
            syncPropIfChanged("persist.sys.beyondx.sdhms_relax", Settings.Global.getString(cr, KEY_SDHMS_RELAX));
            syncPropIfChanged("persist.sys.beyondx.punchhole_vi", Settings.Global.getString(cr, KEY_PUNCHHOLE_VI));
            syncPropIfChanged("persist.sys.beyondx.hbm_boost", Settings.Global.getString(cr, KEY_HBM_BOOST));
            syncPropIfChanged("persist.sys.beyondx.spoof_gphotos", Settings.Global.getString(cr, KEY_SPOOF_GPHOTOS));
            syncPropIfChanged("persist.sys.beyondx.spoof_games", Settings.Global.getString(cr, KEY_SPOOF_GAMES));

            String fdark = Settings.Global.getString(cr, KEY_FORCE_DARK);
            if ("1".equals(fdark)) {
                syncPropIfChanged("debug.hwui.force_dark", "true");
            } else if ("0".equals(fdark)) {
                syncPropIfChanged("debug.hwui.force_dark", "false");
            }

            // Bixby remap settings
            String bix = Settings.Global.getString(cr, KEY_BIXBY_ACT);
            if (bix != null && !bix.isEmpty()) {
                try { sBixbyAction = Integer.parseInt(bix); } catch (Throwable ignored) {}
            }
            String bapp = Settings.Global.getString(cr, KEY_BIXBY_APP);
            if (bapp != null) sBixbyApp = bapp;
            String bqs = Settings.Global.getString(cr, KEY_BIXBY_QS);
            if (bqs != null && !bqs.isEmpty()) {
                try { sBixbyQs = Integer.parseInt(bqs); } catch (Throwable ignored) {}
            }

            // Power & maintenance commands
            String pcmd = Settings.Global.getString(cr, KEY_POWER_CMD);
            if (pcmd != null && !pcmd.isEmpty()) {
                Settings.Global.putString(cr, KEY_POWER_CMD, "");
                if ("soft_reboot".equals(pcmd)) {
                    setProp("ctl.restart", "zygote");
                } else if ("safe_mode".equals(pcmd)) {
                    setProp("persist.sys.safemode", "1");
                    PowerManager pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
                    if (pm != null) pm.reboot(null);
                } else if ("aot_optimize".equals(pcmd)) {
                    setProp("sys.beyondx.aot_now", "1");
                } else if ("restart_sysui".equals(pcmd)) {
                    setProp("sys.beyondx.restart_sysui", "1");
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "syncFromSettings error", t);
        }
    }

    public static boolean isAllowSecureScreenshot() {
        return sAllowSecureSs || "true".equals(getProp("persist.sys.beyondx.allow_secure_ss", "false"));
    }

    public static boolean isAllowApkDowngrade() {
        return sAllowDowngrade || "1".equals(getProp("persist.sys.beyondx.allow_downgrade", "0"));
    }

    public static boolean isAllowSigMismatch() {
        return sAllowSigMismatch || "1".equals(getProp("persist.sys.beyondx.allow_sig_mismatch", "0"));
    }

    /**
     * Linux 4.14 compatibility: redirect Chromium's Android 17 NativeOnlySandboxedProcessService*
     * (which requires zygote_next) to its identical Java-backed SandboxedProcessService* counterpart
     * so Chrome & Chromium browsers render web pages cleanly on zygote64 with full sandboxing.
     */
    public static void rewriteNativeServiceIntent(Intent service) {
        if (service == null) return;
        try {
            ComponentName cn = service.getComponent();
            if (cn == null) return;
            String cls = cn.getClassName();
            if (cls != null && cls.contains(".NativeOnlySandboxedProcessService")) {
                String newCls = cls.replace(".NativeOnlySandboxedProcessService", ".SandboxedProcessService");
                service.setComponent(new ComponentName(cn.getPackageName(), newCls));
                Log.i(TAG, "Redirected native-only service " + cls + " -> " + newCls);
            }
        } catch (Throwable t) {
            Log.w(TAG, "rewriteNativeServiceIntent error", t);
        }
    }

    private static void injectKey(Context ctx, int keyCode) throws Exception {
        InputManager im = (InputManager) ctx.getSystemService(Context.INPUT_SERVICE);
        if (im != null) {
            long now = SystemClock.uptimeMillis();
            Method inj = InputManager.class.getMethod("injectInputEvent", InputEvent.class, int.class);
            inj.invoke(im, new KeyEvent(now, now, KeyEvent.ACTION_DOWN, keyCode, 0), 0);
            inj.invoke(im, new KeyEvent(now, now, KeyEvent.ACTION_UP, keyCode, 0), 0);
        }
    }

    private static boolean isCameraForeground(Context ctx) {
        try {
            ActivityManager am = (ActivityManager) ctx.getSystemService(Context.ACTIVITY_SERVICE);
            if (am != null) {
                List<ActivityManager.RunningTaskInfo> tasks = am.getRunningTasks(1);
                if (tasks != null && !tasks.isEmpty() && tasks.get(0).topActivity != null) {
                    String pkg = tasks.get(0).topActivity.getPackageName();
                    if (pkg != null && pkg.toLowerCase().contains("camera")) {
                        return true;
                    }
                }
            }
        } catch (Throwable ignored) {}
        return false;
    }

    private static void runQuickSettingAction(Context ctx, int qsAction) {
        try {
            switch (qsAction) {
                case 0: { // Expand Quick Settings
                    Object sb = ctx.getSystemService("statusbar");
                    if (sb != null) {
                        sb.getClass().getMethod("expandSettingsPanel").invoke(sb);
                    }
                    break;
                }
                case 1: { // Expand Notifications
                    Object sb = ctx.getSystemService("statusbar");
                    if (sb != null) {
                        sb.getClass().getMethod("expandNotificationsPanel").invoke(sb);
                    }
                    break;
                }
                case 2: { // Toggle Wi-Fi
                    WifiManager wm = (WifiManager) ctx.getSystemService(Context.WIFI_SERVICE);
                    if (wm != null) {
                        wm.setWifiEnabled(!wm.isWifiEnabled());
                    }
                    break;
                }
                case 3: { // Toggle Bluetooth
                    BluetoothManager bm = (BluetoothManager) ctx.getSystemService(Context.BLUETOOTH_SERVICE);
                    BluetoothAdapter ba = (bm != null) ? bm.getAdapter() : BluetoothAdapter.getDefaultAdapter();
                    if (ba != null) {
                        if (ba.isEnabled()) ba.disable();
                        else ba.enable();
                    }
                    break;
                }
                case 4: { // Toggle Auto-Rotate
                    ContentResolver cr = ctx.getContentResolver();
                    int cur = Settings.System.getInt(cr, Settings.System.ACCELEROMETER_ROTATION, 0);
                    Settings.System.putInt(cr, Settings.System.ACCELEROMETER_ROTATION, cur == 0 ? 1 : 0);
                    break;
                }
                case 5: { // Toggle Do Not Disturb
                    NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
                    if (nm != null) {
                        int filter = nm.getCurrentInterruptionFilter();
                        nm.setInterruptionFilter(
                            filter == NotificationManager.INTERRUPTION_FILTER_ALL
                                ? NotificationManager.INTERRUPTION_FILTER_PRIORITY
                                : NotificationManager.INTERRUPTION_FILTER_ALL
                        );
                    }
                    break;
                }
                case 6: { // Media Play / Pause
                    injectKey(ctx, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE);
                    break;
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "runQuickSettingAction(" + qsAction + ") failed", t);
        }
    }

    public static boolean handleBixbyKey(Context ctx, KeyEvent event) {
        if (ctx != null && !sInitialized) {
            ensureInit(ctx);
        }
        if (ctx == null || event == null) return false;
        int code = event.getKeyCode();
        if (code != KEYCODE_VOICE_ASSIST && code != KEYCODE_WINK) {
            return false;
        }
        int action = sBixbyAction;
        if (action == 0) {
            return false;
        }
        if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) {
            try {
                switch (action) {
                    case 1: { /* Torch toggle */
                        CameraManager cm = (CameraManager) ctx.getSystemService(Context.CAMERA_SERVICE);
                        if (cm != null) {
                            sTorchOn = !sTorchOn;
                            cm.setTorchMode("0", sTorchOn);
                        }
                        break;
                    }
                    case 2: { /* Screenshot */
                        injectKey(ctx, 120 /* KEYCODE_SYSRQ */);
                        break;
                    }
                    case 3: { /* Screen Off */
                        PowerManager pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
                        if (pm != null) {
                            Method goToSleep = PowerManager.class.getMethod("goToSleep", long.class);
                            goToSleep.invoke(pm, SystemClock.uptimeMillis());
                        }
                        break;
                    }
                    case 4: { /* Cycle Ringer (Normal / Vibrate / Silent) */
                        AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
                        if (am != null) {
                            int cur = am.getRingerMode();
                            int next = (cur == AudioManager.RINGER_MODE_NORMAL) ? AudioManager.RINGER_MODE_VIBRATE
                                     : (cur == AudioManager.RINGER_MODE_VIBRATE) ? AudioManager.RINGER_MODE_SILENT
                                     : AudioManager.RINGER_MODE_NORMAL;
                            am.setRingerMode(next);
                        }
                        break;
                    }
                    case 5: { /* Camera Launch / Camera Shutter */
                        if (isCameraForeground(ctx)) {
                            injectKey(ctx, KeyEvent.KEYCODE_CAMERA);
                        } else {
                            Intent intent = new Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA);
                            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                            ctx.startActivity(intent);
                        }
                        break;
                    }
                    case 6: { /* Launch Custom App */
                        String pkg = sBixbyApp;
                        if (pkg != null && !pkg.isEmpty()) {
                            PackageManager pm = ctx.getPackageManager();
                            Intent launch = pm.getLaunchIntentForPackage(pkg);
                            if (launch != null) {
                                launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                                ctx.startActivity(launch);
                            }
                        }
                        break;
                    }
                    case 7: { /* Run Custom Quick Setting / System Action */
                        runQuickSettingAction(ctx, sBixbyQs);
                        break;
                    }
                }
            } catch (Throwable t) {
                Log.w(TAG, "Bixby remap action " + action + " failed", t);
            }
        }
        return true;
    }
}
