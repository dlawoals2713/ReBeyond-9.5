#!/usr/bin/env python3
"""
Boot #100 Smoothness Patcher (Windows):
  1. services.jar (based on current live Boot #99 services.jar — preserves Boot #82/#87/#96!):
     - Extends OomAdjusterCallback.onProcessGroupUpdated() so com.sec.android.app.launcher
       (One UI Home) and com.samsung.android.honeyboard (Samsung Keyboard) are NEVER demoted to
       cpuset:/restricted (0-2 little cores) or background (0); keeps them in foreground (0-7)
       so Home swipes, Recents, and keyboard pop-ups wake on big/mid cores immediately!
  2. framework.jar (based on current live Boot #99 framework.jar):
     - Refines SemBlurInfo$Builder.setRadius() BLUR_MODE_WINDOW cap: 100 -> 72 default
       (drops 1 Kawase GPU pass on QHD+ Mali-G76 MP12 while keeping lush One UI 9.5 glass),
       and 48 -> 40 when ReBeyond Lightweight Blur is enabled.
"""
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

WIN_TMP = Path(r"D:\Work\tmp\win_temp")
WORK_BASE = Path(r"D:\Work\tmp\b100_work")
SRC_SRV = WORK_BASE / "services.jar"
SRC_FW = WORK_BASE / "framework.jar"
OOM_SRC = WORK_BASE / r"srv_dump\com\android\server\am\ActivityManagerService$OomAdjusterCallback.smali"
BLUR_SRC = WORK_BASE / r"fw_dump\android\view\SemBlurInfo$Builder.smali"

OUT_SRV = WORK_BASE / "services_b100.jar"
OUT_FW = WORK_BASE / "framework_b100.jar"

JAVA = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\java.exe"
DEXTOOL_CP = r"D:\Work\tools;D:\Work\tools\jars\apktool.jar"
ZA_EXE = WIN_TMP / r"zipalign_bin\win-zipalign_33_0_2.exe"


