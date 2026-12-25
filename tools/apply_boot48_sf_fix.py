#!/usr/bin/env python3
"""
Boot #48 Fix (Beta 3 SurfaceFlinger + protobuf-cpp-lite-6.33.5-absl20260526.so):
  - Copy Beta 3 /system/bin/surfaceflinger into /mnt/porting/work/system/system/bin/surfaceflinger
    preserving uid/gid/mode/SELinux.
  - Apply the 2 exact 4-byte NOPs for Exynos 9820 HWC2 log-spam suppression:
      * 0x54796c: 476a1094 -> 1f2003d5 (getDisplayConnectionType failed)
      * 0x62533c: d3f30c94 -> 1f2003d5 (chicken: perf_hint failed)
  - Verify zero missing NEEDED libraries on /system/bin/surfaceflinger.
  - Rebuild & mount-verify ONLY system.img (product.img & vendor.img are already flashed!).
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
B3_SF = Path("/tmp/b3_sys_mnt/system/bin/surfaceflinger")
NOP_A64 = bytes.fromhex("1f2003d5")


def main():
    t0 = time.time()
    assert B3_SF.is_file(), f"Missing mounted Beta 3 surfaceflinger: {B3_SF}"
    dst = SYS / "bin/surfaceflinger"
    st = os.lstat(dst)
    ctx = os.getxattr(dst, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")

    data = bytearray(B3_SF.read_bytes())
    patches = [
        (0x54796C, bytes.fromhex("476a1094"), "getDisplayConnectionType failed (180x/sec)"),
        (0x62533C, bytes.fromhex("d3f30c94"), "chicken: perf_hint failed (5s)"),
    ]
    for off, expected, desc in patches:
        cur = bytes(data[off:off + 4])
        assert cur == expected, f"Unexpected bytes at 0x{off:x}: {cur.hex()} (expected {expected.hex()})"
        data[off:off + 4] = NOP_A64
        print(f"  [+] Patched Beta 3 surfaceflinger @ 0x{off:x} ({desc}): {cur.hex()} -> {NOP_A64.hex()}", flush=True)

    dst.write_bytes(bytes(data))
    base.set_meta(dst, st.st_uid, st.st_gid, 0o755, ctx)

    # Verify NEEDED libs all resolve in work/system
    out = subprocess.check_output(["readelf", "-d", str(dst)], text=True)
    needed = [ln.split("[")[1].split("]")[0] for ln in out.splitlines() if "(NEEDED)" in ln]
    missing = [
        lib for lib in needed
        if lib not in ("libc.so", "libm.so", "libdl.so")
        and not (SYS / "lib64" / lib).exists()
        and not (SYS / "system_ext/lib64" / lib).exists()
    ]
    assert not missing, f"surfaceflinger still has missing NEEDED libs: {missing}"
    assert "libprotobuf-cpp-lite-6.33.5-absl20260526.so" in needed
    print("  [+++] Verified Beta 3 surfaceflinger NEEDED libs: 0 missing (uses libprotobuf-cpp-lite-6.33.5-absl20260526.so)!", flush=True)

    print("\n=== Rebuilding & Mount-Verifying Boot #48 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    erofs.verify_erofs("system", [
        "system/bin/surfaceflinger",
        "system/bin/netd",
        "system/framework/services.jar",
        "system/framework/framework.jar",
        "system/system_ext/priv-app/SystemUI/SystemUI.apk",
        "system/build.prop",
    ])
    smnt = Path("/tmp/verify_sys_b48")
    smnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT / "system.img"), str(smnt)], check=True)
    try:
        sf_b = (smnt / "system/bin/surfaceflinger").read_bytes()
        assert sf_b[0x54796C:0x547970] == NOP_A64
        assert sf_b[0x62533C:0x625340] == NOP_A64
        assert b"libprotobuf-cpp-lite-6.33.5-absl20260526.so\x00" in sf_b
        assert b"libprotobuf-cpp-lite-6.33.5.so\x00" not in sf_b
        ndata = (smnt / "system/bin/netd").read_bytes()
        assert bytes.fromhex("e023009101088052a7ec0094") in ndata
        print("  [+++] Boot #48 system.img mount-verified 100%!", flush=True)
    finally:
        subprocess.run(["umount", str(smnt)], check=False)
        smnt.rmdir()

    shutil.copyfile(OUT / "system.img", REL / "system.img")
    print(f"\n[+++] Boot #48 system.img ({(REL/'system.img').stat().st_size/(1024**3):.2f} GB) READY in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
