#!/usr/bin/env python3
"""
Boot #68 Patcher:
  1. AODService_v80.apk:
     - Issue #1 (AOD Auto-Brightness):
       * BrightnessManager.l() -> return false (native S10 5G 4-step 2/10/30/60 nit LPM brightness
         + SemContextMonitor CarryingDetection(11,0), while keeping Full-Screen AOD enabled!)
       * aod/a2.l()[I -> return {10, 55, 82, 120} matching s6e3ha9_beyondx_a3_s0_panel_aod_dimming.h
         (BRT_LT(40)->2nit, BRT_LT(71)->10nit, BRT_LT(94)->30nit, BRT(255)->60nit)
       * AODLightSensorModel.a()/b() + aod/l1.onSensorChanged(): enable built-in one-shot TYPE_LIGHT
         (TCS3701) read on AOD entry -> immediate accurate ambient brightness, then auto-unregister
         while SensorHub CarryingDetection(11,0) maintains continuous zero-drain updates.
     - Issue #4 (AOD Battery Cutout Alignment):
       * aod/qf2.a(): set common_statusbar_battery_container width = MATCH_PARENT (-1) instead of
         455px so marginEnd (synced from Lockscreen KeyguardStatusBarView = 467px) aligns the AOD
         battery icon right edge to 973px — pixel-identical to Lockscreen and clear of S10 5G's pill cutout.
  2. framework.jar:
     - Issue #3B (Lockscreen / AOD->Lockscreen GPU Blur Smoothness):
       * SemBlurInfo$Builder.setRadius(int): for BLUR_MODE_WINDOW (0), cap excessive blur radius at
         100 (default) or 48 (when persist.sys.rebeyond.light_blur=1), cutting Mali-G76 MP12 Kawase
         blur passes by ~50% across Lockscreen shortcuts, Now Bar, Glass Clock, and Quick Panel.
"""
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

JAVA = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\java.exe"
WIN_TMP = r"D:\Work\tmp\win_temp"
TOOLS = Path(r"D:\Work\tools")
APKTOOL = TOOLS / "jars/apktool.jar"
SIGNER = TOOLS / "jars/uber-apk-signer.jar"
ZA_EXE = r"D:\Work\tmp\win_temp\zipalign_bin\win-zipalign_33_0_2.exe"
KS = Path(r"D:\Work\tmp\aosp_platform.p12")

DIAG = Path(r"D:\Work\tmp\b68_diag")
WORK = Path(r"D:\Work\tmp\b68_work")
OUT = Path(r"D:\Work\tmp\b68_out")


def run(cmd):
    env = os.environ.copy()
    env["TEMP"] = WIN_TMP
    env["TMP"] = WIN_TMP
    print("  [RUN]", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)


def replace_once(text, old, new, label):
    cnt = text.count(old)
    if cnt != 1:
        raise RuntimeError(f"[{label}] Expected 1 match, found {cnt}")
    print(f"  [+] Patched {label}", flush=True)
    return text.replace(old, new, 1)


