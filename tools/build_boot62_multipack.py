#!/usr/bin/env python3
"""
Builds Boot #62 Artifacts for ReBeyond.X-9.5:
  1. S10PrismLiveWallpaper.apk v2.0:
     - S10MultipackTiltService: 13 authentic One UI 4.1 S10 5G Fluid Paint / Alcohol Ink
       wallpapers + automatic wake cycling + 60fps horizontal tilt color shift + Settings UI
     - S10PrismWallpaperService: 3 authentic S10 5G Prism wallpapers + tilt color shift
  2. wallpaper-res.apk:
     - Adds stock S10 5G "types" entry ("MULTIPLE=com.samsung.android.beyondx.p00.wallpapermulti:tilt")
       alongside S26 Interactive 6 + S26 Static 6 + S10 5G Base 3
  3. BeyondXRomSettings.apk (Port #62):
     - Adds 1-tap "S10 5G 멀티팩, 틸트 배경화면" picker inside Display & UI
  4. MultipleWallpaperResource.apk (already built at D:/Work/tmp/b62_final/MultipleWallpaperResource.apk,
     One UI 4.1 63.74 MB, targetSdk=34)
"""
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from PIL import Image

WIN_TMP = Path(r"D:\Work\tmp\win_temp")
S10_WP = Path(r"D:\Work\tmp\s10_wp")
B62_WORK = S10_WP / "b62_work"
B62_FINAL = Path(r"D:\Work\tmp\b62_final")

JAVA = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\java.exe"
JAVAC = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\javac.exe"
SDK = Path(os.environ.get("LOCALAPPDATA", os.path.expanduser(r"~\AppData\Local"))) / r"Android\Sdk"
ANDROID_JAR = SDK / r"platforms\android-36\android.jar"
AAPT2 = SDK / r"build-tools\36.0.0\aapt2.exe"
D8 = SDK / r"build-tools\36.0.0\d8.bat"
APKTOOL = Path(r"D:\Work\tools\jars\apktool.jar")
SIGNER = Path(r"D:\Work\tools\jars\uber-apk-signer.jar")
ZA_EXE = WIN_TMP / r"zipalign_bin\win-zipalign_33_0_2.exe"
KS = Path(r"D:\Work\tmp\aosp_platform.p12")


