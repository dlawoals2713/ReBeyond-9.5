#!/usr/bin/env python3
"""
Compiles ReBeyondKRNL-v1.0 (OpenELA 4.14.356 Exynos 9820 beyondx) with AOSP Clang 20 + ThinLTO,
packs boot_rebeyond_v1.img using the EXACT verified ramdisk from boot_live_backup.img,
and builds dtb_rebeyond_v1.img with mkdtimg!
"""
import os
import shutil
import struct
import subprocess
import time
from pathlib import Path

SRC = Path("/mnt/kernel/src")
OUT = SRC / "out"
CLANG_BIN = SRC / "toolchain/clang-r547379/bin"
LIVE_BOOT = Path("/mnt/d/Work/release/kernel_backup/boot_live_backup.img")
REL_DIR = Path("/mnt/d/Work/release")


def extract_live_ramdisk(boot_img: Path, out_ramdisk: Path):
    data = boot_img.read_bytes()
    magic, ksz, kaddr, rsz, raddr, ssz, saddr, taddr, pgsz, hv, osv = struct.unpack("<8sIIIIIIIIII", data[:48])
    assert magic == b"ANDROID!", f"Bad boot magic: {magic}"
    k_pages = (ksz + pgsz - 1) // pgsz
    ramdisk_off = (1 + k_pages) * pgsz
    ramdisk_bytes = data[ramdisk_off : ramdisk_off + rsz]
    assert len(ramdisk_bytes) == rsz
    out_ramdisk.write_bytes(ramdisk_bytes)
    print(f"  [+] Extracted exact live ramdisk ({rsz} bytes, offset=0x{ramdisk_off:x}) from {boot_img.name}", flush=True)
    return kaddr, raddr, saddr, taddr, pgsz, hv, osv


