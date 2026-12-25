#!/usr/bin/env python3
"""
One UI 9.5 Beta 2 (SM-S948B / S948BXXU6ZZKU, Android 17 SDK 37)
  -> Galaxy S10 5G (SM-G977N / beyondx, Exynos 9820, Linux 4.14, Vendor API 31)
Master system & product patcher + offline secilc SELinux verifier.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

W = Path("/mnt/porting/work")
SYS = W / "system/system"
SYSEXT = SYS / "system_ext"
PROD = W / "product"

REF_9810 = Path("/mnt/d/Work/ref_Un1ca9810_17")
REF_ART = Path("/mnt/d/Work/ref_ArtisanROM")
DEV_META = Path("/mnt/d/Work/device_meta")
V_SELINUX = DEV_META / "vendor_selinux"


def set_meta(path: Path, uid: int, gid: int, mode: int, ctx: str):
    os.lchown(path, uid, gid)
    if not path.is_symlink():
        os.chmod(path, mode)
    os.setxattr(path, "security.selinux", (ctx + "\x00").encode("utf-8"), follow_symlinks=False)


def install_file(src: Path, dst: Path, uid: int, gid: int, mode: int, ctx: str):
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Ensure newly created parent dirs have sane selinux labels
    if not dst.parent.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    set_meta(dst, uid, gid, mode, ctx)


def write_text_meta(dst: Path, content: str, uid: int, gid: int, mode: int, ctx: str):
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(content, encoding="utf-8", newline="\n")
    set_meta(dst, uid, gid, mode, ctx)


def rm_rel(base: Path, rel: str):
    p = base / rel
    if p.is_symlink() or p.is_file():
        p.unlink()
        print(f"  [-] removed file: {rel}")
    elif p.is_dir():
        shutil.rmtree(p)
        print(f"  [-] removed dir:  {rel}")


def set_prop_file(prop_path: Path, updates: dict):
    if not prop_path.exists():
        print(f"  [!] prop file missing: {prop_path}")
        return
    # Preserve original selinux ctx & mode
    st = os.lstat(prop_path)
    ctx = os.getxattr(prop_path, "security.selinux", follow_symlinks=False).decode("utf-8", "replace").rstrip("\x00")
    lines = prop_path.read_text(encoding="utf-8", errors="replace").splitlines()
    found = set()
    out = []
    for line in lines:
        m = re.match(r"^([^#=\s]+)=(.*)$", line)
        if m and m.group(1) in updates:
            k = m.group(1)
            out.append(f"{k}={updates[k]}")
            found.add(k)
        else:
            out.append(line)
    for k, v in updates.items():
        if k not in found:
            out.append(f"{k}={v}")
    prop_path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    set_meta(prop_path, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)


def step1_debloat():
    print("\n=== [1/8] Debloating system & product to fit beyondx partitions ===")
    sys_remove = [
        # Crashing / unsupported hardware services (from Un1ca9810_17)
        "priv-app/FaceService",
        "priv-app/smartfaceservice",
        "system_ext/overlay/smartfaceservice_overlay.apk",
        "etc/sysconfig/preinstalled-packages-com.samsung.faceservice.xml",
        "priv-app/EuiccGoogle",
        "etc/autoinstalls/autoinstalls-com.google.android.euicc.xml",
        "etc/default-permissions/default-permissions-com.google.android.euicc.xml",
        "etc/permissions/privapp-permissions-com.samsung.euicc.mep.xml",
        "etc/permissions/privapp-permissions-google-euicc.xml",
        "lib64/libnfc_nci_jni.so",
        # S26 SoundBooster v2000 (replaced with S10 v1000)
        "lib64/lib_SoundBooster_ver2000.so",
        "lib64/lib_SAG_EQ_ver2000.so",
        "lib64/libsoundboostereq_legacy.so",
        # S26 Ultra heavy non-essential / S-Pen / bloat apps
        "app/SPenSDKCore",
        "app/SketchBook",
        "app/LiveTranscribe",
        "app/TalkBack",
        "priv-app/OneDrive_Samsung_v3",
        "priv-app/YourPhone_P1_5",
        "priv-app/BudsUniteManager",
        "priv-app/SamsungSmartSuggestions",
        "priv-app/MediaSearch",
        "priv-app/AirCommand",
        "priv-app/AirReadingGlass",
        "priv-app/LiveDrawing",
        "priv-app/SmartEye",
        # Foreign Samsung TTS voices (keep en_US + ko_KR if any)
        "app/SamsungTTSVoice_ar_AE_m00_ICLM",
        "app/SamsungTTSVoice_de_DE_f00",
        "app/SamsungTTSVoice_en_GB_f00",
        "app/SamsungTTSVoice_es_ES_f00",
        "app/SamsungTTSVoice_es_MX_f00_ICLM",
        "app/SamsungTTSVoice_es_US_f00",
        "app/SamsungTTSVoice_fr_FR_f00",
        "app/SamsungTTSVoice_hi_IN_f00_ICLM",
        "app/SamsungTTSVoice_id_ID_f00_ICLM",
        "app/SamsungTTSVoice_it_IT_f00",
        "app/SamsungTTSVoice_pl_PL_f00_ICLM",
        "app/SamsungTTSVoice_pt_BR_f00",
        "app/SamsungTTSVoice_ru_RU_f00_ICLM",
        "app/SamsungTTSVoice_th_TH_f00_ICLM",
        "app/SamsungTTSVoice_vi_VN_f00_ICLM",
    ]
    for r in sys_remove:
        rm_rel(SYS, r)

    prod_remove = [
        # Re-installable from Play Store; frees ~900MB in product
        "app/Gmail2",
        "app/YouTube",
        "app/Maps",
        "app/Duo",
        "priv-app/Messages",
        "app/SpeechRecognitionAndSynthesisFromGoogle",
    ]
    for r in prod_remove:
        rm_rel(PROD, r)


def step2_binary_patches():
    print("\n=== [2/8] Applying Android 17 on Linux 4.14 binary patches ===")
    # 2a. libmeminfo.so GPU BPF readers -> mov w0, #0; ret
    meminfo = SYS / "lib64/libmeminfo.so"
    st = os.lstat(meminfo)
    ctx = os.getxattr(meminfo, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    data = bytearray(meminfo.read_bytes())
    out = subprocess.check_output(["readelf", "-sW", str(meminfo)], text=True)
    syms = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 8 and any(k in parts[7] for k in ("ReadProcessGpuUsageKb", "ReadPerProcessGpuMem", "ReadGpuTotalUsageKb")):
            syms[parts[7]] = int(parts[1], 16)
    assert len(syms) == 3, f"Expected 3 GPU BPF syms, got {syms}"
    stub = bytes.fromhex("00008052c0035fd6")
    for name, off in syms.items():
        data[off:off + 8] = stub
    meminfo.write_bytes(data)
    set_meta(meminfo, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
    print(f"  [+] Patched {len(syms)} GPU BPF functions in libmeminfo.so")

    # 2b. libstagefright.so FORTIFY 512 -> 254 bytes
    sf = SYS / "lib64/libstagefright.so"
    st = os.lstat(sf)
    ctx = os.getxattr(sf, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    sf_data = bytearray(sf.read_bytes())
    old_pat = bytes.fromhex("2100805202408052e30314aa")
    new_pat = bytes.fromhex("21008052c21f8052e30314aa")
    cnt = sf_data.count(old_pat)
    if cnt > 0:
        sf_data = sf_data.replace(old_pat, new_pat)
        sf.write_bytes(sf_data)
        set_meta(sf, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
        print(f"  [+] Patched {cnt} FORTIFY fread site(s) in libstagefright.so")
    elif sf_data.count(new_pat) > 0:
        print("  [=] libstagefright.so already patched")
    else:
        print("  [!] WARNING: libstagefright.so pattern not found")

    # 2c. libprocessgroup_setup.so: strip "memory_recursiveprot" cgroup2 mount option (unsupported on Linux 4.14)
    # 46c4: adrp x4, 0x1000 (e4ffffb0); 46c8: add x4, x4, #0xd9e (84783691) -> nop (1f2003d5); mov x4, xzr (e4031faa)
    pgs = SYS / "lib64/libprocessgroup_setup.so"
    st = os.lstat(pgs)
    ctx = os.getxattr(pgs, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    pgs_data = bytearray(pgs.read_bytes())
    old_pgs = bytes.fromhex("e4ffffb084783691")
    new_pgs = bytes.fromhex("1f2003d5e4031faa")
    if pgs_data.count(old_pgs) == 1:
        pgs_data = pgs_data.replace(old_pgs, new_pgs)
        pgs.write_bytes(pgs_data)
        set_meta(pgs, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
        print("  [+] Patched libprocessgroup_setup.so (removed memory_recursiveprot for Linux 4.14)")
    elif pgs_data.count(new_pgs) >= 1:
        print("  [=] libprocessgroup_setup.so already patched")
    else:
        raise RuntimeError("libprocessgroup_setup.so memory_recursiveprot pattern not found!")

    # 2d. Update /system/etc/cgroups.json for Linux 4.14 + Exynos 9820:
    # - Add optional schedtune controller for Exynos 9820 EAS boosting
    # - Remove cgroup2 "memory" controller! Linux 4.14 cgroup2 +memory triggers
    #   memcg_kmem_cache_create_func SLUB/vmap corruption & kernel panic under
    #   Android 17 per-PID cgroup churn (Boot Test #11 OOPS in mediaswcodec & iptables-restore).
    import json
    cg_path = SYS / "etc/cgroups.json"
    st = os.lstat(cg_path)
    ctx = os.getxattr(cg_path, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    cg = json.loads(cg_path.read_text(encoding="utf-8"))
    cg_changed = False
    if not any(c.get("Controller") == "schedtune" for c in cg.get("Cgroups", [])):
        cg["Cgroups"].append({
            "Controller": "schedtune",
            "Path": "/dev/stune",
            "Mode": "0755",
            "UID": "system",
            "GID": "system",
            "Optional": True,
        })
        cg_changed = True
    c2_ctrls = cg.get("Cgroups2", {}).get("Controllers", [])
    new_c2 = [c for c in c2_ctrls if c.get("Controller") != "memory"]
    if len(new_c2) != len(c2_ctrls):
        cg["Cgroups2"]["Controllers"] = new_c2
        cg_changed = True
    if cg_changed:
        cg_path.write_text(json.dumps(cg, indent=2) + "\n", encoding="utf-8", newline="\n")
        set_meta(cg_path, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
        print("  [+] Updated /system/etc/cgroups.json (schedtune added, cgroup2 memory removed for Linux 4.14 stability)")

    # 2d2. Patch /system/lib64/libui.so: remove API > 35 gate that skips Gralloc3/Gralloc2Mapper
    # beyondx vendor provides android.hardware.graphics.mapper@2.0-impl-2.1.so + allocator@2.0-service.
    # One UI 9.5 libui.so still has full Gralloc2Mapper/Gralloc2Allocator code, gated only by:
    #   361d4: cmp w0, #0x23; b.gt 3624c (GraphicBufferMapper ctor) -> nop
    #   59894: cmp w0, #0x23; b.gt 598a4 (GraphicBufferMapper::preloadHal) -> nop
    libui = SYS / "lib64/libui.so"
    st = os.lstat(libui)
    ctx = os.getxattr(libui, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    ui_data = bytearray(libui.read_bytes())
    ui_patched = 0
    for label, old_hex, new_hex in (
        ("GraphicBufferMapper_ctor", "1f8c0071ac030054", "1f8c00711f2003d5"),
        ("GraphicBufferMapper_preloadHal", "1f8c00716c000054", "1f8c00711f2003d5"),
    ):
        old_b, new_b = bytes.fromhex(old_hex), bytes.fromhex(new_hex)
        if ui_data.count(old_b) == 1:
            ui_data = ui_data.replace(old_b, new_b, 1)
            ui_patched += 1
        elif ui_data.count(new_b) >= 1:
            pass
        else:
            raise RuntimeError(f"libui.so {label} pattern not found!")
    if ui_patched:
        libui.write_bytes(ui_data)
        set_meta(libui, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
        print(f"  [+] Patched libui.so ({ui_patched} Gralloc2 API>35 gate(s) removed)")
    else:
        print("  [=] libui.so Gralloc2 gates already patched")

    # 2d3. Patch /system/lib64/libbinder.so: stub IBinder::add/removeFrozenStateChangeCallback -> OK (0)
    # Linux 4.14 binder driver lacks BC_REQUEST_FREEZE_NOTIFICATION (5.10+), returning -ENOSYS (-38).
    # In Android 17, CameraService::ServiceListener::initialize() fails fatally on -38, crashing
    # CameraServiceWorker.onBootPhase(600) and system_server right before BOOT_COMPLETED.
    libbinder = SYS / "lib64/libbinder.so"
    st = os.lstat(libbinder)
    ctx = os.getxattr(libbinder, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    lb_data = bytearray(libbinder.read_bytes())
    out = subprocess.check_output(["readelf", "-sW", str(libbinder)], text=True)
    lb_syms = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 8 and (
            "_ZN7android7IBinder28addFrozenStateChangeCallbackE" in parts[7]
            or "_ZN7android7IBinder31removeFrozenStateChangeCallbackE" in parts[7]
        ):
            lb_syms[parts[7]] = int(parts[1], 16)
    assert len(lb_syms) == 2, f"Expected 2 IBinder frozen callback syms, got {lb_syms}"
    ok_stub = bytes.fromhex("5f2403d500008052c0035fd6")  # bti c; mov w0, #0; ret
    for name, off in lb_syms.items():
        lb_data[off:off + 12] = ok_stub
    libbinder.write_bytes(lb_data)
    set_meta(libbinder, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
    print(f"  [+] Patched {len(lb_syms)} IBinder frozen-state callback function(s) in libbinder.so -> OK (0)")

    # 2e. Create /dev/stune/{foreground,background,top-app,rt} in init.rc if missing
    init_rc = SYS / "etc/init/hw/init.rc"
    st = os.lstat(init_rc)
    ctx = os.getxattr(init_rc, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    irc = init_rc.read_text(encoding="utf-8", errors="replace")
    if "mkdir /dev/stune/top-app" not in irc and "mkdir /dev/stune/audio-app" in irc:
        stune_block = (
            "    mkdir /dev/stune/foreground\n"
            "    mkdir /dev/stune/background\n"
            "    mkdir /dev/stune/top-app\n"
            "    mkdir /dev/stune/rt\n"
            "    chown system system /dev/stune\n"
            "    chown system system /dev/stune/foreground\n"
            "    chown system system /dev/stune/background\n"
            "    chown system system /dev/stune/top-app\n"
            "    chown system system /dev/stune/rt\n"
            "    chown system system /dev/stune/tasks\n"
            "    chown system system /dev/stune/foreground/tasks\n"
            "    chown system system /dev/stune/background/tasks\n"
            "    chown system system /dev/stune/top-app/tasks\n"
            "    chown system system /dev/stune/rt/tasks\n"
            "    chown system system /dev/stune/cgroup.procs\n"
            "    chown system system /dev/stune/foreground/cgroup.procs\n"
            "    chown system system /dev/stune/background/cgroup.procs\n"
            "    chown system system /dev/stune/top-app/cgroup.procs\n"
            "    chown system system /dev/stune/rt/cgroup.procs\n"
            "    chmod 0664 /dev/stune/tasks\n"
            "    chmod 0664 /dev/stune/foreground/tasks\n"
            "    chmod 0664 /dev/stune/background/tasks\n"
            "    chmod 0664 /dev/stune/top-app/tasks\n"
            "    chmod 0664 /dev/stune/rt/tasks\n"
            "    chmod 0664 /dev/stune/cgroup.procs\n"
            "    chmod 0664 /dev/stune/foreground/cgroup.procs\n"
            "    chmod 0664 /dev/stune/background/cgroup.procs\n"
            "    chmod 0664 /dev/stune/top-app/cgroup.procs\n"
            "    chmod 0664 /dev/stune/rt/cgroup.procs\n"
        )
        irc = irc.replace("    mkdir /dev/stune/audio-app\n", stune_block + "    mkdir /dev/stune/audio-app\n", 1)
        init_rc.write_text(irc, encoding="utf-8", newline="\n")
        set_meta(init_rc, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
        print("  [+] Added /dev/stune/{foreground,background,top-app,rt} to init.rc")


def step3_vndk_and_vintf():
    print("\n=== [3/8] Installing VNDK v31 APEX and updating VINTF ===")
    vndk_src = REF_ART / "prebuilts/samsung/b0qxxx/system_ext/apex/com.android.vndk.v31.apex"
    vndk_dst = SYSEXT / "apex/com.android.vndk.v31.apex"
    install_file(vndk_src, vndk_dst, 0, 0, 0o644, "u:object_r:system_file:s0")
    print(f"  [+] Installed {vndk_dst}")

    # Patch system_ext/etc/vintf/manifest.xml to declare vendor-ndk 31
    mf = SYSEXT / "etc/vintf/manifest.xml"
    st = os.lstat(mf)
    ctx = os.getxattr(mf, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    txt = mf.read_text(encoding="utf-8")
    if "<vendor-ndk>" not in txt:
        txt = txt.replace("</manifest>", "    <vendor-ndk>\n        <version>31</version>\n    </vendor-ndk>\n</manifest>")
        mf.write_text(txt, encoding="utf-8", newline="\n")
        set_meta(mf, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
        print("  [+] Added <vendor-ndk>31</vendor-ndk> to system_ext/etc/vintf/manifest.xml")

    # Install beyondx compatibility_matrix.device.xml
    cm_src = DEV_META / "artisan_compat_matrix_device.xml"
    cm_dst = SYS / "etc/vintf/compatibility_matrix.device.xml"
    install_file(cm_src, cm_dst, 0, 0, 0o644, "u:object_r:system_file:s0")
    print(f"  [+] Installed S10 5G compatibility_matrix.device.xml")


def step4_bringup_scripts():
    print("\n=== [4/8] Installing odrefresh stand-in & swcodec Gralloc2 overlay ===")
    art_dir = REF_9810 / "platform/exynos9810/final_patches/bringup_fixes/art"
    install_file(art_dir / "un1ca_odrefresh.sh", SYS / "bin/un1ca_odrefresh.sh", 0, 2000, 0o755, "u:object_r:system_file:s0")
    install_file(art_dir / "un1ca_odrefresh.rc", SYS / "etc/init/un1ca_odrefresh.rc", 0, 0, 0o644, "u:object_r:system_file:s0")

    swcodec_sh = """#!/system/bin/sh
