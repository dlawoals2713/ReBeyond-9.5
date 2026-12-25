package i3;

import android.app.WallpaperManager;
import android.content.ContentResolver;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.ColorMatrix;
import android.graphics.ColorMatrixColorFilter;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;
import android.view.Choreographer;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.animation.PathInterpolator;
import java.lang.reflect.Method;
import java.util.WeakHashMap;

/**
 * 1:1 Authentic Galaxy S10 5G TiltColorController injected natively into One UI 9.5
 * SpriteWallpaper UnifiedWallpaperService ImageEngine (i3.f).
 *
 * Features:
 * - Activates ONLY on Lock Screen (which & 2 != 0) when a native Galaxy Themes multipack with
 *   ?tilt=true (Default 13-wallpaper pack / Galaxy picks) is active.
 * - Authentic S10 5G wake-up zoom-out enter animation when waking from OFF or AOD_WITHOUT_WALLPAPER
 *   (NOT Full-Screen AOD): 1000ms PathInterpolator(0.17, 0.17, 0.0, 1.0), scale 1.1x -> 1.0x,
 *   hue -30 deg -> 0 deg, saturation 1.2 -> 1.0, alpha kept at 255 (zero black flash).
 * - Authentic S10 5G horizontal-only 0x1002b interrupt gyro tilt (+/-30 deg hue, 0px vertical shift).
 * - Zero HWUI teardown hiccup via isTiltActive() guard in i3/f.smali.
 */
public final class BeyondXUnifiedTiltHelper implements SensorEventListener, Choreographer.FrameCallback {
    private static final String TAG = "BeyondXUnifiedTilt";

    private static final int FLAG_LOCK = 2;
    private static final int SENSOR_TYPE_INTERRUPT_GYRO = 0x1002b; // 65579
    private static final PathInterpolator BASE_INTERPOLATOR =
            new PathInterpolator(0.17f, 0.17f, 0.0f, 1.0f);
    private static final float HUE_LIMIT = 30.0f;
    private static final float MAX_TOTAL_ROTATION = 160.0f;
    private static final float MIN_ROTATION_DIVISOR = 10.0f;

    // Exact stock S10 5G TiltColorController enter animation constants
    private static final long ENTER_DURATION_MS = 1000L;
    private static final float ENTER_SCALE_START = 1.1f;
    private static final float ENTER_SCALE_END = 1.0f;
    private static final float ENTER_HUE_START = -30.0f;
    private static final float ENTER_HUE_END = 0.0f;
    private static final float ENTER_SAT_START = 1.2f;
    private static final float ENTER_SAT_END = 1.0f;

    private static final WeakHashMap<f, BeyondXUnifiedTiltHelper> sMap = new WeakHashMap<>();
    private static Method sSemGetUriMethod;
    private static boolean sSemGetUriChecked = false;

    private final f mEngine;
    private final Context mContext;
    private final Handler mMainHandler = new Handler(Looper.getMainLooper());
    private final SensorManager mSensorManager;
    private final Sensor mGyroSensor;
    private final boolean mUsingInterruptGyro;

    private volatile boolean mTiltEnabled = false;
    private volatile boolean mVisible = false;
    private volatile boolean mDisplayOn = true;
    private volatile boolean mArmedEnterAnim = false;
    private volatile boolean mEnterRunning = false;
    private long mEnterStartMs = 0L;

    private boolean mSensorRegistered = false;
    private boolean mFrameScheduled = false;
    private long mLastStdGyroNs = 0L;

    // Exact stock TiltColorController state
    private float mTotalRotation = 0f;
    private float mMaxRotation = 0f;
    private float mTiltScale = 0f;
    private float mTiltStart = 0f;
    private float mTiltTarget = 0f;
    private float mTiltDelta = 0f;
    private volatile float mScale = 1.0f;
    private volatile float mHue = 0f;
    private volatile float mSaturation = 1.0f;

