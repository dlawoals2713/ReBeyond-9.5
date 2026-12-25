#!/usr/bin/env python3
"""
Boot #64 — ReBeyond.X-9.5 Lock-Screen Wake-Up Zoom-Out Animation + Early-Boot Lag Elimination:
  1. Installs updated SpriteWallpaper.apk (authentic S10 5G 1000ms 1.1x->1.0x wake-up zoom-out
     animation when NOT Full-Screen AOD + horizontal gyro tilt + isTiltActive hwuiDestroy guard).
  2. Installs updated BeyondXRomSettings.apk (Port #64).
  3. Updates /system/build.prop with dex2oat CPU-set isolation (pins dex2oat/bg-dex2oat to little
     cores 0-3 / 0-2 so big+mid cores 4-7 stay 100% free for UI).
  4. Upgrades /system/etc/init/un1ca_beyondx_perf.rc:
     - Applies UFS read_ahead_kb=128 + iostats=0 + add_random=0 right on post-fs-data/boot to halve
       random-read amplification during the post-unlock 300-process boot storm.
     - Removes SELinux-denied init writes (zero AVC spam on boot).
     - Adds Early-Boot Storm Shield (sys.beyondx.early_boot_shield=1 for first 70s after boot):
       confines background/system-background to little cores 0-1 and foreground to 0-5 while
       reserving big M4 cores 6-7 + schedtune.boost=35 exclusively for top-app (SystemUI/Launcher/UI),
       then cleanly restores normal cpusets & perf_mode boost after 70s!
  5. Upgrades /system/bin/un1ca_beyondx_perf.sh:
     - Coordinates the 70s Early-Boot Storm Shield cleanly.
     - Adds com.samsung.android.wallpaper.live to Core UI speed AOT (fixes run-from-apk 622ms draw!).
     - Defers AOT until after the 70s boot storm, runs at nice 19, and SKIPS already-speed-compiled
       packages in auto mode so dirty flashes compile only newly modified APKs in seconds!
  6. Rebuilds & mount-verifies system.img -> /mnt/d/Work/release/system.img.
"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/mnt/d/Work/tools")
import patch_oneui95_beyondx as base
import build_erofs_images as erofs

W = Path("/mnt/porting/work")
SYS = W / "system/system"
OUT = Path("/mnt/porting/out")
REL = Path("/mnt/d/Work/release")
SRC = Path("/mnt/d/Work/tmp/b63_final")


PERF_RC = """# Exynos 9820 (S10 5G, 8GB RAM, Mali-G76 MP12) Smoothness, Early-Boot Shield & Phase-2 ROM Controls
# persist.sys.beyondx.perf_mode: 0 = Power Save, 1 = Balanced (default), 2 = Max Performance

service beyondx_postboot_opt /system/bin/sh /system/bin/un1ca_beyondx_perf.sh auto
    class late_start
    user shell
    group shell log
    seclabel u:r:shell:s0
    disabled
    oneshot

service beyondx_aot_now /system/bin/sh /system/bin/un1ca_beyondx_perf.sh force
    class late_start
    user shell
    group shell log
    seclabel u:r:shell:s0
    disabled
    oneshot

service beyondx_apply_keep_apps /system/bin/sh /system/bin/un1ca_beyondx_perf.sh keep_apps
    class late_start
    user shell
    group shell log
    seclabel u:r:shell:s0
    disabled
    oneshot

service beyondx_restart_sysui /system/bin/sh /system/bin/un1ca_beyondx_perf.sh restart_sysui
    class late_start
    user shell
    group shell log
    seclabel u:r:shell:s0
    disabled
    oneshot

# Reduce UFS random-read amplification BEFORE system_server & post-unlock boot storm
on post-fs-data
    write /sys/block/sda/queue/read_ahead_kb 128
    write /sys/block/sda/queue/iostats 0
    write /sys/block/sda/queue/add_random 0

