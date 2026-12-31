#!/usr/bin/env python3
"""
Boot #96 — ReBeyond.X-9.5 Smoothness Recovery (Eliminate Boot #91 kswapd/zstd/max_cached Thrashing):
  Measured root causes from Boot #95 live telemetry (13m uptime):
    - zstd ZRAM (5-8x slower CPU than lz4) + vm.watermark_scale_factor=200 + vm.swappiness=100
      caused 32.7 GB kswapd scans, 132,872 major faults (937 in SystemUI in 3m!), and
      1,424 direct reclaim UI stalls (SystemUI 95th=150ms, Launcher 99th=1400ms)!
    - device_config put activity_manager max_cached_processes failed silently on Samsung One UI 9.5,
      leaving CUR_MAX_CACHED_PROCESSES at S26 Ultra's 542 on an 8 GB phone!

  Surgical fixes:
    1. vendor.img (~40s):
       - Switch zram0 back to fast `lz4` at 5 GB (5368709120 bytes) with page-cluster=0.
    2. system.img (~12m):
       - un1ca_beyondx_perf.rc: watermark_scale_factor 200 -> 30, swappiness 100/80 -> 60/50.
       - un1ca_beyondx_perf.sh: use `settings put global activity_manager_constants max_cached_processes=...`
         (24 default / 36 when keep_apps=1) which immediately takes effect as CUR_MAX_CACHED_PROCESSES!
       - Preserves ALL prior Boot #95 patches (services.jar, floating_feature.xml, libgui.so, Settings v4.1).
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

INIT_RAMPLUS_RC = """# ReBeyond Boot #96: 5 GB fast LZ4 ZRAM (low-latency swap, zero zstd CPU stall!)
on property:sys.boot_completed=1
    write /proc/sys/vm/page-cluster 0
    write /sys/block/zram0/comp_algorithm lz4
    swapon_all /vendor/etc/fstab.ramplus
"""

FSTAB_RAMPLUS = """# Android fstab file (ReBeyond Boot #96: 5 GB fast LZ4 ZRAM)
#<src>                  <mnt_point>         <type>    <mnt_flags and options>                               <fs_mgr_flags>

# SWAP
/dev/block/zram0                                   none                swap      defaults                                              zramsize=5368709120
"""

PERF_SH = """#!/system/bin/sh
# ReBeyond.X-9.5 Boot #96 Post-Boot Helper & On-Demand AOT Compiler
# NOTE: auto/keep_apps NEVER launches heavy dex2oat after unlock (zero post-unlock lag!).
MODE="${1:-auto}"

if [ "$MODE" = "restart_sysui" ]; then
    /system/bin/cmd activity crash --user 0 com.android.systemui >/dev/null 2>&1 || true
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

log -t beyondx_perf "Starting on-demand ReBeyond Core UI + full speed-profile AOT..."
for pkg in \
    com.android.systemui \
    com.sec.android.app.launcher \
    com.android.settings \
    com.samsung.android.honeyboard \
    com.samsung.android.app.aodservice \
    com.samsung.android.wallpaper.live \
    com.samsung.android.app.dressroom \
    com.sec.android.gallery3d \
    com.sec.android.app.camera \
    com.beyondx.romsettings \
    com.android.phone \
    com.samsung.android.incallui \
    com.samsung.android.messaging \
    com.sec.android.app.myfiles \
    com.samsung.android.lool \
    com.samsung.android.biometrics.app.setting \
    com.samsung.android.sidegesturepad \
    com.samsung.android.multistar; do
    nice -n 19 cmd package compile -m speed "$pkg" >/dev/null 2>&1 || true