    // Cached frame for zero-decode <1ms GPU tilt/zoom redraws
    private final Object mCacheLock = new Object();
    private Bitmap mCachedBitmap;
    private int mLastSrcIdentity = 0;
    private int mLastSrcGenId = -1;
    private final Matrix mCachedMatrix = new Matrix();

    private final Paint mTiltPaint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final ColorMatrix mColorMatrix = new ColorMatrix();
    private final float[] mHueMatArr = new float[25];
    private float mLastFilterHue = Float.NaN;
    private float mLastFilterSat = Float.NaN;

    private final Runnable mResumeSensorTask = new Runnable() {
        @Override
        public void run() {
            if (mVisible && mDisplayOn && mTiltEnabled && !mEnterRunning) {
                resumeSensorOnMain();
            }
        }
    };

    private final Runnable mEnterFallbackTask = new Runnable() {
        @Override
        public void run() {
            if (mArmedEnterAnim && mDisplayOn && mTiltEnabled && !mEnterRunning) {
                if (mVisible || mEngine.isVisible()) {
                    mVisible = true;
                    startEnterAnimationOnMain();
                }
            }
        }
    };

    private BeyondXUnifiedTiltHelper(f engine) {
        mEngine = engine;
        mContext = engine.getAppContext().getApplicationContext();
        mSensorManager = (SensorManager) mContext.getSystemService(Context.SENSOR_SERVICE);
        Sensor s = null;
        boolean intr = false;
        if (mSensorManager != null) {
            s = mSensorManager.getDefaultSensor(SENSOR_TYPE_INTERRUPT_GYRO);
            if (s != null) {
                intr = true;
            } else {
                s = mSensorManager.getDefaultSensor(Sensor.TYPE_GYROSCOPE);
            }
        }
        mGyroSensor = s;
        mUsingInterruptGyro = intr;
        Log.i(TAG, "Init UnifiedTiltHelper: interrupt_gyro=" + intr + ", which=" + engine.getWhich());
    }

    private static BeyondXUnifiedTiltHelper getOrCreate(f engine) {
        synchronized (sMap) {
            BeyondXUnifiedTiltHelper h = sMap.get(engine);
            if (h == null) {
                h = new BeyondXUnifiedTiltHelper(engine);
                sMap.put(engine, h);
            }
            return h;
        }
    }

    private static BeyondXUnifiedTiltHelper getExisting(f engine) {
        synchronized (sMap) {
            return sMap.get(engine);
        }
    }

    private static boolean isStateOn(Object state) {
        return state != null && "ON".equals(state.toString());
    }

    private static boolean isStateAodWithWallpaper(Object state) {
        return state != null && "AOD_WITH_WALLPAPER".equals(state.toString());
    }

    private static boolean isStateNonWallpaperSleep(Object state) {
        if (state == null) return false;
        String s = state.toString();
        return "OFF".equals(s) || "AOD_WITHOUT_WALLPAPER".equals(s);
    }

    private static boolean checkTiltEnabled(f engine) {
        try {
            int which = engine.getWhich();
            if ((which & FLAG_LOCK) == 0 || engine.isPreview()) {
                return false;
            }
            Context ctx = engine.getAppContext();
            if (ctx == null) return false;
            ContentResolver cr = ctx.getContentResolver();
            if (Settings.System.getInt(cr, "wallpaper_tilt_status", 0) == 1) {
                return true;
            }
            WallpaperManager wm = engine.getWallpaperManager();
            if (wm == null) wm = WallpaperManager.getInstance(ctx);
            if (wm != null) {
                if (!sSemGetUriChecked) {
                    sSemGetUriChecked = true;
                    try {
                        sSemGetUriMethod = WallpaperManager.class.getMethod("semGetUri", int.class);
                    } catch (Throwable ignored) {}
                }
                if (sSemGetUriMethod != null) {
                    Object uriObj = sSemGetUriMethod.invoke(wm, which);
                    if (uriObj == null && which != 6) {
                        uriObj = sSemGetUriMethod.invoke(wm, 6);
                    }
                    if (uriObj instanceof Uri) {
                        String u = uriObj.toString();
                        if (u != null && u.contains("tilt=true")) {
                            return true;
                        }
                    }
                }
            }
        } catch (Throwable ignored) {}
        return false;
    }

