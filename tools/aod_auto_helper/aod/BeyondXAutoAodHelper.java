package aod;

import android.app.AlarmManager;
import android.content.ContentResolver;
import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.hardware.TriggerEvent;
import android.hardware.TriggerEventListener;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;

/**
 * ReBeyond Boot #90: Native-integrated Auto AOD engine for Galaxy S10 5G (beyondx / Exynos 9820).
 *
 * S10 5G's 2019 BCM4775 SensorHub DPCM (0x38) only reports ambient brightness levels
 * (101=2NIT, 102=10NIT, 103=30NIT, 104=60NIT, reason=12) on a slow ~30s cycle, and never
 * fires One UI 6.1+/9.5 Auto AOD OFF events (AODStatus=2, reason=7/8/9) under AODService_v80.
 *
 * Boot #90 architecture (zero overnight drain, zero held wakelocks, zero blinking prox dot):
 *   1. Face-Down (z < -7.5 m/s^2, 3s verify -> DPCM_REASON_OFF_LCD_DOWN_START_STATE = 8):
 *      - Hardware wake-up SAMSUNG Tilt Detector (type=22, special-trigger, ~0 uA) catches
 *        gentle desk flips face-down or face-up in < 0.5s!
 *      - Backup: every dark probe (brightness=101) ALSO checks 1-shot Accelerometer first!
 *   2. Pocket / Covered (8s verify -> DPCM_REASON_OFF_CARRYING_IN = 9):
 *      - Ignores TMD4910 (65592) startup/uncalibrated sentinel val=9.0 (> maxRange 8.0) and
 *        waits for genuine 0.0 (NEAR) / 8.0 (FAR), while also checking SAMSUNG Pocket Mode (65605).
 *      - Upright/tilted pocket orientation (z < 7.5f while dark) triggers 8s pocket OFF even
 *        when TMD4910 returns 9.0 sentinel on dark/low-IR surfaces.
 *   3. Dark Room Stationary (Auto mode, flat face-up z >= 7.5f, 5 min -> reason = 7):
 *      - Exact AlarmManager wakeup -> native REASON_SEMCONTEXT_AOD_STATUS_OFF (7).
 *   4. Fast Brightness & Cover/Uncover Response (non-wakeUp TCS3701 type=5 active window):
 *      - Runs ONLY for 90s on AOD start and 20s on tilt/motion/DPCM wake, then unregisters
 *        completely for 0% overnight battery impact. Debounced 1.2s before dispatching 101..104.
 */
public final class BeyondXAutoAodHelper {
    private static final String TAG = "BeyondXAutoAOD";

    // Native Samsung DPCM status & reason constants (matches aod.cy6 & AlwaysOnDisplayEx)
    private static final int STATUS_ON = 1;
    private static final int STATUS_OFF = 2;
    private static final int BRIGHTNESS_DARK_2NIT = 101;
    private static final int BRIGHTNESS_DIM_10NIT = 102;
    private static final int BRIGHTNESS_INDOOR_30NIT = 103;
    private static final int BRIGHTNESS_OUTDOOR_60NIT = 104;
    private static final int BRIGHTNESS_MIN = 101;
    private static final int BRIGHTNESS_MAX = 104;

    private static final int REASON_ON_MOVEMENT_WITH_LCD_DOWN = 2;
    private static final int REASON_ON_MOVEMENT_WITH_LCD_UP = 3;
    private static final int REASON_ON_CARRYING_OUT = 4;

    private static final int REASON_OFF_NO_MOVE_LCD_UP_TIME_OUT = 7;
    private static final int REASON_OFF_LCD_DOWN_START_STATE = 8;
    private static final int REASON_OFF_CARRYING_IN = 9;
    private static final int REASON_BRIGHTNESS_CHANGE = 12;

    // Default timings (matching One UI 9.5 S26 Ultra; overridable via Settings.System)
    private static final long DEFAULT_DARK_TIMEOUT_MS = 300_000L;   // 5 minutes
    private static final long DEFAULT_POCKET_DELAY_MS = 8_000L;     // 8 seconds
    private static final long DEFAULT_FACEDOWN_DELAY_MS = 3_000L;   // 3 seconds

    // Fast light active window (non-wakeUp TCS3701; auto-unregisters so overnight drain = 0)
    private static final long LIGHT_WINDOW_START_MS = 90_000L;
    private static final long LIGHT_WINDOW_REARM_MS = 20_000L;
    private static final long LIGHT_DEBOUNCE_MS = 1_200L;
    private static final long MOTION_COOLDOWN_MS = 1_500L;

    // S10 5G hardware sensors
    private static final int TYPE_TILT_DETECTOR = 22;         // special-trigger, wakeUp, perm: n/a
    private static final int TYPE_PICK_UP_GESTURE = 25;       // one-shot, wakeUp, perm: n/a
    private static final int TYPE_WAKE_UP_MOTION = 65590;     // special-trigger, wakeUp, perm: SSENSOR
    private static final int TYPE_PHYSICAL_PROXIMITY = 65592; // TMD4910, on-change, wakeUp, perm: SSENSOR
    private static final int TYPE_POCKET_MODE = 65605;        // SAMSUNG Pocket Mode, on-change, wakeUp, perm: SSENSOR

    private static final float FACEDOWN_Z_THRESHOLD = -7.5f;
    private static final float FACEUP_Z_THRESHOLD = -3.0f;
    private static final float FLAT_FACEUP_Z_THRESHOLD = 7.5f;

    private static final Handler sMain = new Handler(Looper.getMainLooper());

    private static dy6 sMonitor;
    private static Context sContext;
    private static SensorManager sSensorManager;
    private static AlarmManager sAlarmManager;
    private static PowerManager.WakeLock sWakeLock;

    private static boolean sActive = false;
    private static boolean sAodOffByHelper = false;
    private static boolean sHardwareOff = false;
    private static int sOffReason = 0;
    private static int sLastBrightness = -1;
    private static long sLastMotionHandleMs = 0L;

    // Alarm listeners
    private static AlarmManager.OnAlarmListener sDarkAlarm;
    private static AlarmManager.OnAlarmListener sPocketAlarm;
    private static AlarmManager.OnAlarmListener sFaceDownAlarm;

