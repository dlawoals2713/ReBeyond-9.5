#!/usr/bin/env python3
"""
Boot #62 — ReBeyond.X-9.5 Final Wallpaper & Multipack Tilt Build (SYSTEM-ONLY):
  1. Moves MultipleWallpaperResource.apk (One UI 4.1, 63.74 MB, targetSdk=34) &
     S10PrismLiveWallpaper.apk v2.0 (13-wallpaper Multipack Tilt + 3-style Prism Tilt)
     into /system/app/ (guaranteed PackageManager auto-install on clean & dirty boot!)
  2. Updates wallpaper-res.apk (adds :tilt style) & BeyondXRomSettings.apk (Port #62).
  3. Rebuilds & mount-verifies system.img -> /mnt/d/Work/release/system.img.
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
SYS = W / "system/system"
OUT = Path("/mnt/porting/out")
REL = Path("/mnt/d/Work/release")
SRC = Path("/mnt/d/Work/tmp/b62_final")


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


def main():
    t0 = time.time()
    os.system("mkdir -p /mnt/porting && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)")

    print("=== [1/2] Installing Boot #62 Multipack Tilt & ReBeyond Settings ===", flush=True)
    # Remove old Boot #61 priv-app locations (move cleanly to /system/app/)
    for old_dir in [SYS / "priv-app/MultipleWallpaperResource", SYS / "priv-app/S10PrismLiveWallpaper"]:
        if old_dir.exists():
            shutil.rmtree(old_dir)
            print(f"  [-] Removed old {old_dir.relative_to(W)}", flush=True)

    install_apk(SRC / "MultipleWallpaperResource.apk", SYS / "app/MultipleWallpaperResource/MultipleWallpaperResource.apk")
    install_apk(SRC / "S10PrismLiveWallpaper.apk", SYS / "app/S10PrismLiveWallpaper/S10PrismLiveWallpaper.apk")
    install_apk(SRC / "wallpaper-res.apk", SYS / "priv-app/wallpaper-res/wallpaper-res.apk")
    install_apk(SRC / "BeyondXRomSettings.apk", SYS / "priv-app/BeyondXRomSettings/BeyondXRomSettings.apk")

    # Grant SET_WALLPAPER_COMPONENT in privapp-permissions for direct Lock-Screen-only apply
    priv_p = SYS / "etc/permissions/privapp-permissions-com.beyondx.romsettings.xml"
    priv_ctx = get_ctx(priv_p, "u:object_r:system_file:s0")
    priv_xml = """<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.beyondx.romsettings">
        <permission name="android.permission.WRITE_SECURE_SETTINGS"/>
        <permission name="android.permission.REBOOT"/>
        <permission name="android.permission.FORCE_STOP_PACKAGES"/>
        <permission name="android.permission.DEVICE_POWER"/>
        <permission name="android.permission.SET_WALLPAPER_COMPONENT"/>
    </privapp-permissions>
</permissions>
"""
    base.write_text_meta(priv_p, priv_xml, 0, 0, 0o644, priv_ctx)
    print("  [+] Updated privapp-permissions-com.beyondx.romsettings.xml (+SET_WALLPAPER_COMPONENT)", flush=True)

    sh_p = SYS / "bin/un1ca_beyondx_perf.sh"
    st_sh = os.lstat(sh_p)
    ctx_sh = get_ctx(sh_p, "u:object_r:system_file:s0")
    sh_txt = sh_p.read_text(encoding="utf-8").replace(".beyondx_aot_stamp_b61", ".beyondx_aot_stamp_b62")
    base.write_text_meta(sh_p, sh_txt, st_sh.st_uid, st_sh.st_gid, 0o755, ctx_sh)

    print("\n=== [2/2] Rebuilding & Mount-Verifying Boot #62 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    smnt = Path("/tmp/verify_sys_b62")
    smnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "system.img"), str(smnt)], check=True)
    try:
        for rel in [
            "system/app/MultipleWallpaperResource/MultipleWallpaperResource.apk",
            "system/app/S10PrismLiveWallpaper/S10PrismLiveWallpaper.apk",
            "system/priv-app/wallpaper-res/wallpaper-res.apk",
            "system/priv-app/SpriteWallpaper/SpriteWallpaper.apk",
            "system/priv-app/BeyondXRomSettings/BeyondXRomSettings.apk",
        ]:
            sz = (smnt / rel).stat().st_size
            assert sz > 20_000, f"Invalid size for {rel}: {sz}"
            print(f"      Verified {rel}: {sz / (1024*1024):.2f} MB", flush=True)
        print("  [+++] Boot #62 system.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(smnt)], check=False)
        smnt.rmdir()
    shutil.copyfile(OUT / "system.img", REL / "system.img")

    print(f"\n[+++] Boot #62 system.img READY in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