    // =========================================================================
    // 5 Surgical Hooks Called From SpriteWallpaper i3.f
    // =========================================================================

    public static boolean isTiltActive(f engine) {
        if (engine == null) return false;
        BeyondXUnifiedTiltHelper h = getExisting(engine);
        return h != null && h.mTiltEnabled;
    }

    public static void drawWithTilt(f engine, Canvas canvas, Bitmap bitmap, Matrix matrix, Paint paint) {
        if (engine == null || canvas == null || bitmap == null || bitmap.isRecycled()) {
            if (canvas != null && bitmap != null && !bitmap.isRecycled()) {
                canvas.drawBitmap(bitmap, matrix, paint);
            }
            return;
        }
        if (!checkTiltEnabled(engine)) {
            BeyondXUnifiedTiltHelper existing = getExisting(engine);
            if (existing != null) existing.disableAndClearCache();
            canvas.drawBitmap(bitmap, matrix, paint);
            return;
        }

        try {
            BeyondXUnifiedTiltHelper h = getOrCreate(engine);
            h.mTiltEnabled = true;
            h.mVisible = engine.isVisible();
            Object ds = engine.getDisplayState();
            h.mDisplayOn = isStateOn(ds);

            // Keep wallpaper pre-staged at 1.1x / -30deg / 1.2 sat whenever enter zoom-out is armed
            // (BOTH while sleeping AND during the first wake frame before startEnterAnimationOnMain runs)
            // so ZERO 1.0x frame can ever flash before the 1.1x -> 1.0x zoom-out!
            if (isStateAodWithWallpaper(ds)) {
                h.mArmedEnterAnim = false;
                h.mScale = 1.0f;
                h.mHue = 0f;
                h.mSaturation = 1.0f;
                h.mTiltScale = 0f;
            } else if (h.mArmedEnterAnim && !h.mEnterRunning) {
                h.mScale = ENTER_SCALE_START;
                h.mHue = ENTER_HUE_START;
                h.mSaturation = ENTER_SAT_START;
                h.mTiltScale = 0f;
            }

            h.updateCachedFrame(bitmap, matrix);
            h.drawOnCanvas(canvas, bitmap, matrix, paint);

            if (h.mVisible && h.mDisplayOn && !h.mEnterRunning) {
                if (h.mArmedEnterAnim) {
                    if (Looper.myLooper() == Looper.getMainLooper()) {
                        h.startEnterAnimationOnMain();
                    } else {
                        h.mMainHandler.post(new Runnable() {
                            @Override
                            public void run() {
                                if (h.mArmedEnterAnim && h.mVisible && h.mDisplayOn && h.mTiltEnabled) {
                                    h.startEnterAnimationOnMain();
                                }
                            }
                        });
                    }
                } else if (!h.mSensorRegistered) {
                    h.scheduleResumeSensor(200L);
                }
            }
        } catch (Throwable t) {
            Log.e(TAG, "drawWithTilt fallback", t);
            canvas.drawBitmap(bitmap, matrix, paint);
        }
    }

    public static void onVisibilityChanged(f engine, boolean visible) {
        if (engine == null) return;
        if ((engine.getWhich() & FLAG_LOCK) == 0 || engine.isPreview()) return;
        if (!checkTiltEnabled(engine)) {
            BeyondXUnifiedTiltHelper existing = getExisting(engine);
            if (existing != null) existing.disableAndClearCache();
            return;
        }
        BeyondXUnifiedTiltHelper h = getOrCreate(engine);
        h.mTiltEnabled = true;
        h.mVisible = visible;
        Object ds = engine.getDisplayState();
        h.mDisplayOn = isStateOn(ds);

        if (visible && h.mDisplayOn) {
            if (h.mArmedEnterAnim) {
                h.mScale = ENTER_SCALE_START;
                h.mHue = ENTER_HUE_START;
                h.mSaturation = ENTER_SAT_START;
                h.mTiltScale = 0f;
                h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
                if (Looper.myLooper() == Looper.getMainLooper()) {
                    h.startEnterAnimationOnMain();
                } else {
                    h.mMainHandler.post(new Runnable() {
                        @Override
                        public void run() {
                            if (h.mArmedEnterAnim && h.mVisible && h.mDisplayOn && h.mTiltEnabled) {
                                h.startEnterAnimationOnMain();
                            }
                        }
                    });
                }
            } else if (!h.mEnterRunning) {
                h.scheduleResumeSensor(260L);
            }
        } else if (!visible) {
            // Preserve pre-staged 1.1x enter state when screen is OFF / AOD_WITHOUT_WALLPAPER
            boolean keepPreStaged = h.mArmedEnterAnim && isStateNonWallpaperSleep(ds);
            h.pauseAndResetOnMain(keepPreStaged);
        }
    }

