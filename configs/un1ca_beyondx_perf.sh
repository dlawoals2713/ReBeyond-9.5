#!/system/bin/sh
# BeyondX Post-Boot Smoothness + Anti-Refresh + Core UI AOT Compiler (Boot #46)
MODE="${1:-auto}"

if [ "$MODE" = "restart_sysui" ]; then
    /system/bin/cmd activity crash --user 0 com.android.systemui >/dev/null 2>&1 || true
    exit 0
fi

apply_keep_apps() {
    KEEP=$(getprop persist.sys.beyondx.keep_apps)
    if [ "$KEEP" = "0" ]; then
        device_config put activity_manager max_cached_processes 32 >/dev/null 2>&1 || true
        device_config put activity_manager use_compaction true >/dev/null 2>&1 || true
    else
        device_config put activity_manager max_cached_processes 64 >/dev/null 2>&1 || true
        device_config put activity_manager use_compaction false >/dev/null 2>&1 || true
    fi
}

apply_keep_apps
if [ "$MODE" = "keep_apps" ]; then
    exit 0
fi

STAMP_FILE=/data/local/tmp/.beyondx_aot_stamp_b60
FW_SIG=$(ls -l     /system/framework/framework.jar     /system/framework/services.jar     /system/system_ext/priv-app/SystemUI/SystemUI.apk     /system/priv-app/BeyondXRomSettings/BeyondXRomSettings.apk 2>/dev/null | cksum)

if [ "$MODE" != "force" ] && [ -f "$STAMP_FILE" ] && [ "$(cat "$STAMP_FILE" 2>/dev/null)" = "$FW_SIG" ]; then
    exit 0
fi

if [ "$MODE" = "auto" ]; then
    sleep 12
fi
log -t beyondx_perf "Starting BeyondX Core UI AOT speed compilation (mode=$MODE)..."

for pkg in     com.android.systemui     com.sec.android.app.launcher     com.android.settings     com.samsung.android.honeyboard     com.samsung.android.app.aodservice     com.samsung.android.app.dressroom     com.sec.android.gallery3d     com.sec.android.app.camera     com.beyondx.romsettings     com.samsung.android.incallui     com.samsung.android.messaging     com.sec.android.app.myfiles     com.samsung.android.lool     com.samsung.android.biometrics.app.setting     com.samsung.android.sidegesturepad; do
    cmd package compile -m speed -f "$pkg" >/dev/null 2>&1 || true
done

for pkg in     com.sec.android.app.samsungapps     com.sec.android.app.vepreload     com.sec.android.mimage.photoretouching     com.samsung.android.smartsuggestions     com.samsung.android.app.smartcapture     com.sec.android.app.sbrowser     com.google.android.gms     com.samsung.android.calendar     com.sec.android.app.clockpackage     com.samsung.android.dialer     com.samsung.android.app.cocktailbarservice; do
    cmd package compile -m speed-profile -f "$pkg" >/dev/null 2>&1 || true
done

echo "$FW_SIG" > "$STAMP_FILE" 2>/dev/null || true
log -t beyondx_perf "BeyondX Core UI AOT compilation complete!"
exit 0
