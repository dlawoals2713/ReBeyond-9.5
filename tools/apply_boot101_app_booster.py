#!/usr/bin/env python3
"""
Boot #101 — ReBeyond App Booster (Galaxy App Booster Style Live ART AOT Optimizer) + Settings v4.5:
  1. Installs platform-signed BeyondXRomSettings.apk v4.5 (Port #101) with AppBoosterActivity
     (shows optimized vs unoptimized app counts, live unoptimized/optimized app lists with real
     app icons/names/status badges, real-time Galaxy App Booster progress screen, core-only fast
     mode, all-unoptimized speed mode, single-app tap optimize, and instant cancel).
  2. Adds sys.rebeyond.aot.cmd=scan|run root/shell init hooks to /system/etc/init/un1ca_beyondx_perf.rc.
  3. Upgrades /system/bin/un1ca_beyondx_perf.sh with fast dexopt scanner & live-progress booster
     engine communicating via Settings.Global (100% SELinux Enforcing compatible, zero denials).
  4. Rebuilds & mount-verifies EROFS lz4 system.img.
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
SRC_APK = Path("/mnt/d/Work/tmp/win_temp/signed_b101/BeyondXRomSettings_platform.apk")

BOOSTER_RC_BLOCK = """
# ReBeyond App Booster (Galaxy App Booster style live scan & ART AOT compile)
service beyondx_aot_scan /system/bin/sh /system/bin/un1ca_beyondx_perf.sh scan
    class late_start
    user shell
    group shell log
    seclabel u:r:shell:s0
    disabled
    oneshot

service beyondx_aot_booster /system/bin/sh /system/bin/un1ca_beyondx_perf.sh booster
    class late_start
    user shell
    group shell log
    seclabel u:r:shell:s0
    disabled
    oneshot

on property:sys.rebeyond.aot.cmd=scan
    setprop sys.rebeyond.aot.cmd 0
    start beyondx_aot_scan

on property:sys.rebeyond.aot.cmd=run
    setprop sys.rebeyond.aot.cmd 0
    start beyondx_aot_booster
