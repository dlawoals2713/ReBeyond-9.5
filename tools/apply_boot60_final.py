#!/usr/bin/env python3
"""
Boot #60 — ReBeyond.X-9.5 Final SYSTEM-ONLY Build:
  1. Install Boot #60 services.jar (ActiveServices redirects Chromium NativeOnlySandboxedProcessService*
     -> SandboxedProcessService* for 100% native Chrome rendering on Linux 4.14!)
     and BeyondXRomSettings.apk (Port #60).
  2. Bump AOT stamp to .beyondx_aot_stamp_b60.
  3. Rebuild & mount-verify ONLY system.img -> /mnt/d/Work/release/system.img.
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
SRC = Path("/mnt/d/Work/tmp/b60_final")


def get_ctx(p: Path, default: str) -> str:
    try:
        return os.getxattr(p, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    except OSError:
        return default


def install_file(src: Path, dst: Path):
    st = os.lstat(dst)
    ctx = get_ctx(dst, "u:object_r:system_file:s0")
    shutil.copyfile(src, dst)
    base.set_meta(dst, st.st_uid, st.st_gid, 0o644, ctx)
    oat = dst.parent / "oat"
    if oat.is_dir():
        shutil.rmtree(oat)
    print(f"  [+] Installed {dst.relative_to(W)} ({dst.stat().st_size / (1024*1024):.2f} MB)", flush=True)


def main():
    t0 = time.time()
    os.system("mkdir -p /mnt/porting && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)")

    print("=== [1/2] Installing Boot #60 services.jar + BeyondXRomSettings.apk ===", flush=True)
    install_file(SRC / "BeyondXRomSettings.apk", SYS / "priv-app/BeyondXRomSettings/BeyondXRomSettings.apk")
    install_file(SRC / "services.jar", SYS / "framework/services.jar")

    sh_p = SYS / "bin/un1ca_beyondx_perf.sh"
    st_sh = os.lstat(sh_p)
    ctx_sh = get_ctx(sh_p, "u:object_r:system_file:s0")
    sh_txt = sh_p.read_text(encoding="utf-8").replace(".beyondx_aot_stamp_b59", ".beyondx_aot_stamp_b60")
    base.write_text_meta(sh_p, sh_txt, st_sh.st_uid, st_sh.st_gid, 0o755, ctx_sh)

    print("\n=== [2/2] Rebuilding & Mount-Verifying Boot #60 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    smnt = Path("/tmp/verify_sys_b60")
    smnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "system.img"), str(smnt)], check=True)
    try:
        assert (smnt / "system/framework/services.jar").stat().st_size > 28_000_000
        assert (smnt / "system/priv-app/BeyondXRomSettings/BeyondXRomSettings.apk").stat().st_size > 50_000
        print("  [+++] Boot #60 system.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(smnt)], check=False)
        smnt.rmdir()
    shutil.copyfile(OUT / "system.img", REL / "system.img")

    print(f"\n[+++] Boot #60 system.img READY in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
