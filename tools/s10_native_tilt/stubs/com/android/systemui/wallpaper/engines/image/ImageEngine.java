package com.android.systemui.wallpaper.engines.image;

import android.app.WallpaperManager;
import android.view.SurfaceHolder;
import com.android.systemui.wallpaper.engines.WallpaperEngine;

/** Compile-only stub matching One UI 9.5 SystemUI ImageEngine. */
public class ImageEngine extends WallpaperEngine {
    public SurfaceHolder mSurfaceHolder;
    public final Object mSurfaceLock = new Object();
    public WallpaperManager mWallpaperManager;
    public final boolean isSurfaceCreated() { return false; }
}