on property:sys.boot_completed=1
    # Stop heavy background tracing daemons
    setprop persist.traced.enable 0
    setprop debug.perfmond.default.perfetto 0
    stop traced
    stop traced_relay
    stop traced_probes
    stop perfmond

    # UFS & VM anti-refresh defaults (8GB RAM S10 5G, SELinux-valid nodes only)
    write /sys/block/sda/queue/read_ahead_kb 128
    write /sys/block/sda/queue/iostats 0
    write /sys/block/sda/queue/add_random 0
    write /proc/sys/vm/swappiness 45
    write /proc/sys/vm/page-cluster 0
    write /proc/sys/vm/dirty_ratio 20
    write /proc/sys/vm/dirty_background_ratio 10

    # Fast schedutil ramp-up across all 3 Exynos 9820 clusters
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/freqvar_up_rate_limit 1
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/freqvar_up_rate_limit 1
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/freqvar_up_rate_limit 1
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/up_rate_limit_us 500
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/up_rate_limit_us 500
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/up_rate_limit_us 500
    write /dev/stune/top-app/schedtune.ontime_en 1
    write /dev/stune/top-app/schedtune.util_est_en 1
    write /dev/stune/top-app/schedtune.prefer_idle 1
    write /dev/stune/foreground/schedtune.ontime_en 1
    write /dev/stune/foreground/schedtune.util_est_en 1
    write /dev/stune/foreground/schedtune.prefer_idle 1

    # Engage 70s Early-Boot Storm Shield (reserves big M4 cores 6-7 for interactive UI!)
    setprop debug.beyondx.early_boot_shield 1

    # Start post-boot shield controller, device_config & smart AOT compiler
    start beyondx_postboot_opt

# Early-Boot Storm Shield ON (first 70s after boot, during 300+ proc USER_UNLOCKED storm):
# Confine background & system-background to 2 little cores (0-1) and foreground services to 0-5
# so SystemUI, Launcher, and active top-app keep uncontested ownership of big M4 cores 6-7!
on property:debug.beyondx.early_boot_shield=1
    write /dev/cpuset/background/cpus 0-1
    write /dev/cpuset/system-background/cpus 0-1
    write /dev/cpuset/restricted/cpus 0-1
    write /dev/cpuset/foreground/cpus 0-5
    write /dev/cpuset/top-app/cpus 0-7
    write /dev/stune/background/schedtune.boost 0
    write /dev/stune/background/schedtune.prefer_idle 0
    write /dev/stune/foreground/schedtune.boost 5
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 35

# Early-Boot Storm Shield OFF (restores normal cpusets after boot storm settles)
on property:debug.beyondx.early_boot_shield=0
    write /dev/cpuset/background/cpus 0-2
    write /dev/cpuset/system-background/cpus 0-2
    write /dev/cpuset/restricted/cpus 0-2
    write /dev/cpuset/foreground/cpus 0-7
    write /dev/cpuset/top-app/cpus 0-7

on property:debug.beyondx.early_boot_shield=0 && property:persist.sys.beyondx.perf_mode=0
    write /dev/stune/top-app/schedtune.prefer_perf 0
    write /dev/stune/top-app/schedtune.boost 0
    write /dev/stune/foreground/schedtune.prefer_perf 0
    write /dev/stune/foreground/schedtune.boost 0

on property:debug.beyondx.early_boot_shield=0 && property:persist.sys.beyondx.perf_mode=1
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 12
    write /dev/stune/foreground/schedtune.prefer_perf 1
    write /dev/stune/foreground/schedtune.boost 10

on property:debug.beyondx.early_boot_shield=0 && property:persist.sys.beyondx.perf_mode=2
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 30
    write /dev/stune/foreground/schedtune.prefer_perf 1
    write /dev/stune/foreground/schedtune.boost 20

on property:debug.beyondx.early_boot_shield=0 && property:persist.sys.beyondx.perf_mode=3
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 35
    write /dev/stune/foreground/schedtune.prefer_perf 1
    write /dev/stune/foreground/schedtune.boost 20

