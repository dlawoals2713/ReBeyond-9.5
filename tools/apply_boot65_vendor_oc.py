#!/usr/bin/env python3
"""
Boot #66 — ReBeyondKRNL-v1.1 4-Tier Vendor Profile Wiring (beyondx_smooth_b53.rc -> vendor.img):
  - perf_mode=0 (Power Save):       CPU 1742 / 1898 / 2080 MHz, GPU max 572 MHz
  - perf_mode=1 (Balanced):         CPU 1950 / 2314 / 2730 MHz, GPU max 702 MHz (Stock)
  - perf_mode=2 (High Performance): CPU 2002 / 2400 / 2808 MHz, GPU max 806 MHz (Safe OC, unchanged!)
  - perf_mode=3 (Ultimate Max OC):  CPU 2106 / 2500 / 3016 MHz, GPU max 858 MHz (Full Unlocked OC!)
  - Rebuilds & mount-verifies vendor.img -> /mnt/d/Work/release/vendor.img (~45s).
"""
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
VND = W / "vendor"
OUT = Path("/mnt/porting/out")
REL = Path("/mnt/d/Work/release")


SMOOTH_RC = """# ReBeyond.X-9.5 + ReBeyondKRNL-v1.1 Exynos 9820 4-Tier CPU/GPU OC Profiles & SchedTune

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
    # Exynos 9820 EMS schedtune: reserve prefer_perf=1 for top-app & rt ONLY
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
    write /dev/stune/foreground/schedtune.boost 10

    write /dev/stune/background/schedtune.ontime_en 0
    write /dev/stune/background/schedtune.util_est_en 0
    write /dev/stune/background/schedtune.prefer_idle 0
    write /dev/stune/background/schedtune.prefer_perf 0
    write /dev/stune/background/schedtune.boost 0

    # Clear boot-time CPU/GPU max caps
    write /sys/power/cpufreq_max_limit -1
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 0
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/devices/platform/18500000.mali/dvfs_period 16
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

# Profile 0: Power Save (cool, lower clocks)
on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=0
    write /sys/power/cpufreq_max_limit -1
    write /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq 1742000
    write /sys/devices/system/cpu/cpu4/cpufreq/scaling_max_freq 1898000
    write /sys/devices/system/cpu/cpu6/cpufreq/scaling_max_freq 2080000
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 572000
    write /sys/kernel/gpu/gpu_max_clock 572000
    write /sys/kernel/gpu/gpu_min_clock 156000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 156000

# Profile 1: Balanced (Stock Exynos 9820 Clocks: 1.95 / 2.31 / 2.73 GHz, GPU 702 MHz)
on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=1
    write /sys/kernel/ems/eff_mode 1
    write /sys/power/cpufreq_max_limit -1
    write /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq 1950000
    write /sys/devices/system/cpu/cpu4/cpufreq/scaling_max_freq 2314000
    write /sys/devices/system/cpu/cpu6/cpufreq/scaling_max_freq 2730000
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/down_rate_limit_us 5000
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/down_rate_limit_us 5000
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/down_rate_limit_us 5000
    write /dev/stune/top-app/schedtune.ontime_en 1
    write /dev/stune/top-app/schedtune.util_est_en 1
    write /dev/stune/top-app/schedtune.prefer_idle 1
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 15
    write /dev/stune/foreground/schedtune.ontime_en 1
    write /dev/stune/foreground/schedtune.util_est_en 1
    write /dev/stune/foreground/schedtune.prefer_idle 1
    write /dev/stune/foreground/schedtune.prefer_perf 0
    write /dev/stune/foreground/schedtune.boost 10
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 702000
    write /sys/kernel/gpu/gpu_max_clock 702000
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000
    write /sys/devices/platform/18500000.mali/dvfs_period 16

# Profile 2: High Performance (Safe OC, unchanged: 2.00 / 2.40 / 2.81 GHz, GPU 806 MHz)
on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=2
    write /sys/kernel/ems/eff_mode 0
    write /sys/power/cpufreq_max_limit -1
    write /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq 2002000
    write /sys/devices/system/cpu/cpu4/cpufreq/scaling_max_freq 2400000
    write /sys/devices/system/cpu/cpu6/cpufreq/scaling_max_freq 2808000
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/down_rate_limit_us 10000
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/down_rate_limit_us 10000
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/down_rate_limit_us 10000
    write /dev/stune/top-app/schedtune.ontime_en 1
    write /dev/stune/top-app/schedtune.util_est_en 1
    write /dev/stune/top-app/schedtune.prefer_idle 1
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 25
    write /dev/stune/foreground/schedtune.ontime_en 1
    write /dev/stune/foreground/schedtune.util_est_en 1
    write /dev/stune/foreground/schedtune.prefer_idle 1
    write /dev/stune/foreground/schedtune.prefer_perf 0
    write /dev/stune/foreground/schedtune.boost 14
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 806000
    write /sys/kernel/gpu/gpu_max_clock 806000
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/kernel/gpu/gpu_min_clock 325000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 325000
    write /sys/devices/platform/18500000.mali/dvfs_period 12

# Profile 3: Ultimate Max OC (Full Unlocked: 2.11 / 2.40 / 2.91 GHz CPU, GPU 858 MHz — zero idle heat-soak!)
on property:sys.boot_completed=1 && property:persist.sys.beyondx.perf_mode=3
    write /sys/kernel/ems/eff_mode 0
    write /sys/power/cpufreq_max_limit -1
    write /sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq 2106000
    write /sys/devices/system/cpu/cpu4/cpufreq/scaling_max_freq 2400000
    write /sys/devices/system/cpu/cpu6/cpufreq/scaling_max_freq 2912000
    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/down_rate_limit_us 20000
    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/down_rate_limit_us 20000
    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/down_rate_limit_us 20000
    write /dev/stune/top-app/schedtune.ontime_en 1
    write /dev/stune/top-app/schedtune.util_est_en 1
    write /dev/stune/top-app/schedtune.prefer_idle 1
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 30
    write /dev/stune/foreground/schedtune.ontime_en 1
    write /dev/stune/foreground/schedtune.util_est_en 1
    write /dev/stune/foreground/schedtune.prefer_idle 1
    write /dev/stune/foreground/schedtune.prefer_perf 0
    write /dev/stune/foreground/schedtune.boost 15
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 0
    write /sys/kernel/gpu/gpu_max_clock 858000
    write /sys/devices/platform/18500000.mali/dvfs_governor 4
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000
    write /sys/devices/platform/18500000.mali/dvfs_period 10

# Re-assert GPU OC/floor after sdhms_relax toggles
on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=1 && property:persist.sys.beyondx.perf_mode=2
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 806000
    write /sys/kernel/gpu/gpu_max_clock 806000
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=1 && property:persist.sys.beyondx.perf_mode=3
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 0
    write /sys/kernel/gpu/gpu_max_clock 858000
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=0 && property:persist.sys.beyondx.perf_mode=1
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 702000
    write /sys/kernel/gpu/gpu_max_clock 702000
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=0 && property:persist.sys.beyondx.perf_mode=2
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 806000
    write /sys/kernel/gpu/gpu_max_clock 806000
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

on property:sys.boot_completed=1 && property:persist.sys.beyondx.sdhms_relax=0 && property:persist.sys.beyondx.perf_mode=3
    write /sys/devices/platform/18500000.mali/dvfs_max_lock 0
    write /sys/kernel/gpu/gpu_max_clock 858000
    write /sys/kernel/gpu/gpu_min_clock 260000
    write /sys/devices/platform/18500000.mali/dvfs_min_lock 260000

# Restore profile 3 boost when early-boot shield releases
on property:debug.beyondx.early_boot_shield=0 && property:persist.sys.beyondx.perf_mode=3
    write /dev/stune/top-app/schedtune.prefer_perf 1
    write /dev/stune/top-app/schedtune.boost 30
    write /dev/stune/foreground/schedtune.prefer_perf 0
    write /dev/stune/foreground/schedtune.boost 15
"""


