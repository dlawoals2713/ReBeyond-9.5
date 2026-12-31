#!/usr/bin/env python3
"""
Boot #99 — ReBeyond.X-9.5 All-Region 162-CSC Preconfig + Extra Options Checklist (v4.3):
  1. Installs BeyondXRomSettings.apk v4.3 (5-region 162-CSC Preconfig UI, live /prism carrier
     asset detection, and 5-option checklist dialog on Apply & Reboot, plus Port #99 About).
  2. Adds CHANGE_COMPONENT_ENABLED_STATE to privapp-permissions-com.beyondx.romsettings.xml.
  3. Installs a valid 100ms silent Ogg Vorbis stub (/system/media/audio/ui/ReBeyondSilent.ogg)
     for clean carrier boot/shutdown audio muting when the user unchecks Boot Audio.
  4. Upgrades root init hooks in /system/etc/init/un1ca_beyondx_perf.rc to support selectable
     Boot Animation (carrier vs stock Samsung logo via /omr/res/media), Boot Audio (carrier vs
     silent), and optional OMC/IMS network path reset with 0% data wipe.
  5. Rebuilds & mount-verifies EROFS lz4 system.img.
"""
import os
import re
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
SRC_APK = Path("/mnt/d/Work/tmp/win_temp/signed_b99/BeyondXRomSettings_platform.apk")

PRIVAPP_XML = """<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.beyondx.romsettings">
        <permission name="android.permission.WRITE_SECURE_SETTINGS"/>
        <permission name="android.permission.REBOOT"/>
        <permission name="android.permission.FORCE_STOP_PACKAGES"/>
        <permission name="android.permission.DEVICE_POWER"/>
        <permission name="android.permission.SET_WALLPAPER_COMPONENT"/>
        <permission name="android.permission.CHANGE_COMPONENT_ENABLED_STATE"/>
    </privapp-permissions>
</permissions>
"""

CSC_INIT_BLOCK = """
# ReBeyond Zero-Wipe All-Region Preconfig CSC Changer (preserves /data 100%)
on property:persist.sys.rebeyond.csc_apply=1 && property:persist.sys.rebeyond.csc_bootanim=1
    rm /omr/res/media/bootsamsung.qmg
    rm /omr/res/media/bootsamsungloop.qmg
    rm /omr/res/media/bootsamsungcarrier.qmg
    rm /omr/res/media/shutdown.qmg
    rm /omr/res/media/video/shutdown/shutdown.qmg
    rm /omr/res/media/video/shutdown/shutdownloop.qmg

on property:persist.sys.rebeyond.csc_apply=1 && property:persist.sys.rebeyond.csc_bootanim=0
    mkdir /omr/res 0755 root root
    mkdir /omr/res/media 0755 root root
    mkdir /omr/res/media/video 0755 root root
    mkdir /omr/res/media/video/shutdown 0755 root root
    copy /system/media/bootsamsung.qmg /omr/res/media/bootsamsung.qmg
    copy /system/media/bootsamsungloop.qmg /omr/res/media/bootsamsungloop.qmg
    copy /system/media/shutdown.qmg /omr/res/media/shutdown.qmg
    copy /system/media/shutdown.qmg /omr/res/media/video/shutdown/shutdown.qmg
    rm /omr/res/media/video/shutdown/shutdownloop.qmg
    chmod 0644 /omr/res/media/bootsamsung.qmg
    chmod 0644 /omr/res/media/bootsamsungloop.qmg
    chmod 0644 /omr/res/media/shutdown.qmg
    chmod 0644 /omr/res/media/video/shutdown/shutdown.qmg
    restorecon_recursive /omr/res

on property:persist.sys.rebeyond.csc_apply=1 && property:persist.sys.rebeyond.csc_sound=1
    rm /omr/res/media/audio/ui/PowerOn.ogg
    rm /omr/res/media/audio/ui/PowerOff.ogg

on property:persist.sys.rebeyond.csc_apply=1 && property:persist.sys.rebeyond.csc_sound=0
    mkdir /omr/res 0755 root root
    mkdir /omr/res/media 0755 root root
    mkdir /omr/res/media/audio 0755 root root
    mkdir /omr/res/media/audio/ui 0755 root root
    copy /system/media/audio/ui/ReBeyondSilent.ogg /omr/res/media/audio/ui/PowerOn.ogg
    copy /system/media/audio/ui/ReBeyondSilent.ogg /omr/res/media/audio/ui/PowerOff.ogg
    chmod 0644 /omr/res/media/audio/ui/PowerOn.ogg
    chmod 0644 /omr/res/media/audio/ui/PowerOff.ogg
    restorecon_recursive /omr/res

on property:persist.sys.rebeyond.csc_apply=1 && property:persist.sys.rebeyond.csc_reset_net=1
    write /efs/imei/omcnw_code.dat ${persist.sys.rebeyond.csc_target}
    chmod 0664 /efs/imei/omcnw_code.dat
    chown radio root /efs/imei/omcnw_code.dat
    rm /efs/imei/countryiso_code.json
    setprop persist.sys.omc_path ""
    setprop persist.sys.omcnw_path ""
    setprop persist.sys.omc_etcpath ""
    setprop persist.sys.prev_salescode ""
    setprop persist.sys.prev_omcnwcode ""
    setprop persist.sys.prev_countryisocode ""
    setprop persist.sys.prev_activatedid ""

on property:persist.sys.rebeyond.csc_apply=1
    write /efs/imei/mps_code.dat ${persist.sys.rebeyond.csc_target}
    chmod 0664 /efs/imei/mps_code.dat
    chown radio system /efs/imei/mps_code.dat
    setprop persist.sys.rebeyond.csc_apply 0
"""


