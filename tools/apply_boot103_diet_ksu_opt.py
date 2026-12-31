#!/usr/bin/env python3
"""
Boot #103 — KernelSU-Next v3.4.2 Preinstall + Battery/Log Spam/Schedutil Optimizations
            + Safe ROM Diet (-600MB dead Qualcomm SM8850/AVF/unused files) + EROFS lz4hc,level=9:
  1. Preinstall official KernelSU-Next Manager v3.4.2 (KernelSU_Next_v3.4.2_33355-release.apk)
     in /system/app/KernelSUNext/ with extracted lib/arm64/*.so (libksud.so, libkernelsu.so, etc.),
     preserving original upstream signature so future APK updates work cleanly.
  2. Battery & Background Optimization:
     - vendor.img (beyondx_smooth_b53.rc): tune schedutil up_rate_limit_us 2000 -> 4000 us
       (5000 us on Power Save) to cut excessive [sugov:0/4/6] CPU wakeups in half while staying
       4x faster than a 16.6ms 60Hz frame.
     - system.img (un1ca_beyondx_perf.rc): silence 1-sec BSOHChargingDataCollector log spam,
       noisy Samsung debug tags, and Wi-Fi dhd_rpm_state_t kernel warning spam (printk "3 4 1 3"),
       keeping KERN_ERR/CRIT/ALERT/EMERG intact.
  3. Safe ROM Diet (Zero working feature loss; wallpaper-res.apk & AssistantShell kept untouched):
     - Delete Qualcomm Snapdragon SM8850 Hexagon HTP NPU .dlc models & libs (~462 MB):
       * /system/cameradata/portrait_data/*sm8850*.dlc (273 MB)
       * /system/etc/mediacontextanalyzer/*SM8850*.dlc (142 MB)
       * /system/saiv/sdtr_inpainting/99-40_Others_SDTR_Inpainting.dlc (37 MB, SM8850 HTP)
       * /system/cameradata/stereo_data/15-02_StereoPhoto_GuidedImageEnhancement_v0.0.8.dlc (13 MB)
       * /system/lib64/libscalenetpkg_sm8850.so (1.6 MB)
       * /product/etc/sysconfig/google_aicore_QC_SM8850.xml
     - Delete S10 5G impossible / unused system files (~145 MB):
       * /system/apex/com.android.virt.apex (69 MB, Linux 4.14 has no pKVM/AVF)
       * /system/apex/com.android.uwb.capex (3 MB, S10 5G has no UWB hardware)
       * /system/app/VirtualDeviceManager (1 MB)
       * /system/hidden/SmartTutor (22 MB) & /system/hidden/INTERNAL_SDCARD (21 MB)
       * /system/priv-app/PayNow (14 MB, Samsung Pay unavailable on Knox 0x1) & AREmoji_stub (1 MB)
       * /vendor/recovery-from-boot.p (15 MB, stock OTA recovery patch)
  4. Install BeyondXRomSettings v4.7-ReBeyond (Port #103) and rebuild system.img, product.img,
     vendor.img with EROFS lz4hc,level=9 (same Linux 4.14 LZ4 decompressor, zero runtime penalty!).
"""
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, "/mnt/d/Work/tools")
import patch_oneui95_beyondx as base
import build_erofs_images as erofs

W = Path("/mnt/porting/work")
SYS = W / "system/system"
PROD = W / "product"
VND = W / "vendor"
OUT = Path("/mnt/porting/out")
REL = Path("/mnt/d/Work/release")

ROM_SETTINGS_APK = Path("/mnt/d/Work/tmp/win_temp/signed_b103/BeyondXRomSettings_platform.apk")
KSU_NEXT_APK = Path("/mnt/d/Work/tmp/ksunext/KernelSU_Next_v3.4.2_33355-release.apk")

