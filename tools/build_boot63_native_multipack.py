#!/usr/bin/env python3
"""
Builds Boot #63 Artifacts for ReBeyond.X-9.5 (100% Native Galaxy Themes Multipack + SystemUI Tilt):
  1. MultipleWallpaperResource.apk (One UI 4.1 13-wallpaper Fluid Paint pack, true versionCode=30, targetSdk=34)
  2. SystemUI.apk: injects 1:1 stock S10 5G BeyondXTiltHelper directly into One UI 9.5 ImageEngine
     (active ONLY on Lock Screen when wallpaper_tilt_status==1 or multipack URI has tilt=true;
      0ms black screen, 0 AOD stutter, horizontal-only 0x1002b gyro +/-30 deg hue shift).
  3. BeyondXRomSettings.apk (Port #63, clean without temporary live-wallpaper workaround).
"""
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

WIN_TMP = Path(r"D:\Work\tmp\win_temp")
S10_WP = Path(r"D:\Work\tmp\s10_wp")
B63_WORK = S10_WP / "b63_work"
B63_FINAL = Path(r"D:\Work\tmp\b63_final")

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
DEXTOOL_CP = r"D:\Work\tools;D:\Work\tools\jars\apktool.jar"


def run(cmd):
    env = os.environ.copy()
    env["TEMP"] = str(WIN_TMP)
    env["TMP"] = str(WIN_TMP)
    print("  [RUN]", " ".join(str(x) for x in cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)


def build_multipack_resource_v30():
    print("\n=== [1/3] Checking MultipleWallpaperResource.apk (One UI 4.1, targetSdk=34) ===", flush=True)
    out_apk = B63_FINAL / "MultipleWallpaperResource.apk"
    if out_apk.is_file() and out_apk.stat().st_size > 60_000_000:
        res = subprocess.run([str(AAPT2), "dump", "badging", str(out_apk)], capture_output=True, text=True, check=True)
        pkg_line = [l for l in res.stdout.splitlines() if l.startswith("package:")][0]
        print("  [=] Using existing", pkg_line, flush=True)
        return
    mp_src = S10_WP / "MultipleWallpaperResource_OneUI41.apk"
    dec_dir = B63_WORK / "mp_res_dec"
    if dec_dir.exists():
        shutil.rmtree(dec_dir)
    run([JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(APKTOOL), "d", "-f", "-s", str(mp_src), "-o", str(dec_dir)])

    yml_p = dec_dir / "apktool.yml"
    yml = yml_p.read_text(encoding="utf-8")
    yml = re.sub(r"minSdkVersion:\s*\S+", "minSdkVersion: 24", yml)
    yml = re.sub(r"targetSdkVersion:\s*\S+", "targetSdkVersion: 34", yml)
    yml = re.sub(r"versionCode:\s*['\"]?\d+['\"]?", "versionCode: 30", yml)
    yml_p.write_text(yml, encoding="utf-8")

    # Also patch AndroidManifest.xml directly if versionCode is present there
    mf_p = dec_dir / "AndroidManifest.xml"
    mf = mf_p.read_text(encoding="utf-8")
    mf = re.sub(r'android:versionCode="\d+"', 'android:versionCode="30"', mf)
    mf_p.write_text(mf, encoding="utf-8")

    unsigned = B63_WORK / "MultipleWallpaperResource_v30_unsigned.apk"
    run([JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(APKTOOL), "b", str(dec_dir), "-o", str(unsigned)])

    sdir = B63_WORK / "mp_res_signed"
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
    out_apk = B63_FINAL / "MultipleWallpaperResource.apk"
    shutil.move(str(sdir / "MultipleWallpaperResource_v30_unsigned-aligned-signed.apk"), str(out_apk))
    unsigned.unlink(missing_ok=True)
    shutil.rmtree(dec_dir, ignore_errors=True)

    # Verify versionCode=30
    res = subprocess.run([str(AAPT2), "dump", "badging", str(out_apk)], capture_output=True, text=True, check=True)
    pkg_line = [l for l in res.stdout.splitlines() if l.startswith("package:")][0]
    print("  [VERIFY]", pkg_line, flush=True)
    assert "versionCode='30'" in pkg_line, f"Expected versionCode=30, got: {pkg_line}"
    print(f"  [+++] Built {out_apk} ({out_apk.stat().st_size/1024/1024:.2f} MB)", flush=True)


def build_systemui_with_native_tilt():
    print("\n=== [2/3] Patching SystemUI.apk with Native 1:1 S10 5G BeyondXTiltHelper ===", flush=True)
    orig_sysui = S10_WP / "native_mp_check" / "SystemUI.apk"
    assert orig_sysui.is_file(), f"Missing {orig_sysui}"

    tdir = B63_WORK / "sysui_tilt"
    if tdir.exists():
        shutil.rmtree(tdir)
    for sub in ("classes", "dex", "helper_smali", "override", "out_dex", "signed"):
        (tdir / sub).mkdir(parents=True)

    # 1. Compile BeyondXTiltHelper.java against android.jar + compile-only SystemUI stubs
    tilt_root = Path(r"D:\Work\tools\s10_native_tilt")
    java_files = list((tilt_root / "stubs").rglob("*.java")) + list((tilt_root / "src").rglob("*.java"))
    run([
        JAVAC, "-source", "11", "-target", "11",
        "-cp", str(ANDROID_JAR),
        "-d", str(tdir / "classes"),
        *[str(f) for f in java_files],
    ])

    # 2. Convert ONLY BeyondXTiltHelper*.class to DEX (exclude compile-only stubs!)
    helper_classes = sorted((tdir / "classes" / "com/android/systemui/wallpaper/engines/image").glob("BeyondXTiltHelper*.class"))
    assert helper_classes, "No BeyondXTiltHelper*.class compiled!"
    print(f"  [+] Compiled {len(helper_classes)} BeyondXTiltHelper class files", flush=True)
    run([
        str(D8), "--min-api", "31",
        "--lib", str(ANDROID_JAR),
        "--output", str(tdir / "dex"),
        *[str(c) for c in helper_classes],
    ])

    # 3. Copy & patch ImageEngine.smali with the 4 surgical 1-line hooks (only existing class in override/)
    ie_src = S10_WP / "native_mp_check/sysui_smali/com/android/systemui/wallpaper/engines/image/ImageEngine.smali"
    ie_dst = tdir / "override/com/android/systemui/wallpaper/engines/image/ImageEngine.smali"
    ie_dst.parent.mkdir(parents=True, exist_ok=True)
    txt = ie_src.read_text(encoding="utf-8")

    # Hook 1: drawFrameOnCanvas hardware canvas drawBitmap (line 742)
    t1 = "    invoke-virtual {v12, v3, v10, v0}, Landroid/graphics/Canvas;->drawBitmap(Landroid/graphics/Bitmap;Landroid/graphics/Matrix;Landroid/graphics/Paint;)V"
    r1 = "    invoke-static {v1, v12, v3, v10, v0}, Lcom/android/systemui/wallpaper/engines/image/BeyondXTiltHelper;->drawWithTilt(Lcom/android/systemui/wallpaper/engines/image/ImageEngine;Landroid/graphics/Canvas;Landroid/graphics/Bitmap;Landroid/graphics/Matrix;Landroid/graphics/Paint;)V"
    assert txt.count(t1) == 1, f"Expected 1 drawBitmap hook target, found {txt.count(t1)}"
    txt = txt.replace(t1, r1, 1)

    # Hook 2: onVisibilityChanged(Z)
    t2 = ".method public final onVisibilityChanged(Z)V\n    .locals 5"
    r2 = (
        ".method public final onVisibilityChanged(Z)V\n"
        "    .locals 5\n\n"
        "    invoke-static {p0, p1}, Lcom/android/systemui/wallpaper/engines/image/BeyondXTiltHelper;->onVisibilityChanged(Lcom/android/systemui/wallpaper/engines/image/ImageEngine;Z)V"
    )
    txt_norm = txt.replace("\r\n", "\n")
    assert txt_norm.count(t2) == 1, f"Expected 1 onVisibilityChanged target, found {txt_norm.count(t2)}"
    txt_norm = txt_norm.replace(t2, r2, 1)

    # Hook 3: onDisplayStateChanged(DisplayState, DisplayState)
    t3 = ".method public final onDisplayStateChanged(Lcom/samsung/android/wallpaper/live/sdk/data/DisplayState;Lcom/samsung/android/wallpaper/live/sdk/data/DisplayState;)V\n    .locals 7"
    r3 = (
        ".method public final onDisplayStateChanged(Lcom/samsung/android/wallpaper/live/sdk/data/DisplayState;Lcom/samsung/android/wallpaper/live/sdk/data/DisplayState;)V\n"
        "    .locals 7\n\n"
        "    invoke-static {p0, p1}, Lcom/android/systemui/wallpaper/engines/image/BeyondXTiltHelper;->onDisplayStateChanged(Lcom/android/systemui/wallpaper/engines/image/ImageEngine;Ljava/lang/Object;)V"
    )
    assert txt_norm.count(t3) == 1, f"Expected 1 onDisplayStateChanged target, found {txt_norm.count(t3)}"
    txt_norm = txt_norm.replace(t3, r3, 1)

    # Hook 4: onDestroy()
    t4 = ".method public final onDestroy()V\n    .locals 4"
    r4 = (
        ".method public final onDestroy()V\n"
        "    .locals 4\n\n"
        "    invoke-static {p0}, Lcom/android/systemui/wallpaper/engines/image/BeyondXTiltHelper;->onDestroy(Lcom/android/systemui/wallpaper/engines/image/ImageEngine;)V"
    )
    assert txt_norm.count(t4) == 1, f"Expected 1 onDestroy target, found {txt_norm.count(t4)}"
    txt_norm = txt_norm.replace(t4, r4, 1)

    ie_dst.write_text(txt_norm, encoding="utf-8")
    print("  [+] Applied 4 surgical BeyondXTiltHelper hooks to ImageEngine.smali", flush=True)

    # 4. Rebuild SystemUI classes4.dex cleanly using DexTool rebuild
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-cp", DEXTOOL_CP,
        "DexTool", "rebuild", str(orig_sysui), str(tdir / "out_dex"), str(tdir / "override"),
    ])

    # 5. Repackage SystemUI.apk with patched classes4.dex + new BeyondXTiltHelper dex as next classesN.dex
    rebuilt_dex = {p.name: p for p in (tdir / "out_dex").glob("*.dex")}
    assert "classes4.dex" in rebuilt_dex, f"Missing classes4.dex in {rebuilt_dex.keys()}"
    with zipfile.ZipFile(orig_sysui, "r") as zin:
        existing_dex = [n for n in zin.namelist() if re.fullmatch(r"classes\d*\.dex", n)]
    next_idx = len(existing_dex) + 1
    next_dex_name = f"classes{next_idx}.dex"
    rebuilt_dex[next_dex_name] = tdir / "dex" / "classes.dex"
    print(f"  [+] Injecting BeyondXTiltHelper as {next_dex_name} ({rebuilt_dex[next_dex_name].stat().st_size // 1024} KB)", flush=True)
    unsigned = tdir / "SystemUI_b63_unsigned.apk"
    with zipfile.ZipFile(orig_sysui, "r") as zin, zipfile.ZipFile(unsigned, "w", allowZip64=True) as zout:
        written = set()
        for item in zin.infolist():
            fn = item.filename
            if fn.startswith("META-INF/"):
                continue
            if fn in rebuilt_dex:
                zi = zipfile.ZipInfo(fn)
                zi.compress_type = zipfile.ZIP_STORED
                zout.writestr(zi, rebuilt_dex[fn].read_bytes(), compress_type=zipfile.ZIP_STORED)
                written.add(fn)
            else:
                zi = zipfile.ZipInfo(fn)
                ctype = zipfile.ZIP_STORED if (fn == "resources.arsc" or fn.endswith(".dex") or fn.endswith(".so")) else item.compress_type
                zi.compress_type = ctype
                zout.writestr(zi, zin.read(fn), compress_type=ctype)
                written.add(fn)
        for name, p in sorted(rebuilt_dex.items()):
            if name not in written:
                zi = zipfile.ZipInfo(name)
                zi.compress_type = zipfile.ZIP_STORED
                zout.writestr(zi, p.read_bytes(), compress_type=zipfile.ZIP_STORED)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-jar", str(SIGNER),
        "-a", str(unsigned), "-o", str(tdir / "signed"),
        "--zipAlignPath", str(ZA_EXE),
        "--ks", str(KS), "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])
    out_apk = B63_FINAL / "SystemUI.apk"
    shutil.move(str(tdir / "signed" / "SystemUI_b63_unsigned-aligned-signed.apk"), str(out_apk))
    run([ZA_EXE, "-c", "-p", "4", str(out_apk)])
    unsigned.unlink(missing_ok=True)
    print(f"  [+++] Built {out_apk} ({out_apk.stat().st_size/1024/1024:.2f} MB)", flush=True)


def build_rom_settings_port63():
    print("\n=== [3/3] Building BeyondXRomSettings.apk (Port #63) ===", flush=True)
    sys.path.insert(0, r"D:\Work\tools")
    import build_boot57_artifacts as b57
    b57.B57_WORK = B63_WORK / "romsettings_work"
    b57.B57_FINAL = B63_FINAL
    b57.B57_WORK.mkdir(parents=True, exist_ok=True)
    b57.build_rom_settings_apk()


if __name__ == "__main__":
    t0 = time.time()
    B63_WORK.mkdir(parents=True, exist_ok=True)
    B63_FINAL.mkdir(parents=True, exist_ok=True)
    build_multipack_resource_v30()
    build_systemui_with_native_tilt()
    build_rom_settings_port63()
    for f in sorted(B63_FINAL.iterdir()):
        print(f"  - {f.name:36s} {f.stat().st_size/1024/1024:7.2f} MB", flush=True)
    print(f"\n[+++] ALL BOOT #63 ARTIFACTS READY in {time.time()-t0:.1f}s!", flush=True)
