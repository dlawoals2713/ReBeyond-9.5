import os
import shutil
import subprocess
import zipfile
from pathlib import Path

JAVA = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\java.exe"
APKTOOL_JAR = r"D:\Work\tools\jars\apktool.jar"
DEXTOOL_CP = r"D:\Work\tools;" + APKTOOL_JAR
WIN_TMP = Path(r"D:\Work\tmp\win_temp")
B3_ORIG = Path(r"D:\Work\tmp\b3_orig")
B3_FINAL = Path(r"D:\Work\tmp\b3_final")
WORK = WIN_TMP / "b3_patch_work"
SVC_OV = WORK / "svc_ov"
SVC_OUT = WORK / "svc_out"
SVC_B46 = WIN_TMP / "services_b46.jar"


def run(cmd):
    print("  [RUN]", " ".join(str(x) for x in cmd))
    env = os.environ.copy()
    env["TEMP"] = str(WIN_TMP)
    env["TMP"] = str(WIN_TMP)
    subprocess.run(cmd, check=True, env=env)


def main():
    dar_smali = SVC_OV / "com/android/server/knox/dar/DarManagerService.smali"
    assert dar_smali.exists(), f"Missing {dar_smali}"

    # Backup real patched DarManagerService.smali
    dar_stage = WORK / "dar_stage"
    if dar_stage.exists():
        shutil.rmtree(dar_stage)
    (dar_stage / "com/android/server/knox/dar").mkdir(parents=True)
    shutil.copy2(dar_smali, dar_stage / "com/android/server/knox/dar/DarManagerService.smali")

    if SVC_OUT.exists():
        shutil.rmtree(SVC_OUT)
    SVC_OUT.mkdir(parents=True)

    # 1. Assemble patched DarManagerService.smali into classes6.dex (API 34 -> DEX v040)
    classes6 = SVC_OUT / "classes6.dex"
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-cp", DEXTOOL_CP,
        "DexTool", "assemble", str(dar_stage), str(classes6),
    ])
    assert classes6.exists() and classes6.stat().st_size > 1024
    print(f"  [+] Built classes6.dex ({classes6.stat().st_size // 1024} KB)")

    # 2. Mark DarManagerService.smali as # DROP_CLASS in svc_ov so classes2.dex stays under 65535 methods
    dar_smali.write_text(
        ".class public Lcom/android/server/knox/dar/DarManagerService;\n# DROP_CLASS\n",
        encoding="utf-8",
    )

    # 3. Rebuild classes.dex, classes2.dex, classes3.dex
    src = B3_ORIG / "services.jar"
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-cp", DEXTOOL_CP,
        "DexTool", "rebuild", str(src), str(SVC_OUT), str(SVC_OV),
    ])

    # 4. Restore real patched DarManagerService.smali in svc_ov for future reference
    shutil.copy2(dar_stage / "com/android/server/knox/dar/DarManagerService.smali", dar_smali)

    # 5. Extract classes4.dex (FaceunlockFixHidl) & classes5.dex (BeyondXHooks) from Boot #46 services.jar
    with zipfile.ZipFile(SVC_B46, "r") as zf:
        for name in ("classes4.dex", "classes5.dex"):
            (SVC_OUT / name).write_bytes(zf.read(name))
            print(f"  [+] Extracted {name} from services_b46.jar ({(SVC_OUT / name).stat().st_size // 1024} KB)")

    # 6. Repack services.jar (uncompressed classes*.dex, preserving original non-dex entries)
    dst = B3_FINAL / "services.jar"
    dex_names = ["classes.dex", "classes2.dex", "classes3.dex", "classes4.dex", "classes5.dex", "classes6.dex"]
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_STORED) as zout:
        for item in zin.infolist():
            if item.filename.startswith("classes") and item.filename.endswith(".dex"):
                continue
            zout.writestr(item, zin.read(item.filename))
        for name in dex_names:
            p = SVC_OUT / name
            assert p.exists(), f"Missing {p}"
            zout.write(p, arcname=name, compress_type=zipfile.ZIP_STORED)

    print(f"  [+++] Built Beta 3 {dst} ({dst.stat().st_size / (1024*1024):.2f} MB) with 6 dex files!")


if __name__ == "__main__":
    main()