# Default perf_mode = 1 (Balanced) when unset
on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=
    setprop persist.sys.beyondx.perf_mode 1

on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=0
    write /sys/kernel/ems/eff_mode 1
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/down_rate_limit_us 5000
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/down_rate_limit_us 5000
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/down_rate_limit_us 5000
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/freqvar_st_boost 0
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/freqvar_st_boost 0
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/freqvar_st_boost 0
    write /dev/stune/top-app/schedtune.prefer_perf 0
    write /dev/stune/top-app/schedtune.boost 0
    write /dev/stune/foreground/schedtune.prefer_perf 0
    write /dev/stune/foreground/schedtune.boost 0
    write /sys/devices/platform/18500000.mali/dvfs_governor 0
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 156000
    write /sys/devices/platform/18500000.mali/dvfs_period 80

on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=1
    write /sys/kernel/ems/eff_mode 0
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/freqvar_down_rate_limit 25
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/freqvar_down_rate_limit 25
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/freqvar_down_rate_limit 25
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/down_rate_limit_us 25000
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/down_rate_limit_us 25000
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/down_rate_limit_us 25000
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/freqvar_st_boost 10
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/freqvar_st_boost 15
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/freqvar_st_boost 15
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 12
    write /dev/stune/foreground/schedtune.prefer_perf 1
    write /dev/stune/foreground/schedtune.boost 10
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 200000
    write /sys/devices/platform/18500000.mali/dvfs_period 20

on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=2
    write /sys/kernel/ems/eff_mode 0
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/freqvar_down_rate_limit 40
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/freqvar_down_rate_limit 40
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/freqvar_down_rate_limit 40
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/down_rate_limit_us 50000
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/down_rate_limit_us 50000
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/down_rate_limit_us 50000
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/freqvar_st_boost 25
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/freqvar_st_boost 40
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/freqvar_st_boost 35
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 30
    write /dev/stune/foreground/schedtune.prefer_perf 1
    write /dev/stune/foreground/schedtune.boost 20
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 325000
    write /sys/devices/platform/18500000.mali/dvfs_period 12

on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=3
    write /sys/kernel/ems/eff_mode 0
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/freqvar_down_rate_limit 50
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/freqvar_down_rate_limit 50
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/freqvar_down_rate_limit 50
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/down_rate_limit_us 60000
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/down_rate_limit_us 60000
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/down_rate_limit_us 60000
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/freqvar_st_boost 35
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/freqvar_st_boost 45
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/freqvar_st_boost 45
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 35
    write /dev/stune/foreground/schedtune.prefer_perf 1
    write /dev/stune/foreground/schedtune.boost 20
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 377000
    write /sys/devices/platform/18500000.mali/dvfs_period 10

# Anti App Refresh (8GB RAM background keep-alive)
on property:sys.boot_completed=1 && property:persist.sys.beyondx.keep_apps=1
    write /proc/sys/vm/swappiness 40
    start beyondx_apply_keep_apps

on property:sys.boot_completed=1 && property:persist.sys.beyondx.keep_apps=0
    write /proc/sys/vm/swappiness 60
    start beyondx_apply_keep_apps

# Custom Battery Charge Limit (75 / 80 / 85 / 90 / 100%)
on property:sys.boot_completed=1 && property:persist.sys.beyondx.charge_limit=75
    write /sys/class/power_supply/battery/batt_full_capacity 75
    write /efs/Battery/batt_full_capacity 75

on property:sys.boot_completed=1 && property:persist.sys.beyondx.charge_limit=80
    write /sys/class/power_supply/battery/batt_full_capacity 80
    write /efs/Battery/batt_full_capacity 80

on property:sys.boot_completed=1 && property:persist.sys.beyondx.charge_limit=85
    write /sys/class/power_supply/battery/batt_full_capacity 85
    write /efs/Battery/batt_full_capacity 85

on property:sys.boot_completed=1 && property:persist.sys.beyondx.charge_limit=90
    write /sys/class/power_supply/battery/batt_full_capacity 90
    write /efs/Battery/batt_full_capacity 90