    public static void onDisplayStateChanged(f engine, Object newState, Object oldState) {
        if (engine == null) return;
        if ((engine.getWhich() & FLAG_LOCK) == 0 || engine.isPreview()) return;
        BeyondXUnifiedTiltHelper h = getExisting(engine);
        if (h == null) {
            if (!checkTiltEnabled(engine)) return;
            h = getOrCreate(engine);
            h.mTiltEnabled = true;
        }

        if (isStateNonWallpaperSleep(newState)) {
            // Entering OFF or AOD_WITHOUT_WALLPAPER (NOT Full-Screen AOD):
            // Synchronously arm 1.1x pre-stage & pre-render 1.1x into Surface so wake NEVER flashes 1.0x!
            h.mDisplayOn = false;
            h.mArmedEnterAnim = true;
            h.mScale = ENTER_SCALE_START;
            h.mHue = ENTER_HUE_START;
            h.mSaturation = ENTER_SAT_START;
            h.mTiltScale = 0f;
            h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
            h.pauseAndResetOnMain(true);
            return;
        }

        if (isStateAodWithWallpaper(newState)) {
            // Entering Full-Screen AOD: do NOT arm zoom-out; ensure clean 1.0x neutral frame
            h.mDisplayOn = false;
            h.mArmedEnterAnim = false;
            h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
            final boolean wasZoomed = (Math.abs(h.mScale - 1.0f) > 0.005f || Math.abs(h.mHue) > 0.5f);
            h.pauseAndResetOnMain(false);
            if (wasZoomed) {
                final BeyondXUnifiedTiltHelper ref = h;
                h.mMainHandler.post(new Runnable() {
                    @Override
                    public void run() {
                        ref.redrawCachedFrameForce();
                    }
                });
            }
            return;
        }

        if (isStateOn(newState)) {
            h.mDisplayOn = true;
            if (isStateAodWithWallpaper(oldState)) {
                // Waking from Full-Screen AOD -> Lock: skip zoom-out, just resume gyro cleanly
                h.mArmedEnterAnim = false;
                h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
                h.mScale = 1.0f;
                h.mHue = 0f;
                h.mSaturation = 1.0f;
                if (h.mVisible && h.mTiltEnabled) {
                    h.scheduleResumeSensor(280L);
                }
            } else if (isStateNonWallpaperSleep(oldState) || h.mArmedEnterAnim) {
                // Waking from OFF or AOD_WITHOUT_WALLPAPER -> Lock!
                h.mArmedEnterAnim = true;
                h.mScale = ENTER_SCALE_START;
                h.mHue = ENTER_HUE_START;
                h.mSaturation = ENTER_SAT_START;
                h.mTiltScale = 0f;
                if (h.mVisible && h.mTiltEnabled) {
                    h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
                    if (Looper.myLooper() == Looper.getMainLooper()) {
                        h.startEnterAnimationOnMain();
                    } else {
                        final BeyondXUnifiedTiltHelper ref = h;
                        h.mMainHandler.post(new Runnable() {
                            @Override
                            public void run() {
                                if (ref.mArmedEnterAnim && ref.mVisible && ref.mDisplayOn && ref.mTiltEnabled) {
                                    ref.startEnterAnimationOnMain();
                                }
                            }
                        });
                    }
                } else {
                    // Wait for onVisibilityChanged(true) which arrives ~400ms after OFF->ON;
                    // safety fallback in case visibility is already true without callback.
                    h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
                    h.mMainHandler.postDelayed(h.mEnterFallbackTask, 650L);
                }
            } else if (h.mVisible && h.mTiltEnabled && !h.mEnterRunning) {
                h.scheduleResumeSensor(260L);
            }
        }
    }