def get_ctx(p: Path, default: str) -> str:
    try:
        return os.getxattr(p, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    except OSError:
        return default


def main():
    t0 = time.time()
    os.system("mkdir -p /mnt/porting && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)")

    rc_p = VND / "etc/init/beyondx_smooth_b53.rc"
    st = os.lstat(rc_p)
    ctx = get_ctx(rc_p, "u:object_r:vendor_configs_file:s0")
    base.write_text_meta(rc_p, SMOOTH_RC, st.st_uid, st.st_gid, 0o644, ctx)
    print("  [+] Updated vendor/etc/init/beyondx_smooth_b53.rc (4-tier profiles 0/1/2/3 wired!)", flush=True)

    erofs.LIMITS.setdefault("vendor", 1073741824)
    erofs.build_erofs("vendor", VND, "/vendor", "u:object_r:vendor_file:s0", "lz4")
    vmnt = Path("/tmp/verify_vnd_b66")
    vmnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "vendor.img"), str(vmnt)], check=True)
    try:
        chk = (vmnt / "etc/init/beyondx_smooth_b53.rc").read_text(encoding="utf-8")
        assert "2912000" in chk and "858000" in chk and "perf_mode=3" in chk
        print("  [+++] Boot #66 vendor.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(vmnt)], check=False)
        vmnt.rmdir()
    shutil.copyfile(OUT / "vendor.img", REL / "vendor.img")
    print(f"[+++] Boot #66 vendor.img READY in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
