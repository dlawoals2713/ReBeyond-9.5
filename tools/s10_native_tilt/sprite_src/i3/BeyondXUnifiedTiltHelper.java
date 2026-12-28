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
import android.graphics.PorterDuff;
import android.graphics.RectF;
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
 * Boot #74 fixes:
 * - Auto-arms 1.1x / -30deg / 1.2sat directly inside drawWithTilt() whenever a fresh multipack
 *   ImageEngine renders while display is OFF or AOD_WITHOUT_WALLPAPER, eliminating the 1.0x -> 1.1x
 *   zoom-in bounce ("들썩임") on wake.
 * - Never blits stale mCachedBitmap in pauseAndResetOnMain(true) and guards all callbacks with
 *   mDestroyed + mEpoch so a destroyed previous multipack engine can never flash the old wallpaper.
 * Boot #78 fixes:
 * - Restores full native QHD+ resolution for the tilt animation cache (eliminates blurry 900px
 *   downscaling when tilting left/right while keeping zero-decode GPU blits & Boot #74/#75 fixes).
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
    // Boot #87: Cross-engine handoff so even if MultipackEngine swaps ImageEngine during
    // a quick Normal-AOD sleep -> immediate wake (while displayState is already ON),
    // the newly attached ImageEngine STILL renders frame 1 at 1.1x and runs the zoom-out!
    private static volatile boolean sPendingNonWallpaperEnter = false;

    private final f mEngine;
    private final Context mContext;
    private final Handler mMainHandler = new Handler(Looper.getMainLooper());
    private final SensorManager mSensorManager;
    private final Sensor mGyroSensor;
    private final boolean mUsingInterruptGyro;

    private volatile boolean mDestroyed = false;
    private volatile boolean mTiltEnabled = false;
    private volatile boolean mVisible = false;
    private volatile boolean mDisplayOn = true;
    private volatile boolean mArmedEnterAnim = false;
    private volatile boolean mEnterRunning = false;
    private volatile int mEpoch = 0;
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

    // Cached frame for zero-decode fast GPU tilt/zoom redraws
    private final Object mCacheLock = new Object();
    private Bitmap mCachedBitmap;
    private int mLastSrcIdentity = 0;
    private int mLastSrcGenId = -1;
    private float mCacheOffsetX = 0f;
    private float mCacheOffsetY = 0f;
    private final Matrix mCachedMatrix = new Matrix();

    private final Paint mTiltPaint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final ColorMatrix mColorMatrix = new ColorMatrix();
    private final float[] mHueMatArr = new float[25];
    private float mLastFilterHue = Float.NaN;
    private float mLastFilterSat = Float.NaN;
    private volatile Integer mDimColor = null;

    private final Runnable mResumeSensorTask = new Runnable() {
        @Override
        public void run() {
            if (!mDestroyed && mVisible && mDisplayOn && mTiltEnabled && !mEnterRunning) {
                resumeSensorOnMain();
            }
        }
    };

    private final Runnable mEnterFallbackTask = new Runnable() {
        @Override
        public void run() {
            if (mDestroyed) return;
            boolean dispOn = mDisplayOn || isStateOn(mEngine.getDisplayState());
            if (dispOn) mDisplayOn = true;
            if (mArmedEnterAnim && dispOn && mTiltEnabled && !mEnterRunning) {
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
        return h != null && !h.mDestroyed && h.mTiltEnabled;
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
            if (h.mDestroyed) {
                canvas.drawBitmap(bitmap, matrix, paint);
                return;
            }
            h.mTiltEnabled = true;
            h.mVisible = engine.isVisible();
            Object ds = engine.getDisplayState();
            h.mDisplayOn = isStateOn(ds);

            // CRITICAL (Boot #74): SwitchableWallpaperService destroys the old ImageEngine and
            // creates a brand-new ImageEngine for the next multipack image while display is OFF /
            // AOD_WITHOUT_WALLPAPER. Auto-arm and pre-stage 1.1x / -30deg / 1.2sat right here so
            // the hidden Surface ALREADY holds the NEW wallpaper zoomed-in before wake!
            if (isStateAodWithWallpaper(ds)) {
                sPendingNonWallpaperEnter = false;
                h.mArmedEnterAnim = false;
                h.mScale = 1.0f;
                h.mHue = 0f;
                h.mSaturation = 1.0f;
                h.mTiltScale = 0f;
            } else if (isStateNonWallpaperSleep(ds)) {
                sPendingNonWallpaperEnter = true;
                h.mArmedEnterAnim = true;
                h.mEnterRunning = false;
                h.mScale = ENTER_SCALE_START;
                h.mHue = ENTER_HUE_START;
                h.mSaturation = ENTER_SAT_START;
                h.mTiltScale = 0f;
            } else if ((h.mArmedEnterAnim || (h.mDisplayOn && sPendingNonWallpaperEnter)) && !h.mEnterRunning) {
                h.mArmedEnterAnim = true;
                h.mScale = ENTER_SCALE_START;
                h.mHue = ENTER_HUE_START;
                h.mSaturation = ENTER_SAT_START;
                h.mTiltScale = 0f;
            }

            h.refreshDimColor();
            h.updateCachedFrame(bitmap, matrix, canvas.getWidth(), canvas.getHeight());
            Bitmap drawBmp = bitmap;
            Matrix drawMat = matrix;
            if (canvas.isHardwareAccelerated()) {
                synchronized (h.mCacheLock) {
                    if (h.mCachedBitmap != null && !h.mCachedBitmap.isRecycled()) {
                        drawBmp = h.mCachedBitmap;
                        drawMat = h.mCachedMatrix;
                    }
                }
            }
            h.drawOnCanvas(canvas, drawBmp, drawMat);

            if (h.mVisible && h.mDisplayOn && !h.mEnterRunning) {
                if (h.mArmedEnterAnim || sPendingNonWallpaperEnter) {
                    h.mArmedEnterAnim = true;
                    if (Looper.myLooper() == Looper.getMainLooper()) {
                        h.startEnterAnimationOnMain();
                    } else {
                        h.mMainHandler.post(new Runnable() {
                            @Override
                            public void run() {
                                if (!h.mDestroyed && (h.mArmedEnterAnim || sPendingNonWallpaperEnter) && h.mVisible && h.mDisplayOn && h.mTiltEnabled && !h.mEnterRunning) {
                                    h.startEnterAnimationOnMain();
                                }
                            }
                        });
                    }
                } else if (!h.mSensorRegistered) {
                    h.scheduleResumeSensor(200L);
                }
            } else if (h.mDisplayOn && !h.mVisible && (h.mArmedEnterAnim || sPendingNonWallpaperEnter) && !h.mEnterRunning) {
                h.mArmedEnterAnim = true;
                h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
                h.mMainHandler.postDelayed(h.mEnterFallbackTask, 80L);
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
        if (h.mDestroyed) return;
        h.mTiltEnabled = true;
        h.mVisible = visible;
        Object ds = engine.getDisplayState();
        h.mDisplayOn = isStateOn(ds);
        if (visible) {
            h.refreshDimColor();
        }

        if (visible && h.mDisplayOn) {
            if (h.mArmedEnterAnim || (sPendingNonWallpaperEnter && !h.mEnterRunning)) {
                h.mArmedEnterAnim = true;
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
                            if (!h.mDestroyed && (h.mArmedEnterAnim || sPendingNonWallpaperEnter) && h.mVisible && h.mDisplayOn && h.mTiltEnabled && !h.mEnterRunning) {
                                h.startEnterAnimationOnMain();
                            }
                        }
                    });
                }
            } else if (!h.mEnterRunning) {
                h.scheduleResumeSensor(260L);
            }
        } else if (visible && (h.mArmedEnterAnim || sPendingNonWallpaperEnter) && !h.mDisplayOn) {
            h.mArmedEnterAnim = true;
            h.mScale = ENTER_SCALE_START;
            h.mHue = ENTER_HUE_START;
            h.mSaturation = ENTER_SAT_START;
            h.mTiltScale = 0f;
            h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
            h.mMainHandler.postDelayed(h.mEnterFallbackTask, 120L);
        } else if (!visible) {
            if (h.mEnterRunning && (SystemClock.uptimeMillis() - h.mEnterStartMs) < 250L && !isStateAodWithWallpaper(ds)) {
                sPendingNonWallpaperEnter = true;
                h.mArmedEnterAnim = true;
            }
            boolean keepPreStaged = (h.mArmedEnterAnim || sPendingNonWallpaperEnter) && !isStateAodWithWallpaper(ds);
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
        if (h.mDestroyed) return;

        if (isStateNonWallpaperSleep(newState)) {
            // Entering OFF or AOD_WITHOUT_WALLPAPER (NOT Full-Screen AOD):
            // Arm both instance & static cross-engine flag so even a freshly swapped ImageEngine
            // that finishes decoding after wake STILL executes the 1.1x -> 1.0x zoom-out!
            sPendingNonWallpaperEnter = true;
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
            sPendingNonWallpaperEnter = false;
            h.mDisplayOn = false;
            h.mArmedEnterAnim = false;
            h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
            final boolean wasZoomed = (Math.abs(h.mScale - 1.0f) > 0.005f || Math.abs(h.mHue) > 0.5f);
            h.pauseAndResetOnMain(false);
            if (wasZoomed) {
                final BeyondXUnifiedTiltHelper ref = h;
                final int epochSnap = h.mEpoch;
                h.mMainHandler.post(new Runnable() {
                    @Override
                    public void run() {
                        if (!ref.mDestroyed && ref.mEpoch == epochSnap && !ref.mDisplayOn) {
                            ref.redrawCachedFrameForce();
                        }
                    }
                });
            }
            return;
        }

        if (isStateOn(newState)) {
            h.mDisplayOn = true;
            h.refreshDimColor();
            if (isStateAodWithWallpaper(oldState)) {
                sPendingNonWallpaperEnter = false;
                h.mArmedEnterAnim = false;
                h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
                h.mScale = 1.0f;
                h.mHue = 0f;
                h.mSaturation = 1.0f;
                if (h.mVisible && h.mTiltEnabled) {
                    h.scheduleResumeSensor(280L);
                }
            } else if (isStateNonWallpaperSleep(oldState) || h.mArmedEnterAnim || sPendingNonWallpaperEnter) {
                h.mArmedEnterAnim = true;
                h.mScale = ENTER_SCALE_START;
                h.mHue = ENTER_HUE_START;
                h.mSaturation = ENTER_SAT_START;
                h.mTiltScale = 0f;
                if ((h.mVisible || engine.isVisible()) && h.mTiltEnabled) {
                    h.mVisible = true;
                    h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
                    if (Looper.myLooper() == Looper.getMainLooper()) {
                        h.startEnterAnimationOnMain();
                    } else {
                        final BeyondXUnifiedTiltHelper ref = h;
                        h.mMainHandler.post(new Runnable() {
                            @Override
                            public void run() {
                                if (!ref.mDestroyed && (ref.mArmedEnterAnim || sPendingNonWallpaperEnter) && ref.mVisible && ref.mDisplayOn && ref.mTiltEnabled && !ref.mEnterRunning) {
                                    ref.startEnterAnimationOnMain();
                                }
                            }
                        });
                    }
                } else {
                    h.mMainHandler.removeCallbacks(h.mEnterFallbackTask);
                    h.mMainHandler.postDelayed(h.mEnterFallbackTask, 80L);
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
            h.mDestroyed = true;
            h.disableAndClearCache();
        }
    }

    // =========================================================================
    // Frame Cache & GPU Blit (100% Native QHD+ Pixels, Lossless Viewport Crop +
    // GPU-Resident Bitmap.Config.HARDWARE AFBC Texture — ZERO Downscaling!)
    // =========================================================================

    private void updateCachedFrame(Bitmap src, Matrix matrix, int canvasW, int canvasH) {
        synchronized (mCacheLock) {
            int id = System.identityHashCode(src);
            int gen = src.getGenerationId();
            if (mCachedBitmap == null || mCachedBitmap.isRecycled()
                    || id != mLastSrcIdentity || gen != mLastSrcGenId) {
                Bitmap copy = null;
                float offX = 0f;
                float offY = 0f;
                try {
                    int sw = src.getWidth();
                    int sh = src.getHeight();
                    Bitmap work = src;
                    boolean needRecycleWork = false;
                    // Losslessly trim ONLY invisible off-screen horizontal/vertical margins
                    // (1:1 exact source pixels, zero resampling/downscaling!)
                    if (matrix != null && canvasW > 0 && canvasH > 0 && sw > 0 && sh > 0) {
                        Matrix inv = new Matrix();
                        if (matrix.invert(inv)) {
                            float pad = Math.max(canvasW, canvasH) * 0.12f;
                            RectF vis = new RectF(-pad, -pad, canvasW + pad, canvasH + pad);
                            inv.mapRect(vis);
                            int cx = Math.max(0, (int) Math.floor(vis.left));
                            int cy = Math.max(0, (int) Math.floor(vis.top));
                            int cr = Math.min(sw, (int) Math.ceil(vis.right));
                            int cb = Math.min(sh, (int) Math.ceil(vis.bottom));
                            int cw = cr - cx;
                            int ch = cb - cy;
                            if (cw > 64 && ch > 64 && ((long) cw * ch) < ((long) sw * sh * 85L / 100L)) {
                                work = Bitmap.createBitmap(src, cx, cy, cw, ch);
                                needRecycleWork = (work != src);
                                offX = cx;
                                offY = cy;
                            }
                        }
                    }
                    // Promote to GPU-resident HARDWARE bitmap (AFBC VRAM, zero per-frame CPU->GPU upload!)
                    try {
                        copy = work.copy(Bitmap.Config.HARDWARE, false);
                    } catch (Throwable ignored) {
                        copy = null;
                    }
                    if (copy == null) {
                        Bitmap.Config cfg = work.getConfig();
                        if (cfg == null || cfg == Bitmap.Config.HARDWARE) {
                            cfg = Bitmap.Config.ARGB_8888;
                        }
                        copy = work.copy(cfg, false);
                    }
                    if (needRecycleWork && work != null && work != copy && !work.isRecycled()) {
                        work.recycle();
                    }
                } catch (Throwable t) {
                    Log.w(TAG, "Failed copying tilt cache bitmap", t);
                }
                if (copy != null) {
                    // Never manually recycle() HARDWARE bitmaps (RenderThread / doFrame may still
                    // hold an async DisplayList reference); let NativeAllocationRegistry free VRAM safely.
                    mCachedBitmap = copy;
                    mCacheOffsetX = offX;
                    mCacheOffsetY = offY;
                    mLastSrcIdentity = id;
                    mLastSrcGenId = gen;
                }
            }
            if (matrix != null) {
                mCachedMatrix.set(matrix);
            } else {
                mCachedMatrix.reset();
            }
            if (mCacheOffsetX != 0f || mCacheOffsetY != 0f) {
                mCachedMatrix.preTranslate(mCacheOffsetX, mCacheOffsetY);
            }
        }
    }

    private void disableAndClearCache() {
        mTiltEnabled = false;
        mArmedEnterAnim = false;
        mEnterRunning = false;
        mEpoch++;
        mMainHandler.removeCallbacks(mResumeSensorTask);
        mMainHandler.removeCallbacks(mEnterFallbackTask);
        pauseAndResetOnMain(false);
        synchronized (mCacheLock) {
            // Release reference without manual recycle() so in-flight RenderThread/doFrame draws
            // never hit libhwui fatal "cannot access an invalid/free'd bitmap here!".
            mCachedBitmap = null;
            mLastSrcIdentity = 0;
            mLastSrcGenId = -1;
            mCacheOffsetX = 0f;
            mCacheOffsetY = 0f;
        }
    }

    private void refreshDimColor() {
        try {
            mDimColor = mEngine.f(mEngine.getSourceWhich());
        } catch (Throwable ignored) {
            mDimColor = null;
        }
    }

    private void drawOnCanvas(Canvas canvas, Bitmap bmp, Matrix matrix) {
        if (canvas == null || bmp == null || bmp.isRecycled()) return;
        float tilt = mTiltScale;
        float hue = mHue;
        float scale = mScale;
        float sat = mSaturation;
        boolean hasScale = Math.abs(scale - 1.0f) >= 0.0005f;
        boolean hasTilt = Math.abs(tilt) >= 0.0005f;
        boolean hasColor = Math.abs(hue) >= 0.05f || Math.abs(sat - 1.0f) >= 0.002f;

        if (hasColor) {
            updateColorFilterIfNeeded(hue, sat);
        } else if (mLastFilterHue != 0f || mLastFilterSat != 1.0f) {
            mTiltPaint.setColorFilter(null);
            mLastFilterHue = 0f;
            mLastFilterSat = 1.0f;
        }

        if (!hasScale && !hasTilt) {
            canvas.drawBitmap(bmp, matrix, mTiltPaint);
        } else {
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
            canvas.drawBitmap(bmp, matrix, mTiltPaint);
            canvas.restore();
        }

        // Preserve Samsung Dark Mode wallpaper dim overlay (i3/f;->f(I)) identically on both
        // initial render and gyro tilt / enter zoom-out redraws (eliminates brightness jump!)
        Integer dim = mDimColor;
        if (dim != null) {
            canvas.drawColor(dim.intValue(), PorterDuff.Mode.SRC_OVER);
        }
    }

    private void redrawCachedFrame() {
        if (mDestroyed || !mVisible || !mDisplayOn || !mTiltEnabled) return;
        redrawCachedFrameForce();
    }

    private void redrawCachedFrameForce() {
        if (mDestroyed || !mTiltEnabled) return;
        Bitmap bmp;
        Matrix mat;
        synchronized (mCacheLock) {
            if (mCachedBitmap == null || mCachedBitmap.isRecycled()) return;
            bmp = mCachedBitmap;
            mat = new Matrix(mCachedMatrix);
        }

        synchronized (mEngine.e) {
            if (mDestroyed || !mEngine.g()) return;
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
                drawOnCanvas(canvas, bmp, mat);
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
        if (mDestroyed) return;
        mEpoch++;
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

        sPendingNonWallpaperEnter = false;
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
        if (mDestroyed) return;
        mMainHandler.removeCallbacks(mResumeSensorTask);
        mMainHandler.postDelayed(mResumeSensorTask, delayMs);
    }

    private void resumeSensorOnMain() {
        if (mDestroyed || mSensorRegistered || mSensorManager == null || mGyroSensor == null || mEnterRunning) return;
        mSensorRegistered = true;
        mLastStdGyroNs = 0L;
        mTotalRotation = 0f;
        mMaxRotation = 0f;
        mSensorManager.registerListener(this, mGyroSensor, SensorManager.SENSOR_DELAY_UI);
    }

    private void pauseAndResetOnMain(final boolean preStageEnter) {
        final int myEpoch = ++mEpoch;
        mMainHandler.removeCallbacks(mResumeSensorTask);
        mMainHandler.post(new Runnable() {
            @Override
            public void run() {
                if (myEpoch != mEpoch) return;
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
                    // Arm 1.1x state ONLY — do NOT blit the old cached bitmap onto the Surface,
                    // preventing any flash of the previous multipack wallpaper on next wake!
                    mScale = ENTER_SCALE_START;
                    mHue = ENTER_HUE_START;
                    mSaturation = ENTER_SAT_START;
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
        if (mDestroyed || !mVisible || !mDisplayOn || !mSensorRegistered || !mTiltEnabled || mEnterRunning) return;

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
        if (mDestroyed || !mVisible || !mDisplayOn || !mTiltEnabled) {
            mEnterRunning = false;
            return;
        }

        if (mEnterRunning) {
            long elapsed = SystemClock.uptimeMillis() - mEnterStartMs;
            float rawT = (elapsed <= 0L) ? 0f : Math.min(1.0f, elapsed / (float) ENTER_DURATION_MS);
            float t = BASE_INTERPOLATOR.getInterpolation(rawT);
            boolean done = (rawT >= 1.0f || t >= 0.985f);

            if (done) {
                mScale = ENTER_SCALE_END;
                mHue = ENTER_HUE_END;
                mSaturation = ENTER_SAT_END;
            } else {
                mScale = ENTER_SCALE_START + (ENTER_SCALE_END - ENTER_SCALE_START) * t;
                mHue = ENTER_HUE_START + (ENTER_HUE_END - ENTER_HUE_START) * t;
                mSaturation = ENTER_SAT_START + (ENTER_SAT_END - ENTER_SAT_START) * t;
            }

            redrawCachedFrame();

            if (!done) {
                mFrameScheduled = true;
                Choreographer.getInstance().postFrameCallback(this);
            } else {
                mEnterRunning = false;
                Log.i(TAG, "enterAnimation complete -> resuming horizontal gyro");
                resumeSensorOnMain();
            }
            return;
        }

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