    public static void onDestroy(f engine) {
        if (engine == null) return;
        BeyondXUnifiedTiltHelper h;
        synchronized (sMap) {
            h = sMap.remove(engine);
        }
        if (h != null) {
            h.disableAndClearCache();
        }
    }

    // =========================================================================
    // Frame Cache & GPU Blit
    // =========================================================================

    private void updateCachedFrame(Bitmap src, Matrix matrix) {
        synchronized (mCacheLock) {
            int id = System.identityHashCode(src);
            int gen = src.getGenerationId();
            if (mCachedBitmap == null || mCachedBitmap.isRecycled()
                    || id != mLastSrcIdentity || gen != mLastSrcGenId) {
                Bitmap copy = null;
                try {
                    Bitmap.Config cfg = src.getConfig();
                    if (cfg == null || cfg == Bitmap.Config.HARDWARE) {
                        cfg = Bitmap.Config.ARGB_8888;
                    }
                    copy = src.copy(cfg, false);
                } catch (Throwable t) {
                    Log.w(TAG, "Failed copying tilt cache bitmap", t);
                }
                if (copy != null) {
                    if (mCachedBitmap != null && !mCachedBitmap.isRecycled()) {
                        mCachedBitmap.recycle();
                    }
                    mCachedBitmap = copy;
                    mLastSrcIdentity = id;
                    mLastSrcGenId = gen;
                }
            }
            if (matrix != null) {
                mCachedMatrix.set(matrix);
            } else {
                mCachedMatrix.reset();
            }
        }
    }

    private void disableAndClearCache() {
        mTiltEnabled = false;
        mArmedEnterAnim = false;
        mMainHandler.removeCallbacks(mEnterFallbackTask);
        pauseAndResetOnMain(false);
        synchronized (mCacheLock) {
            if (mCachedBitmap != null && !mCachedBitmap.isRecycled()) {
                mCachedBitmap.recycle();
            }
            mCachedBitmap = null;
            mLastSrcIdentity = 0;
            mLastSrcGenId = -1;
        }
    }

    private void drawOnCanvas(Canvas canvas, Bitmap bmp, Matrix matrix, Paint fallbackPaint) {
        float tilt = mTiltScale;
        float hue = mHue;
        float scale = mScale;
        float sat = mSaturation;
        boolean hasScale = Math.abs(scale - 1.0f) >= 0.0005f;
        boolean hasTilt = Math.abs(tilt) >= 0.0005f;
        boolean hasColor = Math.abs(hue) >= 0.05f || Math.abs(sat - 1.0f) >= 0.002f;

        if (!hasScale && !hasTilt && !hasColor) {
            canvas.drawBitmap(bmp, matrix, fallbackPaint != null ? fallbackPaint : mTiltPaint);
            return;
        }

        Paint p = fallbackPaint != null ? fallbackPaint : mTiltPaint;
        if (hasColor) {
            updateColorFilterIfNeeded(hue, sat);
            p = mTiltPaint;
        } else {
            mTiltPaint.setColorFilter(null);
            mLastFilterHue = 0f;
            mLastFilterSat = 1.0f;
        }

        int w = canvas.getWidth();
        int h = canvas.getHeight();

        canvas.save();
        if (hasScale) {
            canvas.scale(scale, scale, w / 2.0f, h / 2.0f);
        }
        if (hasTilt) {
            float maxShift = Math.min(Math.min(w, h) * 0.05f, Math.abs(w - h) / 2.0f);
            float tx = -(maxShift * tilt) / (scale > 0.1f ? scale : 1.0f);
            // STRICTLY horizontal X-axis only, 0px vertical movement
            canvas.translate(tx, 0.0f);
        }
        canvas.drawBitmap(bmp, matrix, p);
        canvas.restore();
    }

