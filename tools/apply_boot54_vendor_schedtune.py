#!/usr/bin/env python3
"""
Boot #54 Exynos 9820 SchedTune Cgroup Restoration (vendor.img ONLY — ~60s build + 20s flash!):
  Root cause discovered on Boot #53:
    - S26 Ultra's /system/etc/task_profiles.json uses uclamp (unsupported on Linux 4.14)
      and ONLY joins /dev/cpuctl/*, NEVER joining /dev/stune/*!
    - Result: ALL 3,512 threads in Android (SurfaceFlinger, SystemUI, Launcher, system_server,
      apps, Geekbench) were trapped in root /dev/stune/ with boost=0, prefer_perf=0,
      prefer_idle=0, ontime_en=0, util_est_en=0 — while /dev/stune/top-app & foreground had 0 tasks!
  Fix:
    1. Install /vendor/etc/task_profiles.json (loaded LAST by libprocessgroup TaskProfiles::Load):
       - Overrides MaxPerformance, HighPerformance, HighPerformanceWI, SystemServicePerformance,
         RealtimePerformance, CameraServicePerformance, HighEnergySaving, ServicePerformance,
         NormalPerformance, Dex2oatPerformance to join BOTH `cpu` AND `schedtune` cgroups.
       - Re-declares all AggregateProfiles from /system/etc/task_profiles.json so their
         pre-resolved shared_ptr<TaskProfile> references bind to our new schedtune-enabled profiles!
    2. Upgrade /vendor/etc/init/beyondx_smooth_b53.rc:
       - Configure /dev/stune/rt (boost=25, prefer_idle=1, prefer_perf=1, ontime_en=1, util_est_en=1)
         and ensure 0664 system:system perms on all /dev/stune/*/{tasks,cgroup.procs}.
       - Enable ontime_en=1 & util_est_en=1 on root /dev/stune/ as well.
       - Set schedutil up_rate_limit_us=0 across all 3 Exynos 9820 clusters for instant burst ramp.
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
SYS = W / "system/system"
VEN = W / "vendor"
OUT = Path("/mnt/porting/out")
REL = Path("/mnt/d/Work/release")
VENDOR_LIMIT = 1_048_576_000


def build_vendor_task_profiles():
    sys_tp_path = SYS / "etc/task_profiles.json"
    sys_tp = json.loads(sys_tp_path.read_text(encoding="utf-8"))

    # Map performance profiles to BOTH cpu (cpuctl) AND schedtune (/dev/stune/*)
    stune_overrides = {
        "MaxPerformance":           ("top-app",           "top-app"),
        "HighPerformance":          ("foreground",        "foreground"),
        "HighPerformanceWI":        ("foreground_window", "foreground"),
        "SystemServicePerformance": ("foreground-boost",  "top-app"),
        "RealtimePerformance":      ("rt",                "rt"),
        "CameraServicePerformance": ("camera-daemon",     "top-app"),
        "HighEnergySaving":         ("background",        "background"),
        "ServicePerformance":       ("system-background", "background"),
        "Dex2oatPerformance":       ("dex2oat",           "background"),
        "NormalPerformance":        ("system",            ""),
    }

    profiles = []
    for name, (cpu_path, stune_path) in stune_overrides.items():
        profiles.append({
            "Name": name,
            "Actions": [
                {
                    "Name": "JoinCgroup",
                    "Params": {"Controller": "cpu", "Path": cpu_path},
                },
                {
                    "Name": "JoinCgroup",
                    "Params": {"Controller": "schedtune", "Path": stune_path},
                },
            ],
        })

    # Re-declare ALL AggregateProfiles from /system/etc/task_profiles.json so they bind
    # to the newly overridden Performance profiles above (TaskProfiles::Load resolves
    # sub-profile pointers eagerly when loading AggregateProfiles!).
    aggregates = sys_tp.get("AggregateProfiles", [])
    assert len(aggregates) >= 15, f"Unexpected AggregateProfiles count: {len(aggregates)}"

    vendor_tp = {
        "Attributes": [],
        "Profiles": profiles,
        "AggregateProfiles": aggregates,
    }
    return json.dumps(vendor_tp, indent=2) + "\n"


def main():
    t0 = time.time()
    print("=== [1/3] Installing /vendor/etc/task_profiles.json (Exynos 9820 schedtune bridge) ===", flush=True)
    tp_txt = build_vendor_task_profiles()
    # Validate JSON parses cleanly
    parsed = json.loads(tp_txt)
    print(f"  [+] Generated {len(parsed['Profiles'])} schedtune-bridged Profiles + {len(parsed['AggregateProfiles'])} AggregateProfiles", flush=True)
    tp_path = VEN / "etc/task_profiles.json"
    base.write_text_meta(tp_path, tp_txt, 0, 0, 0o644, "u:object_r:vendor_configs_file:s0")
    print(f"  [+] Installed {tp_path}", flush=True)

    print("=== [2/3] Updating /vendor/etc/init/beyondx_smooth_b53.rc (schedtune rt/root + instant ramp) ===", flush=True)
    rc_path = VEN / "etc/init/beyondx_smooth_b53.rc"
    rc_txt = """# BeyondX Boot #54 Exynos 9820 SchedTune + Mali-G76 MP12 GPU Smoothness Enforcement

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
    # Enable Exynos 9820 EMS ontime migration & util_est across root & rt stune groups
    write /dev/stune/schedtune.ontime_en 1
    write /dev/stune/schedtune.util_est_en 1
    write /dev/stune/schedtune.prefer_idle 0
    write /dev/stune/schedtune.prefer_perf 0
    write /dev/stune/schedtune.boost 0

    write /dev/stune/rt/schedtune.ontime_en 1
    write /dev/stune/rt/schedtune.util_est_en 1
    write /dev/stune/rt/schedtune.prefer_idle 1
    write /dev/stune/rt/schedtune.prefer_perf 1
    write /dev/stune/rt/schedtune.boost 25

    write /dev/stune/background/schedtune.ontime_en 0
    write /dev/stune/background/schedtune.util_est_en 0
    write /dev/stune/background/schedtune.prefer_idle 0
    write /dev/stune/background/schedtune.prefer_perf 0
    write /dev/stune/background/schedtune.boost 0

    # Zero-latency schedutil ramp-up on all 3 Exynos 9820 clusters
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/up_rate_limit_us 0
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/up_rate_limit_us 0
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/up_rate_limit_us 0

    # VM & Mali-G76 MP12 baseline smoothness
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
    write /dev/stune/top-app/schedtune.ontime_en 1
    write /dev/stune/top-app/schedtune.util_est_en 1
    write /dev/stune/top-app/schedtune.prefer_idle 1
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 18
    write /dev/stune/foreground/schedtune.ontime_en 1
    write /dev/stune/foreground/schedtune.util_est_en 1
    write /dev/stune/foreground/schedtune.prefer_idle 1
    write /dev/stune/foreground/schedtune.prefer_perf 1
    write /dev/stune/foreground/schedtune.boost 12
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000
    write /sys/devices/platform/18500000.mali/dvfs_period 16
    write /sys/devices/platform/18500000.mali/polling_speed 16
    write /sys/devices/platform/18500000.mali/highspeed_clock 572000
    write /sys/devices/platform/18500000.mali/highspeed_load 38

