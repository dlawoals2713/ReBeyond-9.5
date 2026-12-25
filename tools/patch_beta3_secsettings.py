import os
import shutil
import subprocess
import zipfile
from pathlib import Path

JAVA = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\java.exe"
APKTOOL_JAR = r"D:\Work\tools\jars\apktool.jar"
DEXTOOL_CP = r"D:\Work\tools;" + APKTOOL_JAR
UBER_SIGNER = r"D:\Work\tools\jars\uber-apk-signer.jar"
ZIPALIGN = r"D:\Work\tmp\win_temp\zipalign_bin\win-zipalign_33_0_2.exe"
KEYSTORE = r"D:\Work\tmp\aosp_platform.p12"
WIN_TMP = Path(r"D:\Work\tmp\win_temp")
WORK = WIN_TMP / "b3_patch_work"
DUMP = WORK / "set_dump"
OV = WORK / "set_ov"
DEX_OUT = WORK / "set_dex_b52"
ORIG = Path(r"D:\Work\tmp\b3_orig\SecSettings.apk")
FINAL = Path(r"D:\Work\tmp\b3_final\SecSettings.apk")


def run(cmd):
    print("  [RUN]", " ".join(str(x) for x in cmd), flush=True)
    env = os.environ.copy()
    env["TEMP"] = str(WIN_TMP)
    env["TMP"] = str(WIN_TMP)
    subprocess.run(cmd, check=True, env=env)