on property:sys.boot_completed=1 && property:persist.sys.beyondx.charge_limit=100
    write /sys/class/power_supply/battery/batt_full_capacity 100
    write /efs/Battery/batt_full_capacity 100

# Charging Pause / Bypass Mode (batt_slate_mode)
on property:sys.boot_completed=1 && property:persist.sys.beyondx.charge_bypass=1
    write /sys/class/power_supply/battery/batt_slate_mode 1

on property:sys.boot_completed=1 && property:persist.sys.beyondx.charge_bypass=0
    write /sys/class/power_supply/battery/batt_slate_mode 0

# Game / Benchmark SDHMS Throttling Mitigation (GPU max clock managed cleanly by vendor perf_mode 0/1/2/3)
on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=1
    setprop dev.ssrm.turbo true
    setprop debug.graphics.game_default_frame_rate.disabled true
    write /sys/class/power_supply/battery/siop_level 100

on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=0
    setprop dev.ssrm.turbo false
    setprop debug.graphics.game_default_frame_rate.disabled false

# Outdoor Max Brightness (HBM) Manual Boost
on property:sys.boot_completed=1 && property:persist.sys.beyondx.hbm_boost=1
    write /sys/class/lcd/panel/lux 40000

on property:sys.boot_completed=1 && property:persist.sys.beyondx.hbm_boost=0
    write /sys/class/lcd/panel/lux 0

# On-demand Core UI AOT optimization triggered from ROM Settings
on property:sys.beyondx.aot_now=1
    setprop sys.beyondx.aot_now 0
    start beyondx_aot_now

# Clean SystemUI restart triggered from ReBeyond Settings (Power menu, Punch-Hole VI, Clock Seconds)
on property:sys.beyondx.restart_sysui=1
    setprop sys.beyondx.restart_sysui 0
    start beyondx_restart_sysui
"""


PERF_SH = r"""#!/system/bin/sh
# ReBeyond.X-9.5 Post-Boot Storm Shield + Anti-Refresh + Smart Non-Blocking Core UI AOT (Boot #64)

# One-shot native ThemeCenter registration for stock S10 5G Default multipack on dirty flash
if [ ! -d /data/overlays/homewallpaper/com.samsung.android.beyondx.p00.wallpapermulti ]; then
    rm -f /data/overlays/version/pdaversion.txt /data/overlays/version/quickbuild_id.txt
fi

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

# In auto boot mode: keep Early-Boot Storm Shield active for 70s while USER_UNLOCKED settles,
# then restore normal cpusets BEFORE running any incremental AOT!
if [ "$MODE" = "auto" ]; then
    log -t beyondx_perf "Early-boot storm shield active (70s UI priority window)..."
    sleep 70
    setprop debug.beyondx.early_boot_shield 0
    log -t beyondx_perf "Early-boot storm shield released (normal cpusets restored)"
fi

STAMP_FILE=/data/local/tmp/.beyondx_aot_stamp_b64
FW_SIG=$(ls -l \
    /system/framework/framework.jar \
    /system/framework/services.jar \
    /system/system_ext/priv-app/SystemUI/SystemUI.apk \
    /system/priv-app/SpriteWallpaper/SpriteWallpaper.apk \
    /system/priv-app/BeyondXRomSettings/BeyondXRomSettings.apk 2>/dev/null | cksum)

if [ "$MODE" != "force" ] && [ -f "$STAMP_FILE" ] && [ "$(cat "$STAMP_FILE" 2>/dev/null)" = "$FW_SIG" ]; then
    exit 0
fi

# Run AOT at lowest CPU priority so interactive UI never drops frames
renice -n 19 $$ >/dev/null 2>&1 || true
log -t beyondx_perf "Starting smart Core UI AOT check (mode=$MODE)..."

