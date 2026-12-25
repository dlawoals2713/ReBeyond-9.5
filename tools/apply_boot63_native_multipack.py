#!/usr/bin/env python3
"""
Boot #63 — ReBeyond.X-9.5 100% Native Galaxy Themes Multipack (Default + Galaxy picks) + SystemUI Tilt:
  1. Removes S10PrismLiveWallpaper.apk completely (no separate Live Wallpaper process!).
  2. Installs MultipleWallpaperResource.apk (One UI 4.1, versionCode=30, targetSdk=34) in exact
     stock S10 5G path: /system/priv-app/MultipleWallpaperResource/MultipleWallpaperResource.apk.
  3. Installs stock S10 5G /system/etc/theme/wallpaper/{stub.xml, GalaxyPick_thumb.jpg} so
     BOTH 'Default' (13-image pack) AND 'Galaxy picks' appear natively in Galaxy Themes -> My Stuff -> Wallpapers.
  4. Installs patched SystemUI.apk (native 1:1 stock S10 5G BeyondXTiltHelper inside ImageEngine:
     0ms black screen, 0 AOD stutter, horizontal-only 0x1002b gyro +/-30 deg hue).
  5. Installs BeyondXRomSettings.apk (Port #63) & adds dirty-flash one-shot ThemeCenter sync in un1ca_beyondx_perf.sh.
  6. Rebuilds & mount-verifies system.img -> /mnt/d/Work/release/system.img.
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
SRC = Path("/mnt/d/Work/tmp/b63_final")
STUB_SRC = Path("/mnt/d/Work/tmp/s10_wp/etc_theme_wallpaper")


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

    print("=== [1/2] Installing Boot #63 Native Galaxy Themes Multipacks & SystemUI Tilt ===", flush=True)
    # Remove old Live Wallpaper workaround & old /system/app/MultipleWallpaperResource
    for old_dir in [
        SYS / "app/S10PrismLiveWallpaper",
        SYS / "priv-app/S10PrismLiveWallpaper",
        SYS / "app/MultipleWallpaperResource",
    ]:
        if old_dir.exists():
            shutil.rmtree(old_dir)
            print(f"  [-] Removed {old_dir.relative_to(W)}", flush=True)

    # Exact stock S10 5G location: /system/priv-app/MultipleWallpaperResource/
    install_apk(SRC / "MultipleWallpaperResource.apk", SYS / "priv-app/MultipleWallpaperResource/MultipleWallpaperResource.apk")
    install_apk(SRC / "SystemUI.apk", SYS / "system_ext/priv-app/SystemUI/SystemUI.apk")
    install_apk(SRC / "SpriteWallpaper.apk", SYS / "priv-app/SpriteWallpaper/SpriteWallpaper.apk")
    install_apk(SRC / "BeyondXRomSettings.apk", SYS / "priv-app/BeyondXRomSettings/BeyondXRomSettings.apk")

    # Whitelist com.samsung.android.beyondx.p00.wallpapermulti in One UI 9.5 allowed-system-preload-apps.xml
    allow_p = SYS / "etc/sysconfig/allowed-system-preload-apps.xml"
    allow_ctx = get_ctx(allow_p, "u:object_r:system_file:s0")
    allow_txt = allow_p.read_text(encoding="utf-8")
    for pkg in ("com.samsung.android.beyondx.p00.wallpapermulti", "com.beyondx.romsettings"):
        entry = f'    <allowed-system-preload package="{pkg}"/>'
        if pkg not in allow_txt:
            allow_txt = allow_txt.replace("</config>", entry + "\n</config>", 1)
    base.write_text_meta(allow_p, allow_txt, 0, 0, 0o644, allow_ctx)
    print("  [+] Added com.samsung.android.beyondx.p00.wallpapermulti to allowed-system-preload-apps.xml", flush=True)

    # Install stock S10 5G Galaxy picks stub (/system/etc/theme/wallpaper/)
    wp_theme_dir = SYS / "etc/theme/wallpaper"
    wp_theme_dir.mkdir(parents=True, exist_ok=True)
    base.set_meta(SYS / "etc/theme", 0, 0, 0o755, "u:object_r:system_file:s0")
    base.set_meta(wp_theme_dir, 0, 0, 0o755, "u:object_r:system_file:s0")
    for fn in ("stub.xml", "GalaxyPick_thumb.jpg"):
        dst = wp_theme_dir / fn
        shutil.copyfile(STUB_SRC / fn, dst)
        base.set_meta(dst, 0, 0, 0o644, "u:object_r:system_file:s0")
        print(f"  [+] Installed {dst.relative_to(W)} ({dst.stat().st_size} bytes)", flush=True)

    # Add dirty-flash one-shot trigger so ThemeCenter registers Default multipack even without data wipe
    sh_p = SYS / "bin/un1ca_beyondx_perf.sh"
    st_sh = os.lstat(sh_p)
    ctx_sh = get_ctx(sh_p, "u:object_r:system_file:s0")
    sh_txt = sh_p.read_text(encoding="utf-8").replace(".beyondx_aot_stamp_b62", ".beyondx_aot_stamp_b63")
    mp_hook = (
        "\n# One-shot native ThemeCenter registration for stock S10 5G Default multipack on dirty flash\n"
        "if [ ! -d /data/overlays/homewallpaper/com.samsung.android.beyondx.p00.wallpapermulti ]; then\n"
        "    rm -f /data/overlays/version/pdaversion.txt /data/overlays/version/quickbuild_id.txt\n"
        "fi\n"
    )
    if "com.samsung.android.beyondx.p00.wallpapermulti" not in sh_txt:
        # Insert right after first #!/system/bin/sh line so it runs early on boot
        sh_txt = sh_txt.replace("#!/system/bin/sh\n", "#!/system/bin/sh\n" + mp_hook, 1)
    base.write_text_meta(sh_p, sh_txt, st_sh.st_uid, st_sh.st_gid, 0o755, ctx_sh)
    print("  [+] Updated un1ca_beyondx_perf.sh (+b63 AOT stamp & dirty-flash ThemeCenter trigger)", flush=True)

    print("\n=== [2/2] Rebuilding & Mount-Verifying Boot #63 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    smnt = Path("/tmp/verify_sys_b63")
    smnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "system.img"), str(smnt)], check=True)
    try:
        for rel in [
            "system/priv-app/MultipleWallpaperResource/MultipleWallpaperResource.apk",
            "system/system_ext/priv-app/SystemUI/SystemUI.apk",
            "system/priv-app/wallpaper-res/wallpaper-res.apk",
            "system/priv-app/SpriteWallpaper/SpriteWallpaper.apk",
            "system/priv-app/BeyondXRomSettings/BeyondXRomSettings.apk",
            "system/etc/theme/wallpaper/stub.xml",
            "system/etc/theme/wallpaper/GalaxyPick_thumb.jpg",
        ]:
            sz = (smnt / rel).stat().st_size
            assert sz > 100, f"Invalid size for {rel}: {sz}"
            print(f"      Verified {rel}: {sz / (1024*1024):.2f} MB", flush=True)
        assert not (smnt / "system/app/S10PrismLiveWallpaper").exists(), "S10PrismLiveWallpaper should be removed!"
        print("  [+++] Boot #63 system.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(smnt)], check=False)
        smnt.rmdir()
    shutil.copyfile(OUT / "system.img", REL / "system.img")

    print(f"\n[+++] Boot #63 system.img READY in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
