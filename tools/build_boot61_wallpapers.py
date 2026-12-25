#!/usr/bin/env python3
"""
Builds Boot #61 Wallpaper Upgrade Artifacts for ReBeyond.X-9.5:
  1. SpriteWallpaper.apk (already built at D:/Work/tmp/s10_wp/SpriteWallpaper_final.apk):
     - Fixes S26 Interactive wallpaper Lock/Home preview & Color Palette via static fallback
  2. S10PrismLiveWallpaper.apk:
     - Official S10 5G Crown Silver / Majestic Black / Royal Gold live horizontal-tilt
       color-shifting + 3D parallax WallpaperService + One UI Settings (EN/KO)
  3. wallpaper-res.apk:
     - Preserves all 6 S26 Ultra Interactive & Static wallpapers
     - Adds 3 stock S10 5G signature wallpapers (s10_wallpaper_001..003.webp)
     - Registers stock S10 5G Multipack (MultipleWallpaperResourceBeyondX.apk) in resources_info.json
     - Streams the 6x 134MB S26 HEVC videos cleanly without decoding/re-compressing them!
  4. MultipleWallpaperResource.apk:
     - Original stock S10 5G 13-wallpaper Multipack (untouched Samsung signature)
  5. BeyondXRomSettings.apk:
     - Bumped footer to Port #61
"""
import json
import os
import re
import shutil
import subprocess
import time
import zipfile
from pathlib import Path
from PIL import Image

WIN_TMP = Path(r"D:\Work\tmp\win_temp")
S10_WP = Path(r"D:\Work\tmp\s10_wp")
B61_WORK = S10_WP / "b61_work"
B61_FINAL = Path(r"D:\Work\tmp\b61_final")

JAVA = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\java.exe"
JAVAC = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\javac.exe"
SDK = Path(os.environ.get("LOCALAPPDATA", r"<USERPROFILE>\AppData\Local")) / r"Android\Sdk"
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


def build_s10_prism_apk():
    print("\n=== [1/4] Building S10PrismLiveWallpaper.apk ===", flush=True)
    src_root = Path(r"D:\Work\tools\s10_prism_wallpaper")
    res_draw = src_root / "res" / "drawable-nodpi"
    res_draw.mkdir(parents=True, exist_ok=True)

    # Extract stock S10 5G wallpaper_001.webp to generate crisp preview thumb & app icon
    s10_res_apk = S10_WP / "out" / "wallpaper-res" / "wallpaper-res.apk"
    tmp_wp1 = B61_WORK / "s10_wp1_src.webp"
    tmp_wp1.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(s10_res_apk) as zf:
        tmp_wp1.write_bytes(zf.read("res/drawable-nodpi-v4/wallpaper_001.webp"))

    im = Image.open(tmp_wp1).convert("RGB")
    thumb = im.resize((432, 912), Image.LANCZOS)
    thumb.save(res_draw / "s10_prism_thumb.webp", "WEBP", quality=90)
    # Square center crop for icon
    w, h = im.size
    side = min(w, h)
    icon = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)).resize((192, 192), Image.LANCZOS)
    icon.save(res_draw / "ic_s10_prism.webp", "WEBP", quality=92)

    bdir = B61_WORK / "s10_prism_build"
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
            zi.compress_type = item.compress_type
            zout.writestr(zi, zin.read(item.filename), compress_type=item.compress_type)
        zout.write(bdir / "dex" / "classes.dex", arcname="classes.dex", compress_type=zipfile.ZIP_STORED)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(SIGNER),
        "-a", str(unsigned), "-o", str(bdir / "signed"),
        "--zipAlignPath", str(ZA_EXE),
        "--ks", str(KS), "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])
    signed_apk = bdir / "signed" / "S10PrismLiveWallpaper_unsigned-aligned-signed.apk"
    out_apk = B61_FINAL / "S10PrismLiveWallpaper.apk"
    shutil.copyfile(signed_apk, out_apk)
    run([ZA_EXE, "-c", "-p", "4", str(out_apk)])
    print(f"  [+++] Built {out_apk} ({out_apk.stat().st_size // 1024} KB)", flush=True)


