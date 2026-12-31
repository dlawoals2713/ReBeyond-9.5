#!/usr/bin/env python3
"""
Boot #102 — ReBeyond App Booster v4.6 (3 Tabs + Instant Move + Persistent Timer)
            + 3 Remaining Stutter Root-Cause Fixes (Vendor + System):
  1. vendor.img (beyondx_smooth_b53.rc):
     - High Performance (perf_mode=2): gpu_min_clock / dvfs_min_lock 260 -> 325 MHz (MIF 1014 MHz,
       +50% memory bandwidth on QHD+ RenderEngine blur ramp-up; Runtime PM still cuts GPU to 0 MHz idle!).
     - Ultimate (perf_mode=3): gpu_min_clock / dvfs_min_lock 260 -> 377 MHz (MIF 1352 MHz, 2x bandwidth!).
     - Balanced (1) stays 260 MHz, Power Save (0) stays 156 MHz.
  2. system.img:
     - BeyondXRomSettings.apk v4.6 (Port #102): 3-tab App Booster (Unoptimized / Done / Blocked with
       debuggable / vmSafeMode / useEmbeddedDex badges), instant per-app tab transfer via rebeyond_aot_last_done,
       and persistent elapsed timer via rebeyond_aot_start_sec!
     - un1ca_beyondx_perf.rc: overrides Samsung's `on property:sys.dexopt.ctrl=false` wipe so
       dalvik.vm.dex2oat-cpu-set stays permanently locked to "0,1,2,3" (4 threads) — zero big-core steals
       during Play Store background app updates!
     - un1ca_beyondx_perf.sh:
       * Delays 8s on boot (`auto`) so DeviceConfig is ready, then permanently enforces
         CUR_MAX_CACHED_PROCESSES = 24 (36 when keep_apps=1) via `device_config put activity_manager`
         (eliminating the 123 unfrozen cached zombie apps & 309 allocstall freezes!).
       * Supports exact UI queue (`queue`/`queue_force`), persistent `rebeyond_aot_start_sec`,
         and instant per-app `rebeyond_aot_last_done` signal!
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
VND = W / "vendor"
OUT = Path("/mnt/porting/out")
REL = Path("/mnt/d/Work/release")
SRC_APK = Path("/mnt/d/Work/tmp/win_temp/signed_b102/BeyondXRomSettings_platform.apk")

DEX2OAT_LOCK_RC = """
# ReBeyond Boot #102: Prevent Samsung init.rc sys.dexopt.ctrl=false from clearing dex2oat little-core isolation
on property:sys.dexopt.ctrl=false
    setprop dalvik.vm.dex2oat-cpu-set "0,1,2,3"
    setprop dalvik.vm.dex2oat-threads 4

on property:sys.boot_completed=1
    setprop dalvik.vm.dex2oat-cpu-set "0,1,2,3"
    setprop dalvik.vm.dex2oat-threads 4