"""

PERF_SH = r'''#!/system/bin/sh
# ReBeyond.X-9.5 Boot #101 Post-Boot Helper & ReBeyond App Booster Engine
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
    settings put global rebeyond_aot_cancel 0 >/dev/null 2>&1 || true

    scan_dexopt
    RAW_LIST="$(settings get global rebeyond_aot_list 2>/dev/null)"

    QUEUE=""
    FORCE_FLAG=""
    if [ "$RUN_MODE" = "single" ] && [ -n "$TARGET_ONE" ] && [ "$TARGET_ONE" != "null" ]; then
        QUEUE="$TARGET_ONE"
        FORCE_FLAG="-f"
    elif [ "$RUN_MODE" = "core" ]; then
        for p in $CORE_PKGS; do
            if printf '%s\n' "$RAW_LIST" | grep -q "^${p}="; then
                QUEUE="${QUEUE}${p}
"
            fi
        done
        FORCE_FLAG="-f"
    elif [ "$RUN_MODE" = "all_force" ]; then
        # Core first, then every remaining compilable app
        for p in $CORE_PKGS; do
            if printf '%s\n' "$RAW_LIST" | grep -q "^${p}="; then
                QUEUE="${QUEUE}${p}
"
            fi
        done
        REST="$(printf '%s\n' "$RAW_LIST" | awk -F= '$2 != "unknown" && $1 != "" { print $1 }')"
        for p in $REST; do
            case " $CORE_PKGS " in
                *" $p "*) ;;
                *) QUEUE="${QUEUE}${p}
" ;;
            esac
        done
        FORCE_FLAG="-f"
    else
        # Default "unopt": core UI apps not yet speed FIRST, then ALL other unoptimized apps -> speed!
        for p in $CORE_PKGS; do
            st="$(printf '%s\n' "$RAW_LIST" | awk -F= -v pk="$p" '$1 == pk { print $2; exit }')"
            if [ -n "$st" ] && [ "$st" != "speed" ] && [ "$st" != "everything" ] && [ "$st" != "unknown" ]; then
                QUEUE="${QUEUE}${p}
"
            fi
        done
        REST="$(printf '%s\n' "$RAW_LIST" | awk -F= '$2 != "speed" && $2 != "speed-profile" && $2 != "everything" && $2 != "everything-profile" && $2 != "unknown" && $1 != "" { print $1 }')"
        for p in $REST; do
            case " $CORE_PKGS " in
                *" $p "*) ;;
                *) QUEUE="${QUEUE}${p}
" ;;
            esac
        done
    fi

    TOTAL="$(printf '%s' "$QUEUE" | awk 'NF { c++ } END { print c+0 }')"
    DONE=0
    CANCELED=0

    log -t beyondx_perf "ReBeyond App Booster started: mode=${RUN_MODE}, total=${TOTAL}"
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
        if [ $((DONE % 8)) -eq 0 ]; then
            scan_dexopt
        fi
    done

    scan_dexopt
    if [ "$CANCELED" = "1" ]; then
        settings put global rebeyond_aot_state "canceled|${DONE}|${TOTAL}||speed" >/dev/null 2>&1 || true
        log -t beyondx_perf "ReBeyond App Booster canceled at ${DONE}/${TOTAL}"
    else
        settings put global rebeyond_aot_state "done|${DONE}|${TOTAL}||speed" >/dev/null 2>&1 || true
        log -t beyondx_perf "ReBeyond App Booster finished ${DONE}/${TOTAL} apps!"
    fi
    exit 0
fi

# Enforce real 8GB RAM cached-process cap (fixes S26U 16GB default max_cached_processes=542!)
KEEP_APPS="$(getprop persist.sys.beyondx.keep_apps)"
if [ "$KEEP_APPS" = "1" ]; then
    MAX_CACHED=36
else
    MAX_CACHED=24
fi
settings put global activity_manager_constants "max_cached_processes=${MAX_CACHED}" >/dev/null 2>&1 || true
device_config put activity_manager use_compaction false >/dev/null 2>&1 || true
device_config put activity_manager max_cached_processes "${MAX_CACHED}" >/dev/null 2>&1 || true

if [ "$MODE" != "force" ]; then
    exit 0
fi

# Legacy direct force trigger -> run unopt booster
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


def main():
    t0 = time.time()
    subprocess.run(
        "mkdir -p /mnt/d /mnt/porting && (mountpoint -q /mnt/d || mount -t drvfs D: /mnt/d) && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)",
        shell=True,
        check=True,
    )

    print("=== [1/3] Installing BeyondXRomSettings v4.5 (ReBeyond App Booster + Port #101) ===", flush=True)
    install_with_xattr(SRC_APK, SYS / "priv-app/BeyondXRomSettings/BeyondXRomSettings.apk")

    print("\n=== [2/3] Installing ReBeyond App Booster hooks in un1ca_beyondx_perf.rc & .sh ===", flush=True)
    perf_rc = SYS / "etc/init/un1ca_beyondx_perf.rc"
    rtxt = perf_rc.read_text(encoding="utf-8")
    rtxt = re.sub(
        r"\n*# ReBeyond App Booster[\s\S]*?start beyondx_aot_booster\n?",
        "\n",
        rtxt,
    )
    rtxt = rtxt.rstrip("\n") + "\n" + BOOSTER_RC_BLOCK
    write_preserving_meta(perf_rc, rtxt, "u:object_r:system_file:s0", mode=0o644)

    perf_sh = SYS / "bin/un1ca_beyondx_perf.sh"
    write_preserving_meta(perf_sh, PERF_SH, "u:object_r:system_file:s0", mode=0o755)
    print("  [+] Updated un1ca_beyondx_perf.rc & un1ca_beyondx_perf.sh (scan + live booster)", flush=True)

    print("\n=== [3/3] Rebuilding & Mount-Verifying Boot #101 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    out_img = OUT / "system.img"

    mnt = Path("/tmp/verify_b101_sys")
    mnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro,loop", str(out_img), str(mnt)], check=True)
    try:
        apk_p = mnt / "system/priv-app/BeyondXRomSettings/BeyondXRomSettings.apk"
        rc_p = mnt / "system/etc/init/un1ca_beyondx_perf.rc"
        sh_p = mnt / "system/bin/un1ca_beyondx_perf.sh"
        assert apk_p.is_file() and apk_p.stat().st_size > 1_000_000
        assert "sys.rebeyond.aot.cmd=scan" in rc_p.read_text(encoding="utf-8")
        assert "rebeyond_aot_state" in sh_p.read_text(encoding="utf-8")
        print(f"  [OK] Mount-verified Boot #101 system.img (APK={apk_p.stat().st_size/(1024*1024):.2f} MB)", flush=True)
    finally:
        subprocess.run(["umount", str(mnt)], check=False)

    shutil.copyfile(out_img, REL / "system.img")
    print(f"\n[+++] Boot #101 system.img READY ({(REL / 'system.img').stat().st_size / (1024*1024):.1f} MB) in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