    // Active 1-shot listeners
    private static SensorEventListener sActiveAccelListener;
    private static Runnable sActiveAccelTimeout;
    private static SensorEventListener sActiveProxListener;
    private static SensorEventListener sActivePocketModeListener;
    private static Runnable sActiveProxTimeout;

    // Hardware wake-up trigger & special-trigger sensors
    private static TriggerEventListener sSigMotionListener;
    private static Sensor sSigMotionSensor;
    private static TriggerEventListener sPickUpListener;
    private static Sensor sPickUpSensor;
    private static SensorEventListener sTiltListener;
    private static SensorEventListener sWakeUpMotionListener;

    // Wake-up physical prox watcher armed ONLY while AOD is OFF due to pocket/covered (reason=9)
    private static SensorEventListener sPocketWakeProxListener;

    // Active-window non-wakeUp light sensor (TCS3701 type=5) for fast S26U-like brightness & dark response
    private static SensorEventListener sFastLightListener;
    private static Runnable sFastLightStopRunnable;
    private static Runnable sLuxDebounceRunnable;
    private static int sPendingLuxLevel = -1;

    private BeyondXAutoAodHelper() {}

    public static void onRegister(final dy6 monitor) {
        if (monitor == null) return;
        sMain.post(new Runnable() {
            @Override
            public void run() {
                try {
                    handleRegister(monitor);
                } catch (Throwable t) {
                    Log.e(TAG, "handleRegister error", t);
                }
            }
        });
    }

    public static void onUnregister(final dy6 monitor) {
        sMain.post(new Runnable() {
            @Override
            public void run() {
                try {
                    handleUnregister(monitor);
                } catch (Throwable t) {
                    Log.e(TAG, "handleUnregister error", t);
                }
            }
        });
    }

    public static void onSensorEvent(final dy6 monitor, final int status, final int reason) {
        if (monitor == null) return;
        if (Looper.myLooper() == Looper.getMainLooper()) {
            try {
                handleSensorEvent(monitor, status, reason);
            } catch (Throwable t) {
                Log.e(TAG, "handleSensorEvent error", t);
            }
        } else {
            sMain.post(new Runnable() {
                @Override
                public void run() {
                    try {
                        handleSensorEvent(monitor, status, reason);
                    } catch (Throwable t) {
                        Log.e(TAG, "handleSensorEvent error", t);
                    }
                }
            });
        }
    }

