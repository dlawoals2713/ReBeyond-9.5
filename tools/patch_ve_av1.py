#!/usr/bin/env python3
"""
Surgical patch for VideoEditorLite_Dream_N.apk (classes2.dex only):
  - VideoContentChecker.isAV1(VideoParams) -> return false
  - Unlocks AV1 video editing (e.g. Cat.mp4) in Samsung Gallery Single & Multi Video Editor
    (works together with libveframework.videoeditor.samsung.so @ 0x458474 AV1 SW decoder bypass).
  - Preserves all other dex/res/lib entries (with 4096-byte alignment for stored .so)
    and signs with the ROM's AOSP platform key (aosp_platform.p12).
"""
import hashlib
import os
import shutil
import struct
import subprocess
import time
import zipfile
import zlib
from pathlib import Path

JAVA = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\java.exe"
APKTOOL = r"D:\Work\tools\jars\apktool.jar"
SIGNER = r"D:\Work\tools\jars\uber-apk-signer.jar"
KEYSTORE_P12 = Path(r"D:\Work\tmp\aosp_platform.p12")
TEMP_DIR = r"D:\Work\tmp\win_temp"

ORIG_APK = Path(r"D:\Work\tmp\win_temp\ve_dec\VideoEditorLite_Dream_N.apk")
SMALI_C2 = Path(r"D:\Work\tmp\win_temp\ve_dec\out\smali_classes2")
VCC_SMALI = SMALI_C2 / r"com\sec\android\app\ve\vekit\validate\post\VideoContentChecker.smali"
OUT_DEX = Path(r"D:\Work\tmp\win_temp\ve_dec\classes2_patched.dex")
UNSIGNED_APK = Path(r"D:\Work\tmp\win_temp\ve_dec\VideoEditorLite_unsigned.apk")
SIGNED_DIR = Path(r"D:\Work\tmp\win_temp\ve_dec\signed_out")
FINAL_APK = Path(r"D:\Work\tmp\win_temp\VideoEditorLite_Dream_N_av1.apk")

os.environ["TEMP"] = TEMP_DIR
os.environ["TMP"] = TEMP_DIR


def fix_dex_v040(dex_bytes: bytes) -> bytes:
    buf = bytearray(dex_bytes)
    assert buf[:4] == b"dex\n"
    buf[4:8] = b"040\x00"
    buf[12:32] = hashlib.sha1(buf[32:]).digest()
    struct.pack_into("<I", buf, 8, zlib.adler32(buf[12:]) & 0xFFFFFFFF)
    return bytes(buf)


def write_aligned_stored(zout: zipfile.ZipFile, name: str, data: bytes, align: int = 4, date_time=(2009, 1, 1, 0, 0, 0)):
    zi = zipfile.ZipInfo(name, date_time=date_time)
    zi.compress_type = zipfile.ZIP_STORED
    # Local file header size = 30 + len(name_bytes) + len(extra)
    pos = zout.fp.tell()
    name_len = len(name.encode("utf-8"))
    data_start = pos + 30 + name_len
    rem = data_start % align
    if rem != 0:
        pad = align - rem
        zi.extra = b"\x00" * pad
    zout.writestr(zi, data, compress_type=zipfile.ZIP_STORED)


