package com.android.systemui.wallpaper.engines;

import android.content.Context;
import android.view.SurfaceHolder;

/** Compile-only stub matching One UI 9.5 SystemUI WallpaperEngine. */
public abstract class WallpaperEngine {
    public final Context getAppContext() { return null; }
    public final int getWhich() { return 0; }
    public final boolean isVisible() { return false; }
    public final SurfaceHolder getSurfaceHolder() { return null; }
}