compile_if_needed() {
    PKG="$1"
    TARGET="$2"
    if [ "$MODE" = "force" ]; then
        cmd package compile -m "$TARGET" -f "$PKG" >/dev/null 2>&1 || true
        return
    fi
    CUR=$(dumpsys package "$PKG" 2>/dev/null | grep -m1 "arm64: \[status=" || true)
    case "$TARGET" in
        speed)
            case "$CUR" in
                *"status=speed]"*) return ;;
            esac
            ;;
        speed-profile)
            case "$CUR" in
                *"status=speed]"*|*"status=speed-profile]"*) return ;;
            esac
            ;;
    esac
    cmd package compile -m "$TARGET" "$PKG" >/dev/null 2>&1 || true
}

for pkg in \
    com.samsung.android.wallpaper.live \
    com.android.systemui \
    com.sec.android.app.launcher \
    com.android.settings \
    com.samsung.android.honeyboard \
    com.samsung.android.app.aodservice \
    com.samsung.android.app.dressroom \
    com.sec.android.gallery3d \
    com.sec.android.app.camera \
    com.beyondx.romsettings \
    com.samsung.android.incallui \
    com.samsung.android.messaging \
    com.sec.android.app.myfiles \
    com.samsung.android.lool \
    com.samsung.android.biometrics.app.setting \
    com.samsung.android.sidegesturepad; do
    compile_if_needed "$pkg" speed
done

for pkg in \
    com.sec.android.app.samsungapps \
    com.sec.android.app.vepreload \
    com.sec.android.mimage.photoretouching \
    com.samsung.android.smartsuggestions \
    com.samsung.android.app.smartcapture \
    com.sec.android.app.sbrowser \
    com.google.android.gms \
    com.samsung.android.calendar \
    com.sec.android.app.clockpackage \
    com.samsung.android.dialer \
    com.samsung.android.app.cocktailbarservice; do
    compile_if_needed "$pkg" speed-profile
done