def main():
    t0 = time.time()
    assert ORIG_APK.is_file(), f"Missing {ORIG_APK}"
    assert VCC_SMALI.is_file(), f"Missing {VCC_SMALI}"
    assert KEYSTORE_P12.is_file(), f"Missing {KEYSTORE_P12}"

    # 1. Patch VideoContentChecker.isAV1() -> return false
    txt = VCC_SMALI.read_text(encoding="utf-8")
    old_m = """.method public isAV1(Lcom/sec/android/app/ve/vekit/content/params/VideoParams;)Z
    .locals 0

    .line 1
    const-string p0, "av1"

    .line 2
    .line 3
    invoke-virtual {p1}, Lcom/sec/android/app/ve/vekit/content/params/VideoParams;->getCodecVideo()Ljava/lang/String;

    .line 4
    .line 5
    .line 6
    move-result-object p1

    .line 7
    invoke-virtual {p0, p1}, Ljava/lang/String;->equalsIgnoreCase(Ljava/lang/String;)Z

    .line 8
    .line 9
    .line 10
    move-result p0

    .line 11
    return p0
.end method"""

    new_m = """.method public isAV1(Lcom/sec/android/app/ve/vekit/content/params/VideoParams;)Z
    .locals 0

    const/4 p0, 0x0

    return p0
.end method"""

    txt_lf = txt.replace("\r\n", "\n")
    if new_m in txt_lf:
        print("[=] VideoContentChecker.isAV1() already patched", flush=True)
    else:
        assert old_m in txt_lf, "Could not match exact isAV1() method in VideoContentChecker.smali!"
        VCC_SMALI.write_text(txt_lf.replace(old_m, new_m, 1), encoding="utf-8", newline="\n")
        print("[+] Patched VideoContentChecker.isAV1() -> return false!", flush=True)

    # 2. Rebuild DEX via DexTool (overrides ONLY VideoContentChecker.smali — takes ~3s!)
    ov_dir = Path(r"D:\Work\tmp\win_temp\ve_dec\override")
    dex_out_dir = Path(r"D:\Work\tmp\win_temp\ve_dec\rebuilt_dex")
    for d in (ov_dir, dex_out_dir):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    ov_dst = ov_dir / r"com\sec\android\app\ve\vekit\validate\post\VideoContentChecker.smali"
    ov_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(VCC_SMALI, ov_dst)

    dextool_cp = rf"D:\Work\tools;{APKTOOL}"
    cmd_dex = [
        JAVA, "-Xmx4G", f"-Djava.io.tmpdir={TEMP_DIR}",
        "-cp", dextool_cp,
        "DexTool", "rebuild",
        str(ORIG_APK), str(dex_out_dir), str(ov_dir),
    ]
    print("[RUN]", " ".join(cmd_dex), flush=True)
    subprocess.run(cmd_dex, check=True)

    rebuilt_dex = {p.name: p.read_bytes() for p in dex_out_dir.glob("classes*.dex")}
    assert "classes2.dex" in rebuilt_dex, f"Expected classes2.dex in {list(rebuilt_dex)}"
    print(f"[+] Rebuilt {len(rebuilt_dex)} dex files via DexTool!", flush=True)

    # 3. Repack APK replacing classes*.dex (strip old META-INF signatures for clean re-signing)
    if UNSIGNED_APK.exists():
        UNSIGNED_APK.unlink()
    with zipfile.ZipFile(ORIG_APK, "r") as zin, zipfile.ZipFile(UNSIGNED_APK, "w") as zout:
        for info in zin.infolist():
            fn = info.filename
            if fn.startswith("META-INF/") and (fn.endswith(".SF") or fn.endswith(".RSA") or fn.endswith(".DSA") or fn.endswith(".EC") or fn == "META-INF/MANIFEST.MF"):
                continue
            data = rebuilt_dex[fn] if fn in rebuilt_dex else zin.read(fn)
            if info.compress_type == zipfile.ZIP_STORED or fn in rebuilt_dex:
                align = 4096 if fn.endswith(".so") else 4
                write_aligned_stored(zout, fn, data, align=align, date_time=info.date_time)
            else:
                zi = zipfile.ZipInfo(fn, date_time=info.date_time)
                zi.compress_type = info.compress_type
                zout.writestr(zi, data, compress_type=info.compress_type)
    print(f"[+] Repacked unsigned APK ({UNSIGNED_APK.stat().st_size / (1024**2):.2f} MB)", flush=True)

    # 4. Platform-sign & zipalign with uber-apk-signer
    if SIGNED_DIR.exists():
        shutil.rmtree(SIGNED_DIR)
    SIGNED_DIR.mkdir(parents=True)
    subprocess.run(
        [
            JAVA, "-Xmx2G", f"-Djava.io.tmpdir={TEMP_DIR}",
            "-jar", SIGNER,
            "-a", str(UNSIGNED_APK),
            "-o", str(SIGNED_DIR),
            "--ks", str(KEYSTORE_P12),
            "--ksAlias", "platform",
            "--ksPass", "android",
            "--ksKeyPass", "android",
            "--allowResign",
        ],
        check=True,
    )
    signed = list(SIGNED_DIR.glob("*.apk"))
    assert len(signed) == 1, f"Expected 1 signed apk, got {signed}"
    if FINAL_APK.exists():
        FINAL_APK.unlink()
    shutil.move(str(signed[0]), str(FINAL_APK))
    print(f"[+++] Built & signed {FINAL_APK} ({FINAL_APK.stat().st_size / (1024**2):.2f} MB) in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