    private void redrawCachedFrame() {
        if (!mVisible || !mDisplayOn || !mTiltEnabled) return;
        redrawCachedFrameForce();
    }

    private void redrawCachedFrameForce() {
        if (!mTiltEnabled) return;
        Bitmap bmp;
        Matrix mat;
        synchronized (mCacheLock) {
            if (mCachedBitmap == null || mCachedBitmap.isRecycled()) return;
            bmp = mCachedBitmap;
            mat = new Matrix(mCachedMatrix);
        }

        synchronized (mEngine.e) {
            if (!mEngine.g()) return;
            SurfaceHolder holder = mEngine.c;
            if (holder == null) return;
            Surface surface = holder.getSurface();
            if (surface == null || !surface.isValid()) return;
            Canvas canvas = null;
            try {
                canvas = surface.lockHardwareCanvas();
            } catch (Throwable ignored) {}
            if (canvas == null) return;
            try {
                drawOnCanvas(canvas, bmp, mat, mTiltPaint);
            } catch (Throwable ignored) {
            } finally {
                try {
                    surface.unlockCanvasAndPost(canvas);
                } catch (Throwable ignored) {}
            }
        }
    }

    // =========================================================================
    // Exact Stock S10 5G Enter Zoom-Out & Gyro Tilt Math (Main Thread)
    // =========================================================================

    private void startEnterAnimationOnMain() {
        mMainHandler.removeCallbacks(mResumeSensorTask);
        mMainHandler.removeCallbacks(mEnterFallbackTask);
        if (mSensorRegistered) {
            mSensorRegistered = false;
            if (mSensorManager != null) {
                mSensorManager.unregisterListener(this);
            }
        }
        if (mFrameScheduled) {
            mFrameScheduled = false;
            Choreographer.getInstance().removeFrameCallback(this);
        }

        mArmedEnterAnim = false;
        mEnterRunning = true;
        mEnterStartMs = SystemClock.uptimeMillis();
        mTotalRotation = 0f;
        mMaxRotation = 0f;
        mTiltScale = 0f;
        mTiltStart = 0f;
        mTiltTarget = 0f;
        mTiltDelta = 0f;
        mScale = ENTER_SCALE_START;
        mHue = ENTER_HUE_START;
        mSaturation = ENTER_SAT_START;

        Log.i(TAG, "startEnterAnimation: scale 1.1->1.0, hue -30->0, sat 1.2->1.0 (1000ms)");
        redrawCachedFrame();

        mFrameScheduled = true;
        Choreographer.getInstance().postFrameCallback(this);
    }

    private void scheduleResumeSensor(long delayMs) {
        mMainHandler.removeCallbacks(mResumeSensorTask);
        mMainHandler.postDelayed(mResumeSensorTask, delayMs);
    }

    private void resumeSensorOnMain() {
        if (mSensorRegistered || mSensorManager == null || mGyroSensor == null || mEnterRunning) return;
        mSensorRegistered = true;
        mLastStdGyroNs = 0L;
        mTotalRotation = 0f;
        mMaxRotation = 0f;
        mSensorManager.registerListener(this, mGyroSensor, SensorManager.SENSOR_DELAY_UI);
    }