def main():
    if OV.exists():
        shutil.rmtree(OV)
    OV.mkdir(parents=True)

    # 1. Patch SecDisplayUtils.smali
    src1 = DUMP / "com/samsung/android/settings/display/SecDisplayUtils.smali"
    dst1 = OV / "com/samsung/android/settings/display/SecDisplayUtils.smali"
    dst1.parent.mkdir(parents=True, exist_ok=True)
    s = src1.read_text(encoding="utf-8")
    sig = ".method public static setDisplayMode(Landroid/content/Context;Ljava/lang/String;Landroid/view/Display;)V"
    a = s.index(sig)
    e = s.index(".end method", a) + len(".end method")
    new_method = """.method public static setDisplayMode(Landroid/content/Context;Ljava/lang/String;Landroid/view/Display;)V
    .locals 8

    # beyondx One UI 9.5: logical resolution control for 1440x3040 single-mode panel (keeps sw=411dp)
    invoke-static {p1}, Ljava/lang/Integer;->parseInt(Ljava/lang/String;)I

    move-result v1

    if-nez v1, :beyondx_check_fhd

    const/16 v2, 0x2d0

    goto :beyondx_res_ready

    :beyondx_check_fhd
    const/4 v3, 0x1

    if-ne v1, v3, :beyondx_check_wqhd

    const/16 v2, 0x438

    goto :beyondx_res_ready

    :beyondx_check_wqhd
    const/4 v3, 0x2

    if-ne v1, v3, :beyondx_res_return

    const/16 v2, 0x5a0

    :beyondx_res_ready
    const/4 v0, 0x0

    new-instance v3, Landroid/graphics/Point;

    invoke-direct {v3}, Landroid/graphics/Point;-><init>()V

    :try_start_0
    invoke-static {}, Landroid/view/WindowManagerGlobal;->getWindowManagerService()Landroid/view/IWindowManager;

    move-result-object v4

    invoke-interface {v4, v0, v3}, Landroid/view/IWindowManager;->getInitialDisplaySize(ILandroid/graphics/Point;)V

    iget v5, v3, Landroid/graphics/Point;->x:I

    iget v6, v3, Landroid/graphics/Point;->y:I

    if-lez v5, :beyondx_res_return

    if-lez v6, :beyondx_res_return

    if-ne v2, v5, :beyondx_set_forced

    invoke-interface {v4, v0}, Landroid/view/IWindowManager;->clearForcedDisplaySize(I)V

    goto :beyondx_set_density

    :beyondx_set_forced
    mul-int v7, v6, v2

    div-int/2addr v7, v5

    invoke-interface {v4, v0, v2, v7}, Landroid/view/IWindowManager;->setForcedDisplaySize(III)V

    :beyondx_set_density
    invoke-interface {v4, v0}, Landroid/view/IWindowManager;->getInitialDisplayDensity(I)I

    move-result v6

    mul-int/2addr v6, v2

    div-int/2addr v6, v5

    invoke-static {p0, v6}, Lcom/samsung/android/settings/display/SecDisplayUtils;->applyForcedDisplayDensity(Landroid/content/Context;I)V
    :try_end_0
    .catch Landroid/os/RemoteException; {:try_start_0 .. :try_end_0} :catch_0

    :beyondx_res_return
    return-void

    :catch_0
    move-exception v1

    const-string v2, "SecDisplayUtils"

    const-string v3, "Unable to apply beyondx logical display resolution"

    invoke-static {v2, v3, v1}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I

    return-void
.end method"""
    dst1.write_text(s[:a] + new_method + s[e:], encoding="utf-8", newline="\n")
    print("  [+] Patched Beta 3 SecDisplayUtils.smali", flush=True)

    # 2. Patch ScreenResolutionFragment.smali
    src2 = DUMP / "com/samsung/android/settings/display/ScreenResolutionFragment.smali"
    dst2 = OV / "com/samsung/android/settings/display/ScreenResolutionFragment.smali"
    s2 = src2.read_text(encoding="utf-8")
    anchor = "    :goto_1c4\n    iget-object v0, p0, Lcom/samsung/android/settings/display/ScreenResolutionFragment;->mSubTitleList:Ljava/util/ArrayList;"
    assert anchor in s2, "Anchor not found in Beta 3 ScreenResolutionFragment.smali!"
    preview = """    :goto_1c4
    # beyondx: S10 5G native 3040x1440 preview labels (HD+ 1520x720 / FHD+ 2280x1080 / WQHD+ 3040x1440)
    const/16 v2, 0xbe0

    const/16 v0, 0x5a0

    div-int/lit8 p1, v2, 0x2

    div-int/lit8 v3, v0, 0x2

    invoke-static {v5, p1, v3}, Lcom/samsung/android/settings/display/ScreenResolutionFragment;->formatDimensions(Ljava/text/NumberFormat;II)Ljava/lang/String;

    move-result-object p1

    mul-int/lit8 v3, v2, 0x3

    div-int/lit8 v3, v3, 0x4

    mul-int/lit8 v4, v0, 0x3

    div-int/lit8 v4, v4, 0x4

    invoke-static {v5, v3, v4}, Lcom/samsung/android/settings/display/ScreenResolutionFragment;->formatDimensions(Ljava/text/NumberFormat;II)Ljava/lang/String;

    move-result-object v3

    invoke-static {v5, v2, v0}, Lcom/samsung/android/settings/display/ScreenResolutionFragment;->formatDimensions(Ljava/text/NumberFormat;II)Ljava/lang/String;

    move-result-object v4

    iget-object v0, p0, Lcom/samsung/android/settings/display/ScreenResolutionFragment;->mSubTitleList:Ljava/util/ArrayList;"""
    dst2.write_text(s2.replace(anchor, preview, 1), encoding="utf-8", newline="\n")
    print("  [+] Patched Beta 3 ScreenResolutionFragment.smali", flush=True)

    # 3. Rebuild all 4 dex files via DexTool
    if DEX_OUT.exists():
        shutil.rmtree(DEX_OUT)
    DEX_OUT.mkdir(parents=True)
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-cp", DEXTOOL_CP,
        "DexTool", "rebuild", str(ORIG), str(DEX_OUT), str(OV),
    ])

    dex_names = ["classes.dex", "classes2.dex", "classes3.dex", "classes4.dex"]
    for d in dex_names:
        assert (DEX_OUT / d).is_file(), f"Missing {DEX_OUT / d}"

    # 4. Repack with ALL 4 dex files stored, preserving original compression for resources.arsc/.so
    unsigned = WORK / "SecSettings_b52_unsigned.apk"
    signed_dir = WORK / "signed_SecSettings_b52"
    if signed_dir.exists():
        shutil.rmtree(signed_dir)
    signed_dir.mkdir(parents=True)

    with zipfile.ZipFile(ORIG, "r") as zin, zipfile.ZipFile(unsigned, "w") as zout:
        for item in zin.infolist():
            fn = item.filename
            if fn.startswith("META-INF/") or (fn.startswith("classes") and fn.endswith(".dex")):
                continue
            data = zin.read(fn)
            zi = zipfile.ZipInfo(fn)
            zi.compress_type = item.compress_type
            zout.writestr(zi, data, compress_type=item.compress_type)
        for d in dex_names:
            zout.write(DEX_OUT / d, arcname=d, compress_type=zipfile.ZIP_STORED)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", UBER_SIGNER,
        "-a", str(unsigned), "-o", str(signed_dir),
        "--zipAlignPath", ZIPALIGN,
        "--ks", KEYSTORE, "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])
    signed_apk = signed_dir / "SecSettings_b52_unsigned-aligned-signed.apk"
    assert signed_apk.is_file()
    shutil.copyfile(signed_apk, FINAL)
    run([ZIPALIGN, "-c", "-p", "4", str(FINAL)])

    with zipfile.ZipFile(FINAL, "r") as zf:
        dexs = [i.filename for i in zf.infolist() if i.filename.endswith(".dex")]
        assert dexs == dex_names, f"Bad dex list: {dexs}"
    print(f"  [+++] Built Beta 3 SecSettings.apk ({FINAL.stat().st_size / (1024*1024):.2f} MB) with all 4 DEX!", flush=True)


if __name__ == "__main__":
    main()