def get_ctx(p: Path, default: str) -> str:
    try:
        return os.getxattr(str(p), "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    except OSError:
        return default


def install_with_xattr(src: Path, dst: Path, mode=0o644, default_ctx="u:object_r:system_file:s0"):
    assert src.exists(), f"Missing {src}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    oat_dir = dst.parent / "oat"
    if oat_dir.exists():
        shutil.rmtree(oat_dir)
    ctx = get_ctx(dst, default_ctx) if dst.exists() else default_ctx
    shutil.copyfile(src, dst)
    os.chown(dst, 0, 0)
    os.chmod(dst, mode)
    os.setxattr(str(dst), "security.selinux", ctx.encode("utf-8") + b"\x00")
    print(f"  [+] Installed {dst} ({dst.stat().st_size / (1024*1024):.2f} MB, ctx={ctx})", flush=True)


def _ogg_crc(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= (b << 24)
        for _ in range(8):
            if crc & 0x80000000:
                crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF
            else:
                crc = (crc << 1) & 0xFFFFFFFF
    return crc


def _ogg_page(header_type: int, granule: int, serial: int, seq: int, packets: list[bytes]) -> bytes:
    import struct
    segs = bytearray()
    body = bytearray()
    for p in packets:
        rem = len(p)
        while rem >= 255:
            segs.append(255)
            rem -= 255
        segs.append(rem)
        body.extend(p)
    hdr = struct.pack("<4sBBqIIIB", b"OggS", 0, header_type, granule, serial, seq, 0, len(segs))
    raw = bytearray(hdr) + segs + body
    crc = _ogg_crc(bytes(raw))
    raw[22:26] = struct.pack("<I", crc)
    return bytes(raw)


def create_silent_ogg(dst: Path):
    import struct
    serial = 0x52454259  # 'REBY'
    opus_head = struct.pack("<8sBBHIhB", b"OpusHead", 1, 1, 312, 48000, 0, 0)
    vendor = b"ReBeyond"
    opus_tags = b"OpusTags" + struct.pack("<I", len(vendor)) + vendor + struct.pack("<I", 0)
    # 5x 20ms CELT/Opus silent frames (0xf8 0xff 0xfe = valid 20ms 48kHz mono silence)
    silent_frame = b"\xf8\xff\xfe"
    ogg_bytes = (
        _ogg_page(0x02, 0, serial, 0, [opus_head])
        + _ogg_page(0x00, 0, serial, 1, [opus_tags])
        + _ogg_page(0x04, 4800 + 312, serial, 2, [silent_frame] * 5)
    )
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(ogg_bytes)
    os.chown(dst, 0, 0)
    os.chmod(dst, 0o644)
    os.setxattr(str(dst), "security.selinux", b"u:object_r:system_file:s0\x00")
    print(f"  [+] Installed {dst} ({dst.stat().st_size} bytes, valid 100ms silent Ogg Opus)", flush=True)


def main():
    t0 = time.time()
    subprocess.run(
        "mkdir -p /mnt/d /mnt/porting && (mountpoint -q /mnt/d || mount -t drvfs D: /mnt/d) && (mountpoint -q /mnt/porting || mount -o loop /mnt/d/Work/porting_ext4.img /mnt/porting)",
        shell=True,
        check=True,
    )

    print("=== [1/4] Installing BeyondXRomSettings v4.3 (All-Region Preconfig + Extra Options) ===", flush=True)
    install_with_xattr(SRC_APK, SYS / "priv-app/BeyondXRomSettings/BeyondXRomSettings.apk")

    print("\n=== [2/4] Updating privapp-permissions & installing ReBeyondSilent.ogg ===", flush=True)
    priv_xml = SYS / "etc/permissions/privapp-permissions-com.beyondx.romsettings.xml"
    ctx_xml = get_ctx(priv_xml, "u:object_r:system_file:s0")
    base.write_text_meta(priv_xml, PRIVAPP_XML, 0, 0, 0o644, ctx_xml)
    print(f"  [+] Updated {priv_xml} (+CHANGE_COMPONENT_ENABLED_STATE)", flush=True)

    create_silent_ogg(SYS / "media/audio/ui/ReBeyondSilent.ogg")

    print("\n=== [3/4] Upgrading Zero-Wipe All-Region CSC hooks in un1ca_beyondx_perf.rc ===", flush=True)
    perf_rc = SYS / "etc/init/un1ca_beyondx_perf.rc"
    st = os.lstat(perf_rc)
    ctx = get_ctx(perf_rc, "u:object_r:system_file:s0")
    rc_txt = perf_rc.read_text(encoding="utf-8")
    rc_txt = re.sub(
        r"\n*# ReBeyond Zero-Wipe (?:All-Region )?Preconfig CSC Changer[\s\S]*?setprop persist\.sys\.rebeyond\.csc_apply 0\n?",
        "\n",
        rc_txt,
    )
    rc_txt = rc_txt.rstrip("\n") + "\n" + CSC_INIT_BLOCK
    base.write_text_meta(perf_rc, rc_txt, st.st_uid, st.st_gid, 0o644, ctx)
    final_rc = perf_rc.read_text(encoding="utf-8")
    assert "csc_bootanim=0" in final_rc and "csc_sound=0" in final_rc and "csc_reset_net=1" in final_rc
    print("  [+] Added bootanim/sound/reset_net compound init triggers in un1ca_beyondx_perf.rc", flush=True)

    print("\n=== [4/4] Rebuilding & Mount-Verifying Boot #99 system.img (EROFS lz4) ===", flush=True)
    erofs.build_erofs("system", W / "system", "/", "u:object_r:rootfs:s0", "lz4")
    out_img = OUT / "system.img"

    mnt = Path("/tmp/verify_b99_sys")
    mnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro,loop", str(out_img), str(mnt)], check=True)
    try:
        apk_p = mnt / "system/priv-app/BeyondXRomSettings/BeyondXRomSettings.apk"
        rc_p = mnt / "system/etc/init/un1ca_beyondx_perf.rc"
        ogg_p = mnt / "system/media/audio/ui/ReBeyondSilent.ogg"
        xml_p = mnt / "system/etc/permissions/privapp-permissions-com.beyondx.romsettings.xml"
        assert apk_p.is_file() and apk_p.stat().st_size > 1_000_000
        assert ogg_p.is_file() and ogg_p.stat().st_size >= 100
        assert "CHANGE_COMPONENT_ENABLED_STATE" in xml_p.read_text(encoding="utf-8")
        assert "csc_bootanim=0" in rc_p.read_text(encoding="utf-8")
        print(
            f"  [OK] Mount-verified Boot #99 system.img "
            f"(APK={apk_p.stat().st_size/(1024*1024):.2f} MB, SilentOGG={ogg_p.stat().st_size}B)",
            flush=True,
        )
    finally:
        subprocess.run(["umount", str(mnt)], check=False)

    shutil.copyfile(out_img, REL / "system.img")
    print(f"\n[+++] Boot #99 system.img READY ({(REL / 'system.img').stat().st_size / (1024*1024):.1f} MB) in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
