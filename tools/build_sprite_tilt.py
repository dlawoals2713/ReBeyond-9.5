#!/usr/bin/env python3
"""
Patches SpriteWallpaper.apk (UnifiedWallpaperService ImageEngine i3.f) with 1:1 stock S10 5G
horizontal-only TiltColorController (BeyondXUnifiedTiltHelper as classes2.dex).
Preserves Boot #61 S26 Interactive preview fallback fix!
"""
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

WIN_TMP = Path(r"D:\Work\tmp\win_temp")
S10_WP = Path(r"D:\Work\tmp\s10_wp")
WORK = S10_WP / "b63_sprite_tilt"
OUT_FINAL = Path(r"D:\Work\tmp\b63_final")

JAVA = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\java.exe"
JAVAC = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\javac.exe"
SDK = Path(os.environ.get("LOCALAPPDATA", os.path.expanduser(r"~\AppData\Local"))) / r"Android\Sdk"
ANDROID_JAR = SDK / r"platforms\android-36\android.jar"
D8 = SDK / r"build-tools\36.0.0\d8.bat"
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


def main():
    t0 = time.time()
    orig = Path(r"D:\Work\tmp\b61_final\SpriteWallpaper.apk")
    assert orig.is_file(), f"Missing {orig}"

    if WORK.exists():
        shutil.rmtree(WORK)
    for sub in ("classes", "dex", "override", "out_dex", "signed"):
        (WORK / sub).mkdir(parents=True)
    OUT_FINAL.mkdir(parents=True, exist_ok=True)

    # 1. Compile BeyondXUnifiedTiltHelper.java + stubs
    root = Path(r"D:\Work\tools\s10_native_tilt")
    jfiles = list((root / "sprite_stubs").rglob("*.java")) + list((root / "sprite_src").rglob("*.java"))
    run([
        JAVAC, "-source", "11", "-target", "11",
        "-cp", str(ANDROID_JAR),
        "-d", str(WORK / "classes"),
        *[str(f) for f in jfiles],
    ])

    # 2. Convert ONLY BeyondXUnifiedTiltHelper*.class to classes2.dex
    hclasses = sorted((WORK / "classes/i3").glob("BeyondXUnifiedTiltHelper*.class"))
    assert hclasses, "No BeyondXUnifiedTiltHelper classes compiled!"
    run([
        str(D8), "--min-api", "31",
        "--lib", str(ANDROID_JAR),
        "--output", str(WORK / "dex"),
        *[str(c) for c in hclasses],
    ])

    # 3. Patch i3/f.smali with the 4 surgical 1-line hooks
    f_src = S10_WP / "sprite_img_dump/i3/f.smali"
    f_dst = WORK / "override/i3/f.smali"
    f_dst.parent.mkdir(parents=True, exist_ok=True)
    txt = f_src.read_text(encoding="utf-8").replace("\r\n", "\n")

    t1 = "    invoke-virtual {v4, v0, v10, v8}, Landroid/graphics/Canvas;->drawBitmap(Landroid/graphics/Bitmap;Landroid/graphics/Matrix;Landroid/graphics/Paint;)V"
    r1 = "    invoke-static {v1, v4, v0, v10, v8}, Li3/BeyondXUnifiedTiltHelper;->drawWithTilt(Li3/f;Landroid/graphics/Canvas;Landroid/graphics/Bitmap;Landroid/graphics/Matrix;Landroid/graphics/Paint;)V"
    assert txt.count(t1) == 1, f"drawBitmap count={txt.count(t1)}"
    txt = txt.replace(t1, r1, 1)

    t2 = ".method public final onVisibilityChanged(Z)V\n    .locals 3"
    r2 = (
        ".method public final onVisibilityChanged(Z)V\n"
        "    .locals 3\n\n"
        "    invoke-static {p0, p1}, Li3/BeyondXUnifiedTiltHelper;->onVisibilityChanged(Li3/f;Z)V"
    )
    assert txt.count(t2) == 1, f"onVisibilityChanged count={txt.count(t2)}"
    txt = txt.replace(t2, r2, 1)

    t3 = ".method public final onDisplayStateChanged(LG2/a;LG2/a;)V\n    .locals 3"
    r3 = (
        ".method public final onDisplayStateChanged(LG2/a;LG2/a;)V\n"
        "    .locals 3\n\n"
        "    invoke-static {p0, p1, p2}, Li3/BeyondXUnifiedTiltHelper;->onDisplayStateChanged(Li3/f;Ljava/lang/Object;Ljava/lang/Object;)V"
    )
    assert txt.count(t3) == 1, f"onDisplayStateChanged count={txt.count(t3)}"
    txt = txt.replace(t3, r3, 1)

    t4 = ".method public final onDestroy()V\n    .locals 3"
    r4 = (
        ".method public final onDestroy()V\n"
        "    .locals 3\n\n"
        "    invoke-static {p0}, Li3/BeyondXUnifiedTiltHelper;->onDestroy(Li3/f;)V"
    )
    assert txt.count(t4) == 1, f"onDestroy count={txt.count(t4)}"
    txt = txt.replace(t4, r4, 1)

    # 5th hook: skip surface.hwuiDestroy() when tilt/zoom-out is active so 60fps enter animation
    # starts with zero HWUI teardown/re-init frame drop!
    t5 = (
        "    :try_start_1e4\n"
        "    invoke-virtual {v7, v4}, Landroid/view/Surface;->unlockCanvasAndPost(Landroid/graphics/Canvas;)V\n\n"
        "    iget-object v0, v1, Li3/f;->b:Li3/h;"
    )
    r5 = (
        "    :try_start_1e4\n"
        "    invoke-virtual {v7, v4}, Landroid/view/Surface;->unlockCanvasAndPost(Landroid/graphics/Canvas;)V\n\n"
        "    invoke-static {v1}, Li3/BeyondXUnifiedTiltHelper;->isTiltActive(Li3/f;)Z\n\n"
        "    move-result v0\n\n"
        "    if-nez v0, :goto_222\n\n"
        "    iget-object v0, v1, Li3/f;->b:Li3/h;"
    )
    assert txt.count(t5) == 1, f"hwuiDestroy guard count={txt.count(t5)}"
    txt = txt.replace(t5, r5, 1)

    f_dst.write_text(txt, encoding="utf-8")
    print("  [+] Applied 5 surgical BeyondXUnifiedTiltHelper hooks (incl. zoom-out & hwui guard) to i3/f.smali", flush=True)

    # 4. Rebuild classes.dex cleanly
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-cp", DEXTOOL_CP,
        "DexTool", "rebuild", str(orig), str(WORK / "out_dex"), str(WORK / "override"),
    ])

    # 5. Repackage SpriteWallpaper.apk (classes.dex + classes2.dex) & platform-sign
    unsigned = WORK / "SpriteWallpaper_b63_unsigned.apk"
    with zipfile.ZipFile(orig, "r") as zin, zipfile.ZipFile(unsigned, "w", allowZip64=True) as zout:
        for item in zin.infolist():
            fn = item.filename
            if fn.startswith("META-INF/"):
                continue
            if fn == "classes.dex":
                zi = zipfile.ZipInfo(fn)
                zi.compress_type = zipfile.ZIP_STORED
                zout.writestr(zi, (WORK / "out_dex/classes.dex").read_bytes(), compress_type=zipfile.ZIP_STORED)
            else:
                zi = zipfile.ZipInfo(fn)
                ctype = zipfile.ZIP_STORED if (fn == "resources.arsc" or fn.endswith(".so") or fn.endswith(".dex")) else item.compress_type
                zi.compress_type = ctype
                zout.writestr(zi, zin.read(fn), compress_type=ctype)
        zi2 = zipfile.ZipInfo("classes2.dex")
        zi2.compress_type = zipfile.ZIP_STORED
        zout.writestr(zi2, (WORK / "dex/classes.dex").read_bytes(), compress_type=zipfile.ZIP_STORED)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-jar", str(SIGNER),
        "-a", str(unsigned), "-o", str(WORK / "signed"),
        "--zipAlignPath", str(ZA_EXE),
        "--ks", str(KS), "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])
    out_apk = OUT_FINAL / "SpriteWallpaper.apk"
    shutil.move(str(WORK / "signed/SpriteWallpaper_b63_unsigned-aligned-signed.apk"), str(out_apk))
    run([ZA_EXE, "-c", "-p", "4", str(out_apk)])
    unsigned.unlink(missing_ok=True)
    print(f"  [+++] Built {out_apk} ({out_apk.stat().st_size/1024/1024:.2f} MB) in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
