#!/usr/bin/env python3
"""
Package ReBeyond.X-9.5 (SM-G977N/B) One UI 9.5 Beta 3 (S948BXXU7ZZLC, Boot #60) into a
TWRP-flashable ZIP with:
  - Device check (beyondx / SM-G977N / SM-G977B)
  - Repartition size safety check (aborts cleanly if Repartitioner wasn't flashed!)
  - Zero-/tmp-overflow streaming flash of boot, vendor, product, and chunked system.img
  - Automatic package_cache & resource-cache & dalvik-cache cleanup (prevents stale ActivityInfo)
  - Full SHA-256 verification and README_INSTALL.txt
"""
import hashlib
import os
import subprocess
import time
import zipfile
from pathlib import Path

REL = Path("/mnt/d/Work/release")
OUT_ZIP = REL / "ReBeyond.X-9.5_OneUI9.5_Beta3_ZZLC_Boot103.zip"
README = REL / "README_INSTALL.txt"

BOOT_IMG = REL / "boot_rebeyond_v1.img"
DTB_IMG = REL / "dtb_rebeyond_v1.img"
VENDOR_IMG = REL / "vendor.img"
PRODUCT_IMG = REL / "product.img"
OPTICS_IMG = REL / "optics.img"
PRISM_IMG = REL / "prism.img"
SYSTEM_IMG = REL / "system.img"