def run(cmd):
    env = os.environ.copy()
    env["TEMP"] = str(WIN_TMP)
    env["TMP"] = str(WIN_TMP)
    print("  [RUN]", " ".join(str(x) for x in cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)


def repack_jar(src_jar: Path, out_dex_dir: Path, out_jar: Path):
    rebuilt = {p.name: p.read_bytes() for p in out_dex_dir.glob("*.dex")}
    assert rebuilt, f"No dex rebuilt in {out_dex_dir}"
    unaligned = out_jar.with_suffix(".unaligned.jar")
    with zipfile.ZipFile(src_jar, "r") as zin, zipfile.ZipFile(unaligned, "w", allowZip64=True) as zout:
        for item in zin.infolist():
            fn = item.filename
            zi = zipfile.ZipInfo(fn)
            zi.compress_type = item.compress_type
            if fn in rebuilt:
                zout.writestr(zi, rebuilt[fn], compress_type=item.compress_type)
            else:
                zout.writestr(zi, zin.read(fn), compress_type=item.compress_type)
    run([str(ZA_EXE), "-f", "4", str(unaligned), str(out_jar)])
    run([str(ZA_EXE), "-c", "4", str(out_jar)])
    unaligned.unlink(missing_ok=True)
    print(f"  [+++] Built {out_jar} ({out_jar.stat().st_size / (1024*1024):.2f} MB)", flush=True)


def main():
    t0 = time.time()
    for p in (SRC_SRV, SRC_FW, OOM_SRC, BLUR_SRC):
        assert p.is_file(), f"Missing {p}"

    # 1. Patch services.jar OomAdjusterCallback
    srv_work = WORK_BASE / "srv_build"
    if srv_work.exists():
        shutil.rmtree(srv_work)
    (srv_work / "override/com/android/server/am").mkdir(parents=True)
    (srv_work / "out_dex").mkdir(parents=True)

    otxt = OOM_SRC.read_text(encoding="utf-8").replace("\r\n", "\n")
    t_oom = (
        "    :cond_18\n"
        "    const-string/jumbo v7, \"com.samsung.android.wallpaper.live\"\n\n"
        "    invoke-virtual {v7, v3}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v7\n\n"
        "    if-eqz v7, :cond_27\n\n"
        "    if-eqz p2, :cond_26\n\n"
        "    const/4 v7, 0x7\n\n"
        "    if-ne p2, v7, :cond_27\n\n"
        "    :cond_26\n"
        "    const/4 p2, -0x1"
    )
    r_oom = (
        "    :cond_18\n"
        "    const-string/jumbo v7, \"com.samsung.android.wallpaper.live\"\n\n"
        "    invoke-virtual {v7, v3}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v7\n\n"
        "    if-eqz v7, :cond_bx_chk_launcher\n\n"
        "    goto :goto_bx_protect_fg\n\n"
        "    :cond_bx_chk_launcher\n"
        "    const-string/jumbo v7, \"com.sec.android.app.launcher\"\n\n"
        "    invoke-virtual {v7, v3}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v7\n\n"
        "    if-eqz v7, :cond_bx_chk_ime\n\n"
        "    goto :goto_bx_protect_fg\n\n"
        "    :cond_bx_chk_ime\n"
        "    const-string/jumbo v7, \"com.samsung.android.honeyboard\"\n\n"
        "    invoke-virtual {v7, v3}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v7\n\n"
        "    if-eqz v7, :cond_27\n\n"
        "    :goto_bx_protect_fg\n"
        "    if-eqz p2, :cond_26\n\n"
        "    const/4 v7, 0x7\n\n"
        "    if-ne p2, v7, :cond_27\n\n"
        "    :cond_26\n"
        "    const/4 p2, -0x1"
    )
    assert otxt.count(t_oom) == 1, f"Expected 1 OomAdjusterCallback match, got {otxt.count(t_oom)}"
    otxt = otxt.replace(t_oom, r_oom, 1)
    (srv_work / "override/com/android/server/am/ActivityManagerService$OomAdjusterCallback.smali").write_text(
        otxt, encoding="utf-8"
    )
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-cp", DEXTOOL_CP,
        "DexTool", "rebuild", str(SRC_SRV), str(srv_work / "out_dex"), str(srv_work / "override"),
    ])
    repack_jar(SRC_SRV, srv_work / "out_dex", OUT_SRV)

    # 2. Patch framework.jar SemBlurInfo$Builder.setRadius (100 -> 72 default, 48 -> 40 light_blur)
    fw_work = WORK_BASE / "fw_build"
    if fw_work.exists():
        shutil.rmtree(fw_work)
    (fw_work / "override/android/view").mkdir(parents=True)
    (fw_work / "out_dex").mkdir(parents=True)

    btxt = BLUR_SRC.read_text(encoding="utf-8").replace("\r\n", "\n")
    t_blur = (
        "    if-eqz v0, :cond_10\n\n"
        "    const/16 v0, 0x30\n\n"
        "    goto :goto_12\n\n"
        "    :cond_10\n"
        "    const/16 v0, 0x64"
    )
    r_blur = (
        "    if-eqz v0, :cond_10\n\n"
        "    const/16 v0, 0x28\n\n"
        "    goto :goto_12\n\n"
        "    :cond_10\n"
        "    const/16 v0, 0x48"
    )
    assert btxt.count(t_blur) == 1, f"Expected 1 SemBlurInfo setRadius match, got {btxt.count(t_blur)}"
    btxt = btxt.replace(t_blur, r_blur, 1)
    (fw_work / "override/android/view/SemBlurInfo$Builder.smali").write_text(btxt, encoding="utf-8")
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-cp", DEXTOOL_CP,
        "DexTool", "rebuild", str(SRC_FW), str(fw_work / "out_dex"), str(fw_work / "override"),
    ])
    repack_jar(SRC_FW, fw_work / "out_dex", OUT_FW)

    print(f"\n[+++] Boot #100 services.jar + framework.jar patched cleanly in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