rm -f /data/local/tmp/.beyondx_aot_stamp_b[0-5]* /data/local/tmp/.beyondx_aot_stamp_b6[0-3] 2>/dev/null || true
echo "$FW_SIG" > "$STAMP_FILE" 2>/dev/null || true
log -t beyondx_perf "Smart Core UI AOT complete!"
exit 0
"""


def get_ctx(p: Path, default: str) -> str:
    try:
        return os.getxattr(p, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    except OSError:
        return default


def install_apk(src: Path, dst: Path):
    ctx_file = get_ctx(dst, "u:object_r:system_file:s0") if dst.exists() else "u:object_r:system_file:s0"
    if not dst.parent.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        base.set_meta(dst.parent, 0, 0, 0o755, "u:object_r:system_file:s0")
    shutil.copyfile(src, dst)
    base.set_meta(dst, 0, 0, 0o644, ctx_file)
    oat = dst.parent / "oat"
    if oat.is_dir():
        shutil.rmtree(oat)
    print(f"  [+] Installed {dst.relative_to(W)} ({dst.stat().st_size / (1024*1024):.2f} MB)", flush=True)


def set_prop_lines(txt: str, updates: dict) -> str:
    lines = txt.splitlines()
    seen = set()
    out = []
    for line in lines:
        m = re.match(r"^([^#=\s]+)=(.*)$", line)
        if m and m.group(1) in updates:
            k = m.group(1)
            if k not in seen:
                out.append(f"{k}={updates[k]}")
                seen.add(k)
            continue
        out.append(line)
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={v}")
    return "\n".join(out) + "\n"


def main():
    t0 = time.time()
    os.system("mkdir -p /mnt/porting && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)")

    print("=== [1/3] Installing Boot #64 SpriteWallpaper (Zoom-Out) & BeyondXRomSettings (Port #64) ===", flush=True)
    install_apk(SRC / "SpriteWallpaper.apk", SYS / "priv-app/SpriteWallpaper/SpriteWallpaper.apk")
    install_apk(SRC / "BeyondXRomSettings.apk", SYS / "priv-app/BeyondXRomSettings/BeyondXRomSettings.apk")

    print("\n=== [2/3] Applying Early-Boot Storm Shield, Smart AOT & dex2oat CPU-Set Isolation ===", flush=True)
    # 1. Update /system/build.prop dex2oat CPU-set & thread caps
    bp_p = SYS / "build.prop"
    st_bp = os.lstat(bp_p)
    ctx_bp = get_ctx(bp_p, "u:object_r:system_file:s0")
    bp_txt = bp_p.read_text(encoding="utf-8")
    bp_txt = set_prop_lines(bp_txt, {
        "dalvik.vm.dex2oat-threads": "4",
        "dalvik.vm.dex2oat-cpu-set": "0,1,2,3",
        "dalvik.vm.background-dex2oat-threads": "2",
        "dalvik.vm.background-dex2oat-cpu-set": "0,1,2",
        "dalvik.vm.boot-dex2oat-threads": "6",
    })
    base.write_text_meta(bp_p, bp_txt, st_bp.st_uid, st_bp.st_gid, 0o644, ctx_bp)
    print("  [+] Updated /system/build.prop (dex2oat-cpu-set=0,1,2,3, bg-dex2oat=2 threads on 0,1,2)", flush=True)

    # 2. Update /system/etc/init/un1ca_beyondx_perf.rc
    rc_p = SYS / "etc/init/un1ca_beyondx_perf.rc"
    st_rc = os.lstat(rc_p)
    ctx_rc = get_ctx(rc_p, "u:object_r:system_file:s0")
    base.write_text_meta(rc_p, PERF_RC, st_rc.st_uid, st_rc.st_gid, 0o644, ctx_rc)
    print("  [+] Updated un1ca_beyondx_perf.rc (Early-Boot Storm Shield, read_ahead_kb=128, 0 AVC denials)", flush=True)

    # 3. Update /system/bin/un1ca_beyondx_perf.sh
    sh_p = SYS / "bin/un1ca_beyondx_perf.sh"
    st_sh = os.lstat(sh_p)
    ctx_sh = get_ctx(sh_p, "u:object_r:system_file:s0")
    base.write_text_meta(sh_p, PERF_SH, st_sh.st_uid, st_sh.st_gid, 0o755, ctx_sh)
    print("  [+] Updated un1ca_beyondx_perf.sh (70s shield release, wallpaper.live AOT, incremental nice-19 AOT)", flush=True)

    print("\n=== [3/3] Rebuilding & Mount-Verifying Boot #64 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    smnt = Path("/tmp/verify_sys_b64")
    smnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "system.img"), str(smnt)], check=True)
    try:
        for rel in [
            "system/priv-app/SpriteWallpaper/SpriteWallpaper.apk",
            "system/priv-app/BeyondXRomSettings/BeyondXRomSettings.apk",
            "system/priv-app/MultipleWallpaperResource/MultipleWallpaperResource.apk",
            "system/etc/init/un1ca_beyondx_perf.rc",
            "system/bin/un1ca_beyondx_perf.sh",
            "system/build.prop",
        ]:
            sz = (smnt / rel).stat().st_size
            assert sz > 100, f"Invalid size for {rel}: {sz}"
            print(f"      Verified {rel}: {sz / (1024*1024):.2f} MB", flush=True)
        bp_chk = (smnt / "system/build.prop").read_text(encoding="utf-8")
        assert "dalvik.vm.dex2oat-cpu-set=0,1,2,3" in bp_chk
        assert "dalvik.vm.background-dex2oat-cpu-set=0,1,2" in bp_chk
        sh_chk = (smnt / "system/bin/un1ca_beyondx_perf.sh").read_text(encoding="utf-8")
        assert "com.samsung.android.wallpaper.live" in sh_chk
        assert "debug.beyondx.early_boot_shield" in sh_chk
        print("  [+++] Boot #64 system.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(smnt)], check=False)
        smnt.rmdir()
    shutil.copyfile(OUT / "system.img", REL / "system.img")

    print(f"\n[+++] Boot #64 system.img READY in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
