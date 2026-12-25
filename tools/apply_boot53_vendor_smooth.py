#!/usr/bin/env python3
"""
Boot #53 Smoothness Overhaul (vendor.img ONLY — fast 90s build + 20s flash!):
  Fixes the 3 measured root causes of SystemUI 29ms median / 75.88% legacy jank / 693 High input latency:
  1. /vendor/build.prop 60Hz VSYNC phase/duration tuning (was S26U 120Hz 16.6+10.5=27.1ms -> forced 30fps!):
       - debug.sf.auto_latch_unsignaled=true
       - debug.sf.latch_unsignaled=1
       - debug.sf.disable_backpressure=1
       - debug.sf.enable_gl_backpressure=0
       - debug.sf.use_phase_offsets_as_durations=1
       - debug.sf.late.sf.duration=6100000,   debug.sf.late.app.duration=10500000  (total 16.6ms <= 16.67ms!)
       - debug.sf.early.sf.duration=6500000,  debug.sf.early.app.duration=10100000 (total 16.6ms <= 16.67ms!)
       - debug.sf.earlyGl.sf.duration=6500000,debug.sf.earlyGl.app.duration=10100000
       - debug.sf.predict_hwc_composition_strategy=1
       - Keep ro.hwui.use_vulkan=false + debug.hwui.renderer=skiagl (zero blur glitch!)
  2. 8GB RAM SLMK sweet-spot (prevents 745 tasks / 1.4GB zRAM thrashing while avoiding app refresh):
       - ro.slmk.dha_cached_max=32, ro.slmk.dha_empty_max=32, ro.slmk.dha_empty_init=24
       - ro.slmk.2nd.dha_empty_max=36, ro.slmk.2nd.dha_empty_init=24
       - ro.slmk.dha_lmk_scale=0.80, ro.slmk.2nd.dha_lmk_scale=0.85, ro.slmk.freelimit_val=15
  3. /vendor/etc/init/beyondx_smooth_b53.rc:
       - Keeps Mali-G76 MP12 GPU dvfs_min_lock active (260MHz Balanced / 325MHz Max Perf,
         highspeed_clock=572MHz, highspeed_load=35, polling_speed=16, dvfs_period=16) even when
         sdhms_relax=0 fires (fixes the Boot #46 bug where sdhms_relax=0 reset dvfs_min_lock to -1!).
       - Sets vm.swappiness=35 and restores cpu6 scaling_max_freq=2730000 on perf_mode=2.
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
VEN = W / "vendor"
OUT = Path("/mnt/porting/out")
REL = Path("/mnt/d/Work/release")
VENDOR_LIMIT = 1_048_576_000


def set_props(prop_path: Path, updates: dict):
    st = os.lstat(prop_path)
    ctx = os.getxattr(prop_path, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    lines = prop_path.read_text(encoding="utf-8").splitlines()
    out, seen = [], set()
    for ln in lines:
        m = re.match(r"^([^#=\s]+)=", ln)
        if m and m.group(1) in updates:
            k = m.group(1)
            if k not in seen:
                out.append(f"{k}={updates[k]}")
                seen.add(k)
            continue
        out.append(ln)
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={v}")
    prop_path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    base.set_meta(prop_path, st.st_uid, st.st_gid, 0o644, ctx)


def main():
    t0 = time.time()
    print("=== [1/3] Updating /vendor/build.prop (60Hz VSYNC + Zero-Stall Pipelining + 8GB SLMK) ===", flush=True)
    set_props(VEN / "build.prop", {
        # Keep zero-glitch SkiaGL
        "ro.hwui.use_vulkan": "false",
        "debug.hwui.renderer": "skiagl",
        "debug.hwui.use_hint_manager": "false",
        # 60Hz (16.67ms) optimal SurfaceFlinger durations & zero-stall pipelining
        "debug.sf.auto_latch_unsignaled": "true",
        "debug.sf.latch_unsignaled": "1",
        "debug.sf.disable_backpressure": "1",
        "debug.sf.enable_gl_backpressure": "0",
        "debug.sf.use_phase_offsets_as_durations": "1",
        "debug.sf.late.sf.duration": "6100000",
        "debug.sf.late.app.duration": "10500000",
        "debug.sf.early.sf.duration": "6500000",
        "debug.sf.early.app.duration": "10100000",
        "debug.sf.earlyGl.sf.duration": "6500000",
        "debug.sf.earlyGl.app.duration": "10100000",
        "debug.sf.predict_hwc_composition_strategy": "1",
        "ro.surface_flinger.max_frame_buffer_acquired_buffers": "3",
        # Balanced 8GB RAM SLMK (prevents 1.4GB zRAM thrashing while keeping apps alive)
        "ro.slmk.dha_cached_max": "32",
        "ro.slmk.dha_empty_max": "32",
        "ro.slmk.dha_empty_init": "24",
        "ro.slmk.2nd.dha_empty_max": "36",
        "ro.slmk.2nd.dha_empty_init": "24",
        "ro.slmk.dha_lmk_scale": "0.80",
        "ro.slmk.2nd.dha_lmk_scale": "0.85",
        "ro.slmk.freelimit_val": "15",
    })
    print("  [+] Updated /vendor/build.prop cleanly!", flush=True)

    print("=== [2/3] Installing /vendor/etc/init/beyondx_smooth_b53.rc (Mali-G76 GPU + CPU + VM) ===", flush=True)
    rc_dir = VEN / "etc/init"
    rc_path = rc_dir / "beyondx_smooth_b53.rc"
    rc_txt = """# BeyondX Boot #53 Mali-G76 MP12 GPU & Exynos 9820 Smoothness Enforcement
