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
SYSUI_OV = WORK / "sysui_ov"
SYSUI_DEX = WORK / "sysui_dex_b50"
ORIG_SYSUI = Path(r"D:\Work\tmp\b3_orig\SystemUI.apk")
CUR_FINAL_SYSUI = Path(r"D:\Work\tmp\b3_final\SystemUI.apk")


INDICATOR_CUTOUT_SMALI = """.class public final Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithmNoCutout;
.super Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;
.source "qb/117836740 576f33b8b6a3cb1c6f73cbb4c3f6a8b813396165d4870bfc62eead8cacb8c096"


# direct methods
.method public constructor <init>(Landroid/content/Context;Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;)V
    .locals 0

    invoke-direct {p0, p1, p2}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;-><init>(Landroid/content/Context;Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;)V

    return-void
.end method


# virtual methods
.method public final calculateCameraTopMargin()I
    .locals 2

    iget-object v0, p0, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;->inputProperties:Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;

    invoke-virtual {v0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->hasTopCutout()Z

    move-result v1

    if-eqz v1, :cond_super

    iget v0, v0, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->cutoutTopMarginB:I

    if-lez v0, :cond_super

    return v0

    :cond_super
    invoke-super {p0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;->calculateCameraTopMargin()I

    move-result v0

    return v0
.end method

.method public final calculateCenterContainerMaxWidth()I
    .locals 2

    invoke-virtual {p0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithmNoCutout;->calculateLeftPadding()I

    move-result v0

    invoke-virtual {p0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithmNoCutout;->calculateRightPadding()I

    move-result v1

    add-int/2addr v0, v1

    iget-object p0, p0, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;->inputProperties:Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;

    iget p0, p0, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->statusBarWidth:I

    sub-int/2addr p0, v0

    int-to-float p0, p0

    const/high16 v0, 0x40400000    # 3.0f

    div-float/2addr p0, v0

    float-to-int p0, p0

    const/4 v0, 0x0

    invoke-static {p0, v0}, Ljava/lang/Math;->max(II)I

    move-result p0

    return p0
.end method

.method public final calculateLeftContainerMaxWidth(Lcom/android/systemui/statusbar/phone/IndicatorGarden;)I
    .locals 2

    invoke-virtual {p0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithmNoCutout;->calculateLeftPadding()I

    move-result v0

    invoke-virtual {p0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithmNoCutout;->calculateRightPadding()I

    move-result v1

    invoke-virtual {p0, p1, v0, v1}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;->getLeftContainerMaxWidth(Lcom/android/systemui/statusbar/phone/IndicatorGarden;II)I

    move-result p0

    return p0
.end method

.method public final calculateLeftPadding()I
    .locals 5

    invoke-virtual {p0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;->getDefaultSidePadding()I

    move-result v0

    iget-object v1, p0, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;->inputProperties:Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;

    iget-object v2, v1, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->displayCutout:Landroid/view/DisplayCutout;

    if-eqz v2, :cond_ret

    invoke-virtual {v2}, Landroid/view/DisplayCutout;->getSafeInsetLeft()I

    move-result v3

    if-lez v3, :cond_check_top

    iget v4, v1, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->cutoutSidePaddingD:I

    add-int/2addr v3, v4

    invoke-static {v0, v3}, Ljava/lang/Math;->max(II)I

    move-result v0

    return v0

    :cond_check_top
    invoke-virtual {v2}, Landroid/view/DisplayCutout;->getBoundingRectTop()Landroid/graphics/Rect;

    move-result-object v2

    if-eqz v2, :cond_ret

    invoke-virtual {v2}, Landroid/graphics/Rect;->width()I

    move-result v3

    if-lez v3, :cond_ret

    iget v4, v1, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->statusBarWidth:I

    div-int/lit8 v4, v4, 0x2

    iget v2, v2, Landroid/graphics/Rect;->right:I

    if-ge v2, v4, :cond_ret

    iget v1, v1, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->cutoutSidePaddingD:I

    add-int/2addr v2, v1

    invoke-static {v0, v2}, Ljava/lang/Math;->max(II)I

    move-result v0

    :cond_ret
    return v0
.end method

.method public final calculateRightContainerMaxWidth(Lcom/android/systemui/statusbar/phone/IndicatorGarden;)I
    .locals 2

    invoke-virtual {p0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithmNoCutout;->calculateLeftPadding()I

    move-result v0

    invoke-virtual {p0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithmNoCutout;->calculateRightPadding()I

    move-result v1

    invoke-virtual {p0, p1, v0, v1}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;->getRightContainerMaxWidth(Lcom/android/systemui/statusbar/phone/IndicatorGarden;II)I

    move-result p0

    return p0
.end method

.method public final calculateRightPadding()I
    .locals 5

    invoke-virtual {p0}, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;->getDefaultSidePadding()I

    move-result v0

    iget-object v1, p0, Lcom/android/systemui/statusbar/phone/IndicatorGardenAlgorithm;->inputProperties:Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;

    iget-object v2, v1, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->displayCutout:Landroid/view/DisplayCutout;

    if-eqz v2, :cond_ret

    invoke-virtual {v2}, Landroid/view/DisplayCutout;->getSafeInsetRight()I

    move-result v3

    if-lez v3, :cond_check_top

    iget v4, v1, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->cutoutSidePaddingD:I

    add-int/2addr v3, v4

    invoke-static {v0, v3}, Ljava/lang/Math;->max(II)I

    move-result v0

    return v0

    :cond_check_top
    invoke-virtual {v2}, Landroid/view/DisplayCutout;->getBoundingRectTop()Landroid/graphics/Rect;

    move-result-object v2

    if-eqz v2, :cond_ret

    invoke-virtual {v2}, Landroid/graphics/Rect;->width()I

    move-result v3

    if-lez v3, :cond_ret

    iget v4, v1, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->statusBarWidth:I

    div-int/lit8 v4, v4, 0x2

    iget v2, v2, Landroid/graphics/Rect;->left:I

    if-le v2, v4, :cond_ret

    iget v4, v1, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->statusBarWidth:I

    sub-int/2addr v4, v2

    iget v1, v1, Lcom/android/systemui/statusbar/phone/IndicatorGardenInputProperties;->cutoutSidePaddingD:I

    add-int/2addr v4, v1

    invoke-static {v0, v4}, Ljava/lang/Math;->max(II)I

    move-result v0

    :cond_ret
    return v0
.end method
"""