    private void pauseAndResetOnMain(final boolean preStageEnter) {
        mMainHandler.removeCallbacks(mResumeSensorTask);
        mMainHandler.post(new Runnable() {
            @Override
            public void run() {
                if (mSensorRegistered) {
                    mSensorRegistered = false;
                    if (mSensorManager != null) {
                        mSensorManager.unregisterListener(BeyondXUnifiedTiltHelper.this);
                    }
                }
                if (mFrameScheduled) {
                    mFrameScheduled = false;
                    Choreographer.getInstance().removeFrameCallback(BeyondXUnifiedTiltHelper.this);
                }
                mEnterRunning = false;
                mTotalRotation = 0f;
                mMaxRotation = 0f;
                mTiltScale = 0f;
                mTiltStart = 0f;
                mTiltTarget = 0f;
                mTiltDelta = 0f;
                mLastStdGyroNs = 0L;
                if (preStageEnter) {
                    mScale = ENTER_SCALE_START;
                    mHue = ENTER_HUE_START;
                    mSaturation = ENTER_SAT_START;
                    // Pre-render 1.1x into the hidden Surface front buffer so wake-up frame 0 is
                    // ALREADY zoomed-in (eliminates any brief 1.0x -> 1.1x zoom-in flash!).
                    if (!mDisplayOn && mTiltEnabled) {
                        redrawCachedFrameForce();
                    }
                } else {
                    mScale = 1.0f;
                    mHue = 0f;
                    mSaturation = 1.0f;
                }
            }
        });
    }

    @Override
    public void onSensorChanged(SensorEvent event) {
        if (!mVisible || !mDisplayOn || !mSensorRegistered || !mTiltEnabled || mEnterRunning) return;

        float y;
        if (mUsingInterruptGyro) {
            if (event.sensor.getType() != SENSOR_TYPE_INTERRUPT_GYRO) return;
            y = event.values[1];
        } else {
            if (event.sensor.getType() != Sensor.TYPE_GYROSCOPE) return;
            if (mLastStdGyroNs == 0L) {
                mLastStdGyroNs = event.timestamp;
                return;
            }
            float dt = (event.timestamp - mLastStdGyroNs) * 1e-9f;
            mLastStdGyroNs = event.timestamp;
            if (dt <= 0f || dt > 0.25f) return;
            y = event.values[1] * dt * 57.29578f;
        }
        if (Math.abs(y) <= 0f) return;

        // Exact stock TiltColorController$3 horizontal rotation accumulator
        mTotalRotation += y;
        if (Math.abs(mTotalRotation) > MAX_TOTAL_ROTATION) {
            mTotalRotation = (mTotalRotation >= 0f) ? MAX_TOTAL_ROTATION : -MAX_TOTAL_ROTATION;
            mMaxRotation = mTotalRotation;
        } else if (Math.abs(mTotalRotation) > Math.abs(mMaxRotation)) {
            mMaxRotation = mTotalRotation;
        } else if (mMaxRotation * mTotalRotation < 0f) {
            mMaxRotation = 0f;
        }

        float target;
        if (Math.abs(mMaxRotation) > MIN_ROTATION_DIVISOR) {
            float absMax = Math.abs(mMaxRotation);
            target = Math.max(-absMax, Math.min(absMax, mTotalRotation)) / absMax;
        } else {
            target = Math.max(-MIN_ROTATION_DIVISOR, Math.min(MIN_ROTATION_DIVISOR, mTotalRotation))
                    / MIN_ROTATION_DIVISOR;
        }

        mTiltStart = mTiltScale;
        mTiltTarget = target;
        mTiltDelta = target - mTiltStart;
        if (mTiltScale != mTiltTarget && !mFrameScheduled) {
            mFrameScheduled = true;
            Choreographer.getInstance().postFrameCallback(this);
        }
    }

    @Override
    public void onAccuracyChanged(Sensor sensor, int accuracy) {}