"""

PERF_SH = r'''#!/system/bin/sh
# ReBeyond.X-9.5 Boot #102 Post-Boot Helper & ReBeyond App Booster Engine v4.6
MODE="${1:-auto}"

CORE_PKGS="
com.android.systemui
com.sec.android.app.launcher
com.android.settings
com.samsung.android.honeyboard
com.samsung.android.app.aodservice
com.samsung.android.wallpaper.live
com.samsung.android.app.dressroom
com.sec.android.gallery3d
com.sec.android.app.camera
com.beyondx.romsettings
com.android.phone
com.samsung.android.incallui
com.samsung.android.messaging
com.sec.android.app.myfiles
com.samsung.android.lool
com.samsung.android.biometrics.app.setting
com.samsung.android.sidegesturepad
com.samsung.android.multistar
com.samsung.android.app.smartcapture
com.sec.android.app.sbrowser
com.android.chrome
com.samsung.android.smartsuggestions
com.samsung.android.app.contacts
com.samsung.android.calendar
com.sec.android.app.clockpackage
com.sec.android.app.popupcalculator
com.samsung.android.app.notes
com.android.vending
"

scan_dexopt() {
    OUT="$(dumpsys package dexopt 2>/dev/null | awk '
      /^  \[/ { gsub(/[\[\]]/, "", $1); pkg=$1; st="" }
      /arm64: \[status=/ && st == "" {
        if (match($0, /\[status=[^]]+\]/)) {
          st = substr($0, RSTART+8, RLENGTH-9)
          print pkg "=" st
        }
      }
    ')"
    if [ -n "$OUT" ]; then
        settings put global rebeyond_aot_list "$OUT" >/dev/null 2>&1 || true
        settings put global rebeyond_aot_scan_ts "$(date +%s)" >/dev/null 2>&1 || true
    fi
}

get_pkg_status() {
    dumpsys package "$1" 2>/dev/null | awk '
      /arm64: \[status=/ {
        if (match($0, /\[status=[^]]+\]/)) {
          print substr($0, RSTART+8, RLENGTH-9)
          exit
        }
      }
    '
}

if [ "$MODE" = "restart_sysui" ]; then
    /system/bin/cmd activity crash --user 0 com.android.systemui >/dev/null 2>&1 || true
    exit 0
fi

if [ "$MODE" = "scan" ]; then
    scan_dexopt
    exit 0
fi

if [ "$MODE" = "booster" ]; then
    RUN_MODE="$(settings get global rebeyond_aot_mode 2>/dev/null)"
    [ -z "$RUN_MODE" ] || [ "$RUN_MODE" = "null" ] && RUN_MODE="unopt"
    TARGET_ONE="$(settings get global rebeyond_aot_target 2>/dev/null)"
    SAVED_QUEUE="$(settings get global rebeyond_aot_queue 2>/dev/null)"
    settings put global rebeyond_aot_cancel 0 >/dev/null 2>&1 || true

    START_SEC="$(settings get global rebeyond_aot_start_sec 2>/dev/null)"
    if [ -z "$START_SEC" ] || [ "$START_SEC" = "null" ] || [ "$START_SEC" = "0" ]; then
        settings put global rebeyond_aot_start_sec "$(date +%s)" >/dev/null 2>&1 || true
    fi

    QUEUE=""
    FORCE_FLAG=""
    if [ "$RUN_MODE" = "single" ] && [ -n "$TARGET_ONE" ] && [ "$TARGET_ONE" != "null" ]; then
        QUEUE="$TARGET_ONE"
        FORCE_FLAG="-f"
    elif [ "$RUN_MODE" = "queue" ] && [ -n "$SAVED_QUEUE" ] && [ "$SAVED_QUEUE" != "null" ]; then
        QUEUE="$SAVED_QUEUE"
        FORCE_FLAG=""
    elif [ "$RUN_MODE" = "queue_force" ] && [ -n "$SAVED_QUEUE" ] && [ "$SAVED_QUEUE" != "null" ]; then
        QUEUE="$SAVED_QUEUE"
        FORCE_FLAG="-f"
    elif [ "$RUN_MODE" = "core" ]; then
        scan_dexopt
        RAW_LIST="$(settings get global rebeyond_aot_list 2>/dev/null)"
        for p in $CORE_PKGS; do
            if printf '%s\n' "$RAW_LIST" | grep -q "^${p}="; then
                QUEUE="${QUEUE}${p}
"
            fi
        done
        FORCE_FLAG="-f"
    else
        scan_dexopt
        RAW_LIST="$(settings get global rebeyond_aot_list 2>/dev/null)"
        QUEUE="$(printf '%s\n' "$RAW_LIST" | awk -F= '$2 != "speed" && $2 != "speed-profile" && $2 != "everything" && $2 != "everything-profile" && $2 != "unknown" && $1 != "" { print $1 }')"
    fi

    TOTAL="$(printf '%s' "$QUEUE" | awk 'NF { c++ } END { print c+0 }')"
    DONE=0
    CANCELED=0

    log -t beyondx_perf "ReBeyond App Booster v4.6 started: mode=${RUN_MODE}, total=${TOTAL}"
    for pkg in $QUEUE; do
        [ -z "$pkg" ] && continue
        CFLAG="$(settings get global rebeyond_aot_cancel 2>/dev/null)"
        if [ "$CFLAG" = "1" ]; then
            CANCELED=1
            break
        fi
        settings put global rebeyond_aot_state "running|${DONE}|${TOTAL}|${pkg}|speed" >/dev/null 2>&1 || true
        if [ -n "$FORCE_FLAG" ]; then
            nice -n 19 cmd package compile -m speed -f "$pkg" >/dev/null 2>&1 || true
        else
            nice -n 19 cmd package compile -m speed "$pkg" >/dev/null 2>&1 || true
        fi
        DONE=$((DONE + 1))
        POST_ST="$(get_pkg_status "$pkg")"
        [ -z "$POST_ST" ] && POST_ST="speed"
        # Signal UI to IMMEDIATELY move this exact app from Unoptimized -> Optimized tab!
        settings put global rebeyond_aot_last_done "${DONE}|${pkg}|${POST_ST}" >/dev/null 2>&1 || true
        if [ $((DONE % 15)) -eq 0 ]; then
            scan_dexopt
        fi
    done

    scan_dexopt
    settings put global rebeyond_aot_start_sec 0 >/dev/null 2>&1 || true
    if [ "$CANCELED" = "1" ]; then
        settings put global rebeyond_aot_state "canceled|${DONE}|${TOTAL}||speed" >/dev/null 2>&1 || true
        log -t beyondx_perf "ReBeyond App Booster canceled at ${DONE}/${TOTAL}"
    else
        settings put global rebeyond_aot_state "done|${DONE}|${TOTAL}||speed" >/dev/null 2>&1 || true
        log -t beyondx_perf "ReBeyond App Booster finished ${DONE}/${TOTAL} apps!"
    fi
    exit 0
fi

# Wait briefly on boot so DeviceConfig service is fully up before enforcing CUR_MAX_CACHED_PROCESSES!
if [ "$MODE" = "auto" ]; then
    sleep 8
fi

KEEP_APPS="$(getprop persist.sys.beyondx.keep_apps)"
if [ "$KEEP_APPS" = "1" ]; then
    MAX_CACHED=36
else
    MAX_CACHED=24
fi
device_config set_sync_disabled_for_tests persistent >/dev/null 2>&1 || true
device_config put activity_manager use_compaction false >/dev/null 2>&1 || true
device_config put activity_manager max_cached_processes "${MAX_CACHED}" >/dev/null 2>&1 || true
settings put global activity_manager_constants "max_cached_processes=${MAX_CACHED}" >/dev/null 2>&1 || true
log -t beyondx_perf "Applied CUR_MAX_CACHED_PROCESSES=${MAX_CACHED} (keep_apps=${KEEP_APPS})"

if [ "$MODE" != "force" ]; then
    exit 0
fi

settings put global rebeyond_aot_mode "unopt" >/dev/null 2>&1 || true
exec /system/bin/sh /system/bin/un1ca_beyondx_perf.sh booster
'''


def get_ctx(p: Path, default: str) -> str:
    try:
        return os.getxattr(str(p), "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    except OSError:
        return default


def install_with_xattr(src: Path, dst: Path, mode=0o644, default_ctx="u:object_r:system_file:s0"):
    assert src.exists(), f"Missing {src}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    oat_dir = dst.parent / "oat"
    if oat_dir.exists():
        shutil.rmtree(oat_dir)
    ctx = get_ctx(dst, default_ctx) if dst.exists() else default_ctx
    shutil.copyfile(src, dst)
    os.chown(dst, 0, 0)
    os.chmod(dst, mode)
    os.setxattr(str(dst), "security.selinux", ctx.encode("utf-8") + b"\x00")
    print(f"  [+] Installed {dst} ({dst.stat().st_size / (1024*1024):.2f} MB, ctx={ctx})", flush=True)


def write_preserving_meta(p: Path, content: str, default_ctx: str, mode=0o644):
    st = os.lstat(p)
    ctx = get_ctx(p, default_ctx)
    base.write_text_meta(p, content, st.st_uid, st.st_gid, mode, ctx)


def patch_vendor_gpu_floor(rc_txt: str) -> str:
    # Samsung HyPer resets /sys/kernel/gpu/gpu_min_clock (SYSFS_LOCK slot 1) back to 260000 after every touch boost!
    # Exynos Mali also exposes /sys/kernel/gpu/gpu_mm_min_clock (independent MM_LOCK slot, root-only, untouched by HyPer).
    # Effective min clock = max(SYSFS_LOCK, MM_LOCK), while Mali Runtime PM still powers GPU off to 0 MHz after 100ms idle!
    #   - Power Save (0) & Balanced (1): gpu_mm_min_clock 0 (unlock MM_LOCK, stock HyPer behavior)
    #   - High Performance (2): gpu_mm_min_clock 325000 (MIF 1014 MHz, +50% QHD+ blur bandwidth)
    #   - Ultimate (3): gpu_mm_min_clock 377000 (MIF 1352 MHz, 2x QHD+ blur bandwidth)
    rc_txt = re.sub(r"\n    write /sys/kernel/gpu/gpu_mm_min_clock \d+", "", rc_txt)

    def replace_in_section(txt: str, header_pat: str, sysfs_freq: str, mm_freq: str) -> str:
        pat = re.compile(r"(" + header_pat + r"[\s\S]*?)(?=\n# |\non property:|\Z)")
        def _sub(m):
            blk = m.group(1)
            blk = re.sub(r"(write /sys/kernel/gpu/gpu_min_clock )\d+", rf"\g<1>{sysfs_freq}", blk)
            blk = re.sub(
                r"(write /sys/devices/platform/18500000\.mali/dvfs_min_lock )\d+",
                rf"\g<1>{sysfs_freq}\n    write /sys/kernel/gpu/gpu_mm_min_clock {mm_freq}",
                blk,
            )
            return blk
        return pat.sub(_sub, txt)

    rc_txt = replace_in_section(rc_txt, r"on property:sys\.boot_completed=1\n", "260000", "0")
    rc_txt = replace_in_section(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.perf_mode=0\n", "156000", "0")
    rc_txt = replace_in_section(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.perf_mode=1\n", "260000", "0")
    rc_txt = replace_in_section(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.sdhms_relax=[01] && property:persist\.sys\.beyondx\.perf_mode=1\n", "260000", "0")
    rc_txt = replace_in_section(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.perf_mode=2\n", "325000", "325000")
    rc_txt = replace_in_section(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.sdhms_relax=[01] && property:persist\.sys\.beyondx\.perf_mode=2\n", "325000", "325000")
    rc_txt = replace_in_section(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.perf_mode=3\n", "377000", "377000")
    rc_txt = replace_in_section(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.sdhms_relax=[01] && property:persist\.sys\.beyondx\.perf_mode=3\n", "377000", "377000")
    return rc_txt


def main():
    vendor_only = "--vendor-only" in sys.argv
    t0 = time.time()
    subprocess.run(
        "mkdir -p /mnt/d /mnt/porting && (mountpoint -q /mnt/d || mount -t drvfs D: /mnt/d) && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)",
        shell=True,
        check=True,
    )

    print("=== [1/4] Updating vendor.img (High Perf MM_LOCK 325MHz, Ultimate MM_LOCK 377MHz) ===", flush=True)
    vnd_rc = VND / "etc/init/beyondx_smooth_b53.rc"
    vtxt = patch_vendor_gpu_floor(vnd_rc.read_text(encoding="utf-8"))
    assert "gpu_mm_min_clock 325000" in vtxt and "gpu_mm_min_clock 377000" in vtxt and "gpu_mm_min_clock 0" in vtxt
    write_preserving_meta(vnd_rc, vtxt, "u:object_r:vendor_configs_file:s0")

    erofs.LIMITS.setdefault("vendor", 1073741824)
    erofs.build_erofs("vendor", VND, "/vendor", "u:object_r:vendor_file:s0", "lz4")
    vmnt = Path("/tmp/verify_vnd_b102")
    vmnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro,loop", str(OUT / "vendor.img"), str(vmnt)], check=True)
    try:
        chk = (vmnt / "etc/init/beyondx_smooth_b53.rc").read_text()
        assert "gpu_mm_min_clock 325000" in chk and "gpu_mm_min_clock 377000" in chk and "gpu_mm_min_clock 0" in chk
        print("  [OK] Mount-verified Boot #102 vendor.img (MM_LOCK GPU floor 0/325/377 MHz)!", flush=True)
    finally:
        subprocess.run(["umount", str(vmnt)], check=False)
    shutil.copyfile(OUT / "vendor.img", REL / "vendor.img")

    if vendor_only:
        print(f"\n[+++] Boot #102 vendor.img READY in {time.time() - t0:.1f}s!", flush=True)
        return

    print("\n=== [2/4] Installing BeyondXRomSettings v4.6 (3-Tab App Booster + Live Move + Timer) ===", flush=True)
    install_with_xattr(SRC_APK, SYS / "priv-app/BeyondXRomSettings/BeyondXRomSettings.apk")

    print("\n=== [3/4] Updating un1ca_beyondx_perf.rc (dex2oat 0-3 lock) & .sh (max_cached=24/36 + live booster) ===", flush=True)
    perf_rc = SYS / "etc/init/un1ca_beyondx_perf.rc"
    rtxt = perf_rc.read_text(encoding="utf-8")
    rtxt = re.sub(
        r"\n*# ReBeyond Boot #102: Prevent Samsung init\.rc[\s\S]*?setprop dalvik\.vm\.dex2oat-threads 4\n?",
        "\n",
        rtxt,
    )
    rtxt = rtxt.rstrip("\n") + "\n" + DEX2OAT_LOCK_RC
    write_preserving_meta(perf_rc, rtxt, "u:object_r:system_file:s0", mode=0o644)

    perf_sh = SYS / "bin/un1ca_beyondx_perf.sh"
    write_preserving_meta(perf_sh, PERF_SH, "u:object_r:system_file:s0", mode=0o755)
    print("  [+] Updated un1ca_beyondx_perf.rc & .sh", flush=True)

    print("\n=== [4/4] Rebuilding & Mount-Verifying Boot #102 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    smnt = Path("/tmp/verify_sys_b102")
    smnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro,loop", str(OUT / "system.img"), str(smnt)], check=True)
    try:
        r_chk = (smnt / "system/etc/init/un1ca_beyondx_perf.rc").read_text()
        s_chk = (smnt / "system/bin/un1ca_beyondx_perf.sh").read_text()
        assert "on property:sys.dexopt.ctrl=false" in r_chk
        assert "rebeyond_aot_last_done" in s_chk and "sleep 8" in s_chk
        print("  [OK] Mount-verified Boot #102 system.img!", flush=True)
    finally:
        subprocess.run(["umount", str(smnt)], check=False)

    shutil.copyfile(OUT / "system.img", REL / "system.img")
    print(f"\n[+++] Boot #102 vendor.img + system.img READY in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