def build_wallpaper_res_apk():
    print("\n=== [2/4] Patching wallpaper-res.apk (S26 + Stock S10 5G + Multipack) ===", flush=True)
    orig_s26 = S10_WP / "s26_wallpaper-res.apk"
    if not orig_s26.is_file():
        print("  Pulling /system/priv-app/wallpaper-res/wallpaper-res.apk from device...", flush=True)
        env = os.environ.copy()
        env["ADB_LIBUSB"] = "0"
        subprocess.run(
            [r"C:\platform-tools\adb.exe", "-s", "<DEVICE_SERIAL>", "pull",
             "/system/priv-app/wallpaper-res/wallpaper-res.apk", str(orig_s26)],
            check=True, env=env
        )

    # Step A: Make lightweight 49MB shell APK by replacing 6x 134MB video_001..006.mp4 with 16-byte dummy stubs
    lite_apk = B61_WORK / "wpres_lite.apk"
    vid_names = {f"res/raw/video_00{i}.mp4" for i in range(1, 7)}
    with zipfile.ZipFile(orig_s26, "r") as zin, zipfile.ZipFile(lite_apk, "w") as zout:
        for item in zin.infolist():
            fn = item.filename
            if fn in vid_names:
                zi = zipfile.ZipInfo(fn)
                zi.compress_type = zipfile.ZIP_STORED
                zout.writestr(zi, b"\x00" * 16, compress_type=zipfile.ZIP_STORED)
            else:
                zi = zipfile.ZipInfo(fn)
                zi.compress_type = item.compress_type
                zout.writestr(zi, zin.read(fn), compress_type=item.compress_type)
    print(f"  [+] Lite APK created: {lite_apk.stat().st_size / 1024 / 1024:.1f} MB", flush=True)

    # Step B: Decode lite APK with apktool (takes ~5s!)
    dec_dir = B61_WORK / "wpres_dec"
    if dec_dir.exists():
        shutil.rmtree(dec_dir)
    run([JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(APKTOOL), "d", "-s", "-f", str(lite_apk), "-o", str(dec_dir)])

    # Step C: Add 3 authentic S10 5G wallpapers from stock FUH3 wallpaper-res.apk
    s10_res_apk = S10_WP / "out" / "wallpaper-res" / "wallpaper-res.apk"
    draw_dir = dec_dir / "res" / "drawable-nodpi"
    draw_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(s10_res_apk, "r") as szf:
        for i in (1, 2, 3):
            data = szf.read(f"res/drawable-nodpi-v4/wallpaper_00{i}.webp")
            (draw_dir / f"s10_wallpaper_00{i}.webp").write_bytes(data)
            print(f"  [+] Added s10_wallpaper_00{i}.webp ({len(data)//1024} KB)", flush=True)

    # Step D: Update res/raw/resources_info.json to add S10 5G wallpapers + S10 5G Multipack!
    ri_path = dec_dir / "res" / "raw" / "resources_info.json"
    ri = json.loads(ri_path.read_text(encoding="utf-8"))
    phone = ri["phone"]
    next_idx = max(item.get("index", 0) for item in phone) + 1

    s10_entries = [
        {
            "isDefault": False,
            "index": next_idx,
            "which": 1,
            "screen": 0,
            "type": 0,
            "filename": "s10_wallpaper_001.png",
            "frame_no": -1,
            "desc_str_id": "str_id_silver",
            "cmf_info": [""],
            "logging_info": {"custom_dimens": {"Category": "Featured", "Content": "Featured_S10_5G_Silver"}},
        },
        {
            "isDefault": False,
            "index": next_idx + 1,
            "which": 1,
            "screen": 0,
            "type": 0,
            "filename": "s10_wallpaper_002.png",
            "frame_no": -1,
            "desc_str_id": "str_id_black",
            "cmf_info": [""],
            "logging_info": {"custom_dimens": {"Category": "Featured", "Content": "Featured_S10_5G_Black"}},
        },
        {
            "isDefault": False,
            "index": next_idx + 2,
            "which": 1,
            "screen": 0,
            "type": 0,
            "filename": "s10_wallpaper_003.png",
            "frame_no": -1,
            "desc_str_id": "str_id_gold",
            "cmf_info": [""],
            "logging_info": {"custom_dimens": {"Category": "Featured", "Content": "Featured_S10_5G_Gold"}},
        },
        {
            "isDefault": False,
            "index": next_idx + 3,
            "which": 2,
            "screen": 0,
            "type": 3,
            "filename": "MultipleWallpaperResourceBeyondX.apk",
            "frame_no": -1,
            "cmf_info": [""],
            "logging_info": {"custom_dimens": {"Category": "Featured", "Content": "Featured_S10_5G_Multipack"}},
        },
    ]
    phone.extend(s10_entries)
    ri_path.write_text(json.dumps(ri, indent=2), encoding="utf-8")
    print(f"  [+] Updated resources_info.json (total phone wallpapers: {len(phone)})", flush=True)

    # Step E: Rebuild lite APK with apktool (compiles new resources.arsc with s10_wallpaper_001..003 IDs!)
    rebuilt_lite = B61_WORK / "wpres_rebuilt_lite.apk"
    run([JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(APKTOOL), "b", str(dec_dir), "-o", str(rebuilt_lite)])

    # Step F: Merge rebuilt resources + stream real 6x 134MB videos back as ZIP_STORED -> zipalign -> sign!
    unsigned_full = B61_WORK / "wallpaper-res_unsigned.apk"
    t0 = time.time()
    with zipfile.ZipFile(rebuilt_lite, "r") as zlite, \
         zipfile.ZipFile(orig_s26, "r") as zorig, \
         zipfile.ZipFile(unsigned_full, "w", allowZip64=True) as zout:
        for item in zlite.infolist():
            fn = item.filename
            if fn.startswith("META-INF/"):
                continue
            if fn in vid_names:
                print(f"  [+] Streaming real {fn}...", flush=True)
                zi = zipfile.ZipInfo(fn)
                zi.compress_type = zipfile.ZIP_STORED
                with zorig.open(fn, "r") as src, zout.open(zi, "w") as dst:
                    shutil.copyfileobj(src, dst, length=8 * 1024 * 1024)
            else:
                zi = zipfile.ZipInfo(fn)
                # Keep resources.arsc & mp4 uncompressed!
                ctype = zipfile.ZIP_STORED if (fn == "resources.arsc" or fn.endswith(".mp4")) else item.compress_type
                zi.compress_type = ctype
                zout.writestr(zi, zlite.read(fn), compress_type=ctype)
    print(f"  [+] Merged full unsigned wallpaper-res.apk ({unsigned_full.stat().st_size/1024/1024:.1f} MB) in {time.time()-t0:.1f}s", flush=True)

    signed_dir = B61_WORK / "wpres_signed"
    if signed_dir.exists():
        shutil.rmtree(signed_dir)
    signed_dir.mkdir(parents=True)
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-jar", str(SIGNER),
        "-a", str(unsigned_full), "-o", str(signed_dir),
        "--zipAlignPath", str(ZA_EXE),
        "--ks", str(KS), "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])
    signed_apk = signed_dir / "wallpaper-res_unsigned-aligned-signed.apk"
    out_apk = B61_FINAL / "wallpaper-res.apk"
    shutil.move(str(signed_apk), str(out_apk))
    unsigned_full.unlink(missing_ok=True)
    lite_apk.unlink(missing_ok=True)
    rebuilt_lite.unlink(missing_ok=True)
    print(f"  [+++] Built {out_apk} ({out_apk.stat().st_size/1024/1024:.1f} MB)", flush=True)