    private static void ensureServices(dy6 monitor) {
        sMonitor = monitor;
        Context ctx = monitor.i;
        if (ctx != null) {
            sContext = ctx.getApplicationContext();
            if (sContext == null) sContext = ctx;
        }
        if (sContext != null) {
            if (sSensorManager == null) {
                sSensorManager = (SensorManager) sContext.getSystemService(Context.SENSOR_SERVICE);
            }
            if (sAlarmManager == null) {
                sAlarmManager = (AlarmManager) sContext.getSystemService(Context.ALARM_SERVICE);
            }
            if (sWakeLock == null) {
                PowerManager pm = (PowerManager) sContext.getSystemService(Context.POWER_SERVICE);
                if (pm != null) {
                    sWakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "AOD:BeyondXAutoAOD");
                    sWakeLock.setReferenceCounted(false);
                }
            }
        }
    }

    private static boolean isAutoAodEnabled() {
        if (sContext == null) return false;
        try {
            return Settings.System.getInt(sContext.getContentResolver(), "aod_display_mode_auto", 0) == 1;
        } catch (Throwable t) {
            return false;
        }
    }

    private static long getSettingLong(String key, long defVal, long minVal) {
        if (sContext == null) return defVal;
        try {
            ContentResolver cr = sContext.getContentResolver();
            long v = Settings.System.getLong(cr, key, defVal);
            return (v >= minVal) ? v : defVal;
        } catch (Throwable t) {
            return defVal;
        }
    }

    private static void acquireBriefWakeLock(long ms) {
        try {
            if (sWakeLock != null) {
                sWakeLock.acquire(ms);
            }
        } catch (Throwable ignored) {}
    }

    private static void releaseWakeLock() {
        try {
            if (sWakeLock != null && sWakeLock.isHeld()) {
                sWakeLock.release();
            }
        } catch (Throwable ignored) {}
    }

    private static void handleRegister(dy6 monitor) {
        cleanupAllTimersAndSensors();
        ensureServices(monitor);
        sActive = true;
        sAodOffByHelper = false;
        sHardwareOff = false;
        sOffReason = 0;
        sLastBrightness = -1;
        sLastMotionHandleMs = 0L;

        boolean auto = isAutoAodEnabled();
        Log.i(TAG, "onRegister (b90): autoMode=" + auto
                + " darkMs=" + getSettingLong("rebeyond_auto_aod_dark_ms", DEFAULT_DARK_TIMEOUT_MS, 3000L)
                + " pocketMs=" + getSettingLong("rebeyond_auto_aod_pocket_ms", DEFAULT_POCKET_DELAY_MS, 2000L)
                + " faceDownMs=" + getSettingLong("rebeyond_auto_aod_facedown_ms", DEFAULT_FACEDOWN_DELAY_MS, 1000L));

        // Arm hardware Tilt Detector immediately so gentle flips/pickups fire in <0.5s
        armTiltDetector();
        // Start short active-window light watcher (non-wakeUp TCS3701) for instant cover/brightness response
        startFastLightWindow(LIGHT_WINDOW_START_MS);

        // 1-shot initial orientation check (catches face-down immediately)
        checkAccelOnce(new AccelCallback() {
            @Override
            public void onResult(boolean valid, float z) {
                if (!sActive || sHardwareOff || sAodOffByHelper) return;
                if (valid && z < FACEDOWN_Z_THRESHOLD) {
                    Log.i(TAG, "initial accel: face-down detected (z=" + z + "), scheduling verify");
                    scheduleFaceDownVerify();
                } else {
                    armMotionTriggers(false);
                }
            }
        });
    }

    private static void handleUnregister(dy6 monitor) {
        if (monitor != null && sMonitor != null && monitor != sMonitor) {
            Log.d(TAG, "onUnregister: ignoring stale monitor");
            return;
        }
        Log.i(TAG, "onUnregister: cleaning up (wasOffByHelper=" + sAodOffByHelper + " reason=" + sOffReason + ")");
        sActive = false;
        sAodOffByHelper = false;
        sHardwareOff = false;
        sOffReason = 0;
        sLastBrightness = -1;
        sMonitor = null;
        cleanupAllTimersAndSensors();
        releaseWakeLock();
    }

    private static void handleSensorEvent(dy6 monitor, int status, int reason) {
        if (!sActive || sMonitor != monitor) {
            handleRegister(monitor);
        }

        if (status == STATUS_OFF) {
            sHardwareOff = true;
            cancelAllAlarms();
            stopFastLightWindow();
            Log.i(TAG, "hardware DPCM OFF received (reason=" + reason + "), pausing helper OFF timers");
            return;
        }
        if (status == STATUS_ON) {
            sHardwareOff = false;
            sAodOffByHelper = false;
            sOffReason = 0;
            return;
        }

        if (status >= BRIGHTNESS_MIN && status <= BRIGHTNESS_MAX) {
            onBrightnessLevelChanged(status, "DPCM");
        }
    }

    private static void onBrightnessLevelChanged(int status, String source) {
        int prev = sLastBrightness;
        sLastBrightness = status;

        if ("TCS3701".equals(source) && sMonitor != null && !sAodOffByHelper && !sHardwareOff && prev != status) {
            try {
                Log.i(TAG, "fast-lux brightness update: " + prev + " -> " + status);
                sMonitor.dispatchAutoOnOff(status, REASON_BRIGHTNESS_CHANGE);
            } catch (Throwable t) {
                Log.w(TAG, "dispatchAutoOnOff(brightness) failed: " + t.getMessage());
            }
        }

        if (status == BRIGHTNESS_DARK_2NIT) {
            if (!sAodOffByHelper && !sHardwareOff && prev != BRIGHTNESS_DARK_2NIT) {
                Log.i(TAG, "brightness -> 101 (2NIT dark via " + source + "): probing accel + prox (auto=" + isAutoAodEnabled() + ")");
                if ("DPCM".equals(source)) {
                    startFastLightWindow(LIGHT_WINDOW_REARM_MS);
                }
                probeDarkCondition();
            }
        } else {
            cancelPocketAlarm();
            cancelDarkAlarm();
            if (sAodOffByHelper && (sOffReason == REASON_OFF_CARRYING_IN || sOffReason == REASON_OFF_NO_MOVE_LCD_UP_TIME_OUT)) {
                int wakeReason = (sOffReason == REASON_OFF_CARRYING_IN)
                        ? REASON_ON_CARRYING_OUT
                        : REASON_ON_MOVEMENT_WITH_LCD_UP;
                Log.i(TAG, "brightness -> " + status + " (lit/uncovered via " + source + "): waking AOD (reason=" + wakeReason + ")");
                turnOnAod(wakeReason);
            }
        }
    }

    private static void probeDarkCondition() {
        acquireBriefWakeLock(3000L);
        // Step 1: ALWAYS check Accelerometer orientation first (catches face-down & upright pocket!)
        checkAccelOnce(new AccelCallback() {
            @Override
            public void onResult(final boolean accelValid, final float z) {
                if (!sActive || sAodOffByHelper || sHardwareOff) {
                    releaseWakeLock();
                    return;
                }
                if (accelValid && z < FACEDOWN_Z_THRESHOLD) {
                    Log.i(TAG, "dark probe: face-down detected (z=" + z + ") -> scheduling 3s face-down OFF");
                    cancelDarkAlarm();
                    cancelPocketAlarm();
                    releaseWakeLock();
                    scheduleFaceDownVerify();
                    return;
                }
                if (sLastBrightness != BRIGHTNESS_DARK_2NIT) {
                    releaseWakeLock();
                    return;
                }
                // Step 2: Check optical proximity (ignoring 9.0 init sentinel) + Pocket Mode (65605)
                checkProxOnce(new ProxCallback() {
                    @Override
                    public void onResult(boolean valid, boolean near, String detail) {
                        releaseWakeLock();
                        if (!sActive || sAodOffByHelper || sHardwareOff) return;
                        if (sLastBrightness != BRIGHTNESS_DARK_2NIT) return;

                        // Upright/tilted in pitch dark (z < 7.5f, not lying flat face-up on table) = pocket/bag!
                        boolean pocketPosture = accelValid && (z < FLAT_FACEUP_Z_THRESHOLD);

                        if (valid && near) {
                            Log.i(TAG, "dark probe: prox=NEAR (" + detail + ", z=" + z + ") -> scheduling pocket OFF");
                            cancelDarkAlarm();
                            schedulePocketVerify();
                        } else if (!valid && pocketPosture) {
                            Log.i(TAG, "dark probe: prox=UNKNOWN (" + detail + ") + pocket posture (z=" + z + ") -> scheduling pocket OFF");
                            cancelDarkAlarm();
                            schedulePocketVerify();
                        } else {
                            Log.i(TAG, "dark probe: prox=" + (valid ? "FAR" : "UNKNOWN") + " (" + detail + ", z=" + z + ") -> autoMode=" + isAutoAodEnabled());
                            cancelPocketAlarm();
                            if (isAutoAodEnabled()) {
                                scheduleDarkTimeout();
                                armMotionTriggers(false);
                            }
                        }
                    }
                });
            }
        });
    }

    // --- Alarms ---

    private static void scheduleFaceDownVerify() {
        cancelFaceDownAlarm();
        if (sAlarmManager == null || !sActive) return;
        long delay = getSettingLong("rebeyond_auto_aod_facedown_ms", DEFAULT_FACEDOWN_DELAY_MS, 1000L);
        long triggerAt = SystemClock.elapsedRealtime() + delay;
        sFaceDownAlarm = new AlarmManager.OnAlarmListener() {
            @Override
            public void onAlarm() {
                sFaceDownAlarm = null;
                if (!sActive || sAodOffByHelper || sHardwareOff) return;
                acquireBriefWakeLock(1500L);
                checkAccelOnce(new AccelCallback() {
                    @Override
                    public void onResult(boolean valid, float z) {
                        releaseWakeLock();
                        if (!sActive || sAodOffByHelper || sHardwareOff) return;
                        if (valid && z < FACEDOWN_Z_THRESHOLD) {
                            Log.i(TAG, "face-down verified (z=" + z + ") -> AOD OFF (reason=8)");
                            turnOffAod(REASON_OFF_LCD_DOWN_START_STATE);
                        } else {
                            Log.i(TAG, "face-down cancelled (z=" + z + ")");
                            armMotionTriggers(false);
                        }
                    }
                });
            }
        };
        try {
            sAlarmManager.setExact(AlarmManager.ELAPSED_REALTIME_WAKEUP, triggerAt,
                    "BeyondX_AOD_FaceDown", sFaceDownAlarm, sMain);
            Log.i(TAG, "scheduled face-down verify alarm in " + delay + "ms");
        } catch (Throwable t) {
            Log.e(TAG, "scheduleFaceDownVerify failed", t);
            sFaceDownAlarm = null;
        }
    }

    private static void schedulePocketVerify() {
        if (sPocketAlarm != null || sAlarmManager == null || !sActive) return;
        long delay = getSettingLong("rebeyond_auto_aod_pocket_ms", DEFAULT_POCKET_DELAY_MS, 2000L);
        long triggerAt = SystemClock.elapsedRealtime() + delay;
        sPocketAlarm = new AlarmManager.OnAlarmListener() {
            @Override
            public void onAlarm() {
                sPocketAlarm = null;
                if (!sActive || sAodOffByHelper || sHardwareOff) return;
                if (sLastBrightness != BRIGHTNESS_DARK_2NIT) return;
                acquireBriefWakeLock(2500L);
                checkAccelOnce(new AccelCallback() {
                    @Override
                    public void onResult(final boolean accelValid, final float z) {
                        if (!sActive || sAodOffByHelper || sHardwareOff || sLastBrightness != BRIGHTNESS_DARK_2NIT) {
                            releaseWakeLock();
                            return;
                        }
                        if (accelValid && z < FACEDOWN_Z_THRESHOLD) {
                            releaseWakeLock();
                            Log.i(TAG, "pocket verify: actually face-down (z=" + z + ") -> AOD OFF (reason=8)");
                            turnOffAod(REASON_OFF_LCD_DOWN_START_STATE);
                            return;
                        }
                        checkProxOnce(new ProxCallback() {
                            @Override
                            public void onResult(boolean valid, boolean near, String detail) {
                                releaseWakeLock();
                                if (!sActive || sAodOffByHelper || sHardwareOff) return;
                                if (sLastBrightness != BRIGHTNESS_DARK_2NIT) return;
                                boolean pocketPosture = accelValid && (z < FLAT_FACEUP_Z_THRESHOLD);
                                if ((valid && near) || (!valid && pocketPosture)) {
                                    Log.i(TAG, "pocket/covered verified (" + detail + ", z=" + z + ") -> AOD OFF (reason=9)");
                                    turnOffAod(REASON_OFF_CARRYING_IN);
                                } else {
                                    Log.i(TAG, "pocket verify: now open (" + detail + ", z=" + z + ") -> falling back to dark timer");
                                    if (isAutoAodEnabled()) {
                                        scheduleDarkTimeout();
                                        armMotionTriggers(false);
                                    }
                                }
                            }
                        });
                    }
                });
            }
        };
        try {
            sAlarmManager.setExact(AlarmManager.ELAPSED_REALTIME_WAKEUP, triggerAt,
                    "BeyondX_AOD_Pocket", sPocketAlarm, sMain);
            Log.i(TAG, "scheduled pocket verify alarm in " + delay + "ms");
        } catch (Throwable t) {
            Log.e(TAG, "schedulePocketVerify failed", t);
            sPocketAlarm = null;
        }
    }

    private static void scheduleDarkTimeout() {
        cancelDarkAlarm();
        if (sAlarmManager == null || !sActive || !isAutoAodEnabled()) return;
        long delay = getSettingLong("rebeyond_auto_aod_dark_ms", DEFAULT_DARK_TIMEOUT_MS, 3000L);
        long triggerAt = SystemClock.elapsedRealtime() + delay;
        sDarkAlarm = new AlarmManager.OnAlarmListener() {
            @Override
            public void onAlarm() {
                sDarkAlarm = null;
                if (!sActive || sAodOffByHelper || sHardwareOff) return;
                if (sLastBrightness != BRIGHTNESS_DARK_2NIT || !isAutoAodEnabled()) return;
                Log.i(TAG, "dark room stationary timeout fired -> AOD OFF (reason=7)");
                turnOffAod(REASON_OFF_NO_MOVE_LCD_UP_TIME_OUT);
            }
        };
        try {
            sAlarmManager.setExact(AlarmManager.ELAPSED_REALTIME_WAKEUP, triggerAt,
                    "BeyondX_AOD_DarkTimeout", sDarkAlarm, sMain);
            Log.i(TAG, "scheduled dark-room auto-off alarm in " + delay + "ms");
        } catch (Throwable t) {
            Log.e(TAG, "scheduleDarkTimeout failed", t);
            sDarkAlarm = null;
        }
    }

    private static void cancelDarkAlarm() {
        if (sDarkAlarm != null && sAlarmManager != null) {
            try { sAlarmManager.cancel(sDarkAlarm); } catch (Throwable ignored) {}
        }
        sDarkAlarm = null;
    }

    private static void cancelPocketAlarm() {
        if (sPocketAlarm != null && sAlarmManager != null) {
            try { sAlarmManager.cancel(sPocketAlarm); } catch (Throwable ignored) {}
        }
        sPocketAlarm = null;
    }

    private static void cancelFaceDownAlarm() {
        if (sFaceDownAlarm != null && sAlarmManager != null) {
            try { sAlarmManager.cancel(sFaceDownAlarm); } catch (Throwable ignored) {}
        }
        sFaceDownAlarm = null;
    }

    private static void cancelAllAlarms() {
        cancelDarkAlarm();
        cancelPocketAlarm();
        cancelFaceDownAlarm();
    }

    // --- AOD ON / OFF Dispatch ---

    private static void turnOffAod(int reason) {
        if (!sActive || sMonitor == null || sAodOffByHelper) return;
        cancelAllAlarms();
        sAodOffByHelper = true;
        sOffReason = reason;

        // Overnight dark-room sleep (reason=7): stop fast light immediately for 0% overnight drain
        if (reason == REASON_OFF_NO_MOVE_LCD_UP_TIME_OUT) {
            stopFastLightWindow();
        } else {
            // Brief window so immediate uncover/flip-up is instant, then auto-stops
            startFastLightWindow(LIGHT_WINDOW_REARM_MS);
        }

        Log.i(TAG, ">>> DISPATCHING AOD OFF (status=2, reason=" + reason + ")");
        try {
            sMonitor.dispatchAutoOnOff(STATUS_OFF, reason);
        } catch (Throwable t) {
            Log.e(TAG, "dispatchAutoOnOff(OFF) failed", t);
        }

        // Arm hardware wake-up motion + pickup + wake-up-motion triggers (Tilt stays armed too!)
        armTiltDetector();
        armMotionTriggers(true);
        if (reason == REASON_OFF_CARRYING_IN) {
            armPocketWakeProx();
        }
    }

    private static void turnOnAod(int reason) {
        if (!sActive || sMonitor == null || !sAodOffByHelper) return;
        cancelPocketWakeProx();
        cancelWakeUpMotion();
        sAodOffByHelper = false;
        sOffReason = 0;
        Log.i(TAG, "<<< DISPATCHING AOD ON (status=1, reason=" + reason + ")");
        try {
            sMonitor.dispatchAutoOnOff(STATUS_ON, reason);
        } catch (Throwable t) {
            Log.e(TAG, "dispatchAutoOnOff(ON) failed", t);
        }
        startFastLightWindow(LIGHT_WINDOW_REARM_MS);
        if (sLastBrightness == BRIGHTNESS_DARK_2NIT) {
            probeDarkCondition();
        }
        armTiltDetector();
        armMotionTriggers(false);
    }

    // --- Active-Window Fast Light Sensor (TCS3701 type=5, non-wakeUp) ---

    private static int luxToDpcmLevel(float lux) {
        if (lux <= 1.0f) return BRIGHTNESS_DARK_2NIT;
        if (lux <= 25.0f) return BRIGHTNESS_DIM_10NIT;
        if (lux <= 400.0f) return BRIGHTNESS_INDOOR_30NIT;
        return BRIGHTNESS_OUTDOOR_60NIT;
    }

    private static void startFastLightWindow(long durationMs) {
        if (!sActive || sSensorManager == null) return;
        if (sFastLightStopRunnable != null) {
            sMain.removeCallbacks(sFastLightStopRunnable);
            sFastLightStopRunnable = null;
        }
        if (sFastLightListener == null) {
            Sensor light = sSensorManager.getDefaultSensor(Sensor.TYPE_LIGHT);
            if (light != null) {
                sFastLightListener = new SensorEventListener() {
                    @Override
                    public void onSensorChanged(SensorEvent event) {
                        if (!sActive || event == null || event.values == null || event.values.length < 1) return;
                        float lux = event.values[0];
                        final int level = luxToDpcmLevel(lux);
                        if (level == sLastBrightness) {
                            cancelLuxDebounce();
                            return;
                        }
                        if (level == sPendingLuxLevel && sLuxDebounceRunnable != null) {
                            return;
                        }
                        cancelLuxDebounce();
                        sPendingLuxLevel = level;
                        sLuxDebounceRunnable = new Runnable() {
                            @Override
                            public void run() {
                                sLuxDebounceRunnable = null;
                                int target = sPendingLuxLevel;
                                sPendingLuxLevel = -1;
                                if (!sActive || target < BRIGHTNESS_MIN || target == sLastBrightness) return;
                                onBrightnessLevelChanged(target, "TCS3701");
                            }
                        };
                        sMain.postDelayed(sLuxDebounceRunnable, LIGHT_DEBOUNCE_MS);
                    }
                    @Override
                    public void onAccuracyChanged(Sensor sensor, int accuracy) {}
                };
                try {
                    boolean ok = sSensorManager.registerListener(sFastLightListener, light, SensorManager.SENSOR_DELAY_NORMAL, sMain);
                    Log.i(TAG, "fast-light window started (" + durationMs + "ms, ok=" + ok + ")");
                    if (!ok) sFastLightListener = null;
                } catch (Throwable t) {
                    Log.w(TAG, "startFastLightWindow failed: " + t.getMessage());
                    sFastLightListener = null;
                }
            }
        }
        if (sFastLightListener != null) {
            sFastLightStopRunnable = new Runnable() {
                @Override
                public void run() {
                    sFastLightStopRunnable = null;
                    stopFastLightWindow();
                }
            };
            sMain.postDelayed(sFastLightStopRunnable, durationMs);
        }
    }

    private static void cancelLuxDebounce() {
        if (sLuxDebounceRunnable != null) {
            sMain.removeCallbacks(sLuxDebounceRunnable);
            sLuxDebounceRunnable = null;
        }
        sPendingLuxLevel = -1;
    }

    private static void stopFastLightWindow() {
        cancelLuxDebounce();
        if (sFastLightStopRunnable != null) {
            sMain.removeCallbacks(sFastLightStopRunnable);
            sFastLightStopRunnable = null;
        }
        if (sFastLightListener != null && sSensorManager != null) {
            try { sSensorManager.unregisterListener(sFastLightListener); } catch (Throwable ignored) {}
            Log.i(TAG, "fast-light window stopped");
        }
        sFastLightListener = null;
    }

    // --- Hardware Wake-Up Tilt Detector (22) & Wake Up Motion (65590) ---

    private static void armTiltDetector() {
        if (!sActive || sSensorManager == null || sTiltListener != null) return;
        try {
            Sensor tilt = sSensorManager.getDefaultSensor(TYPE_TILT_DETECTOR, true);
            if (tilt == null) tilt = sSensorManager.getDefaultSensor(TYPE_TILT_DETECTOR);
            if (tilt != null) {
                sTiltListener = new SensorEventListener() {
                    @Override
                    public void onSensorChanged(SensorEvent event) {
                        if (!sActive) return;
                        onDeviceMoved("TiltDetector");
                    }
                    @Override
                    public void onAccuracyChanged(Sensor sensor, int accuracy) {}
                };
                boolean ok = sSensorManager.registerListener(sTiltListener, tilt, SensorManager.SENSOR_DELAY_NORMAL, sMain);
                Log.i(TAG, "armTiltDetector: ok=" + ok);
                if (!ok) sTiltListener = null;
            }
        } catch (Throwable t) {
            Log.w(TAG, "armTiltDetector failed: " + t.getMessage());
            sTiltListener = null;
        }
    }

    private static void cancelTiltDetector() {
        if (sTiltListener != null && sSensorManager != null) {
            try { sSensorManager.unregisterListener(sTiltListener); } catch (Throwable ignored) {}
        }
        sTiltListener = null;
    }

    private static void armWakeUpMotion() {
        if (!sActive || sSensorManager == null || sWakeUpMotionListener != null) return;
        try {
            Sensor wum = sSensorManager.getDefaultSensor(TYPE_WAKE_UP_MOTION, true);
            if (wum == null) wum = sSensorManager.getDefaultSensor(TYPE_WAKE_UP_MOTION);
            if (wum != null) {
                sWakeUpMotionListener = new SensorEventListener() {
                    @Override
                    public void onSensorChanged(SensorEvent event) {
                        if (!sActive) return;
                        onDeviceMoved("WakeUpMotion");
                    }
                    @Override
                    public void onAccuracyChanged(Sensor sensor, int accuracy) {}
                };
                boolean ok = sSensorManager.registerListener(sWakeUpMotionListener, wum, SensorManager.SENSOR_DELAY_NORMAL, sMain);
                Log.i(TAG, "armWakeUpMotion: ok=" + ok);
                if (!ok) sWakeUpMotionListener = null;
            }
        } catch (Throwable t) {
            Log.w(TAG, "armWakeUpMotion failed: " + t.getMessage());
            sWakeUpMotionListener = null;
        }
    }

    private static void cancelWakeUpMotion() {
        if (sWakeUpMotionListener != null && sSensorManager != null) {
            try { sSensorManager.unregisterListener(sWakeUpMotionListener); } catch (Throwable ignored) {}
        }
        sWakeUpMotionListener = null;
    }

    // --- Hardware Low-Power One-Shot Trigger Sensors (Significant Motion & Pick Up) ---

    private static void armMotionTriggers(boolean includePickUp) {
        cancelMotionTriggers();
        if (!sActive || sSensorManager == null) return;

        try {
            sSigMotionSensor = sSensorManager.getDefaultSensor(Sensor.TYPE_SIGNIFICANT_MOTION);
            if (sSigMotionSensor != null) {
                sSigMotionListener = new TriggerEventListener() {
                    @Override
                    public void onTrigger(TriggerEvent event) {
                        sSigMotionListener = null;
                        sMain.post(new Runnable() {
                            @Override
                            public void run() {
                                onDeviceMoved("SignificantMotion");
                            }
                        });
                    }
                };
                sSensorManager.requestTriggerSensor(sSigMotionListener, sSigMotionSensor);
            }
        } catch (Throwable t) {
            Log.w(TAG, "arm SignificantMotion failed: " + t.getMessage());
        }

        if (includePickUp) {
            armWakeUpMotion();
            try {
                sPickUpSensor = sSensorManager.getDefaultSensor(TYPE_PICK_UP_GESTURE);
                if (sPickUpSensor != null) {
                    sPickUpListener = new TriggerEventListener() {
                        @Override
                        public void onTrigger(TriggerEvent event) {
                            sPickUpListener = null;
                            sMain.post(new Runnable() {
                                @Override
                                public void run() {
                                    onDeviceMoved("PickUpGesture");
                                }
                            });
                        }
                    };
                    sSensorManager.requestTriggerSensor(sPickUpListener, sPickUpSensor);
                }
            } catch (Throwable t) {
                Log.w(TAG, "arm PickUpGesture failed: " + t.getMessage());
            }
        }
    }

    private static void cancelMotionTriggers() {
        if (sSensorManager == null) return;
        if (sSigMotionListener != null && sSigMotionSensor != null) {
            try { sSensorManager.cancelTriggerSensor(sSigMotionListener, sSigMotionSensor); } catch (Throwable ignored) {}
        }
        sSigMotionListener = null;
        if (sPickUpListener != null && sPickUpSensor != null) {
            try { sSensorManager.cancelTriggerSensor(sPickUpListener, sPickUpSensor); } catch (Throwable ignored) {}
        }
        sPickUpListener = null;
        cancelWakeUpMotion();
    }

    private static void onDeviceMoved(String source) {
        if (!sActive) return;
        long now = SystemClock.elapsedRealtime();
        if (!sAodOffByHelper && (now - sLastMotionHandleMs) < MOTION_COOLDOWN_MS) {
            return;
        }
        sLastMotionHandleMs = now;

        Log.i(TAG, "onDeviceMoved via " + source + " (aodOffByHelper=" + sAodOffByHelper + " offReason=" + sOffReason + ")");
        acquireBriefWakeLock(2500L);

        if (sAodOffByHelper) {
            final int reason = sOffReason;
            checkAccelOnce(new AccelCallback() {
                @Override
                public void onResult(boolean accelValid, final float z) {
                    if (!sActive || !sAodOffByHelper) {
                        releaseWakeLock();
                        return;
                    }
                    if (accelValid && z < FACEUP_Z_THRESHOLD) {
                        Log.i(TAG, "motion while OFF: still face-down (z=" + z + "), staying OFF");
                        releaseWakeLock();
                        armMotionTriggers(true);
                        return;
                    }
                    if (reason == REASON_OFF_LCD_DOWN_START_STATE) {
                        releaseWakeLock();
                        turnOnAod(REASON_ON_MOVEMENT_WITH_LCD_DOWN);
                        return;
                    }
                    // For pocket (9) or dark-timeout (7): verify prox isn't confirmed NEAR before waking
                    checkProxOnce(new ProxCallback() {
                        @Override
                        public void onResult(boolean proxValid, boolean near, String detail) {
                            releaseWakeLock();
                            if (!sActive || !sAodOffByHelper) return;
                            if (proxValid && near) {
                                Log.i(TAG, "motion while OFF: still prox=NEAR (" + detail + "), staying OFF");
                                armMotionTriggers(true);
                            } else {
                                int wakeReason = (reason == REASON_OFF_CARRYING_IN)
                                        ? REASON_ON_CARRYING_OUT
                                        : REASON_ON_MOVEMENT_WITH_LCD_UP;
                                turnOnAod(wakeReason);
                            }
                        }
                    });
                }
            });
        } else {
            // AOD is ON and user moved/tilted the phone:
            // Open brief fast-light window so putting into pocket or moving into light reacts in ~1.2s
            startFastLightWindow(LIGHT_WINDOW_REARM_MS);

            // Check orientation immediately (catches gentle face-down flip in <0.5s!)
            checkAccelOnce(new AccelCallback() {
                @Override
                public void onResult(boolean valid, float z) {
                    if (!sActive || sAodOffByHelper || sHardwareOff) {
                        releaseWakeLock();
                        return;
                    }
                    if (valid && z < FACEDOWN_Z_THRESHOLD) {
                        releaseWakeLock();
                        Log.i(TAG, "motion -> face-down detected (z=" + z + "), scheduling 3s verify");
                        cancelDarkAlarm();
                        cancelPocketAlarm();
                        scheduleFaceDownVerify();
                        return;
                    }
                    // If already dark (101), re-probe dark condition (resets dark timer / checks pocket!)
                    if (sLastBrightness == BRIGHTNESS_DARK_2NIT) {
                        cancelDarkAlarm();
                        cancelPocketAlarm();
                        probeDarkCondition();
                    } else {
                        releaseWakeLock();
                    }
                    armMotionTriggers(false);
                }
            });
        }
    }

    // --- 1-Shot Accelerometer & Proximity/Pocket Probes ---

    private interface AccelCallback {
        void onResult(boolean valid, float z);
    }

    private interface ProxCallback {
        void onResult(boolean valid, boolean near, String detail);
    }

    private static void cancelActiveAccel() {
        if (sActiveAccelTimeout != null) {
            sMain.removeCallbacks(sActiveAccelTimeout);
            sActiveAccelTimeout = null;
        }
        if (sActiveAccelListener != null && sSensorManager != null) {
            try { sSensorManager.unregisterListener(sActiveAccelListener); } catch (Throwable ignored) {}
            sActiveAccelListener = null;
        }
    }

    private static void cancelActiveProx() {
        if (sActiveProxTimeout != null) {
            sMain.removeCallbacks(sActiveProxTimeout);
            sActiveProxTimeout = null;
        }
        if (sActiveProxListener != null && sSensorManager != null) {
            try { sSensorManager.unregisterListener(sActiveProxListener); } catch (Throwable ignored) {}
            sActiveProxListener = null;
        }
        if (sActivePocketModeListener != null && sSensorManager != null) {
            try { sSensorManager.unregisterListener(sActivePocketModeListener); } catch (Throwable ignored) {}
            sActivePocketModeListener = null;
        }
    }

    private static void checkAccelOnce(final AccelCallback cb) {
        cancelActiveAccel();
        if (sSensorManager == null) {
            cb.onResult(false, 0f);
            return;
        }
        Sensor accel = sSensorManager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        if (accel == null) {
            cb.onResult(false, 0f);
            return;
        }
        final boolean[] done = new boolean[]{false};
        final SensorEventListener listener = new SensorEventListener() {
            @Override
            public void onSensorChanged(SensorEvent event) {
                if (done[0] || event == null || event.values == null || event.values.length < 3) return;
                done[0] = true;
                final float z = event.values[2];
                cancelActiveAccel();
                cb.onResult(true, z);
            }
            @Override
            public void onAccuracyChanged(Sensor sensor, int accuracy) {}
        };
        final Runnable timeout = new Runnable() {
            @Override
            public void run() {
                if (done[0]) return;
                done[0] = true;
                cancelActiveAccel();
                cb.onResult(false, 0f);
            }
        };
        sActiveAccelListener = listener;
        sActiveAccelTimeout = timeout;
        try {
            boolean ok = sSensorManager.registerListener(listener, accel, SensorManager.SENSOR_DELAY_NORMAL, sMain);
            if (!ok) {
                done[0] = true;
                cancelActiveAccel();
                cb.onResult(false, 0f);
                return;
            }
            sMain.postDelayed(timeout, 600L);
        } catch (Throwable t) {
            done[0] = true;
            cancelActiveAccel();
            cb.onResult(false, 0f);
        }
    }

    private static Sensor getPhysicalProxSensor() {
        if (sSensorManager == null) return null;
        Sensor prox = sSensorManager.getDefaultSensor(TYPE_PHYSICAL_PROXIMITY, true);
        if (prox == null) {
            prox = sSensorManager.getDefaultSensor(TYPE_PHYSICAL_PROXIMITY);
        }
        if (prox == null) {
            prox = sSensorManager.getDefaultSensor(Sensor.TYPE_PROXIMITY);
        }
        return prox;
    }

    private static void armPocketWakeProx() {
        cancelPocketWakeProx();
        if (!sActive || sSensorManager == null) return;
        final Sensor prox = getPhysicalProxSensor();
        if (prox == null) return;
        final float maxRange = prox.getMaximumRange();
        final float nearThresh = (maxRange > 0f) ? (maxRange * 0.5f) : 3.0f;
        sPocketWakeProxListener = new SensorEventListener() {
            @Override
            public void onSensorChanged(SensorEvent event) {
                if (!sActive || !sAodOffByHelper || sOffReason != REASON_OFF_CARRYING_IN) {
                    cancelPocketWakeProx();
                    return;
                }
                if (event == null || event.values == null || event.values.length < 1) return;
                float val = event.values[0];
                // Ignore TMD4910 startup/uncalibrated sentinel (val=9.0 > maxRange 8.0)!
                if (maxRange > 0f && val > maxRange) {
                    Log.d(TAG, "pocket wake-prox: ignoring init sentinel val=" + val + " (max=" + maxRange + ")");
                    return;
                }
                boolean near = (val < nearThresh);
                if (!near) {
                    Log.i(TAG, "pocket wake-prox -> FAR (val=" + val + "/" + maxRange + "): waking AOD immediately!");
                    cancelPocketWakeProx();
                    turnOnAod(REASON_ON_CARRYING_OUT);
                }
            }
            @Override
            public void onAccuracyChanged(Sensor sensor, int accuracy) {}
        };
        try {
            boolean ok = sSensorManager.registerListener(sPocketWakeProxListener, prox, SensorManager.SENSOR_DELAY_NORMAL, sMain);
            Log.i(TAG, "armPocketWakeProx: sensor=" + prox.getName() + " type=" + prox.getType() + " ok=" + ok);
            if (!ok) sPocketWakeProxListener = null;
        } catch (Throwable t) {
            Log.w(TAG, "armPocketWakeProx failed: " + t.getMessage());
            sPocketWakeProxListener = null;
        }
    }

    private static void cancelPocketWakeProx() {
        if (sPocketWakeProxListener != null && sSensorManager != null) {
            try { sSensorManager.unregisterListener(sPocketWakeProxListener); } catch (Throwable ignored) {}
        }
        sPocketWakeProxListener = null;
    }

    private static void checkProxOnce(final ProxCallback cb) {
        cancelActiveProx();
        if (sSensorManager == null) {
            cb.onResult(false, false, "no_sm");
            return;
        }
        final Sensor prox = getPhysicalProxSensor();
        final Sensor pocketMode = sSensorManager.getDefaultSensor(TYPE_POCKET_MODE, true);
        if (prox == null && pocketMode == null) {
            cb.onResult(false, false, "no_sensor");
            return;
        }
        final float maxRange = (prox != null) ? prox.getMaximumRange() : 8.0f;
        final float nearThresh = (maxRange > 0f) ? (maxRange * 0.5f) : 3.0f;
        final boolean[] done = new boolean[]{false};
        final int[] sentinelCount = new int[]{0};
        final String[] lastPocketInfo = new String[]{""};

        if (prox != null) {
            final SensorEventListener proxListener = new SensorEventListener() {
                @Override
                public void onSensorChanged(SensorEvent event) {
                    if (done[0] || event == null || event.values == null || event.values.length < 1) return;
                    final float val = event.values[0];
                    // Ignore TMD4910 startup/uncalibrated sentinel val=9.0 (> maxRange 8.0)!
                    if (maxRange > 0f && val > maxRange) {
                        sentinelCount[0]++;
                        Log.i(TAG, "prox 1-shot (" + prox.getName() + "): ignoring sentinel val=" + val
                                + " (> max=" + maxRange + ", cnt=" + sentinelCount[0] + "), waiting for real reading");
                        return;
                    }
                    done[0] = true;
                    final boolean near = (val < nearThresh);
                    String detail = "TMD4910 val=" + val + "/" + maxRange;
                    Log.i(TAG, "prox 1-shot RESOLVED: " + detail + " near=" + near);
                    cancelActiveProx();
                    cb.onResult(true, near, detail);
                }
                @Override
                public void onAccuracyChanged(Sensor sensor, int accuracy) {}
            };
            sActiveProxListener = proxListener;
            try {
                if (!sSensorManager.registerListener(proxListener, prox, SensorManager.SENSOR_DELAY_NORMAL, sMain)) {
                    sActiveProxListener = null;
                }
            } catch (Throwable t) {
                sActiveProxListener = null;
            }
        }

        if (pocketMode != null) {
            final SensorEventListener pmListener = new SensorEventListener() {
                @Override
                public void onSensorChanged(SensorEvent event) {
                    if (done[0] || event == null || event.values == null || event.values.length < 5) return;
                    int state = (int) event.values[0];
                    int reason = (int) event.values[1];
                    int bp = (int) event.values[2];
                    int cp = (int) event.values[3];
                    int lux = (int) event.values[4];
                    String info = "PM(st=" + state + ",r=" + reason + ",bp=" + bp + ",cp=" + cp + ",lux=" + lux + ")";
                    lastPocketInfo[0] = info;
                    Log.i(TAG, "prox 1-shot pocketMode event: " + info);
                    if (state == 1) {
                        done[0] = true;
                        cancelActiveProx();
                        cb.onResult(true, true, info);
                    } else if (bp > 0 && cp > 0 && (cp - bp) >= 350 && lux <= 2) {
                        done[0] = true;
                        cancelActiveProx();
                        cb.onResult(true, true, info + " rawDelta=" + (cp - bp));
                    } else if (state == 2) {
                        done[0] = true;
                        cancelActiveProx();
                        cb.onResult(true, false, info);
                    }
                }
                @Override
                public void onAccuracyChanged(Sensor sensor, int accuracy) {}
            };
            sActivePocketModeListener = pmListener;
            try {
                if (!sSensorManager.registerListener(pmListener, pocketMode, SensorManager.SENSOR_DELAY_NORMAL, sMain)) {
                    sActivePocketModeListener = null;
                }
            } catch (Throwable t) {
                sActivePocketModeListener = null;
            }
        }

        if (sActiveProxListener == null && sActivePocketModeListener == null) {
            done[0] = true;
            cb.onResult(false, false, "reg_failed");
            return;
        }

        final Runnable timeout = new Runnable() {
            @Override
            public void run() {
                if (done[0]) return;
                done[0] = true;
                cancelActiveProx();
                String detail = "timeout(sentinels=" + sentinelCount[0]
                        + (lastPocketInfo[0].isEmpty() ? "" : ", " + lastPocketInfo[0]) + ")";
                Log.i(TAG, "prox 1-shot inconclusive: " + detail);
                cb.onResult(false, false, detail);
            }
        };
        sActiveProxTimeout = timeout;
        sMain.postDelayed(timeout, 1400L);
    }

    private static void cleanupAllTimersAndSensors() {
        cancelAllAlarms();
        stopFastLightWindow();
        cancelTiltDetector();
        cancelMotionTriggers();
        cancelPocketWakeProx();
        cancelActiveAccel();
        cancelActiveProx();
    }
}