    @Override
    public void doFrame(long frameTimeNanos) {
        mFrameScheduled = false;
        if (!mVisible || !mDisplayOn || !mTiltEnabled) {
            mEnterRunning = false;
            return;
        }

        // 1. Authentic S10 5G 1000ms wake-up zoom-out enter animation
        if (mEnterRunning) {
            long elapsed = SystemClock.uptimeMillis() - mEnterStartMs;
            float rawT = (elapsed <= 0L) ? 0f : Math.min(1.0f, elapsed / (float) ENTER_DURATION_MS);
            float t = BASE_INTERPOLATOR.getInterpolation(rawT);

            mScale = ENTER_SCALE_START + (ENTER_SCALE_END - ENTER_SCALE_START) * t;
            mHue = ENTER_HUE_START + (ENTER_HUE_END - ENTER_HUE_START) * t;
            mSaturation = ENTER_SAT_START + (ENTER_SAT_END - ENTER_SAT_START) * t;

            redrawCachedFrame();

            if (rawT < 1.0f) {
                mFrameScheduled = true;
                Choreographer.getInstance().postFrameCallback(this);
            } else {
                mEnterRunning = false;
                mScale = ENTER_SCALE_END;
                mHue = ENTER_HUE_END;
                mSaturation = ENTER_SAT_END;
                Log.i(TAG, "enterAnimation complete -> resuming horizontal gyro");
                resumeSensorOnMain();
            }
            return;
        }

        // 2. Authentic S10 5G horizontal gyro tilt easing
        if (mTiltScale != mTiltTarget) {
            float progress = (mTiltDelta == 0f)
                    ? 1.0f
                    : Math.min(1.0f, Math.abs((mTiltScale - mTiltStart) / mTiltDelta));
            float factor = Math.max(0.001f, 1.0f - BASE_INTERPOLATOR.getInterpolation(progress));
            float step = (factor * mTiltDelta) / 20.0f;
            step = (mTiltDelta > 0f) ? Math.max(0.001f, step) : Math.min(-0.001f, step);

            float remaining = mTiltTarget - mTiltScale;
            if (Math.abs(step) > Math.abs(remaining)) {
                mTiltScale = mTiltTarget;
            } else {
                mTiltScale += step;
            }
            mHue = mTiltScale * HUE_LIMIT;
            redrawCachedFrame();

            if (mTiltScale != mTiltTarget) {
                mFrameScheduled = true;
                Choreographer.getInstance().postFrameCallback(this);
            }
        }
    }

    private void updateColorFilterIfNeeded(float hue, float sat) {
        if (hue == mLastFilterHue && sat == mLastFilterSat) return;
        mLastFilterHue = hue;
        mLastFilterSat = sat;

        mColorMatrix.reset();
        boolean changed = false;
        if (Math.abs(sat - 1.0f) >= 0.002f) {
            mColorMatrix.setSaturation(sat);
            changed = true;
        }

        float rad = (Math.min(180.0f, Math.max(-180.0f, hue)) / 180.0f) * (float) Math.PI;
        if (rad != 0.0f) {
            float cos = (float) Math.cos(rad);
            float sin = (float) Math.sin(rad);
            final float lumR = 0.213f;
            final float lumG = 0.715f;
            final float lumB = 0.072f;

            float[] m = mHueMatArr;
            m[0]  = lumR + cos * (1f - lumR) + sin * (-lumR);
            m[1]  = lumG + cos * (-lumG)     + sin * (-lumG);
            m[2]  = lumB + cos * (-lumB)     + sin * (1f - lumB);
            m[3]  = 0f; m[4] = 0f;

            m[5]  = lumR + cos * (-lumR)     + sin * 0.143f;
            m[6]  = lumG + cos * (1f - lumG) + sin * 0.140f;
            m[7]  = lumB + cos * (-lumB)     + sin * (-0.283f);
            m[8]  = 0f; m[9] = 0f;

            m[10] = lumR + cos * (-lumR)     + sin * (-(1f - lumR));
            m[11] = lumG + cos * (-lumG)     + sin * lumG;
            m[12] = lumB + cos * (1f - lumB) + sin * lumB;
            m[13] = 0f; m[14] = 0f;

            m[15] = 0f; m[16] = 0f; m[17] = 0f; m[18] = 1f; m[19] = 0f;
            m[20] = 0f; m[21] = 0f; m[22] = 0f; m[23] = 0f; m[24] = 1f;

            mColorMatrix.postConcat(new ColorMatrix(m));
            changed = true;
        }

        if (changed) {
            mTiltPaint.setColorFilter(new ColorMatrixColorFilter(mColorMatrix));
        } else {
            mTiltPaint.setColorFilter(null);
        }
    }
}