def patch_aod_service():
    t0 = time.time()
    src_apk = DIAG / "AODService_v80.apk"
    aod_work = WORK / "aod"
    ov = aod_work / "override"
    out_dex = aod_work / "out_dex"
    if aod_work.exists():
        shutil.rmtree(aod_work)
    ov.mkdir(parents=True)
    out_dex.mkdir(parents=True)

    classes = [
        "Lcom/samsung/android/app/aodservice/manager/brightness/BrightnessManager;",
        "Laod/a2;",
        "Lcom/samsung/android/app/aodservice/ui/model/AODLightSensorModel;",
        "Laod/l1;",
        "Laod/qf2;",
    ]
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G",
        "-cp", f"{TOOLS};{APKTOOL}", "DexTool", "dump",
        str(src_apk), str(ov), *classes
    ])

    # 1. BrightnessManager.l() -> return false
    bm_p = ov / "com/samsung/android/app/aodservice/manager/brightness/BrightnessManager.smali"
    bm = bm_p.read_text(encoding="utf-8")
    old_bm_l = (
        ".method public static l()Z\n"
        "    .locals 1\n"
        "\n"
        "    sget-boolean v0, Laod/p6;->p:Z\n"
        "\n"
        "    if-eqz v0, :cond_c\n"
        "\n"
        "    invoke-static {}, Laod/rc0;->E()Z\n"
        "\n"
        "    move-result v0\n"
        "\n"
        "    if-eqz v0, :cond_c\n"
        "\n"
        "    const/4 v0, 0x1\n"
        "\n"
        "    return v0\n"
        "\n"
        "    :cond_c\n"
        "    const/4 v0, 0x0\n"
        "\n"
        "    return v0\n"
        ".end method"
    )
    new_bm_l = (
        ".method public static l()Z\n"
        "    .locals 1\n"
        "\n"
        "    const/4 v0, 0x0\n"
        "\n"
        "    return v0\n"
        ".end method"
    )
    bm = replace_once(bm, old_bm_l, new_bm_l, "BrightnessManager.l() -> false")
    bm_p.write_text(bm, encoding="utf-8")

    # 2. aod/a2.l()[I -> return S10 5G exact 4-step LPM brightness array {10, 55, 82, 120}
    a2_p = ov / "aod/a2.smali"
    a2 = a2_p.read_text(encoding="utf-8")
    m_a2 = re.search(r"\.method public static l\(\)\[I.*?\.end method", a2, re.S)
    if not m_a2:
        raise RuntimeError("Could not find aod/a2.l()[I")
    new_a2_l = (
        ".method public static l()[I\n"
        "    .locals 2\n"
        "\n"
        "    const/4 v0, 0x4\n"
        "\n"
        "    new-array v0, v0, [I\n"
        "\n"
        "    fill-array-data v0, :beyondx_aod_brt_arr\n"
        "\n"
        "    return-object v0\n"
        "\n"
        "    :beyondx_aod_brt_arr\n"
        "    .array-data 4\n"
        "        0xa\n"
        "        0x37\n"
        "        0x52\n"
        "        0x78\n"
        "    .end array-data\n"
        ".end method"
    )
    a2 = a2[:m_a2.start()] + new_a2_l + a2[m_a2.end():]
    print("  [+] Patched aod/a2.l()[I -> {10, 55, 82, 120} (S10 5G 2/10/30/60 nit)", flush=True)
    a2_p.write_text(a2, encoding="utf-8")

    # 3. AODLightSensorModel.a()/b() -> force kq6.u = true (one-shot TYPE_LIGHT initial read)
    ls_p = ov / "com/samsung/android/app/aodservice/ui/model/AODLightSensorModel.smali"
    ls = ls_p.read_text(encoding="utf-8")
    cnt_u = ls.count("sget-boolean v1, Laod/kq6;->u:Z")
    cnt_p = ls.count("sget-boolean p1, Laod/kq6;->u:Z")
    cnt_v0 = ls.count("sget-boolean v0, Laod/kq6;->u:Z")
    if cnt_u != 1 or cnt_p != 1 or cnt_v0 != 1:
        raise RuntimeError(f"Unexpected kq6.u counts in AODLightSensorModel: v1={cnt_u}, p1={cnt_p}, v0={cnt_v0}")
    ls = ls.replace("sget-boolean v1, Laod/kq6;->u:Z", "const/4 v1, 0x1")
    ls = ls.replace("sget-boolean p1, Laod/kq6;->u:Z", "const/4 p1, 0x1")
    ls = ls.replace("sget-boolean v0, Laod/kq6;->u:Z", "const/4 v0, 0x1")
    print("  [+] Patched AODLightSensorModel (one-shot TCS3701 lux read on AOD entry)", flush=True)
    ls_p.write_text(ls, encoding="utf-8")

    # 3b. aod/l1.smali -> force kq6.u = true inside AODLightSensorModel listener
    l1_p = ov / "aod/l1.smali"
    l1 = l1_p.read_text(encoding="utf-8")
    c1 = l1.count("sget-boolean v2, Laod/kq6;->u:Z")
    c2 = l1.count("sget-boolean p1, Laod/kq6;->u:Z")
    if c1 != 1 or c2 != 1:
        raise RuntimeError(f"Unexpected kq6.u counts in l1.smali: v2={c1}, p1={c2}")
    l1 = l1.replace("sget-boolean v2, Laod/kq6;->u:Z", "const/4 v2, 0x1")
    l1 = l1.replace("sget-boolean p1, Laod/kq6;->u:Z", "const/4 p1, 0x1")
    print("  [+] Patched aod/l1.smali (one-shot lux -> BrightnessManager.p + auto-unregister)", flush=True)
    l1_p.write_text(l1, encoding="utf-8")

    # 4. aod/qf2.a() -> set common_statusbar_battery_container width = MATCH_PARENT (-1)
    qf2_p = ov / "aod/qf2.smali"
    qf2 = qf2_p.read_text(encoding="utf-8")
    old_qf2 = (
        "    invoke-virtual {v3}, Landroid/content/Context;->getResources()Landroid/content/res/Resources;\n"
        "\n"
        "    move-result-object v4\n"
        "\n"
        "    sget v5, Laod/r56;->aod_battery_status_bar_container_width:I\n"
        "\n"
        "    invoke-virtual {v4, v5}, Landroid/content/res/Resources;->getDimensionPixelSize(I)I\n"
        "\n"
        "    move-result v4\n"
        "\n"
        "    iput v4, v2, Landroid/view/ViewGroup$MarginLayoutParams;->width:I"
    )
    new_qf2 = (
        "    const/4 v4, -0x1\n"
        "\n"
        "    iput v4, v2, Landroid/view/ViewGroup$MarginLayoutParams;->width:I"
    )
    qf2 = replace_once(qf2, old_qf2, new_qf2, "aod/qf2.a() battery container MATCH_PARENT width")
    qf2_p.write_text(qf2, encoding="utf-8")

    # Rebuild DEXes
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G",
        "-cp", f"{TOOLS};{APKTOOL}", "DexTool", "rebuild",
        str(src_apk), str(out_dex), str(ov)
    ])

    rebuilt_dex = {p.name: p.read_bytes() for p in out_dex.glob("classes*.dex")}
    print(f"  [+] Rebuilt DEXes for AODService_v80: {sorted(rebuilt_dex.keys())}", flush=True)

    unsigned = aod_work / "AODService_v80_unsigned.apk"
    with zipfile.ZipFile(src_apk, "r") as zin, zipfile.ZipFile(unsigned, "w") as zout:
        for item in zin.infolist():
            fn = item.filename
            if fn.startswith("META-INF/"):
                continue
            zi = zipfile.ZipInfo(fn)
            if fn in rebuilt_dex:
                zi.compress_type = zipfile.ZIP_STORED
                zout.writestr(zi, rebuilt_dex[fn], compress_type=zipfile.ZIP_STORED)
            else:
                ctype = zipfile.ZIP_STORED if (fn == "resources.arsc" or fn.endswith(".so") or fn.endswith(".dex")) else item.compress_type
                zi.compress_type = ctype
                zout.writestr(zi, zin.read(fn), compress_type=ctype)

    signed_dir = aod_work / "signed"
    signed_dir.mkdir(parents=True, exist_ok=True)
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-jar", str(SIGNER),
        "-a", str(unsigned), "-o", str(signed_dir),
        "--zipAlignPath", ZA_EXE,
        "--ks", str(KS), "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])

    OUT.mkdir(parents=True, exist_ok=True)
    out_apk = OUT / "AODService_v80.apk"
    shutil.move(str(signed_dir / "AODService_v80_unsigned-aligned-signed.apk"), str(out_apk))
    run([ZA_EXE, "-c", "-p", "4", str(out_apk)])
    unsigned.unlink(missing_ok=True)
    print(f"  [+++] Built {out_apk} ({out_apk.stat().st_size/1024/1024:.2f} MB) in {time.time()-t0:.1f}s!", flush=True)