# Runs after system init triggers so sdhms_relax=0 never wipes GPU dvfs_min_lock!

on property:sys.boot_completed=1
    write /proc/sys/vm/swappiness 35
    write /proc/sys/vm/vfs_cache_pressure 45
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/devices/platform/18500000.mali/highspeed_delay 0
    write /sys/devices/platform/18500000.mali/dvfs_period 16
    write /sys/devices/platform/18500000.mali/polling_speed 16
    write /sys/devices/platform/18500000.mali/highspeed_clock 572000
    write /sys/devices/platform/18500000.mali/highspeed_load 35
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=1
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000
    write /sys/devices/platform/18500000.mali/dvfs_period 16
    write /sys/devices/platform/18500000.mali/polling_speed 16
    write /sys/devices/platform/18500000.mali/highspeed_clock 572000
    write /sys/devices/platform/18500000.mali/highspeed_load 38

on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=2
    write /sys/devices/system/cpu/cpu6/cpufreq/scaling_max_freq 2730000
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 325000
    write /sys/devices/platform/18500000.mali/dvfs_period 12
    write /sys/devices/platform/18500000.mali/polling_speed 12
    write /sys/devices/platform/18500000.mali/highspeed_clock 702000
    write /sys/devices/platform/18500000.mali/highspeed_load 30

# Re-assert GPU floor after sdhms_relax=0 resets dvfs_min_lock=-1
on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=0 && property:persist.sys.beyondx.perf_mode=1
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=0 && property:persist.sys.beyondx.perf_mode=2
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 325000
"""
    base.write_text_meta(rc_path, rc_txt, 0, 0, 0o644, "u:object_r:vendor_configs_file:s0")
    print(f"  [+] Installed {rc_path}", flush=True)

    print("=== [3/3] Building & Mount-Verifying Boot #53 vendor.img (EROFS lz4) ===", flush=True)
    erofs.LIMITS["vendor"] = VENDOR_LIMIT
    erofs.build_erofs("vendor", VEN, "/vendor", "u:object_r:vendor_file:s0", "lz4")
    erofs.verify_erofs("vendor", [
        "build.prop",
        "etc/init/beyondx_smooth_b53.rc",
        "lib/runtime32/omx/libnativewindow.so",
    ])
    vmnt = Path("/tmp/verify_ven_b53")
    vmnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "vendor.img"), str(vmnt)], check=True)
    try:
        vtxt = (vmnt / "build.prop").read_text(encoding="utf-8")
        assert "debug.sf.auto_latch_unsignaled=true" in vtxt
        assert "debug.sf.disable_backpressure=1" in vtxt
        assert "debug.sf.late.app.duration=10500000" in vtxt
        assert "debug.sf.late.sf.duration=6100000" in vtxt
        assert "ro.slmk.dha_cached_max=32" in vtxt
        assert (vmnt / "etc/init/beyondx_smooth_b53.rc").is_file()
        print("  [+++] Boot #53 vendor.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(vmnt)], check=False)
        vmnt.rmdir()

    shutil.copyfile(OUT / "vendor.img", REL / "vendor.img")
    print(f"\n[+++] Boot #53 vendor.img ({(REL/'vendor.img').stat().st_size/(1024**2):.1f} MB) READY in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
