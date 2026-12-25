#!/usr/bin/env python3
"""
Boot #55 Hyper HAL 156MHz GPU Clamp Fix + Balanced Exynos 9820 SchedTune (vendor.img ONLY — ~90s!):
  HUGE root cause caught live on Boot #54:
    - Live sysfs showed:
        gpu_clock=156000 min=-1 max=156000 / -1
        cpu6: max=1820000
      causing 50th GPU percentile to explode to 4950ms and SystemUI p50 to 150ms!
    - Why: S26 Ultra's SDHMS/CFMS sends Snapdragon GPU/CPU max limits to vendor Hyper HAL
      (/vendor/etc/hyper/config_vendor.json):
        * GPUMaxFreq (0x20001002 -> /sys/kernel/gpu/gpu_max_clock) received MHz values (< 156000 kHz)
          and snapped Mali-G76 MP12 ALL THE WAY DOWN to 156 MHz (4.5x slower)!
        * CPUMaxFreq (0x12001002 -> /sys/power/cpufreq_max_limit) clamped Big M4 cores to 1.82 GHz!
        * GPUMinFreq (0x20001001 -> DefaultValue="0#") wiped dvfs_min_lock back to -1 after every hint!
        * TABoost (0x41001003 -> DefaultValue="0") wiped /dev/stune/top-app/schedtune.boost to 0!
    - Also on Boot #54, setting /dev/stune/foreground prefer_perf=1 & boost=20 caused all 1,686
      foreground threads to crowd the 2 Big M4 cores (cpu6-7). Stock Exynos 9820 keeps
      foreground prefer_perf=0 and reserves prefer_perf=1 for top-app only!
  Fixes (all in vendor.img — kernel Exynos TMU hardware thermal throttling stays 100% active):
    1. /vendor/etc/hyper/config_vendor.json:
       - GPUMaxFreq: BoostPath="" (disables broken cross-SoC 156MHz GPU clamp)
       - CPUMaxFreq: BoostPath="" (disables broken cross-SoC 1.82GHz Big-core clamp)
       - GPUMinFreq: DefaultValue="260000", MinValue="260000" (keeps 260MHz smooth GPU floor)
    2. /vendor/etc/hyper/config_chipset.json:
       - TABoost: DefaultValue="15", MinValue="10" (prevents resetting top-app boost to 0)
    3. /vendor/etc/init/beyondx_smooth_b53.rc:
       - Keep Boot #54 /vendor/etc/task_profiles.json schedtune cgroup bridge!
       - Set /dev/stune/foreground prefer_perf=0, prefer_idle=1, ontime_en=1, util_est_en=1, boost=5/8
       - Set /dev/stune/top-app prefer_perf=1, prefer_idle=1, ontime_en=1, util_est_en=1, boost=15/25
       - Clear any boot-time GPU/CPU max lock (-1 / 702000) and lock GPU min at 260000/325000.
"""
import json
import os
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


def patch_hyper_configs():
    cv_path = VEN / "etc/hyper/config_vendor.json"
    cv = json.loads(cv_path.read_text(encoding="utf-8"))
    patched = []
    for r in cv.get("Resources", []):
        name = r.get("Name")
        if name == "GPUMaxFreq":
            r["BoostPath"] = ""
            r["DefaultValue"] = "702000"
            r["MinValue"] = "572000"
            patched.append("GPUMaxFreq(disabled 156MHz clamp)")
        elif name == "CPUMaxFreq":
            r["BoostPath"] = ""
            r["DefaultValue"] = "-1"
            patched.append("CPUMaxFreq(disabled 1.82GHz clamp)")
        elif name == "GPUMinFreq":
            r["DefaultValue"] = "260000"
            r["MinValue"] = "260000"
            patched.append("GPUMinFreq(floor=260000)")
    assert len(patched) == 3, f"Expected 3 patched resources, got {patched}"
    base.write_text_meta(cv_path, json.dumps(cv, indent=2) + "\n", 0, 0, 0o644, "u:object_r:vendor_configs_file:s0")
    print(f"  [+] Patched config_vendor.json: {', '.join(patched)}", flush=True)

    cc_path = VEN / "etc/hyper/config_chipset.json"
    cc = json.loads(cc_path.read_text(encoding="utf-8"))
    ta_done = False
    for r in cc.get("Resources", []):
        if r.get("Name") == "TABoost":
            r["DefaultValue"] = "15"
            r["MinValue"] = "10"
            ta_done = True
    assert ta_done, "TABoost not found in config_chipset.json"
    base.write_text_meta(cc_path, json.dumps(cc, indent=2) + "\n", 0, 0, 0o644, "u:object_r:vendor_configs_file:s0")
    print("  [+] Patched config_chipset.json: TABoost(def=15, min=10)", flush=True)