def run(cmd):
    print("  [RUN]", " ".join(str(x) for x in cmd), flush=True)
    env = os.environ.copy()
    env["TEMP"] = str(WIN_TMP)
    env["TMP"] = str(WIN_TMP)
    subprocess.run(cmd, check=True, env=env)


def main():
    assert (SYSUI_OV / "com/android/systemui/qs/animator/QSAnimView.smali").is_file()
    ind_p = SYSUI_OV / "com/android/systemui/statusbar/phone/IndicatorGardenAlgorithmNoCutout.smali"
    ind_p.parent.mkdir(parents=True, exist_ok=True)
    ind_p.write_text(INDICATOR_CUTOUT_SMALI, encoding="utf-8", newline="\n")
    print(f"  [+] Wrote {ind_p}", flush=True)

    if SYSUI_DEX.exists():
        shutil.rmtree(SYSUI_DEX)
    SYSUI_DEX.mkdir(parents=True)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-cp", DEXTOOL_CP,
        "DexTool", "rebuild", str(ORIG_SYSUI), str(SYSUI_DEX), str(SYSUI_OV),
    ])

    dex_names = ["classes.dex", "classes2.dex", "classes3.dex", "classes4.dex", "classes5.dex"]
    for d in dex_names:
        assert (SYSUI_DEX / d).is_file(), f"Missing {SYSUI_DEX / d}"

    unsigned = WORK / "SystemUI_b50_unsigned.apk"
    signed_dir = WORK / "signed_SystemUI_b50"
    if signed_dir.exists():
        shutil.rmtree(signed_dir)
    signed_dir.mkdir(parents=True)

    with zipfile.ZipFile(CUR_FINAL_SYSUI, "r") as zin, zipfile.ZipFile(unsigned, "w") as zout:
        for item in zin.infolist():
            fn = item.filename
            if fn.startswith("META-INF/") or (fn.startswith("classes") and fn.endswith(".dex")):
                continue
            data = zin.read(fn)
            zi = zipfile.ZipInfo(fn)
            zi.compress_type = item.compress_type
            zout.writestr(zi, data, compress_type=item.compress_type)
        for d in dex_names:
            zout.write(SYSUI_DEX / d, arcname=d, compress_type=zipfile.ZIP_STORED)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", UBER_SIGNER,
        "-a", str(unsigned), "-o", str(signed_dir),
        "--zipAlignPath", ZIPALIGN,
        "--ks", KEYSTORE, "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])

    signed_apk = signed_dir / "SystemUI_b50_unsigned-aligned-signed.apk"
    assert signed_apk.is_file()
    shutil.copyfile(signed_apk, CUR_FINAL_SYSUI)
    run([ZIPALIGN, "-c", "-p", "4", str(CUR_FINAL_SYSUI)])

    with zipfile.ZipFile(CUR_FINAL_SYSUI, "r") as zf:
        dexs = [i.filename for i in zf.infolist() if i.filename.endswith(".dex")]
        assert dexs == dex_names, f"Bad dex list: {dexs}"
    print(f"  [+++] Built Beta 3 SystemUI.apk ({CUR_FINAL_SYSUI.stat().st_size / (1024*1024):.2f} MB) with QSAnimView + S10 5G Cutout + 5 DEX!", flush=True)


if __name__ == "__main__":
    main()