on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=2
    write /sys/devices/system/cpu/cpu6/cpufreq/scaling_max_freq 2730000
    write /dev/stune/top-app/schedtune.ontime_en 1
    write /dev/stune/top-app/schedtune.util_est_en 1
    write /dev/stune/top-app/schedtune.prefer_idle 1
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 30
    write /dev/stune/foreground/schedtune.ontime_en 1
    write /dev/stune/foreground/schedtune.util_est_en 1
    write /dev/stune/foreground/schedtune.prefer_idle 1
    write /dev/stune/foreground/schedtune.prefer_perf 1
    write /dev/stune/foreground/schedtune.boost 20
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

    print("=== [3/3] Building & Mount-Verifying Boot #54 vendor.img (EROFS lz4) ===", flush=True)
    erofs.LIMITS["vendor"] = VENDOR_LIMIT
    erofs.build_erofs("vendor", VEN, "/vendor", "u:object_r:vendor_file:s0", "lz4")
    erofs.verify_erofs("vendor", [
        "build.prop",
        "etc/task_profiles.json",
        "etc/init/beyondx_smooth_b53.rc",
        "lib/runtime32/omx/libnativewindow.so",
    ])
    vmnt = Path("/tmp/verify_ven_b54")
    vmnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "vendor.img"), str(vmnt)], check=True)
    try:
        tp_v = json.loads((vmnt / "etc/task_profiles.json").read_text(encoding="utf-8"))
        names = {p["Name"]: p["Actions"] for p in tp_v["Profiles"]}
        assert any(a["Params"].get("Controller") == "schedtune" and a["Params"].get("Path") == "top-app"
                   for a in names["MaxPerformance"])
        assert any(a["Params"].get("Controller") == "schedtune" and a["Params"].get("Path") == "foreground"
                   for a in names["HighPerformance"])
        assert len(tp_v["AggregateProfiles"]) >= 15
        print("  [+++] Boot #54 vendor.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(vmnt)], check=False)
        vmnt.rmdir()

    shutil.copyfile(OUT / "vendor.img", REL / "vendor.img")
    print(f"\n[+++] Boot #54 vendor.img ({(REL/'vendor.img').stat().st_size/(1024**2):.1f} MB) READY in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