done
nice -n 19 cmd package compile -m speed-profile -a >/dev/null 2>&1 || true
log -t beyondx_perf "On-demand ReBeyond AOT complete!"
exit 0
"""


def get_ctx(p: Path, default: str) -> str:
    try:
        return os.getxattr(str(p), "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    except OSError:
        return default


def write_preserving_meta(p: Path, content: str, default_ctx: str, mode=0o644):
    st = os.lstat(p)
    ctx = get_ctx(p, default_ctx)
    base.write_text_meta(p, content, st.st_uid, st.st_gid, mode, ctx)


def main():
    t0 = time.time()
    subprocess.run(
        "mkdir -p /mnt/porting && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)",
        shell=True,
        check=True,
    )

    print("=== [1/2] Building Boot #96 vendor.img (5 GB fast LZ4 ZRAM) ===", flush=True)
    write_preserving_meta(VND / "etc/init/init.ramplus.rc", INIT_RAMPLUS_RC, "u:object_r:vendor_configs_file:s0")
    write_preserving_meta(VND / "etc/fstab.ramplus", FSTAB_RAMPLUS, "u:object_r:vendor_configs_file:s0")

    erofs.LIMITS.setdefault("vendor", 1073741824)
    erofs.build_erofs("vendor", VND, "/vendor", "u:object_r:vendor_file:s0", "lz4")
    vmnt = Path("/tmp/verify_vnd_b96")
    vmnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro,loop", str(OUT / "vendor.img"), str(vmnt)], check=True)
    try:
        assert "lz4" in (vmnt / "etc/init/init.ramplus.rc").read_text()
        assert "5368709120" in (vmnt / "etc/fstab.ramplus").read_text()
        print("  [OK] Mount-verified Boot #96 vendor.img (5GB lz4 ZRAM)!", flush=True)
    finally:
        subprocess.run(["umount", str(vmnt)], check=False)
    shutil.copyfile(OUT / "vendor.img", REL / "vendor.img")
    print(f"  [OUT] {REL / 'vendor.img'} ({(REL / 'vendor.img').stat().st_size / (1024*1024):.1f} MB)", flush=True)

    print("\n=== [2/2] Building Boot #96 system.img (watermark=30, swappiness=60/50, real max_cached_processes) ===", flush=True)
    perf_rc = SYS / "etc/init/un1ca_beyondx_perf.rc"
    rc_txt = perf_rc.read_text(encoding="utf-8")
    rc_txt = re.sub(r"write /proc/sys/vm/watermark_scale_factor \d+", "write /proc/sys/vm/watermark_scale_factor 30", rc_txt)
    rc_txt = re.sub(r"(on property:sys\.boot_completed=1\n[\s\S]*?)write /proc/sys/vm/swappiness \d+", r"\g<1>write /proc/sys/vm/swappiness 60", rc_txt, count=1)
    rc_txt = re.sub(
        r"(on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.keep_apps=1\n\s+)write /proc/sys/vm/swappiness \d+",
        r"\g<1>write /proc/sys/vm/swappiness 50",
        rc_txt,
        count=1,
    )
    rc_txt = re.sub(
        r"(on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.keep_apps=0\n\s+)write /proc/sys/vm/swappiness \d+",
        r"\g<1>write /proc/sys/vm/swappiness 60",
        rc_txt,
        count=1,
    )
    assert "watermark_scale_factor 30" in rc_txt and "swappiness 60" in rc_txt and "swappiness 50" in rc_txt
    write_preserving_meta(perf_rc, rc_txt, "u:object_r:system_file:s0", mode=0o644)

    perf_sh = SYS / "bin/un1ca_beyondx_perf.sh"
    write_preserving_meta(perf_sh, PERF_SH, "u:object_r:system_file:s0", mode=0o755)
    print("  [+] Updated un1ca_beyondx_perf.rc (watermark=30, swappiness=60/50) & un1ca_beyondx_perf.sh (real CUR_MAX_CACHED=24/36)", flush=True)

    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    smnt = Path("/tmp/verify_sys_b96")
    smnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro,loop", str(OUT / "system.img"), str(smnt)], check=True)
    try:
        r_chk = (smnt / "system/etc/init/un1ca_beyondx_perf.rc").read_text()
        s_chk = (smnt / "system/bin/un1ca_beyondx_perf.sh").read_text()
        assert "watermark_scale_factor 30" in r_chk and "swappiness 60" in r_chk
        assert "activity_manager_constants" in s_chk
        assert "hifills.mpi.v1" not in (smnt / "system/etc/floating_feature.xml").read_text()
        print("  [OK] Mount-verified Boot #96 system.img!", flush=True)
    finally:
        subprocess.run(["umount", str(smnt)], check=False)

    shutil.copyfile(OUT / "system.img", REL / "system.img")
    print(f"\n[+++] Boot #96 vendor.img + system.img READY in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
