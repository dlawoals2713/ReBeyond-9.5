#!/usr/bin/env python3
"""
Boot #57 — ReBeyond.X-9.5 (One UI 9.5 Beta 3 S948BXXU7ZZLC) Full System + Vendor Patcher:
  SYSTEM:
    1. Install Boot #57 BeyondXRomSettings.apk (v3.0-ReBeyond: EN/KO, zero middledots,
       ReBeyond Settings branding, 5 broken toggles fixed, HBM save/restore, custom anim input).
    2. Install Boot #57 framework.jar & services.jar (Chrome/WebView NativeZygote Linux 4.14 fix
       + BeyondXHooks restart_sysui trigger).
    3. Install Boot #57 SystemUI.apk (Status Bar Clock Seconds live hook).
    4. Update /system/etc/init/un1ca_beyondx_perf.rc with beyondx_restart_sysui service
       (/system/bin/am crash --user 0 com.android.systemui) + bump AOT stamp to b57.
    5. Patch /system/lib64/libremotedisplay_wfd.so:
       - Force Wireless DeX / Smart View max resolution to 1280x720@30fps (CEA[5])
       - Disable QHD & HEVC so c2.android.avc.encoder runs smoothly in real time at 720p30.
    6. Rebuild & mount-verify system.img -> /mnt/d/Work/release/system.img.
  VENDOR:
    7. Switch zram0 compression algorithm to zstd in /vendor/etc/init/init.ramplus.rc
       for ~30% better RAM compression & reduced app refreshes on 8GB RAM.
    8. Fix SurfaceFlinger 60Hz frame-pacing budgets in /vendor/build.prop
       (app.duration 10.1ms -> 16.6ms so 11-16ms frames don't drop to 30fps!).
    9. Expand /dev/cpuset/foreground/cpus to 0-7 & tune foreground schedtune in beyondx_smooth_b53.rc.
    10. Rebuild & mount-verify vendor.img -> /mnt/d/Work/release/vendor.img.
"""
import os
import shutil
import struct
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
VEN = W / "vendor"
OUT = Path("/mnt/porting/out")
REL = Path("/mnt/d/Work/release")
SRC = Path("/mnt/d/Work/tmp/b57_final")