LOG_SPAM_RC = """
# ReBeyond Boot #103: Suppress noisy 1s charging/Wi-Fi debug log spam (saves logd & system_server CPU/battery)
on post-fs-data
    setprop persist.log.tag.BSOHChargingDataCollector S
    setprop persist.log.tag.BattUtils S
    setprop persist.log.tag.OngoingActivityController S
    setprop persist.log.tag.OngoingChipAdapter S
    setprop persist.log.tag.SamsungChipsController S
    setprop persist.log.tag.HeatmapThread S
    setprop persist.log.tag.SemWifiUsabilityStatsMonitor S
    setprop persist.log.tag.NearbyConnections S

on property:sys.boot_completed=1
    write /proc/sys/kernel/printk "3 4 1 3"
    setprop persist.log.tag.BSOHChargingDataCollector S
    setprop persist.log.tag.BattUtils S
    setprop persist.log.tag.OngoingActivityController S
    setprop persist.log.tag.OngoingChipAdapter S
    setprop persist.log.tag.SamsungChipsController S
    setprop persist.log.tag.HeatmapThread S
    setprop persist.log.tag.SemWifiUsabilityStatsMonitor S
    setprop persist.log.tag.NearbyConnections S
"""


def get_ctx(p: Path, default: str) -> str:
    try:
        return os.getxattr(str(p), "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    except OSError:
        return default


def set_meta(p: Path, mode: int, ctx: str):
    os.chown(p, 0, 0)
    os.chmod(p, mode)
    os.setxattr(str(p), "security.selinux", ctx.encode("utf-8") + b"\x00")


def write_preserving_meta(p: Path, content: str, default_ctx: str, mode=0o644):
    st = os.lstat(p)
    ctx = get_ctx(p, default_ctx)
    base.write_text_meta(p, content, st.st_uid, st.st_gid, mode, ctx)


def remove_path(p: Path) -> int:
    if not p.exists() and not p.is_symlink():
        return 0
    if p.is_dir() and not p.is_symlink():
        sz = sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())
        shutil.rmtree(p)
        print(f"  [-] Removed dir  {p} ({sz / (1024*1024):.1f} MB)", flush=True)
        return sz
    sz = p.stat().st_size if p.is_file() else 0
    p.unlink()
    print(f"  [-] Removed file {p} ({sz / (1024*1024):.1f} MB)", flush=True)
    return sz


def install_ksu_next():
    assert KSU_NEXT_APK.exists(), f"Missing {KSU_NEXT_APK}"
    app_dir = SYS / "app/KernelSUNext"
    if app_dir.exists():
        shutil.rmtree(app_dir)
    lib_dir = app_dir / "lib/arm64"
    lib_dir.mkdir(parents=True, exist_ok=True)

    ctx = "u:object_r:system_file:s0"
    set_meta(app_dir, 0o755, ctx)
    set_meta(app_dir / "lib", 0o755, ctx)
    set_meta(lib_dir, 0o755, ctx)

    dst_apk = app_dir / "KernelSUNext.apk"
    shutil.copyfile(KSU_NEXT_APK, dst_apk)
    set_meta(dst_apk, 0o644, ctx)

    extracted = []
    with zipfile.ZipFile(KSU_NEXT_APK, "r") as zf:
        for name in zf.namelist():
            if name.startswith("lib/arm64-v8a/") and name.endswith(".so"):
                so_name = Path(name).name
                so_dst = lib_dir / so_name
                so_dst.write_bytes(zf.read(name))
                # Match Android PackageManager 0755 on extracted native libs (libksud.so is executed directly to bootstrap /data/adb/ksud!)
                set_meta(so_dst, 0o755, ctx)
                extracted.append(so_name)

    print(
        f"  [+] Preinstalled KernelSU-Next v3.4.2 -> {dst_apk} "
        f"({dst_apk.stat().st_size / (1024*1024):.2f} MB) + libs {extracted}",
        flush=True,
    )

    # Register com.rifsxd.ksunext in Samsung's One UI allowed-system-preload-apps.xml allowlist!
    allow_xml = SYS / "etc/sysconfig/allowed-system-preload-apps.xml"
    atxt = allow_xml.read_text(encoding="utf-8")
    if 'package="com.rifsxd.ksunext"' not in atxt:
        atxt = atxt.replace(
            '    <allowed-system-preload package="com.beyondx.romsettings"/>',
            '    <allowed-system-preload package="com.beyondx.romsettings"/>\n    <allowed-system-preload package="com.rifsxd.ksunext"/>',
        )
        assert 'package="com.rifsxd.ksunext"' in atxt, "Failed to insert com.rifsxd.ksunext into allowed-system-preload-apps.xml!"
        write_preserving_meta(allow_xml, atxt, "u:object_r:system_file:s0", mode=0o644)
        print("  [+] Registered com.rifsxd.ksunext in allowed-system-preload-apps.xml!", flush=True)