def run(cmd):
    env = os.environ.copy()
    env["TEMP"] = str(WIN_TMP)
    env["TMP"] = str(WIN_TMP)
    print("  [RUN]", " ".join(str(x) for x in cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)


def build_s10_multipack_live_apk():
    print("\n=== [1/3] Building S10PrismLiveWallpaper.apk v2.0 (Multipack Tilt + Prism Tilt) ===", flush=True)
    src_root = Path(r"D:\Work\tools\s10_prism_wallpaper")
    res_draw = src_root / "res" / "drawable-nodpi"
    res_draw.mkdir(parents=True, exist_ok=True)

    # Generate crisp multipack thumb & icon from genuine One UI 4.1 MultipleWallpaperResource wallpaper_1.jpg
    mp_apk = S10_WP / "MultipleWallpaperResource_OneUI41.apk"
    tmp_mp1 = B62_WORK / "mp1_preview.jpg"
    tmp_mp1.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(mp_apk) as zf:
        tmp_mp1.write_bytes(zf.read("assets/preview/wallpaper_1.jpg"))

    im = Image.open(tmp_mp1).convert("RGB")
    im.resize((432, 912), Image.LANCZOS).save(res_draw / "s10_multipack_thumb.webp", "WEBP", quality=90)
    w, h = im.size
    side = min(w, h)
    im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)).resize((192, 192), Image.LANCZOS).save(
        res_draw / "ic_s10_multipack.webp", "WEBP", quality=92
    )

    bdir = B62_WORK / "s10_mp_build"
    if bdir.exists():
        shutil.rmtree(bdir)
    for sub in ("compiled", "gen", "classes", "dex", "signed"):
        (bdir / sub).mkdir(parents=True)

    res_zip = bdir / "compiled" / "res.zip"
    run([AAPT2, "compile", "--dir", str(src_root / "res"), "-o", str(res_zip)])
    base_apk = bdir / "base.apk"
    run([
        AAPT2, "link",
        "-I", str(ANDROID_JAR),
        "--manifest", str(src_root / "AndroidManifest.xml"),
        "--java", str(bdir / "gen"),
        "-o", str(base_apk),
        str(res_zip),
    ])

    java_files = list((src_root / "src").rglob("*.java")) + list((bdir / "gen").rglob("*.java"))
    run([
        JAVAC, "-source", "11", "-target", "11",
        "-cp", str(ANDROID_JAR),
        "-d", str(bdir / "classes"),
        *[str(f) for f in java_files],
    ])
    class_files = list((bdir / "classes").rglob("*.class"))
    run([
        str(D8), "--min-api", "31",
        "--lib", str(ANDROID_JAR),
        "--output", str(bdir / "dex"),
        *[str(f) for f in class_files],
    ])

    unsigned = bdir / "S10PrismLiveWallpaper_unsigned.apk"
    with zipfile.ZipFile(base_apk, "r") as zin, zipfile.ZipFile(unsigned, "w") as zout:
        for item in zin.infolist():
            zi = zipfile.ZipInfo(item.filename)
            ctype = zipfile.ZIP_STORED if item.filename == "resources.arsc" else item.compress_type
            zi.compress_type = ctype
            zout.writestr(zi, zin.read(item.filename), compress_type=ctype)
        zout.write(bdir / "dex" / "classes.dex", arcname="classes.dex", compress_type=zipfile.ZIP_STORED)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(SIGNER),
        "-a", str(unsigned), "-o", str(bdir / "signed"),
        "--zipAlignPath", str(ZA_EXE),
        "--ks", str(KS), "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])
    out_apk = B62_FINAL / "S10PrismLiveWallpaper.apk"
    shutil.copyfile(bdir / "signed" / "S10PrismLiveWallpaper_unsigned-aligned-signed.apk", out_apk)
    run([ZA_EXE, "-c", "-p", "4", str(out_apk)])
    print(f"  [+++] Built {out_apk} ({out_apk.stat().st_size // 1024} KB)", flush=True)


def update_wallpaper_res_tilt():
    print("\n=== [2/3] Updating wallpaper-res.apk resources_info.json with :tilt style ===", flush=True)
    out_apk = B62_FINAL / "wallpaper-res.apk"
    if out_apk.is_file() and out_apk.stat().st_size > 800_000_000:
        print(f"  [=] Using existing {out_apk} ({out_apk.stat().st_size/1024/1024:.1f} MB)", flush=True)
        return
    orig = Path(r"D:\Work\tmp\b61_final\wallpaper-res.apk")
    assert orig.is_file(), f"Missing {orig}"
    unsigned = B62_WORK / "wallpaper-res_b62_unsigned.apk"
    signed_dir = B62_WORK / "wpres_signed"
    if signed_dir.exists():
        shutil.rmtree(signed_dir)
    signed_dir.mkdir(parents=True)

    with zipfile.ZipFile(orig, "r") as zin, zipfile.ZipFile(unsigned, "w", allowZip64=True) as zout:
        for item in zin.infolist():
            fn = item.filename
            if fn.startswith("META-INF/"):
                continue
            if fn == "res/raw/resources_info.json":
                ri = json.loads(zin.read(fn).decode("utf-8"))
                ri["types"] = [
                    {"which": 1, "screen": 0, "type": 10},
                    {
                        "which": 2,
                        "screen": 0,
                        "type": 3,
                        "style": "MULTIPLE=com.samsung.android.beyondx.p00.wallpapermulti:tilt",
                    },
                ]
                data = json.dumps(ri, indent=2).encode("utf-8")
                zi = zipfile.ZipInfo(fn)
                zi.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED)
            elif fn.endswith(".mp4"):
                zi = zipfile.ZipInfo(fn)
                zi.compress_type = zipfile.ZIP_STORED
                with zin.open(fn, "r") as src, zout.open(zi, "w") as dst:
                    shutil.copyfileobj(src, dst, length=8 * 1024 * 1024)
            else:
                zi = zipfile.ZipInfo(fn)
                ctype = zipfile.ZIP_STORED if fn == "resources.arsc" else item.compress_type
                zi.compress_type = ctype
                zout.writestr(zi, zin.read(fn), compress_type=ctype)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-jar", str(SIGNER),
        "-a", str(unsigned), "-o", str(signed_dir),
        "--zipAlignPath", str(ZA_EXE),
        "--ks", str(KS), "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])
    out_apk = B62_FINAL / "wallpaper-res.apk"
    shutil.move(str(signed_dir / "wallpaper-res_b62_unsigned-aligned-signed.apk"), str(out_apk))
    unsigned.unlink(missing_ok=True)
    print(f"  [+++] Built {out_apk} ({out_apk.stat().st_size/1024/1024:.1f} MB)", flush=True)