def main():
    t0 = time.time()
    print("=== [1/3] Patching /vendor/etc/hyper/ (kill S26U 156MHz GPU & 1.82GHz CPU clamps) ===", flush=True)
    patch_hyper_configs()

    print("=== [2/3] Updating /vendor/etc/init/beyondx_smooth_b53.rc (balanced foreground stune + unlock GPU/CPU max) ===", flush=True)
    rc_path = VEN / "etc/init/beyondx_smooth_b53.rc"
    rc_txt = """# BeyondX Boot #55 Exynos 9820 SchedTune + Mali-G76 MP12 GPU + Hyper Anti-Clamp

on early-boot
    chown system system /dev/stune/rt/cgroup.procs
    chown system system /dev/stune/rt/tasks
    chown system system /dev/stune/top-app/cgroup.procs
    chown system system /dev/stune/top-app/tasks
    chown system system /dev/stune/foreground/cgroup.procs
    chown system system /dev/stune/foreground/tasks
    chown system system /dev/stune/background/cgroup.procs
    chown system system /dev/stune/background/tasks
    chmod 0664 /dev/stune/rt/cgroup.procs
    chmod 0664 /dev/stune/rt/tasks
    chmod 0664 /dev/stune/top-app/cgroup.procs
    chmod 0664 /dev/stune/top-app/tasks
    chmod 0664 /dev/stune/foreground/cgroup.procs
    chmod 0664 /dev/stune/foreground/tasks
    chmod 0664 /dev/stune/background/cgroup.procs
    chmod 0664 /dev/stune/background/tasks

on property:sys.boot_completed=1
    # Exynos 9820 EMS schedtune: reserve prefer_perf=1 for top-app & rt ONLY (never starve M4 Big cores!)
    write /dev/stune/schedtune.ontime_en 1
    write /dev/stune/schedtune.util_est_en 1
    write /dev/stune/schedtune.prefer_idle 0
    write /dev/stune/schedtune.prefer_perf 0
    write /dev/stune/schedtune.boost 0

    write /dev/stune/rt/schedtune.ontime_en 1
    write /dev/stune/rt/schedtune.util_est_en 1
    write /dev/stune/rt/schedtune.prefer_idle 1
    write /dev/stune/rt/schedtune.prefer_perf 1
    write /dev/stune/rt/schedtune.boost 20

    write /dev/stune/foreground/schedtune.ontime_en 1
    write /dev/stune/foreground/schedtune.util_est_en 1
    write /dev/stune/foreground/schedtune.prefer_idle 1
    write /dev/stune/foreground/schedtune.prefer_perf 0
    write /dev/stune/foreground/schedtune.boost 5

    write /dev/stune/background/schedtune.ontime_en 0
    write /dev/stune/background/schedtune.util_est_en 0
    write /dev/stune/background/schedtune.prefer_idle 0
    write /dev/stune/background/schedtune.prefer_perf 0
    write /dev/stune/background/schedtune.boost 0

    # Clear any boot-time CPU/GPU max caps
    write /sys/power/cpufreq_max_limit -1
    write /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq 1950000
    write /sys/devices/system/cpu/cpu4/cpufreq/scaling_max_freq 2314000
    write /sys/devices/system/cpu/cpu6/cpufreq/scaling_max_freq 2730000
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 0
    write /sys/kernel/gpu/gpu_max_clock 702000

    # VM & Mali-G76 MP12 baseline smoothness
    write /proc/sys/vm/swappiness 35
    write /proc/sys/vm/vfs_cache_pressure 45
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/devices/platform/18500000.mali/highspeed_delay 0
    write /sys/devices/platform/18500000.mali/dvfs_period 16
    write /sys/devices/platform/18500000.mali/polling_speed 16
    write /sys/devices/platform/18500000.mali/highspeed_clock 572000
    write /sys/devices/platform/18500000.mali/highspeed_load 35
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=1
    write /dev/stune/top-app/schedtune.ontime_en 1
    write /dev/stune/top-app/schedtune.util_est_en 1
    write /dev/stune/top-app/schedtune.prefer_idle 1
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 15
    write /dev/stune/foreground/schedtune.ontime_en 1
    write /dev/stune/foreground/schedtune.util_est_en 1
    write /dev/stune/foreground/schedtune.prefer_idle 1
    write /dev/stune/foreground/schedtune.prefer_perf 0
    write /dev/stune/foreground/schedtune.boost 5
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 0
    write /sys/kernel/gpu/gpu_max_clock 702000
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000
    write /sys/devices/platform/18500000.mali/dvfs_period 16
    write /sys/devices/platform/18500000.mali/polling_speed 16
    write /sys/devices/platform/18500000.mali/highspeed_clock 572000
    write /sys/devices/platform/18500000.mali/highspeed_load 38

on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=2
    write /sys/power/cpufreq_max_limit -1
    write /sys/devices/system/cpu/cpu6/cpufreq/scaling_max_freq 2730000
    write /dev/stune/top-app/schedtune.ontime_en 1
    write /dev/stune/top-app/schedtune.util_est_en 1
    write /dev/stune/top-app/schedtune.prefer_idle 1
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 25
    write /dev/stune/foreground/schedtune.ontime_en 1
    write /dev/stune/foreground/schedtune.util_est_en 1
    write /dev/stune/foreground/schedtune.prefer_idle 1
    write /dev/stune/foreground/schedtune.prefer_perf 0
    write /dev/stune/foreground/schedtune.boost 8
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 0
    write /sys/kernel/gpu/gpu_max_clock 702000
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/kernel/gpu/gpu_min_clock 325000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 325000
    write /sys/devices/platform/18500000.mali/dvfs_period 12
    write /sys/devices/platform/18500000.mali/polling_speed 12
    write /sys/devices/platform/18500000.mali/highspeed_clock 702000
    write /sys/devices/platform/18500000.mali/highspeed_load 30

# Re-assert GPU floor after sdhms_relax=0 resets dvfs_min_lock=-1
on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=0 && property:persist.sys.beyondx.perf_mode=1
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 0
    write /sys/kernel/gpu/gpu_max_clock 702000
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=0 && property:persist.sys.beyondx.perf_mode=2
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 0
    write /sys/kernel/gpu/gpu_max_clock 702000
    write /sys/kernel/gpu/gpu_min_clock 325000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 325000
"""
    base.write_text_meta(rc_path, rc_txt, 0, 0, 0o644, "u:object_r:vendor_configs_file:s0")
    print(f"  [+] Installed {rc_path}", flush=True)

    print("=== [3/3] Building & Mount-Verifying Boot #55 vendor.img (EROFS lz4) ===", flush=True)
    erofs.LIMITS["vendor"] = VENDOR_LIMIT
    erofs.build_erofs("vendor", VEN, "/vendor", "u:object_r:vendor_file:s0", "lz4")
    erofs.verify_erofs("vendor", [
        "build.prop",
        "etc/task_profiles.json",
        "etc/hyper/config_vendor.json",
        "etc/hyper/config_chipset.json",
        "etc/init/beyondx_smooth_b53.rc",
    ])
    vmnt = Path("/tmp/verify_ven_b55")
    vmnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "vendor.img"), str(vmnt)], check=True)
    try:
        cv_v = json.loads((vmnt / "etc/hyper/config_vendor.json").read_text(encoding="utf-8"))
        by_name = {r["Name"]: r for r in cv_v["Resources"]}
        assert by_name["GPUMaxFreq"]["BoostPath"] == ""
        assert by_name["CPUMaxFreq"]["BoostPath"] == ""
        assert by_name["GPUMinFreq"]["DefaultValue"] == "260000"
        assert (vmnt / "etc/task_profiles.json").is_file()
        print("  [+++] Boot #55 vendor.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(vmnt)], check=False)
        vmnt.rmdir()

    shutil.copyfile(OUT / "vendor.img", REL / "vendor.img")
    print(f"\n[+++] Boot #55 vendor.img ({(REL/'vendor.img').stat().st_size/(1024**2):.1f} MB) READY in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