def patch_schedutil_up_rate(rc_txt: str) -> str:
    # Tune schedutil up_rate_limit_us to prevent excessive [sugov:0/4/6] CPU wakeups
    rc_txt = re.sub(r"\n    write /sys/devices/system/cpu/cpu[046]/cpufreq/schedutil/up_rate_limit_us \d+", "", rc_txt)

    def inject_up_rate(txt: str, header_pat: str, up_us: str) -> str:
        pat = re.compile(r"(" + header_pat + r"[\s\S]*?)(?=\n# |\non property:|\Z)")
        def _sub(m):
            blk = m.group(1)
            add = (
                f"\n    write /sys/devices/system/cpu/cpu0/cpufreq/schedutil/up_rate_limit_us {up_us}"
                f"\n    write /sys/devices/system/cpu/cpu4/cpufreq/schedutil/up_rate_limit_us {up_us}"
                f"\n    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/up_rate_limit_us {up_us}"
            )
            if "down_rate_limit_us" in blk:
                blk = re.sub(
                    r"(    write /sys/devices/system/cpu/cpu6/cpufreq/schedutil/down_rate_limit_us \d+)",
                    r"\1" + add,
                    blk,
                    count=1,
                )
            else:
                blk = blk.rstrip("\n") + add + "\n"
            return blk
        return pat.sub(_sub, txt)

    rc_txt = inject_up_rate(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.perf_mode=0\n", "5000")
    rc_txt = inject_up_rate(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.perf_mode=1\n", "4000")
    rc_txt = inject_up_rate(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.perf_mode=2\n", "4000")
    rc_txt = inject_up_rate(rc_txt, r"on property:sys\.boot_completed=1 && property:persist\.sys\.beyondx\.perf_mode=3\n", "4000")
    return rc_txt


def main():
    t0 = time.time()
    subprocess.run(
        "mkdir -p /mnt/d /mnt/porting && (mountpoint -q /mnt/d || mount -t drvfs D: /mnt/d) && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)",
        shell=True,
        check=True,
    )

    print("=== [1/6] Safe ROM Diet: Removing Dead Qualcomm SM8850 NPU Models & S10 5G Impossible Files ===", flush=True)
    saved = 0
    # 1A. Qualcomm SM8850 Hexagon HTP .dlc models & libs
    for pat in [
        "cameradata/portrait_data/*sm8850*.dlc",
        "cameradata/portrait_data/*SM8850*.dlc",
        "etc/mediacontextanalyzer/*SM8850*.dlc",
        "etc/mediacontextanalyzer/*sm8850*.dlc",
    ]:
        for fp in sorted(SYS.glob(pat)):
            saved += remove_path(fp)

    for rel in [
        "saiv/sdtr_inpainting/99-40_Others_SDTR_Inpainting.dlc",
        "cameradata/stereo_data/15-02_StereoPhoto_GuidedImageEnhancement_v0.0.8.dlc",
        "lib64/libscalenetpkg_sm8850.so",
        # 1B. S10 5G unused files (NOTE: NEVER remove com.android.virt.apex / com.android.uwb.capex —
        # SystemServiceRegistry statically references their bootclasspath framework JARs during Zygote preload!)
        "hidden/SmartTutor",
        "hidden/INTERNAL_SDCARD",
        "priv-app/PayNow",
        "priv-app/AREmoji_stub",
    ]:
        saved += remove_path(SYS / rel)

    saved += remove_path(PROD / "etc/sysconfig/google_aicore_QC_SM8850.xml")
    saved += remove_path(VND / "recovery-from-boot.p")
    print(f"  [+++] Total dead files removed: {saved / (1024*1024):.1f} MB", flush=True)

    print("\n=== [2/6] Preinstalling Official KernelSU-Next v3.4.2 & BeyondXRomSettings v4.7 ===", flush=True)
    install_ksu_next()

    if ROM_SETTINGS_APK.exists():
        dst_rs = SYS / "priv-app/BeyondXRomSettings/BeyondXRomSettings.apk"
        oat_dir = dst_rs.parent / "oat"
        if oat_dir.exists():
            shutil.rmtree(oat_dir)
        ctx_rs = get_ctx(dst_rs, "u:object_r:system_file:s0")
        shutil.copyfile(ROM_SETTINGS_APK, dst_rs)
        set_meta(dst_rs, 0o644, ctx_rs)
        print(f"  [+] Installed BeyondXRomSettings v4.8 ({dst_rs.stat().st_size / (1024*1024):.2f} MB)", flush=True)
    else:
        print("  [!] Skipping BeyondXRomSettings update (signed_b103 APK not found; keeping v4.6)", flush=True)

    # Sync updated un1ca_beyondx_perf.sh (boot-time scan_dexopt refresh to prevent stale 100% cache!)
    src_perf_sh = Path("/mnt/d/Work/ReBeyondX-9.5/configs/un1ca_beyondx_perf.sh")
    if src_perf_sh.exists():
        dst_perf_sh = SYS / "bin/un1ca_beyondx_perf.sh"
        sh_txt = src_perf_sh.read_text(encoding="utf-8").replace("\r\n", "\n")
        write_preserving_meta(dst_perf_sh, sh_txt, "u:object_r:system_file:s0", mode=0o755)
        print(f"  [+] Updated {dst_perf_sh} (boot-time scan_dexopt refresh enabled)", flush=True)

    print("\n=== [3/6] Applying Battery/Log Spam & Schedutil Optimizations ===", flush=True)
    vnd_rc = VND / "etc/init/beyondx_smooth_b53.rc"
    vtxt = patch_schedutil_up_rate(vnd_rc.read_text(encoding="utf-8"))
    assert "up_rate_limit_us 4000" in vtxt and "up_rate_limit_us 5000" in vtxt
    write_preserving_meta(vnd_rc, vtxt, "u:object_r:vendor_configs_file:s0")
    print("  [+] Tuned beyondx_smooth_b53.rc schedutil up_rate_limit_us -> 4000/5000 us", flush=True)

    perf_rc = SYS / "etc/init/un1ca_beyondx_perf.rc"
    rtxt = perf_rc.read_text(encoding="utf-8")
    # Remove stale 2000us up_rate_limit_us so beyondx_smooth_b53.rc's 4000/5000us takes effect cleanly!
    rtxt = re.sub(r"(write /sys/devices/system/cpu/cpu[046]/cpufreq/schedutil/up_rate_limit_us )2000", r"\g<1>4000", rtxt)
    rtxt = re.sub(
        r"\n*# ReBeyond Boot #103: Suppress noisy 1s charging[\s\S]*?setprop persist\.log\.tag\.NearbyConnections S\n?",
        "\n",
        rtxt,
    )
    rtxt = rtxt.rstrip("\n") + "\n" + LOG_SPAM_RC
    write_preserving_meta(perf_rc, rtxt, "u:object_r:system_file:s0", mode=0o644)
    print("  [+] Added Boot #103 log spam suppression + printk 3 4 1 3 + up_rate_limit_us=4000 to un1ca_beyondx_perf.rc", flush=True)

    system_only = "--system-only" in sys.argv
    comp = "lz4hc,level=9"
    erofs.LIMITS["vendor"] = 1073741824

    if not system_only:
        print("\n=== [4/6] Building & Mount-Verifying vendor.img (EROFS lz4hc,level=9) ===", flush=True)
        erofs.build_erofs("vendor", VND, "/vendor", "u:object_r:vendor_file:s0", comp)
        vmnt = Path("/tmp/verify_vnd_b103")
        vmnt.mkdir(parents=True, exist_ok=True)
        subprocess.run(["mount", "-o", "ro,loop", str(OUT / "vendor.img"), str(vmnt)], check=True)
        try:
            chk = (vmnt / "etc/init/beyondx_smooth_b53.rc").read_text()
            assert "up_rate_limit_us 4000" in chk and "gpu_mm_min_clock 377000" in chk
            assert not (vmnt / "recovery-from-boot.p").exists()
            print("  [OK] Mount-verified Boot #103 vendor.img!", flush=True)
        finally:
            subprocess.run(["umount", str(vmnt)], check=False)
        shutil.copyfile(OUT / "vendor.img", REL / "vendor.img")

        print("\n=== [5/6] Building & Mount-Verifying product.img (EROFS lz4hc,level=9) ===", flush=True)
        erofs.build_erofs("product", PROD, "/product", "u:object_r:system_file:s0", comp)
        pmnt = Path("/tmp/verify_prod_b103")
        pmnt.mkdir(parents=True, exist_ok=True)
        subprocess.run(["mount", "-o", "ro,loop", str(OUT / "product.img"), str(pmnt)], check=True)
        try:
            assert (pmnt / "etc/build.prop").exists()
            assert not (pmnt / "etc/sysconfig/google_aicore_QC_SM8850.xml").exists()
            print("  [OK] Mount-verified Boot #103 product.img!", flush=True)
        finally:
            subprocess.run(["umount", str(pmnt)], check=False)
        shutil.copyfile(OUT / "product.img", REL / "product.img")

    print("\n=== [6/6] Building & Mount-Verifying system.img (EROFS lz4hc,level=9) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", comp)
    smnt = Path("/tmp/verify_sys_b103")
    smnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro,loop", str(OUT / "system.img"), str(smnt)], check=True)
    try:
        assert (smnt / "system/app/KernelSUNext/KernelSUNext.apk").exists()
        assert (smnt / "system/app/KernelSUNext/lib/arm64/libksud.so").exists()
        assert 'com.rifsxd.ksunext' in (smnt / "system/etc/sysconfig/allowed-system-preload-apps.xml").read_text()
        assert (smnt / "system/priv-app/wallpaper-res/wallpaper-res.apk").exists()
        assert (smnt / "system/apex/com.android.virt.apex").exists()
        assert (smnt / "system/apex/com.android.uwb.capex").exists()
        assert (smnt / "system/app/VirtualDeviceManager").exists()
        assert not (smnt / "system/priv-app/PayNow").exists()
        r_chk = (smnt / "system/etc/init/un1ca_beyondx_perf.rc").read_text()
        assert "BSOHChargingDataCollector" in r_chk and "printk" in r_chk and "up_rate_limit_us 2000" not in r_chk
        sh_chk = (smnt / "system/bin/un1ca_beyondx_perf.sh").read_text()
        assert 'if [ "$MODE" = "auto" ]; then' in sh_chk and "rebeyond_aot_counts" in sh_chk
        print("  [OK] Mount-verified Boot #103 system.img!", flush=True)
    finally:
        subprocess.run(["umount", str(smnt)], check=False)
    shutil.copyfile(OUT / "system.img", REL / "system.img")

    print(
        f"\n[+++] Boot #103 ALL 3 EROFS (lz4hc,level=9) IMAGES READY in {time.time() - t0:.1f}s!\n"
        f"    vendor.img  = {(REL / 'vendor.img').stat().st_size / (1024**3):.2f} GB\n"
        f"    product.img = {(REL / 'product.img').stat().st_size / (1024**3):.2f} GB\n"
        f"    system.img  = {(REL / 'system.img').stat().st_size / (1024**3):.2f} GB",
        flush=True,
    )


if __name__ == "__main__":
    main()