def build_rom_settings_port62():
    print("\n=== [3/3] Building BeyondXRomSettings.apk (Port #62) ===", flush=True)
    sys.path.insert(0, r"D:\Work\tools")
    import build_boot57_artifacts as b57
    b57.B57_WORK = B62_WORK / "romsettings_work"
    b57.B57_FINAL = B62_FINAL
    b57.B57_WORK.mkdir(parents=True, exist_ok=True)
    b57.build_rom_settings_apk()


def ensure_multipack_resource_v30():
    print("\n=== [0/3] Ensuring MultipleWallpaperResource.apk (One UI 4.1, v30, targetSdk=34) ===", flush=True)
    out_apk = B62_FINAL / "MultipleWallpaperResource.apk"
    mp_src = S10_WP / "MultipleWallpaperResource_OneUI41.apk"
    dec_dir = B62_WORK / "mp_res_dec"
    if dec_dir.exists():
        shutil.rmtree(dec_dir)
    run([JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(APKTOOL), "d", "-f", "-s", str(mp_src), "-o", str(dec_dir)])
    yml_p = dec_dir / "apktool.yml"
    yml = yml_p.read_text(encoding="utf-8")
    import re
    yml = re.sub(r"minSdkVersion:\s*\S+", "minSdkVersion: 24", yml)
    yml = re.sub(r"targetSdkVersion:\s*\S+", "targetSdkVersion: 34", yml)
    yml = re.sub(r"versionCode:\s*\S+", "versionCode: 30", yml)
    yml_p.write_text(yml, encoding="utf-8")
    unsigned = B62_WORK / "MultipleWallpaperResource_v30_unsigned.apk"
    run([JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(APKTOOL), "b", str(dec_dir), "-o", str(unsigned)])
    sdir = B62_WORK / "mp_res_signed"
    if sdir.exists():
        shutil.rmtree(sdir)
    sdir.mkdir(parents=True)
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(SIGNER),
        "-a", str(unsigned), "-o", str(sdir),
        "--zipAlignPath", str(ZA_EXE),
        "--ks", str(KS), "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])
    shutil.move(str(sdir / "MultipleWallpaperResource_v30_unsigned-aligned-signed.apk"), str(out_apk))
    unsigned.unlink(missing_ok=True)
    shutil.rmtree(dec_dir, ignore_errors=True)
    print(f"  [+++] Built {out_apk} ({out_apk.stat().st_size/1024/1024:.2f} MB, v30, targetSdk=34)", flush=True)


if __name__ == "__main__":
    t0 = time.time()
    B62_WORK.mkdir(parents=True, exist_ok=True)
    B62_FINAL.mkdir(parents=True, exist_ok=True)
    ensure_multipack_resource_v30()
    build_s10_multipack_live_apk()
    update_wallpaper_res_tilt()
    build_rom_settings_port62()
    for f in sorted(B62_FINAL.iterdir()):
        print(f"  - {f.name:36s} {f.stat().st_size/1024/1024:7.2f} MB", flush=True)
    print(f"\n[+++] ALL BOOT #62 ARTIFACTS READY in {time.time()-t0:.1f}s!", flush=True)