def get_ctx(p: Path, default: str) -> str:
    try:
        return os.getxattr(p, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    except OSError:
        return default


def install_file(src: Path, dst: Path, mode=0o644, clean_oat=True):
    assert src.is_file(), f"Missing source: {src}"
    assert dst.is_file(), f"Missing target: {dst}"
    st = os.lstat(dst)
    ctx = get_ctx(dst, "u:object_r:system_file:s0")
    shutil.copyfile(src, dst)
    base.set_meta(dst, st.st_uid, st.st_gid, mode, ctx)
    if clean_oat:
        oat = dst.parent / "oat"
        if oat.is_dir():
            shutil.rmtree(oat)
    print(f"  [+] Installed {dst.relative_to(W)} ({dst.stat().st_size / (1024*1024):.2f} MB, ctx={ctx})", flush=True)


def patch_wfd_720p(wfd: Path):
    st = os.lstat(wfd)
    ctx = os.getxattr(wfd, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    data = bytearray(wfd.read_bytes())

    def patch_insn(off: int, expected_hex: str, new_hex: str, label: str):
        exp = struct.pack("<I", int(expected_hex, 16))
        new = struct.pack("<I", int(new_hex, 16))
        cur = bytes(data[off:off + 4])
        if cur == new:
            print(f"  [=] WFD 0x{off:x} ({label}) already patched", flush=True)
            return
        assert cur == exp, f"WFD mismatch @ 0x{off:x} ({label}): got {cur.hex()}, expected {exp.hex()}"
        data[off:off + 4] = new
        print(f"  [+++] WFD patched 0x{off:x} ({label}): {expected_hex} -> {new_hex}", flush=True)

    # 1. Disable QHD video formats (setSupportingQHDVideoFormats -> ret)
    patch_insn(0x14e8c4, "d503233f", "d65f03c0", "setSupportingQHDVideoFormats -> ret")

    # 2. Cap native resolution & enableResolutionUpto to CEA[5] = 1280x720@30fps
    for off in (0x14eb5c, 0x14eb74, 0x14eb9c, 0x14ebb0, 0x14ebdc, 0x14ebf4):
        patch_insn(off, "528000e3", "528000a3", "CEA index 7 (1080p) -> 5 (720p30)")

    # 3. Cap maxWidth 3840 (0xf00) -> 1280 (0x500)
    for off in (0x14eb80, 0x14ebbc, 0x14ec00):
        patch_insn(off, "5281e006", "5280a006", "maxWidth 3840 -> 1280")

    # 4. Cap maxHeight 2160 (0x870) -> 720 (0x2d0)
    for off in (0x14eb84, 0x14ebc0, 0x14ec04):
        patch_insn(off, "52810e07", "52805a07", "maxHeight 2160 -> 720")

    # 5. Skip H.265 (codec=2) so fast H.264 720p30 is always negotiated
    patch_insn(0x14ebcc, "36000254", "14000012", "Skip HEVC codec -> b 0x14ec14")

    wfd.write_bytes(bytes(data))
    base.set_meta(wfd, st.st_uid, st.st_gid, 0o644, ctx)


def patch_rc_and_perf():
    # 1. System init RC: add beyondx_restart_sysui service & trigger
    rc_p = SYS / "etc/init/un1ca_beyondx_perf.rc"
    st = os.lstat(rc_p)
    ctx = get_ctx(rc_p, "u:object_r:system_file:s0")
    rc_txt = rc_p.read_text(encoding="utf-8")

    restart_block = """
service beyondx_restart_sysui /system/bin/am crash --user 0 com.android.systemui
    class late_start
    user shell
    group shell log
    seclabel u:r:shell:s0
    disabled
    oneshot
"""
    trigger_block = """
# Clean SystemUI restart triggered from ReBeyond Settings (Power menu, Punch-Hole VI, Clock Seconds)
on property:sys.beyondx.restart_sysui=1
    setprop sys.beyondx.restart_sysui 0
    start beyondx_restart_sysui
"""
    if "service beyondx_restart_sysui" not in rc_txt:
        rc_txt = rc_txt.replace("on property:sys.boot_completed=1", restart_block.lstrip("\n") + "\non property:sys.boot_completed=1", 1)
    if "on property:sys.beyondx.restart_sysui=1" not in rc_txt:
        rc_txt = rc_txt.rstrip() + "\n" + trigger_block
    base.write_text_meta(rc_p, rc_txt, st.st_uid, st.st_gid, 0o644, ctx)
    print("  [+] Added beyondx_restart_sysui service & trigger to un1ca_beyondx_perf.rc", flush=True)

    # 2. Bump AOT stamp to b57
    sh_p = SYS / "bin/un1ca_beyondx_perf.sh"
    st_sh = os.lstat(sh_p)
    ctx_sh = get_ctx(sh_p, "u:object_r:system_file:s0")
    sh_txt = sh_p.read_text(encoding="utf-8")
    sh_txt = sh_txt.replace(".beyondx_aot_stamp_b52", ".beyondx_aot_stamp_b57")
    sh_txt = sh_txt.replace(".beyondx_aot_stamp_b50", ".beyondx_aot_stamp_b57")
    base.write_text_meta(sh_p, sh_txt, st_sh.st_uid, st_sh.st_gid, 0o755, ctx_sh)
    print("  [+] Updated AOT stamp to .beyondx_aot_stamp_b57", flush=True)

    # 3. Vendor init.ramplus.rc: switch zram0 comp_algorithm to zstd before swapon_all
    rp_p = VEN / "etc/init/init.ramplus.rc"
    st_rp = os.lstat(rp_p)
    ctx_rp = get_ctx(rp_p, "u:object_r:vendor_configs_file:s0")
    rp_txt = rp_p.read_text(encoding="utf-8")
    if "comp_algorithm zstd" not in rp_txt:
        rp_txt = rp_txt.replace(
            "    swapon_all /vendor/etc/fstab.ramplus",
            "    write /sys/block/zram0/comp_algorithm zstd\n    swapon_all /vendor/etc/fstab.ramplus",
            1,
        )
        base.write_text_meta(rp_p, rp_txt, st_rp.st_uid, st_rp.st_gid, 0o644, ctx_rp)
        print("  [+++] Enabled zstd compression on zram0 in vendor/etc/init/init.ramplus.rc", flush=True)
    else:
        print("  [=] zram0 zstd already present in init.ramplus.rc", flush=True)

    # 4. Vendor build.prop: fix SurfaceFlinger 60Hz app/sf durations (10.1ms -> 16.6ms app budget!)
    vp_p = VEN / "build.prop"
    st_vp = os.lstat(vp_p)
    ctx_vp = get_ctx(vp_p, "u:object_r:vendor_file:s0")
    vp_txt = vp_p.read_text(encoding="utf-8")
    sf_replacements = {
        "debug.sf.late.sf.duration=6100000": "debug.sf.late.sf.duration=10500000",
        "debug.sf.late.app.duration=10500000": "debug.sf.late.app.duration=16600000",
        "debug.sf.early.sf.duration=6500000": "debug.sf.early.sf.duration=10500000",
        "debug.sf.early.app.duration=10100000": "debug.sf.early.app.duration=16600000",
        "debug.sf.earlyGl.sf.duration=6500000": "debug.sf.earlyGl.sf.duration=13500000",
        "debug.sf.earlyGl.app.duration=10100000": "debug.sf.earlyGl.app.duration=16600000",
    }
    for old_l, new_l in sf_replacements.items():
        if old_l in vp_txt:
            vp_txt = vp_txt.replace(old_l, new_l, 1)
            print(f"  [+++] vendor/build.prop: {old_l} -> {new_l}", flush=True)
    base.write_text_meta(vp_p, vp_txt, st_vp.st_uid, st_vp.st_gid, st_vp.st_mode & 0o777, ctx_vp)

    # 5. Vendor beyondx_smooth_b53.rc: expand foreground cpuset to 0-7 & tune foreground boost
    bs_p = VEN / "etc/init/beyondx_smooth_b53.rc"
    st_bs = os.lstat(bs_p)
    ctx_bs = get_ctx(bs_p, "u:object_r:vendor_configs_file:s0")
    bs_txt = bs_p.read_text(encoding="utf-8")
    if "write /dev/cpuset/foreground/cpus 0-7" not in bs_txt:
        bs_txt = bs_txt.replace(
            "    # Clear any boot-time CPU/GPU max caps",
            "    # Give foreground (Launcher / apps) access to all 8 cores (fixes missing CPU3)\n"
            "    write /dev/cpuset/foreground/cpus 0-7\n\n"
            "    # Clear any boot-time CPU/GPU max caps",
            1,
        )
    bs_txt = bs_txt.replace("write /dev/stune/foreground/schedtune.boost 5", "write /dev/stune/foreground/schedtune.boost 10")
    bs_txt = bs_txt.replace("write /dev/stune/foreground/schedtune.boost 8", "write /dev/stune/foreground/schedtune.boost 14")
    base.write_text_meta(bs_p, bs_txt, st_bs.st_uid, st_bs.st_gid, 0o644, ctx_bs)
    print("  [+++] Tuned beyondx_smooth_b53.rc (foreground cpus=0-7, boost 10/14)", flush=True)


def main():
    t0 = time.time()
    os.system("mkdir -p /mnt/porting && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)")

    print("=== [1/4] Installing Boot #57 APK/JAR artifacts into /mnt/porting/work/system ===", flush=True)
    install_file(SRC / "BeyondXRomSettings.apk", SYS / "priv-app/BeyondXRomSettings/BeyondXRomSettings.apk")
    install_file(SRC / "framework.jar", SYS / "framework/framework.jar")
    install_file(SRC / "services.jar", SYS / "framework/services.jar")
    install_file(SRC / "SystemUI.apk", SYS / "system_ext/priv-app/SystemUI/SystemUI.apk")

    # Also clean stale boot-framework oat if any in system/framework/arm64 (keep intact if boot art, only clear services/systemui/romsettings oat)
    for oat_p in [
        SYS / "framework/oat",
        SYS / "system_ext/priv-app/SystemUI/oat",
        SYS / "priv-app/BeyondXRomSettings/oat",
    ]:
        if oat_p.is_dir():
            shutil.rmtree(oat_p)

    print("\n=== [2/4] Patching libremotedisplay_wfd.so (Wireless DeX 720p30) & RC/Perf configs ===", flush=True)
    patch_wfd_720p(SYS / "lib64/libremotedisplay_wfd.so")
    patch_rc_and_perf()

    print("\n=== [3/4] Rebuilding & Mount-Verifying Boot #57 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    erofs.verify_erofs("system", [
        "system/priv-app/BeyondXRomSettings/BeyondXRomSettings.apk",
        "system/framework/framework.jar",
        "system/framework/services.jar",
        "system/system_ext/priv-app/SystemUI/SystemUI.apk",
        "system/lib64/libremotedisplay_wfd.so",
        "system/etc/init/un1ca_beyondx_perf.rc",
        "system/bin/surfaceflinger",
        "system/build.prop",
    ])
    smnt = Path("/tmp/verify_sys_b57")
    smnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "system.img"), str(smnt)], check=True)
    try:
        wb = (smnt / "system/lib64/libremotedisplay_wfd.so").read_bytes()
        assert struct.unpack_from("<I", wb, 0x14e8c4)[0] == 0xd65f03c0
        assert struct.unpack_from("<I", wb, 0x14eb5c)[0] == 0x528000a3
        assert struct.unpack_from("<I", wb, 0x14eb80)[0] == 0x5280a006
        assert struct.unpack_from("<I", wb, 0x14eb84)[0] == 0x52805a07
        assert struct.unpack_from("<I", wb, 0x14ebcc)[0] == 0x14000012
        rc_v = (smnt / "system/etc/init/un1ca_beyondx_perf.rc").read_text()
        assert "service beyondx_restart_sysui" in rc_v
        print("  [+++] Boot #57 system.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(smnt)], check=False)
        smnt.rmdir()
    shutil.copyfile(OUT / "system.img", REL / "system.img")

    print("\n=== [4/4] Rebuilding & Mount-Verifying Boot #57 vendor.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("vendor", VEN, "/vendor", "u:object_r:vendor_file:s0", "lz4")
    erofs.verify_erofs("vendor", [
        "build.prop",
        "etc/init/init.ramplus.rc",
        "etc/init/beyondx_smooth_b53.rc",
        "etc/task_profiles.json",
        "etc/hyper/config_vendor.json",
    ])
    vmnt = Path("/tmp/verify_ven_b57")
    vmnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "vendor.img"), str(vmnt)], check=True)
    try:
        assert "comp_algorithm zstd" in (vmnt / "etc/init/init.ramplus.rc").read_text()
        assert "debug.sf.late.app.duration=16600000" in (vmnt / "build.prop").read_text()
        assert "write /dev/cpuset/foreground/cpus 0-7" in (vmnt / "etc/init/beyondx_smooth_b53.rc").read_text()
        print("  [+++] Boot #57 vendor.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(vmnt)], check=False)
        vmnt.rmdir()
    shutil.copyfile(OUT / "vendor.img", REL / "vendor.img")

    # Sync b57_final back into b3_final? Keep b57_final separate so b3_final stays clean backup!
    print(f"\n[+++] Boot #57 system.img ({(REL/'system.img').stat().st_size/(1024**3):.2f} GB) + vendor.img ({(REL/'vendor.img').stat().st_size/(1024**2):.1f} MB) READY in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
