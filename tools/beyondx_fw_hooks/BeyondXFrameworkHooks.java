package com.beyondx.fw;

import android.content.Context;
import android.os.Build;
import android.util.Log;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

/**
 * BeyondX Framework Hooks (loaded in framework.jar classes8.dex):
 *   1. Live Punch-Hole VI style override via SemFloatingFeature.getString()
 *      persist.sys.beyondx.punchhole_vi: "bx" (default S10 5G pill) | "circle" | "off"
 *   2. Google Photos Unlimited Original Quality Backup spoof (Pixel XL / marlin)
 *      persist.sys.beyondx.spoof_gphotos: "1" -> spoof Build.* + Pixel features
 *   3. Game High-FPS / Device Model Spoofing (ASUS ROG Phone 8 Pro)
 *      persist.sys.beyondx.spoof_games: "1" -> spoof Build.* for 30+ major games
 */
public final class BeyondXFrameworkHooks {
    private static final String TAG = "BeyondXFwHooks";
    private static final String PUNCHHOLE_KEY = "SEC_FLOATING_FEATURE_LOCKSCREEN_CONFIG_PUNCHHOLE_VI";
    private static final String PUNCHHOLE_CIRCLE = "face,pos:0.8176:0.0281,size:0.2546:0.0571,type:circle";

    private static volatile boolean sIsGooglePhotosSpoof = false;

    private static final Set<String> HIGH_FPS_GAMES = new HashSet<>(Arrays.asList(
        "com.tencent.ig",
        "com.pubg.krmobile",
        "com.pubg.imobile",
        "com.rekoo.pubgm",
        "com.vng.pubgmobile",
        "com.pubg.newstate",
        "com.activision.callofduty.shooter",
        "com.garena.game.codm",
        "com.tencent.tmgp.kr.codm",
        "com.miHoYo.GenshinImpact",
        "com.HoYoverse.hkrpgoversea",
        "com.HoYoverse.Nap",
        "com.kurogame.wutheringwaves.global",
        "com.mobile.legends",
        "com.riotgames.league.wildrift",
        "com.riotgames.league.teamfighttactics",
        "com.epicgames.fortnite",
        "com.dts.freefireth",
        "com.dts.freefiremax",
        "com.gameloft.android.ANMP.GloftA9HM",
        "com.supercell.brawlstars",
        "com.supercell.clashofclans",
        "com.supercell.clashroyale",
        "com.roblox.client",
        "com.mojang.minecraftpe",
        "com.proximabeta.mf.uamo",
        "com.nexon.kartdrift",
        "com.nexon.bluearchive",
        "com.ea.gp.fifamobile",
        "com.ea.gp.apexlegendsmobilefps",
        "com.pearlabyss.blackdesertm.gl",
        "com.pearlabyss.blackdesertm",
        "com.netmarble.sololv",
        "com.kakaogames.odin"
    ));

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

    private static void setBuildField(String fieldName, String value) {
        try {
            Field f = Build.class.getDeclaredField(fieldName);
            f.setAccessible(true);
            f.set(null, value);
        } catch (Throwable ignored) {}
    }

    private static void setBuildVersionInt(String fieldName, int value) {
        try {
            Field f = Build.VERSION.class.getDeclaredField(fieldName);
            f.setAccessible(true);
            f.setInt(null, value);
        } catch (Throwable ignored) {}
    }

    public static void init(Context ctx) {
        if (ctx == null) return;
        try {
            String pkg = ctx.getPackageName();
            if (pkg == null || pkg.isEmpty()) return;

            // Linux 4.14 compatibility: Android 17 Chrome defaults to NativeOnlySandboxedProcessService
            // (zygote_next) when Build.VERSION.SDK_INT >= 37. Presenting SDK 36 to Chromium processes
            // cleanly selects standard SandboxedProcessService on zygote64 with full sandboxing.
            if ("com.android.chrome".equals(pkg)
                    || pkg.startsWith("com.chrome.")
                    || "com.google.android.webview".equals(pkg)) {
                setBuildVersionInt("SDK_INT", 36);
                setBuildVersionInt("SDK_INT_FULL", 3600000);
                Log.i(TAG, "Applied Linux 4.14 SDK_INT=36 compatibility for " + pkg);
            }

            if ("com.google.android.apps.photos".equals(pkg)) {
                if ("1".equals(getProp("persist.sys.beyondx.spoof_gphotos", "0"))) {
                    sIsGooglePhotosSpoof = true;
                    setBuildField("BRAND", "google");
                    setBuildField("MANUFACTURER", "Google");
                    setBuildField("DEVICE", "marlin");
                    setBuildField("PRODUCT", "marlin");
                    setBuildField("MODEL", "Pixel XL");
                    setBuildField("FINGERPRINT", "google/marlin/marlin:10/QP1A.191005.007.A3/5972272:user/release-keys");
                    Log.i(TAG, "Spoofed Google Photos as Pixel XL (unlimited original backup)");
                }
            } else if (HIGH_FPS_GAMES.contains(pkg)) {
                if ("1".equals(getProp("persist.sys.beyondx.spoof_games", "0"))) {
                    setBuildField("BRAND", "asus");
                    setBuildField("MANUFACTURER", "asus");
                    setBuildField("DEVICE", "AI2401");
                    setBuildField("PRODUCT", "WW_AI2401");
                    setBuildField("MODEL", "ASUS_AI2401");
                    Log.i(TAG, "Spoofed game " + pkg + " as ASUS_AI2401 (ROG Phone 8 Pro high-FPS)");
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "init error: " + t.getMessage());
        }
    }

    /**
     * Hooked from SemFloatingFeature.getString(String).
     * Returns non-null override string, or null to fall through to XML value.
     */
    public static String overrideFloatingFeature(String tag) {
        if (!PUNCHHOLE_KEY.equals(tag)) {
            return null;
        }
        String mode = getProp("persist.sys.beyondx.punchhole_vi", "bx");
        if ("circle".equals(mode)) {
            return PUNCHHOLE_CIRCLE;
        }
        if ("off".equals(mode)) {
            return "";
        }
        return null; // "bx" -> use genuine S10 5G pill from floating_feature.xml
    }

    /**
     * Hooked from ApplicationPackageManager.hasSystemFeature(String, int).
     * Returns: -1 = pass through, 0 = false, 1 = true.
     */
    public static int overrideSystemFeature(String name) {
        if (!sIsGooglePhotosSpoof || name == null) {
            return -1;
        }
        if (name.contains("NEXUS_PRELOAD") || name.contains("nexus_preload")
                || name.equals("com.google.android.feature.GOOGLE_EXPERIENCE")) {
            return 1;
        }
        if (name.startsWith("com.google.android.apps.photos.PIXEL_201")
                || name.startsWith("com.google.android.apps.photos.PIXEL_202")
                || name.startsWith("com.google.android.feature.PIXEL_201")
                || name.startsWith("com.google.android.feature.PIXEL_202")) {
            return 0;
        }
        return -1;
    }
}
