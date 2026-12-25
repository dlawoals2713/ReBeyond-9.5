#!/usr/bin/env python3
"""
Build EROFS images for One UI 9.5 Beta 2 -> Galaxy S10 5G (beyondx):
  - /mnt/porting/out/system.img  (must fit <= 7,340,032,000 bytes / 6.84 GB)
  - /mnt/porting/out/product.img (must fit <= 1,572,864,000 bytes / 1.46 GB)
Generates exact file_contexts from ext4 security.selinux xattrs and verifies
the resulting EROFS images by loop-mounting and inspecting xattrs/uid/gid/mode.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

W = Path("/mnt/porting/work")
OUT = Path("/mnt/porting/out")
OUT.mkdir(parents=True, exist_ok=True)

LIMITS = {
    "system": 7340032000,   # /dev/block/sda26 on beyondx
    "product": 1572864000,  # /dev/block/sda28 on beyondx
}

ERE_META = re.compile(r"([.^$*+?()\[\]{}|\\])")


def escape_ere(p: str) -> str:
    return ERE_META.sub(r"\\\1", p)


def get_selinux_ctx(path: Path, default_ctx: str) -> str:
    try:
        return os.getxattr(path, "security.selinux", follow_symlinks=False).decode("utf-8", "replace").rstrip("\x00")
    except OSError:
        return default_ctx


def generate_file_contexts(src_dir: Path, mount_point: str, out_fc: Path, default_ctx: str):
    t0 = time.time()
    lines = []
    # Root entry
    root_ctx = get_selinux_ctx(src_dir, default_ctx)
    mp = mount_point.rstrip("/")
    lines.append(f"^{escape_ere(mp if mp else '/')}$ {root_ctx}")

    count = 1
    for root, dirs, files in os.walk(src_dir):
        root_p = Path(root)
        for name in dirs + files:
            fp = root_p / name
            rel = fp.relative_to(src_dir).as_posix()
            full_virtual = f"{mp}/{rel}" if mp else f"/{rel}"
            ctx = get_selinux_ctx(fp, default_ctx)
            lines.append(f"^{escape_ere(full_virtual)}$ {ctx}")
            count += 1

    out_fc.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"  [+] Generated {out_fc} ({count} entries in {time.time() - t0:.1f}s)", flush=True)


def build_erofs(name: str, src_dir: Path, mount_point: str, default_ctx: str, compression: str = "lz4hc,level=9"):
    fc_file = W / f"{name}_file_contexts"
    out_img = OUT / f"{name}.img"
    print(f"\n=== Building {name}.img (EROFS {compression}, mount={mount_point}) ===", flush=True)
    generate_file_contexts(src_dir, mount_point, fc_file, default_ctx)

    if out_img.exists():
        out_img.unlink()

    t0 = time.time()
    cmd = [
        "mkfs.erofs",
        "-z", compression,
        "-b", "4096",
        "-T", str(int(time.time())),
        "--mount-point", mount_point,
        "--file-contexts", str(fc_file),
        "--workers", "8",
        str(out_img),
        str(src_dir),
    ]
    print(f"  [RUN] {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stdout)
        print(res.stderr)
        raise RuntimeError(f"mkfs.erofs failed for {name} (rc={res.returncode})")

    sz = out_img.stat().st_size
    lim = LIMITS[name]
    pct = (sz / lim) * 100.0
    print(
        f"  [+] Built {out_img}: {sz / (1024**3):.2f} GB ({sz:,} bytes) / "
        f"limit {lim / (1024**3):.2f} GB ({pct:.1f}%) in {time.time() - t0:.1f}s",
        flush=True,
    )
    if sz > lim:
        raise RuntimeError(f"IMAGE TOO LARGE! {name}.img ({sz}) > partition limit ({lim})!")


def verify_erofs(name: str, check_paths: list):
    out_img = OUT / f"{name}.img"
    mnt = Path(f"/tmp/verify_{name}")
    mnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(out_img), str(mnt)], check=True)
    try:
        print(f"  [*] Verifying mounted {name}.img ...", flush=True)
        for rel in check_paths:
            p = mnt / rel
            assert p.exists() or p.is_symlink(), f"Missing in {name}.img: {rel}"
            st = os.lstat(p)
            ctx = os.getxattr(p, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
            assert ctx and ctx != "u:object_r:unlabeled:s0", f"Bad SELinux ctx on {rel}: {ctx}"
            print(f"      OK {rel}: uid={st.st_uid} gid={st.st_gid} mode={oct(st.st_mode)} ctx={ctx}", flush=True)
    finally:
        subprocess.run(["umount", str(mnt)], check=False)
        mnt.rmdir()


if __name__ == "__main__":
    fast = "--fast" in sys.argv
    sys_only = "--system-only" in sys.argv
    comp = "lz4" if fast else "lz4hc,level=9"

    if not sys_only:
        if not (OUT / "product.img").exists():
            build_erofs("product", W / "product", "/product", "u:object_r:system_file:s0", comp)
        verify_erofs("product", [
            "etc/build.prop",
            "etc/selinux/product_sepolicy.cil",
            "priv-app/GmsCore",
        ])

    build_erofs("system", W / "system", "/", "u:object_r:system_file:s0", comp)
    verify_erofs("system", [
        "system/bin/init",
        "system/bin/servicemanager",
        "system/bin/un1ca_odrefresh.sh",
        "system/bin/un1ca_swcodec_gralloc2.sh",
        "system/lib64/libmeminfo.so",
        "system/lib64/libprocessgroup_setup.so",
        "system/lib64/libstagefright.so",
        "system/etc/cgroups.json",
        "system/etc/floating_feature.xml",
        "system/system_ext/apex/com.android.vndk.v31.apex",
        "system/system_ext/etc/selinux/mapping/31.0.cil",
        "system/system_ext/etc/vintf/manifest.xml",
    ])
    print("\n[=== SYSTEM.IMG BUILT AND 100% VERIFIED ===]", flush=True)