def patch_framework_jar():
    t0 = time.time()
    src_jar = DIAG / "framework.jar"
    fw_work = WORK / "fw"
    ov = fw_work / "override"
    out_dex = fw_work / "out_dex"
    if fw_work.exists():
        shutil.rmtree(fw_work)
    ov.mkdir(parents=True)
    out_dex.mkdir(parents=True)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G",
        "-cp", f"{TOOLS};{APKTOOL}", "DexTool", "dump",
        str(src_jar), str(ov),
        "Landroid/view/SemBlurInfo$Builder;",
    ])

    sb_p = ov / "android/view/SemBlurInfo$Builder.smali"
    sb = sb_p.read_text(encoding="utf-8")
    old_set_radius = (
        ".method public whitelist setRadius(I)Landroid/view/SemBlurInfo$Builder;\n"
        "    .locals 4\n"
        "\n"
        "    iget-wide v0, p0, Landroid/view/SemBlurInfo$Builder;->mBuilderFieldsSet:J\n"
        "\n"
        "    const-wide/16 v2, 0x4\n"
        "\n"
        "    or-long/2addr v0, v2\n"
        "\n"
        "    iput-wide v0, p0, Landroid/view/SemBlurInfo$Builder;->mBuilderFieldsSet:J\n"
        "\n"
        "    iput p1, p0, Landroid/view/SemBlurInfo$Builder;->mBlurRadius:I\n"
        "\n"
        "    return-object p0\n"
        ".end method"
    )
    new_set_radius = (
        ".method public whitelist setRadius(I)Landroid/view/SemBlurInfo$Builder;\n"
        "    .locals 4\n"
        "\n"
        "    iget v0, p0, Landroid/view/SemBlurInfo$Builder;->mBlurMode:I\n"
        "\n"
        "    if-nez v0, :cond_after_cap\n"
        "\n"
        "    const-string v0, \"persist.sys.rebeyond.light_blur\"\n"
        "\n"
        "    const/4 v1, 0x0\n"
        "\n"
        "    invoke-static {v0, v1}, Landroid/os/SystemProperties;->getInt(Ljava/lang/String;I)I\n"
        "\n"
        "    move-result v0\n"
        "\n"
        "    if-eqz v0, :cond_default_cap\n"
        "\n"
        "    const/16 v0, 0x30\n"
        "\n"
        "    goto :cond_do_cap\n"
        "\n"
        "    :cond_default_cap\n"
        "    const/16 v0, 0x64\n"
        "\n"
        "    :cond_do_cap\n"
        "    if-le p1, v0, :cond_after_cap\n"
        "\n"
        "    move p1, v0\n"
        "\n"
        "    :cond_after_cap\n"
        "    iget-wide v0, p0, Landroid/view/SemBlurInfo$Builder;->mBuilderFieldsSet:J\n"
        "\n"
        "    const-wide/16 v2, 0x4\n"
        "\n"
        "    or-long/2addr v0, v2\n"
        "\n"
        "    iput-wide v0, p0, Landroid/view/SemBlurInfo$Builder;->mBuilderFieldsSet:J\n"
        "\n"
        "    iput p1, p0, Landroid/view/SemBlurInfo$Builder;->mBlurRadius:I\n"
        "\n"
        "    return-object p0\n"
        ".end method"
    )
    sb = replace_once(sb, old_set_radius, new_set_radius, "SemBlurInfo$Builder.setRadius(I) cap 100 / light_blur 48")
    sb_p.write_text(sb, encoding="utf-8")

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G",
        "-cp", f"{TOOLS};{APKTOOL}", "DexTool", "rebuild",
        str(src_jar), str(out_dex), str(ov)
    ])

    rebuilt_dex = {p.name: p.read_bytes() for p in out_dex.glob("classes*.dex")}
    print(f"  [+] Rebuilt DEXes for framework.jar: {sorted(rebuilt_dex.keys())}", flush=True)

    OUT.mkdir(parents=True, exist_ok=True)
    out_jar = OUT / "framework.jar"
    with zipfile.ZipFile(src_jar, "r") as zin, zipfile.ZipFile(out_jar, "w") as zout:
        for item in zin.infolist():
            fn = item.filename
            zi = zipfile.ZipInfo(fn)
            if fn in rebuilt_dex:
                zi.compress_type = zipfile.ZIP_STORED
                zout.writestr(zi, rebuilt_dex[fn], compress_type=zipfile.ZIP_STORED)
            else:
                ctype = zipfile.ZIP_STORED if fn.endswith(".dex") else item.compress_type
                zi.compress_type = ctype
                zout.writestr(zi, zin.read(fn), compress_type=ctype)
    print(f"  [+++] Built {out_jar} ({out_jar.stat().st_size/1024/1024:.2f} MB) in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    patch_aod_service()
    patch_framework_jar()
    print("\nALL BOOT #68 ARTIFACTS BUILT SUCCESSFULLY!", flush=True)