def build_rom_settings_port61():
    print("\n=== [3/4] Bumping ReBeyond Settings to Port #61 ===", flush=True)
    java_path = Path(r"D:\Work\tools\beyondx_rom_settings\src\com\beyondx\romsettings\RomSettingsActivity.java")
    txt = java_path.read_text(encoding="utf-8")
    txt = re.sub(r'PORT_NUM = "\d+"', 'PORT_NUM = "61"', txt)
    java_path.write_text(txt, encoding="utf-8")

    # Reuse build_boot57_artifacts.build_rom_settings logic directly!
    import sys
    sys.path.insert(0, r"D:\Work\tools")
    import build_boot57_artifacts as b57
    b57.B57_WORK = B61_WORK / "romsettings_work"
    b57.B57_FINAL = B61_FINAL
    b57.B57_WORK.mkdir(parents=True, exist_ok=True)
    b57.build_rom_settings()


def stage_remaining():
    print("\n=== [4/4] Staging SpriteWallpaper.apk & MultipleWallpaperResource.apk ===", flush=True)
    shutil.copyfile(S10_WP / "SpriteWallpaper_final.apk", B61_FINAL / "SpriteWallpaper.apk")
    shutil.copyfile(
        S10_WP / "out" / "MultipleWallpaperResource" / "MultipleWallpaperResource.apk",
        B61_FINAL / "MultipleWallpaperResource.apk",
    )
    for f in sorted(B61_FINAL.iterdir()):
        print(f"  - {f.name:36s} {f.stat().st_size/1024/1024:7.2f} MB", flush=True)


if __name__ == "__main__":
    t0 = time.time()
    B61_WORK.mkdir(parents=True, exist_ok=True)
    B61_FINAL.mkdir(parents=True, exist_ok=True)
    build_s10_prism_apk()
    build_wallpaper_res_apk()
    build_rom_settings_port61()
    stage_remaining()
    print(f"\n[+++] ALL BOOT #61 WALLPAPER ARTIFACTS READY in {time.time()-t0:.1f}s!", flush=True)
