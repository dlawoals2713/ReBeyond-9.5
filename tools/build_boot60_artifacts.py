#!/usr/bin/env python3
"""
Builds Boot #60 Windows artifacts:
  1. BeyondXRomSettings.apk (Port #60)
  2. services.jar (from b58_final/services.jar):
     - ActiveServices.retrieveServiceLocked calls BeyondXHooks.rewriteNativeServiceIntent(Intent)
       to redirect Chromium's NativeOnlySandboxedProcessService* -> SandboxedProcessService*!
     - Recompiles BeyondXHooks.java into classes5.dex.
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

WIN_TMP = Path(r"D:\Work\tmp\win_temp")
B58_FINAL = Path(r"D:\Work\tmp\b58_final")
B60_WORK = WIN_TMP / "b60_work"
B60_FINAL = Path(r"D:\Work\tmp\b60_final")

JAVA = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\java.exe"
JAVAC = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.6.7-hotspot\bin\javac.exe"
SDK = Path(r"<USERPROFILE>\AppData\Local\Android\Sdk")
ANDROID_JAR = SDK / r"platforms\android-36\android.jar"
AAPT2 = SDK / r"build-tools\36.0.0\aapt2.exe"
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


def fix_dex_v040(dex_bytes: bytes) -> bytes:
    buf = bytearray(dex_bytes)
    assert buf[:4] == b"dex\n"
    buf[4:8] = b"040\x00"
    buf[12:32] = hashlib.sha1(buf[32:]).digest()
    struct.pack_into("<I", buf, 8, zlib.adler32(buf[12:]) & 0xFFFFFFFF)
    return bytes(buf)


def write_aligned_stored(zout: zipfile.ZipFile, name: str, data: bytes, align: int = 4):
    zi = zipfile.ZipInfo(name, date_time=(2022, 1, 1, 0, 0, 0))
    zi.compress_type = zipfile.ZIP_STORED
    pos = zout.fp.tell()
    data_start = pos + 30 + len(name.encode("utf-8"))
    rem = data_start % align
    if rem != 0:
        zi.extra = b"\x00" * (align - rem)
    zout.writestr(zi, data, compress_type=zipfile.ZIP_STORED)


def sign_apk(unsigned: Path, out_apk: Path):
    signed_dir = B60_WORK / f"signed_{out_apk.stem}"
    if signed_dir.exists():
        shutil.rmtree(signed_dir)
    signed_dir.mkdir(parents=True)
    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx2G", "-jar", str(SIGNER),
        "-a", str(unsigned), "-o", str(signed_dir),
        "--zipAlignPath", str(ZA_EXE),
        "--ks", str(KS), "--ksAlias", "platform", "--ksPass", "android", "--ksKeyPass", "android",
        "--allowResign",
    ])
    signed = list(signed_dir.glob("*.apk"))[0]
    if out_apk.exists():
        out_apk.unlink()
    shutil.copyfile(signed, out_apk)
    run([str(ZA_EXE), "-c", "-p", "4", str(out_apk)])


def build_rom_settings_b60():
    print("\n=== [1/2] Building BeyondXRomSettings.apk (Port #60) ===", flush=True)
    src_root = Path(r"D:\Work\tools\beyondx_rom_settings")
    build = B60_WORK / "romsettings_build"
    if build.exists():
        shutil.rmtree(build)
    (build / "res_flat").mkdir(parents=True)
    (build / "gen").mkdir()
    (build / "classes").mkdir()
    (build / "dex").mkdir()

    run([str(AAPT2), "compile", "--dir", str(src_root / "res"), "-o", str(build / "res_flat")])
    flat_files = list((build / "res_flat").glob("*.flat"))
    res_apk = build / "res_only.apk"
    run([
        str(AAPT2), "link", "-I", str(ANDROID_JAR),
        "--manifest", str(src_root / "AndroidManifest.xml"),
        "--java", str(build / "gen"), "-o", str(res_apk),
        *[str(f) for f in flat_files],
    ])
    java_files = list((src_root / "src").rglob("*.java")) + list((build / "gen").rglob("*.java"))
    run([JAVAC, "--release", "11", "-classpath", str(ANDROID_JAR), "-d", str(build / "classes"), *[str(f) for f in java_files]])
    run([str(D8), "--min-api", "31", "--lib", str(ANDROID_JAR), "--output", str(build / "dex"), *[str(f) for f in (build / "classes").rglob("*.class")]])

    unsigned = build / "BeyondXRomSettings_unsigned.apk"
    with zipfile.ZipFile(res_apk, "r") as zin, zipfile.ZipFile(unsigned, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.compress_type == zipfile.ZIP_STORED:
                write_aligned_stored(zout, info.filename, data, align=4)
            else:
                zi = zipfile.ZipInfo(info.filename, date_time=(2022, 1, 1, 0, 0, 0))
                zi.compress_type = info.compress_type
                zout.writestr(zi, data)
        write_aligned_stored(zout, "classes.dex", (build / "dex/classes.dex").read_bytes(), align=4)
    sign_apk(unsigned, B60_FINAL / "BeyondXRomSettings.apk")


def patch_services_b60():
    print("\n=== [2/2] Patching services.jar (ActiveServices Chromium NativeOnly -> Sandboxed redirect) ===", flush=True)
    src = B58_FINAL / "services.jar"

    hooks_dex_name = None
    with zipfile.ZipFile(src, "r") as zf:
        for n in sorted(x for x in zf.namelist() if x.endswith(".dex")):
            if b"BeyondXHooks.java" in zf.read(n):
                hooks_dex_name = n
                break
    assert hooks_dex_name is not None
    print(f"  [+] Located BeyondXHooks in services.jar: {hooks_dex_name}", flush=True)

    hb = B60_WORK / "hooks_build"
    (hb / "classes").mkdir(parents=True)
    (hb / "dex").mkdir()
    run([
        JAVAC, "--release", "11", "-classpath", str(ANDROID_JAR),
        "-d", str(hb / "classes"),
        r"D:\Work\tools\beyondx_hooks\com\beyondx\hooks\BeyondXHooks.java",
    ])
    run([
        str(D8), "--min-api", "31", "--lib", str(ANDROID_JAR),
        "--output", str(hb / "dex"),
        *[str(f) for f in (hb / "classes").rglob("*.class")],
    ])
    new_hooks_dex = fix_dex_v040((hb / "dex/classes.dex").read_bytes())

    dump_d = B60_WORK / "svc_dump"
    ov_d = B60_WORK / "svc_ov"
    dex_d = B60_WORK / "svc_dex"
    for d in (dump_d, ov_d, dex_d):
        d.mkdir(parents=True, exist_ok=True)

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx3G", "-cp", DEXTOOL_CP,
        "DexTool", "dump", str(src), str(dump_d),
        "Lcom/android/server/am/ActiveServices;",
    ])

    as_p = dump_d / r"com\android\server\am\ActiveServices.smali"
    txt = as_p.read_text(encoding="utf-8")
    old_anchor = (
        ".method public final retrieveServiceLocked(Landroid/content/Intent;Ljava/lang/String;ZILjava/lang/String;Ljava/lang/String;Ljava/lang/String;IIIZZZZLandroid/app/ForegroundServiceDelegationOptions;ZZZLcom/android/server/am/ProcessRecord;Ljava/lang/String;)Lcom/android/server/am/ActiveServices$ServiceLookupResult;\n"
        "    .locals 61\n\n"
        "    move-object/from16 v1, p0\n\n"
        "    move-object/from16 v4, p1"
    )
    new_anchor = (
        old_anchor + "\n\n"
        "    invoke-static {v4}, Lcom/beyondx/hooks/BeyondXHooks;->rewriteNativeServiceIntent(Landroid/content/Intent;)V"
    )
    assert txt.count(old_anchor) == 1, f"Anchor mismatch: {txt.count(old_anchor)}"
    txt = txt.replace(old_anchor, new_anchor, 1)
    dst = ov_d / r"com\android\server\am\ActiveServices.smali"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(txt, encoding="utf-8")

    run([
        JAVA, f"-Djava.io.tmpdir={WIN_TMP}", "-Xmx4G", "-cp", DEXTOOL_CP,
        "DexTool", "rebuild", str(src), str(dex_d), str(ov_d),
    ])
    rebuilt = {p.name: fix_dex_v040(p.read_bytes()) for p in dex_d.glob("*.dex")}
    rebuilt[hooks_dex_name] = new_hooks_dex

    unaligned = B60_WORK / "unaligned_services.jar"
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(unaligned, "w") as zout:
        for info in zin.infolist():
            if info.filename in rebuilt:
                write_aligned_stored(zout, info.filename, rebuilt[info.filename], align=4)
            else:
                data = zin.read(info.filename)
                if info.compress_type == zipfile.ZIP_STORED:
                    write_aligned_stored(zout, info.filename, data, align=4)
                else:
                    zi = zipfile.ZipInfo(info.filename, date_time=(2022, 1, 1, 0, 0, 0))
                    zi.compress_type = info.compress_type
                    zout.writestr(zi, data)
    out_jar = B60_FINAL / "services.jar"
    if out_jar.exists():
        out_jar.unlink()
    run([str(ZA_EXE), "-f", "-p", "4", str(unaligned), str(out_jar)])
    run([str(ZA_EXE), "-c", "-p", "4", str(out_jar)])
    unaligned.unlink(missing_ok=True)
    print(f"  [+++] Built {out_jar} ({out_jar.stat().st_size / (1024*1024):.2f} MB)", flush=True)


def main():
    t0 = time.time()
    B60_WORK.mkdir(parents=True, exist_ok=True)
    B60_FINAL.mkdir(parents=True, exist_ok=True)
    build_rom_settings_b60()
    patch_services_b60()
    print(f"\n[+++] Boot #60 Windows artifacts built in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()