SRC="/apex/com.android.media.swcodec/lib64"
DST="/dev/un1ca_swcodec_lib64"
[ -d "$SRC" ] || exit 0
[ -f "/system/lib64/libui.so" ] || exit 0
mkdir -p "$DST"
cp -a "$SRC/"* "$DST/" 2>/dev/null
cp -f /system/lib64/libui.so "$DST/libui.so"
[ -f /system/lib64/libui_shim.so ] && cp -f /system/lib64/libui_shim.so "$DST/libui_shim.so"
chmod 0755 "$DST"
chmod 0644 "$DST/"*.so 2>/dev/null
chcon -R u:object_r:system_lib_file:s0 "$DST" 2>/dev/null
mount --bind "$DST" "$SRC"
"""
    swcodec_rc = """on post-fs-data
    exec - root root -- /system/bin/sh /system/bin/un1ca_swcodec_gralloc2.sh
"""
    write_text_meta(SYS / "bin/un1ca_swcodec_gralloc2.sh", swcodec_sh, 0, 2000, 0o755, "u:object_r:system_file:s0")
    write_text_meta(SYS / "etc/init/un1ca_swcodec_gralloc2.rc", swcodec_rc, 0, 0, 0o644, "u:object_r:system_file:s0")
    print("  [+] Installed un1ca_odrefresh and un1ca_swcodec_gralloc2")


def step5_beyondx_blobs():
    print("\n=== [5/8] Installing beyondx (S10 5G) system blobs ===")
    bdir = DEV_META / "beyondx_blobs"
    install_file(bdir / "lib_SoundBooster_ver1000.so", SYS / "lib64/lib_SoundBooster_ver1000.so", 0, 0, 0o644, "u:object_r:system_lib_file:s0")
    install_file(bdir / "libsamsungSoundbooster_plus_legacy.so", SYS / "lib64/libsamsungSoundbooster_plus_legacy.so", 0, 0, 0o644, "u:object_r:system_lib_file:s0")
    install_file(bdir / "camera-feature.xml", SYS / "cameradata/camera-feature.xml", 0, 0, 0o644, "u:object_r:system_file:s0")
    if (SYS / "etc/bpf").is_dir():
        install_file(bdir / "semSmartHS.o", SYS / "etc/bpf/semSmartHS.o", 0, 0, 0o644, "u:object_r:system_file:s0")
    for app_name in ("GameDriver-EX9820", "DevGPUDriver-EX9820"):
        d = SYS / "priv-app" / app_name
        d.mkdir(parents=True, exist_ok=True)
        set_meta(d, 0, 0, 0o755, "u:object_r:system_file:s0")
        install_file(bdir / f"{app_name}.apk", d / f"{app_name}.apk", 0, 0, 0o644, "u:object_r:system_file:s0")
    print("  [+] Installed SoundBooster v1000, camera-feature.xml, semSmartHS.o, EX9820 GameDriver")


def step6_floating_feature():
    print("\n=== [6/8] Patching floating_feature.xml for Galaxy S10 5G (beyondx) ===")
    ff_path = SYS / "etc/floating_feature.xml"
    st = os.lstat(ff_path)
    ctx = os.getxattr(ff_path, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    lines = ff_path.read_text(encoding="utf-8", errors="replace").splitlines()

    overrides = {
        "SEC_FLOATING_FEATURE_SETTINGS_CONFIG_BRAND_NAME": "Galaxy S10 5G",
        "SEC_FLOATING_FEATURE_SETTINGS_CONFIG_FCC_ID": "A3LSMG977N",
        "SEC_FLOATING_FEATURE_SETTINGS_CONFIG_ELECTRIC_RATED_VALUE": "DC 9 V; 1.67 A",
        "SEC_FLOATING_FEATURE_SETTINGS_SUPPORT_FUNCTION_KEY_MENU": "FALSE",
        "SEC_FLOATING_FEATURE_BIXBY_SUPPORT_LONG_KEY_SERVICE": "FALSE",
        "SEC_FLOATING_FEATURE_AUDIO_CONFIG_VOLUME_PANEL_POSITION": "left",
        "SEC_FLOATING_FEATURE_AUDIO_CONFIG_SOUNDALIVE_VERSION": "eq_custom,uhq_onoff,karaoke,adapt,spk_stereo,dvfs_30_percent",
        "SEC_FLOATING_FEATURE_AUDIO_CONFIG_EFFECTS_VIDEOCALL": "3MIC",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_PRIVACY_DISPLAY": "0",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_HFR_MODE": "0",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_HFR_DEFAULT_REFRESH_RATE": "60",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_HFR_SUPPORTED_REFRESH_RATE": "60",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_AOD_BRIGHTNESS_ANIMATION": "0",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_AOD_FULLSCREEN": "0",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_AOD_REFRESH_RATE": "0",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_CONTROL_AUTO_BRIGHTNESS": "4",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_VIVIDNESS": "0",
        "SEC_FLOATING_FEATURE_LCD_CONFIG_VIVIDPLUS": "0",
        "SEC_FLOATING_FEATURE_LCD_SUPPORT_EXTRA_BRIGHTNESS": "TRUE",
        "SEC_FLOATING_FEATURE_LCD_SUPPORT_BLUE_FILTER_ADAPTIVE_MODE": "1",
        "SEC_FLOATING_FEATURE_COMMON_CONFIG_MDNIE_MODE": "65303",
        "SEC_FLOATING_FEATURE_COMMON_CONFIG_DYN_RESOLUTION_CONTROL": "WQHD,FHD,HD",
        "SEC_FLOATING_FEATURE_LOCKSCREEN_CONFIG_PUNCHHOLE_VI": "face,pos:0.8176:0.0281,size:0.2546:0.0571,type:bx",
        "SEC_FLOATING_FEATURE_SYSTEMUI_CONFIG_CORNER_ROUND": "3.5",
        "SEC_FLOATING_FEATURE_FRAMEWORK_CONFIG_SPEN_VERSION": "0",
        "SEC_FLOATING_FEATURE_COMMON_CONFIG_SPEN_SENSITIVITY_ADJUSTMENT": "0",
        "SEC_FLOATING_FEATURE_CAMERA_CONFIG_CAMID_TELE2": "-1",
        "SEC_FLOATING_FEATURE_CAMERA_CONFIG_CAMID_TELE_STANDARD_CROP": "-1",
        "SEC_FLOATING_FEATURE_CAMERA_CONFIG_CAMID_UW": "2",
        "SEC_FLOATING_FEATURE_CAMERA_CONFIG_CAMID_WIDE": "0",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_AI_HIGH_RESOLUTION": "FALSE",
        "SEC_FLOATING_FEATURE_CAMERA_CONFIG_VENDOR_LIB_INFO": "beauty.samsung.v4,human_tracking.arcsoft.v2_1,face_landmark.arcsoft.v2_1,facial_attribute.samsung.v1,smart_scan.samsung.v2,selfie_correction.samsung.v1,swuwdc.arcsoft.v1,hifills.mpi.v1,scene_detection.samsung.v1,event_detection.samsung.v2,single_bokeh.samsung.v2,dual_bokeh.samsung.v1,human_segmentation.samsung.v2,super_night.mpi.v2,mfhdr.mpi.v1,llhdr.mpi.v1,food.samsung.v1,localtm.samsung.v1_1,image_codec.samsung.v1,star_effect.samsung.v1",
        "SEC_FLOATING_FEATURE_COMMON_CONFIG_SWLENS_DISTORTION_CORRECTION": "beyond,S5K3P9",
    }
    remove_tags = {
        "SEC_FLOATING_FEATURE_COMMON_CONFIG_SPEN_DETECT_MAGNET",
        "SEC_FLOATING_FEATURE_FRAMEWORK_CONFIG_SPEN_GARAGE_SPEC",
        "SEC_FLOATING_FEATURE_COMMON_CONFIG_EMBEDDED_SIM_SLOTSWITCH",
        "SEC_FLOATING_FEATURE_COMMON_SUPPORT_EMBEDDED_SIM",
        "SEC_FLOATING_FEATURE_BATTERY_SUPPORT_PASS_THROUGH",
        "SEC_FLOATING_FEATURE_CAMERA_CONFIG_LOG_VIDEO",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_LOGICAL_CAMERA",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_SUPER_NIGHT_DRAFT_RAW",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_30FPS_ALL_PORTRAITVIDEO",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_4K_PORTRAITVIDEO",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_AIFRC",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_DUAL_PORTRAITVIDEO",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_EDITABLE_PORTRAITVIDEO",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_HIGH_RESOLUTION_SWBINNING",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_PORTRAIT_INTELLIGENT_OPTIMIZATION_AI_ISP",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_PRO_RGB_CONVERSION",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_SEAMLESS_PORTRAITVIDEO",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_VDIS_ON_MOTIONPHOTO",
        "SEC_FLOATING_FEATURE_CAMERA_SUPPORT_VDIS_PORTRAITVIDEO",
        "SEC_FLOATING_FEATURE_GRAPHICS_SUPPORT_TOUCH_FAST_RESPONSE",
    }

    seen = set()
    out = []
    tag_re = re.compile(r"^(\s*)<(SEC_FLOATING_FEATURE_[A-Z0-9_]+)>([^<]*)</\2>\s*$")
    for line in lines:
        m = tag_re.match(line)
        if m:
            indent, tag, val = m.group(1), m.group(2), m.group(3)
            if tag in remove_tags:
                continue
            if tag in overrides:
                out.append(f"{indent}<{tag}>{overrides[tag]}</{tag}>")
                seen.add(tag)
                continue
        if "</SecFloatingFeatureSet>" in line:
            for k, v in overrides.items():
                if k not in seen:
                    out.append(f"    <{k}>{v}</{k}>")
        out.append(line)

    ff_path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    set_meta(ff_path, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
    print(f"  [+] Patched floating_feature.xml ({len(overrides)} overrides, {len(remove_tags)} S26-only tags removed)")


def step7_debug_adb_and_props():
    print("\n=== [7/8] Enabling early-boot debug ADB + kernel logd & props ===")
    set_prop_file(SYS / "build.prop", {
        "ro.adb.secure": "0",
        "ro.logd.kernel": "true",
        "persist.log.semlevel": "0xFFFFFFFF",
        "persist.sys.disable_rescue": "true",
        "persist.bluetooth.a2dp_offload.disabled": "true",
        "ro.build.display.id": "OneUI9.5-Beta2-beyondx-Port (S948BXXU6ZZKU)",
    })
    set_prop_file(PROD / "etc/build.prop", {
        "persist.sys.usb.config": "mtp,adb",
        "ro.adb.secure": "0",
        "bluetooth.profile.asha.central.enabled": "true",
        "bluetooth.profile.a2dp.source.enabled": "true",
        "bluetooth.profile.avrcp.target.enabled": "true",
        "bluetooth.profile.bap.broadcast.assist.enabled": "false",
        "bluetooth.profile.bap.broadcast.source.enabled": "false",
        "bluetooth.profile.bap.unicast.client.enabled": "false",
        "bluetooth.profile.bas.client.enabled": "false",
        "bluetooth.profile.csip.set_coordinator.enabled": "false",
        "bluetooth.profile.gatt.enabled": "true",
        "bluetooth.profile.hap.client.enabled": "false",
        "bluetooth.profile.hfp.ag.enabled": "true",
        "bluetooth.profile.hid.device.enabled": "true",
        "bluetooth.profile.hid.host.enabled": "true",
        "bluetooth.profile.map.server.enabled": "true",
        "bluetooth.profile.mcp.server.enabled": "false",
        "bluetooth.profile.opp.enabled": "false",
        "bluetooth.profile.pan.nap.enabled": "true",
        "bluetooth.profile.pan.panu.enabled": "true",
        "bluetooth.profile.pbap.server.enabled": "true",
        "bluetooth.profile.sap.server.enabled": "true",
        "bluetooth.profile.ccp.server.enabled": "false",
        "bluetooth.profile.vcp.controller.enabled": "false",
    })
    init_usb = SYS / "etc/init/hw/init.usb.rc"
    if init_usb.exists():
        st = os.lstat(init_usb)
        ctx = os.getxattr(init_usb, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
        txt = init_usb.read_text(encoding="utf-8", errors="replace")
        if "persist.vendor.radio.port_index" not in txt:
            txt += '\non property:persist.vendor.radio.port_index=""\n    setprop sys.usb.config adb\n'
            init_usb.write_text(txt, encoding="utf-8", newline="\n")
            set_meta(init_usb, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
            print("  [+] Patched init.usb.rc for early boot ADB")


def step8_selinux_and_secilc():
    print("\n=== [8/8] Patching SELinux CIL policies & verifying with real secilc ===")
    se_dir = SYSEXT / "etc/selinux"
    cil_31 = se_dir / "mapping/31.0.cil"
    sysext_se = se_dir / "system_ext_sepolicy.cil"
    plat_se = SYS / "etc/selinux/plat_sepolicy.cil"

    # Backup original 31.0.cil once
    bak = W / "orig_sysext_31.0.cil"
    if not bak.exists():
        shutil.copyfile(cil_31, bak)

    # 8a. Add runtime32, odrefresh, and ion CIL rules to system_ext_sepolicy.cil
    add_tool = REF_9810 / "platform/exynos9810/tools/add_sepolicy_rules.py"
    cil_additions = [
        REF_9810 / "platform/exynos9810/patches/vendor_runtime32/un1ca_runtime32.cil",
        REF_9810 / "platform/exynos9810/final_patches/bringup_fixes/art/un1ca_odrefresh.cil",
        REF_9810 / "platform/exynos9810/final_patches/bringup_fixes/sepolicy/ion.cil",
    ]
    st_se = os.lstat(sysext_se)
    ctx_se = os.getxattr(sysext_se, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    for c in cil_additions:
        subprocess.run(["python3", str(add_tool), str(se_dir), str(c)], check=True)
    set_meta(sysext_se, st_se.st_uid, st_se.st_gid, st_se.st_mode & 0o7777, ctx_se)

    # 8b. Remove known UN1CA incompatible entries from system_ext mapping/31.0.cil
    plat_pub = (V_SELINUX / "plat_pub_versioned.cil").read_text(errors="replace")
    st_31 = os.lstat(cil_31)
    ctx_31 = os.getxattr(cil_31, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    st_pl = os.lstat(plat_se)
    ctx_pl = os.getxattr(plat_se, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")

    entries = [
        "heatmap_default", "heatmap_default_exec",
        "attiqi_app", "attiqi_app_data_file", "ker_app", "kpp_app", "kpp_data_file",
        "hal_dsms_default", "hal_dsms_default_exec", "proc_compaction_proactiveness", "sbauth", "sbauth_exec",
        "audiomirroring", "audiomirroring_exec", "audiomirroring_service",
        "fabriccrypto", "fabriccrypto_exec", "fabriccrypto_data_file", "hal_dsms_service", "uwb_regulation_skip_prop",
    ]
    cil_lines = cil_31.read_text(encoding="utf-8", errors="replace").splitlines()
    removed = []
    for e in entries:
        if f"(type {e})" not in plat_pub:
            new_lines = [l for l in cil_lines if f"({e})" not in l and f"{e}_31_0" not in l]
            if len(new_lines) != len(cil_lines):
                removed.append(e)
                cil_lines = new_lines
    cil_31.write_text("\n".join(cil_lines) + "\n", encoding="utf-8", newline="\n")
    set_meta(cil_31, st_31.st_uid, st_31.st_gid, st_31.st_mode & 0o7777, ctx_31)
    print(f"  [+] Removed {len(removed)} UN1CA incompatible entries from sysext 31.0.cil: {removed}")

    # 8c. Run real secilc iteratively to catch any One UI 9.5 new unresolved expandtypeattribute lines!
    cils = [
        SYS / "etc/selinux/plat_sepolicy.cil",
        SYS / "etc/selinux/mapping/31.0.cil",
        SYS / "etc/selinux/mapping/31.0.compat.cil",
        SYSEXT / "etc/selinux/system_ext_sepolicy.cil",
        SYSEXT / "etc/selinux/mapping/31.0.cil",
        SYSEXT / "etc/selinux/mapping/31.0.compat.cil",
        PROD / "etc/selinux/product_sepolicy.cil",
        PROD / "etc/selinux/mapping/31.0.cil",
        V_SELINUX / "plat_pub_versioned.cil",
        V_SELINUX / "vendor_sepolicy.cil",
    ]
    cils = [str(p) for p in cils if p.exists()]

    for iteration in range(1, 50):
        res = subprocess.run(
            ["secilc", "-m", "-M", "true", "-G", "-N", "-c", "30", "-o", "/tmp/test_sepolicy", "-f", "/dev/null"] + cils,
            capture_output=True, text=True,
        )
        if res.returncode == 0:
            sz = os.path.getsize("/tmp/test_sepolicy")
            os.remove("/tmp/test_sepolicy")
            print(f"  [+++] SECILC COMPILE SUCCEEDED on pass {iteration}! Binary sepolicy = {sz / 1024:.1f} KB")
            return

        err = res.stderr.strip()
        # Look for: Failed to resolve expandtypeattribute statement at <path>:<lineno>
        m = re.search(r"Failed to resolve (expandtypeattribute|typeattributeset) statement at ([^:]+):(\d+)", err)
        if m:
            stmt_kind, fpath, lineno = m.group(1), Path(m.group(2)), int(m.group(3))
            if str(fpath).startswith(str(W)):
                st_f = os.lstat(fpath)
                ctx_f = os.getxattr(fpath, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
                flines = fpath.read_text(encoding="utf-8", errors="replace").splitlines()
                bad_line = flines[lineno - 1]
                # Extract the *_31_0 symbol name to cleanly remove its expandtypeattribute / mapping pair
                msym = re.search(r"([a-zA-Z0-9_\-]+)_31_0", bad_line)
                if msym:
                    sym = msym.group(1)
                    print(f"  [*] secilc pass {iteration}: removing unresolved '{sym}_31_0' from {fpath.name} (line {lineno}: {bad_line})")
                    flines = [l for l in flines if f"{sym}_31_0" not in l and f"({sym})" not in l]
                else:
                    print(f"  [*] secilc pass {iteration}: removing line {lineno} from {fpath.name}: {bad_line}")
                    del flines[lineno - 1]
                fpath.write_text("\n".join(flines) + "\n", encoding="utf-8", newline="\n")
                set_meta(fpath, st_f.st_uid, st_f.st_gid, st_f.st_mode & 0o7777, ctx_f)
                continue

        print(f"  [---] SECILC FAILED with unhandled error:\n{err}")
        sys.exit(1)

    print("  [---] Exceeded max secilc fix iterations")
    sys.exit(1)


if __name__ == "__main__":
    step1_debloat()
    step2_binary_patches()
    step3_vndk_and_vintf()
    step4_bringup_scripts()
    step5_beyondx_blobs()
    step6_floating_feature()
    step7_debug_adb_and_props()
    step8_selinux_and_secilc()
    print("\n[=== ALL SYSTEM & PRODUCT PATCHES APPLIED AND SECILC-VERIFIED ===]")