def main():
    t0 = time.time()
    os.system("mkdir -p /mnt/kernel && (mountpoint -q /mnt/kernel || mount -o loop /mnt/d/Work/kernel_ext4.img /mnt/kernel)")
    os.chdir(SRC)

    env = os.environ.copy()
    env["PATH"] = f"{CLANG_BIN}:{env.get('PATH', '')}"
    env["ARCH"] = "arm64"
    env["LLVM"] = "1"
    env["LLVM_IAS"] = "1"
    jobs = str(os.cpu_count() or 8)

    make_base = ["make", "LLVM=1", "LLVM_IAS=1", "ARCH=arm64", "O=out", f"-j{jobs}"]

    print(f"=== [1/4] Generating ReBeyondKRNL-v1.9 .config (beyondx, KernelSU-Next Manual Hook, jobs={jobs}) ===", flush=True)
    subprocess.run(make_base + ["exynos9820_defconfig", "beyondx.config"], env=env, check=True)

    # Verify critical config options before compiling!
    cfg = (OUT / ".config").read_text(encoding="utf-8")
    for req in [
        'CONFIG_LOCALVERSION="-ReBeyondKRNL-v1.9"',
        "CONFIG_KSU=y",
        "CONFIG_KSU_MANUAL_HOOK=y",
        "CONFIG_EROFS_FS=y",
        "CONFIG_EROFS_FS_ZIP=y",
        "CONFIG_EROFS_FS_PCPU_KTHREAD=y",
        "CONFIG_BPF_JIT_ALWAYS_ON=y",
        "CONFIG_HZ_300=y",
        "CONFIG_THINLTO=y",
        "CONFIG_MALI_BIFROST_R38P1=y",
        "CONFIG_ZRAM_LRU_WRITEBACK=y",
        "CONFIG_TCP_CONG_BBR=y",
    ]:
        assert req in cfg, f"Missing required .config flag: {req}"
    assert "CONFIG_KSU_KPROBES_HOOK=y" not in cfg, "Expected pure manual-hook KSU (no kprobes overhead)!"
    print("  [+++] Verified all 12 critical .config flags (including KernelSU-Next manual hook)!", flush=True)

    print(f"\n=== [2/4] Compiling Image + Exynos 9820 DTB (Clang 20 ThinLTO, -j{jobs}) ===", flush=True)
    subprocess.run(make_base + ["Image", "exynos/exynos9820.dtb"], env=env, check=True)

    img_path = OUT / "arch/arm64/boot/Image"
    dtb_raw = OUT / "arch/arm64/boot/dts/exynos/exynos9820.dtb"
    assert img_path.is_file() and img_path.stat().st_size > 20_000_000, f"Invalid Image: {img_path}"
    assert dtb_raw.is_file() and dtb_raw.stat().st_size > 50_000, f"Invalid DTB: {dtb_raw}"
    print(f"  [+] Compiled Image ({img_path.stat().st_size / (1024*1024):.2f} MB) + exynos9820.dtb ({dtb_raw.stat().st_size // 1024} KB)", flush=True)

    # Verify compiled Image & DTB strings!
    img_bytes = img_path.read_bytes()
    assert b"ReBeyondKRNL-v1.9" in img_bytes, "ReBeyondKRNL-v1.9 banner missing in Image!"
    assert b"KernelSU" in img_bytes or b"kernelsu" in img_bytes, "KernelSU symbols missing in compiled Image!"
    dtb_bytes = dtb_raw.read_bytes()
    assert b"gpu_dvfs_table" in dtb_bytes, "gpu_dvfs_table missing in compiled DTB!"
    print("  [+++] Verified 'ReBeyondKRNL-v1.9' + KernelSU in Image and 'gpu_dvfs_table' in exynos9820.dtb!", flush=True)

    print("\n=== [3/4] Packing dtb_rebeyond_v1.img & boot_rebeyond_v1.img ===", flush=True)
    bdir = SRC / "build/out/beyondx_rebeyond"
    bdir.mkdir(parents=True, exist_ok=True)
    dtb_img = bdir / "dtb_rebeyond_v1.img"
    subprocess.run(
        ["./toolchain/mkdtimg", "cfg_create", str(dtb_img), "build/dtconfigs/exynos9820.cfg", "-d", "out/arch/arm64/boot/dts/exynos"],
        check=True,
    )

    ramdisk_out = bdir / "ramdisk_live.cpio.gz"
    extract_live_ramdisk(LIVE_BOOT, ramdisk_out)

    boot_img = bdir / "boot_rebeyond_v1.img"
    subprocess.run([
        "./toolchain/mkbootimg",
        "--base", "0x10000000",
        "--board", "SRPSC04B014KU",
        "--cmdline", "loop.max_part=7",
        "--hashtype", "sha1",
        "--header_version", "1",
        "--kernel", str(img_path),
        "--kernel_offset", "0x00008000",
        "--os_patch_level", "2025-08",
        "--os_version", "16.0.0",
        "--pagesize", "2048",
        "--ramdisk", str(ramdisk_out),
        "--ramdisk_offset", "0xF0000000",
        "--second_offset", "0xF0000000",
        "--tags_offset", "0x00000100",
        "-o", str(boot_img),
    ], check=True)

    assert boot_img.stat().st_size <= 57_671_680, f"boot.img exceeds 55MB partition limit: {boot_img.stat().st_size}"
    assert dtb_img.stat().st_size <= 8_388_608, f"dtb.img exceeds 8MB partition limit: {dtb_img.stat().st_size}"

    print("\n=== [4/4] Copying final kernel images to /mnt/d/Work/release/ ===", flush=True)
    dst_boot = REL_DIR / "boot_rebeyond_v1.img"
    dst_dtb = REL_DIR / "dtb_rebeyond_v1.img"
    shutil.copyfile(boot_img, dst_boot)
    shutil.copyfile(dtb_img, dst_dtb)
    print(f"  [+++] {dst_boot} ({dst_boot.stat().st_size / (1024*1024):.2f} MB)", flush=True)
    print(f"  [+++] {dst_dtb} ({dst_dtb.stat().st_size / 1024:.1f} KB)", flush=True)
    print(f"\n[+++] ReBeyondKRNL-v1.0 BUILD COMPLETE in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