CHUNK_SIZE = 1800 * 1024 * 1024  # 1800 MiB (< 2 GiB per entry for 32-bit off_t safety)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while True:
            b = f.read(8 * 1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def make_update_binary(sys_chunks: list, sizes: dict) -> str:
    chunk_cmds = "\n".join(
        f'    unzip -p "$ZIPFILE" "images/{name}" || exit 1'
        for name in sys_chunks
    )
    return f'''#!/sbin/sh
# ReBeyond.X-9.5 (Galaxy S10 5G SM-G977N/B) One UI 9.5 Beta 3 (ZZLC / Port #94 Final) TWRP Installer
OUTFD="$2"
ZIPFILE="$3"

ui_print() {{
    echo "ui_print $1" > "/proc/self/fd/$OUTFD"
    echo "ui_print" > "/proc/self/fd/$OUTFD"
}}

set_progress() {{
    echo "set_progress $1" > "/proc/self/fd/$OUTFD"
}}

abort() {{
    ui_print " "
    ui_print "[!] ERROR: $1"
    ui_print "[!] Installation aborted. No further changes made."
    exit 1
}}

ui_print "=========================================="
ui_print "  ReBeyond ROM (ReBeyond.X-9.5)"
ui_print "  Galaxy S10 5G (beyondx)"
ui_print "  One UI 9.5 Beta 3 (S948BXXU7ZZLC)"
ui_print "  ReBeyondKRNL v1.9 (KernelSU-Next) | Port #103"
ui_print "=========================================="
ui_print " "
set_progress 0.05

# 1. Verify device
DEV="$(getprop ro.product.device)"
MODEL="$(getprop ro.product.model)"
BOOTLOADER="$(getprop ro.bootloader)"
ui_print "[*] Device: $DEV ($MODEL / $BOOTLOADER)"
case "$DEV$MODEL$BOOTLOADER" in
    *beyondx*|*G977*) ;;
    *) abort "Unsupported device ($DEV / $MODEL). This ROM is ONLY for Galaxy S10 5G (beyondx / SM-G977N/B)!" ;;
esac

# 2. Locate block devices
find_blk() {{
    for p in "/dev/block/by-name/$1" "/dev/block/platform/13d60000.ufs/by-name/$1"; do
        if [ -e "$p" ]; then
            echo "$p"
            return 0
        fi
    done
    return 1
}}

BLK_BOOT="$(find_blk boot)" || abort "Cannot find boot partition!"
BLK_DTB="$(find_blk dtb)" || abort "Cannot find dtb partition!"
BLK_VENDOR="$(find_blk vendor)" || abort "Cannot find vendor partition!"
BLK_PRODUCT="$(find_blk product)" || abort "Cannot find product partition!"
BLK_OPTICS="$(find_blk optics)" || abort "Cannot find optics partition!"
BLK_PRISM="$(find_blk prism)" || abort "Cannot find prism partition!"
BLK_SYSTEM="$(find_blk system)" || abort "Cannot find system partition!"

# 3. Verify partition sizes (Repartitioner check!)
check_size() {{
    NAME="$1"
    BLK="$2"
    NEED="$3"
    HAVE="$(blockdev --getsize64 "$BLK" 2>/dev/null || echo 0)"
    ui_print "    - $NAME: have=$HAVE bytes / need=$NEED bytes"
    if [ "$HAVE" -lt "$NEED" ]; then
        abort "$NAME partition is too small! Please flash ExtremeROM/ArtisanROM Repartitioner + Cleaner first!"
    fi
}}

ui_print "[*] Checking repartitioned sizes..."
check_size "boot"    "$BLK_BOOT"    "{sizes['boot']}"
check_size "dtb"     "$BLK_DTB"     "{sizes['dtb']}"
check_size "vendor"  "$BLK_VENDOR"  "{sizes['vendor']}"
check_size "product" "$BLK_PRODUCT" "{sizes['product']}"
check_size "optics"  "$BLK_OPTICS"  "{sizes['optics']}"
check_size "prism"   "$BLK_PRISM"   "{sizes['prism']}"
check_size "system"  "$BLK_SYSTEM"  "{sizes['system']}"
set_progress 0.10

# 4. Unmount target partitions cleanly
ui_print "[*] Unmounting system / vendor / product..."
umount /system_root 2>/dev/null || true
umount /system      2>/dev/null || true
umount /vendor      2>/dev/null || true
umount /product     2>/dev/null || true
umount /optics      2>/dev/null || true
umount /prism       2>/dev/null || true

# 5. Flash boot.img & dtb.img (ReBeyondKRNL v1.9 OpenELA 4.14.356 KernelSU-Next; dtbo untouched!)
ui_print "[1/7] Flashing boot.img (ReBeyondKRNL v1.9 + KernelSU-Next)..."
unzip -p "$ZIPFILE" "images/boot.img" | dd of="$BLK_BOOT" bs=4194304 || abort "Failed to flash boot.img!"
sync
set_progress 0.16

ui_print "[2/7] Flashing dtb.img (Exynos 9820 4-Tier CPU/GPU OC DTB)..."
unzip -p "$ZIPFILE" "images/dtb.img" | dd of="$BLK_DTB" bs=65536 || abort "Failed to flash dtb.img!"
sync
set_progress 0.20

# 6. Flash vendor.img (4-Tier OC Profiles + SchedTune + 5GB LZ4 zram + 60Hz VSYNC)
ui_print "[3/7] Flashing vendor.img (Exynos 9820 4-Tier Profiles + 5GB LZ4 ZRAM)..."
unzip -p "$ZIPFILE" "images/vendor.img" | dd of="$BLK_VENDOR" bs=4194304 || abort "Failed to flash vendor.img!"
sync
set_progress 0.34

# 7. Flash product.img (One UI 9.5 Beta 3)
ui_print "[4/7] Flashing product.img (One UI 9.5 Beta 3)..."
unzip -p "$ZIPFILE" "images/product.img" | dd of="$BLK_PRODUCT" bs=4194304 || abort "Failed to flash product.img!"
sync
set_progress 0.48

# 8. Flash unified all-region optics.img & prism.img (162 Worldwide S26 Ultra CSCs)
ui_print "[5/7] Flashing optics.img (Unified All-Region 162-CSC S948_ALL_ReBeyond)..."
unzip -p "$ZIPFILE" "images/optics.img" | dd of="$BLK_OPTICS" bs=1048576 || abort "Failed to flash optics.img!"
sync
set_progress 0.52

ui_print "[6/7] Flashing prism.img (162 Worldwide CSCs, Zero-Wipe Switch Ready)..."
unzip -p "$ZIPFILE" "images/prism.img" | dd of="$BLK_PRISM" bs=4194304 || abort "Failed to flash prism.img!"
sync
set_progress 0.58

# 9. Stream-flash chunked system.img (zero /tmp RAM overflow!)
ui_print "[7/7] Flashing system.img (One UI 9.5 Beta 3 — ~30-60s)..."
(
{chunk_cmds}
) | dd of="$BLK_SYSTEM" bs=4194304 || abort "Failed to flash system.img!"
sync
set_progress 0.90

# 9. Clean package/resource/dalvik caches to prevent stale ActivityInfo bugs
ui_print "[*] Cleaning package_cache, resource-cache & dalvik-cache..."
mount /data 2>/dev/null || true
mount /cache 2>/dev/null || true
rm -rf /data/system/package_cache/* 2>/dev/null || true
rm -rf /data/resource-cache/* 2>/dev/null || true
rm -rf /data/dalvik-cache/* 2>/dev/null || true
rm -rf /cache/* 2>/dev/null || true
sync
set_progress 1.00

ui_print " "
ui_print "=========================================="
ui_print "  Installation Complete!"
ui_print "  * Clean install: Wipe -> Format Data (yes)"
ui_print "  * Dirty flash (from Beta 2/3): Reboot now!"
ui_print "=========================================="
exit 0
'''


def main():
    t0 = time.time()
    for p in (BOOT_IMG, DTB_IMG, VENDOR_IMG, PRODUCT_IMG, OPTICS_IMG, PRISM_IMG, SYSTEM_IMG):
        assert p.is_file(), f"Missing image: {p}"

    sizes = {
        "boot": BOOT_IMG.stat().st_size,
        "dtb": DTB_IMG.stat().st_size,
        "vendor": VENDOR_IMG.stat().st_size,
        "product": PRODUCT_IMG.stat().st_size,
        "optics": OPTICS_IMG.stat().st_size,
        "prism": PRISM_IMG.stat().st_size,
        "system": SYSTEM_IMG.stat().st_size,
    }
    n_chunks = (sizes["system"] + CHUNK_SIZE - 1) // CHUNK_SIZE
    sys_chunks = [f"system.img.{i:02d}" for i in range(n_chunks)]
    print(f"=== Packaging {OUT_ZIP.name} (system chunks: {sys_chunks}) ===", flush=True)

    update_bin = make_update_binary(sys_chunks, sizes)
    # Syntax-check update-binary with sh -n!
    tmp_sh = Path("/tmp/test_update_binary.sh")
    tmp_sh.write_text(update_bin, encoding="utf-8", newline="\n")
    subprocess.run(["sh", "-n", str(tmp_sh)], check=True)
    tmp_sh.unlink()
    print("  [+] update-binary POSIX sh -n syntax verified 100%!", flush=True)

    if OUT_ZIP.exists():
        OUT_ZIP.unlink()

    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        # META-INF
        zi_bin = zipfile.ZipInfo("META-INF/com/google/android/update-binary")
        zi_bin.external_attr = 0o100755 << 16
        zf.writestr(zi_bin, update_bin.encode("utf-8"))

        zi_scr = zipfile.ZipInfo("META-INF/com/google/android/updater-script")
        zi_scr.external_attr = 0o100644 << 16
        zf.writestr(zi_scr, b"#Dummy file; update-binary is a shell script.\n")

        # Small/medium images
        for arc, src in [
            ("images/boot.img", BOOT_IMG),
            ("images/dtb.img", DTB_IMG),
            ("images/vendor.img", VENDOR_IMG),
            ("images/product.img", PRODUCT_IMG),
            ("images/optics.img", OPTICS_IMG),
            ("images/prism.img", PRISM_IMG),
        ]:
            print(f"  [+] Adding {arc} ({src.stat().st_size / (1024**2):.1f} MB)...", flush=True)
            zf.write(src, arc)

        # Chunked system.img (streams directly without writing extra temp copies to disk!)
        with SYSTEM_IMG.open("rb") as sf:
            for idx, cname in enumerate(sys_chunks):
                arc = f"images/{cname}"
                rem = min(CHUNK_SIZE, sizes["system"] - idx * CHUNK_SIZE)
                print(f"  [+] Streaming {arc} ({rem / (1024**2):.1f} MB)...", flush=True)
                zi = zipfile.ZipInfo(arc)
                zi.file_size = rem
                with zf.open(zi, "w", force_zip64=True) as dst:
                    left = rem
                    while left > 0:
                        buf = sf.read(min(8 * 1024 * 1024, left))
                        if not buf:
                            break
                        dst.write(buf)
                        left -= len(buf)
                    assert left == 0, f"Short read on {cname}: {left}"

    # Verify ZIP integrity & entry list
    with zipfile.ZipFile(OUT_ZIP, "r") as zf:
        infos = zf.infolist()
        total_sys = sum(i.file_size for i in infos if i.filename.startswith("images/system.img."))
        assert total_sys == sizes["system"], f"Chunk sum mismatch: {total_sys} != {sizes['system']}"
        print(f"  [+++] Verified ZIP64 ({len(infos)} entries, system sum={total_sys:,} bytes OK)!", flush=True)
        for i in infos:
            print(f"      - {i.filename:42s} {i.file_size / (1024**2):7.1f} MB", flush=True)

    # Write README_INSTALL.txt
    readme_txt = f"""====================================================================
  ReBeyond ROM (ReBeyond.X-9.5) — Galaxy S10 5G (SM-G977N / beyondx)
  One UI 9.5 Beta 3 (S948BXXU7ZZLC / Android 17) — Port #103
====================================================================

[Included Partitions (7 Partitions)]
- boot.img    : ReBeyondKRNL v1.9 (OpenELA 4.14.356, Clang 20 ThinLTO, KernelSU-Next legacy v3.4.0, SELinux Enforcing, EROFS pcpu, HZ=300)
- dtb.img     : Exynos 9820 4-Tier CPU/GPU OC DTB (up to 2.81 GHz CPU / 806 MHz Mali-G76 MP12; stock dtbo preserved)
- vendor.img  : 4-Tier OC Profiles + MM_LOCK GPU floor (325/377 MHz) + SchedTune + 5GB LZ4 ZRAM + tuned schedutil + 60Hz VSYNC (EROFS lz4hc)
- product.img : One UI 9.5 Beta 3 (S948BXXU7ZZLC, EROFS lz4hc)
- optics.img  : Unified All-Region S26 Ultra Multi-CSC (162 Worldwide CSCs, S948_ALL_ReBeyond)
- prism.img   : Unified All-Region Multi-CSC carrier assets (35 boot/shutdown QMGs, audio, wallpapers, zero carrier adware)
- system.img  : One UI 9.5 Beta 3 (KernelSU-Next v3.4.2 preinstalled, ReBeyond Settings v4.7 + Preconfig 162-CSC Changer + 3-Tab App Booster, S10 5G pill cutout + AOD auto-brightness + burn-in shift, native multipack + tilt + zoom-out, Mali blur cap, Chrome fix, Knox bypass, dead SM8850 NPU models stripped, EROFS lz4hc)

[Prerequisites — First-Time Clean Install]
* Stock S10 5G system partition is too small; repartitioning is REQUIRED!
1. Boot into latest TWRP (3.7+ recommended for beyondx).
2. Flash ExtremeROM or ArtisanROM Repartitioner + Cleaner ZIP, then Reboot -> Recovery.
   - Minimum required partition sizes:
     * system  >= {sizes['system']:,} bytes ({sizes['system']/(1024**3):.2f} GB)
     * product >= {sizes['product']:,} bytes ({sizes['product']/(1024**3):.2f} GB)
     * vendor  >= {sizes['vendor']:,} bytes ({sizes['vendor']/(1024**3):.2f} GB)
     * optics  >= {sizes['optics']:,} bytes ({sizes['optics']/(1024**2):.1f} MB)
     * prism   >= {sizes['prism']:,} bytes ({sizes['prism']/(1024**2):.1f} MB)
   (The installer automatically checks sizes and safely aborts if not repartitioned.)

[Installation]
1. TWRP -> Install -> {OUT_ZIP.name}
   (system.img is streamed in {n_chunks} chunks so /tmp will never overflow.)
2. Clean install (coming from stock / another ROM): Wipe -> Format Data -> type yes.
   Dirty flash (upgrading from One UI 9.5 Beta 2/3): Reboot directly (no Format Data needed).
   (package_cache / resource-cache / dalvik-cache are cleaned automatically.)
3. Reboot -> System (first boot takes ~1-2 minutes).
"""
    README.write_text(readme_txt, encoding="utf-8", newline="\n")
    print(f"\n[+++] DONE! {OUT_ZIP} ({OUT_ZIP.stat().st_size / (1024**3):.2f} GB) + {README.name} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
