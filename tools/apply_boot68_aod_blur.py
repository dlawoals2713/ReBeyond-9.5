#!/usr/bin/env python3
"""
Boot #68 — ReBeyond.X-9.5 System Image Builder:
  1. Installs patched AODService_v80.apk (native S10 5G 4-step LPM auto-brightness + one-shot
     TCS3701 lux init + SemContextMonitor(11,0) + AOD battery MATCH_PARENT cutout alignment).
  2. Installs patched framework.jar (SemBlurInfo$Builder.setRadius BLUR_MODE_WINDOW cap 100 /
     light_blur 48 for smooth Lockscreen / NowBar / ClockBlur GPU rendering).
  3. Installs updated SpriteWallpaper.apk (pre-renders 1.1x enter frame into Surface on sleep +
     synchronous enter arming on wake -> zero brief zoom-in flash).
  4. Preserves exact SELinux xattrs (u:object_r:system_file:s0) & rebuilds EROFS lz4 system.img.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/mnt/d/Work/tools")
import build_erofs_images as erofs

W = Path("/mnt/porting/work")
SYS = W / "system/system"
OUT = Path("/mnt/porting/out")
REL = Path("/mnt/d/Work/release")
B68_OUT = Path("/mnt/d/Work/tmp/b68_out")
B63_FINAL = Path("/mnt/d/Work/tmp/b63_final")


def install_with_xattr(src: Path, dst: Path, mode=0o644, ctx="u:object_r:system_file:s0"):
    assert src.exists(), f"Missing {src}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    oat_dir = dst.parent / "oat"
    if oat_dir.exists():
        shutil.rmtree(oat_dir)
    if dst.exists():
        try:
            ctx = os.getxattr(str(dst), "security.selinux").rstrip(b"\x00").decode("utf-8")
        except Exception:
            pass
    shutil.copyfile(src, dst)
    os.chown(dst, 0, 0)
    os.chmod(dst, mode)
    os.setxattr(str(dst), "security.selinux", ctx.encode("utf-8") + b"\x00")
    print(f"  [+] Installed {dst} ({dst.stat().st_size / 1024 / 1024:.2f} MB, ctx={ctx})", flush=True)


def main():
    t0 = time.time()
    os.system("mkdir -p /mnt/porting && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)")

    print("=== Boot #68: Installing patched AODService_v80, framework.jar, SpriteWallpaper ===", flush=True)
    install_with_xattr(B68_OUT / "AODService_v80.apk", SYS / "priv-app/AODService_v80/AODService_v80.apk")
    install_with_xattr(B68_OUT / "framework.jar", SYS / "framework/framework.jar")
    install_with_xattr(B63_FINAL / "SpriteWallpaper.apk", SYS / "priv-app/SpriteWallpaper/SpriteWallpaper.apk")

    print("\n=== Rebuilding & Mount-Verifying Boot #68 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    out_img = OUT / "system.img"

    mnt = Path("/tmp/verify_b68_sys")
    mnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro,loop", str(out_img), str(mnt)], check=True)
    try:
        for rel in [
            "system/priv-app/AODService_v80/AODService_v80.apk",
            "system/framework/framework.jar",
            "system/priv-app/SpriteWallpaper/SpriteWallpaper.apk",
            "system/bin/un1ca_beyondx_perf.sh",
        ]:
            p = mnt / rel
            assert p.exists() and p.stat().st_size > 1000, f"Verify failed: {p}"
            ctx = os.getxattr(str(p), "security.selinux").rstrip(b"\x00").decode("utf-8")
            print(f"  [OK] Verified {rel}: {p.stat().st_size / 1024 / 1024:.2f} MB (ctx={ctx})", flush=True)
    finally:
        subprocess.run(["umount", str(mnt)], check=False)

    rel_img = REL / "system.img"
    shutil.copyfile(out_img, rel_img)
    print(f"\n[+++] Boot #68 system.img READY: {rel_img} ({rel_img.stat().st_size / 1024 / 1024:.1f} MB) in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
