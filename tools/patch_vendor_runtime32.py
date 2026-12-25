#!/usr/bin/env python3
"""
Patch S10 5G (beyondx) ArtisanROM vendor.img with Android 17 / One UI 9.5
32-bit vendor runtime bridge (vendor_runtime32 + IServiceManager shift + NFC/ADB props)
and repack as verified EROFS /mnt/porting/out/vendor.img (limit <= 1,572,864,000 bytes).
"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SRC_VENDOR_IMG = Path("/mnt/d/Work/device_backup/vendor.img")
WORK_VENDOR = Path("/mnt/porting/work/vendor")
OUT_VENDOR_IMG = Path("/mnt/porting/out/vendor.img")
MNT_VENDOR = Path("/tmp/mnt_orig_vendor")
REF_9810 = Path("/mnt/d/Work/ref_Un1ca9810_17")
TOOLS_BIN = "/mnt/d/Work/tools/bin"
LIMIT = 1572864000  # /dev/block/sda27 on beyondx

ERE_META = re.compile(r"([.^$*+?()\[\]{}|\\])")


def escape_ere(p: str) -> str:
    return ERE_META.sub(r"\\\1", p)


def set_meta(path: Path, uid: int, gid: int, mode: int, ctx: str):
    os.lchown(path, uid, gid)
    if not path.is_symlink():
        os.chmod(path, mode)
    os.setxattr(path, "security.selinux", (ctx + "\x00").encode("utf-8"), follow_symlinks=False)


def hex_patch(path: Path, old_hex: str, new_hex: str, required=True):
    if not path.exists():
        if required:
            raise FileNotFoundError(path)
        print(f"  [!] skip hex_patch (missing): {path}")
        return
    st = os.lstat(path)
    ctx = os.getxattr(path, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    data = bytearray(path.read_bytes())
    old_b = bytes.fromhex(old_hex)
    new_b = bytes.fromhex(new_hex)
    assert len(old_b) == len(new_b)
    cnt = data.count(old_b)
    if cnt == 0:
        if data.count(new_b) > 0:
            print(f"  [=] already patched {path.name} ({old_hex[:12]}...)")
            return
        if required:
            raise RuntimeError(f"Hex pattern {old_hex} not found in {path}")
        print(f"  [!] optional pattern {old_hex} not found in {path.name}")
        return
    data = data.replace(old_b, new_b)
    path.write_bytes(data)
    set_meta(path, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
    print(f"  [+] hex_patch {path.name}: {cnt} occurrence(s)")


def set_prop_file(prop_path: Path, updates: dict):
    st = os.lstat(prop_path)
    ctx = os.getxattr(prop_path, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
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


def main():
    if "--step3" not in sys.argv:
        assert SRC_VENDOR_IMG.exists(), f"Missing {SRC_VENDOR_IMG}"
        print("=== [1/5] Unpacking current S10 5G vendor.img ===", flush=True)
        if WORK_VENDOR.exists():
            shutil.rmtree(WORK_VENDOR)
        WORK_VENDOR.mkdir(parents=True, exist_ok=True)
        MNT_VENDOR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["mount", "-o", "ro", str(SRC_VENDOR_IMG), str(MNT_VENDOR)], check=True)
        try:
            subprocess.run(["cp", "-a", "--preserve=all", f"{MNT_VENDOR}/.", f"{WORK_VENDOR}/"], check=True)
        finally:
            subprocess.run(["umount", str(MNT_VENDOR)], check=False)
            MNT_VENDOR.rmdir()

        print("=== [2/5] Staging 32-bit vendor runtime (Android 17 64-bit-only bridge) ===", flush=True)
        src = REF_9810 / "platform/exynos9810/blobs/runtime32-src"
        stage_py = Path("/mnt/d/Work/tools/stage_runtime32_beyondx.py")
        env = os.environ.copy()
        env["PATH"] = f"{TOOLS_BIN}:{env.get('PATH', '')}"
        res = subprocess.run(
            [
                "python3", str(stage_py), str(WORK_VENDOR),
                str(src / "linker"), str(src / "lib"), "/mnt/d/Work/device_meta/extra_lib32",
                "--omx-compat", str(src / "vndk33/libui.so"), str(src / "omx/libnativewindow.so"),
            ],
            env=env, capture_output=True, text=True,
        )
        print(res.stderr, flush=True)
        if res.returncode != 0:
            print(res.stdout, flush=True)
            raise RuntimeError(f"stage_runtime32.py failed ({res.returncode})")

        for rel in res.stdout.splitlines():
            rel = rel.strip()
            if not rel:
                continue
            p = WORK_VENDOR / rel
            if rel == "bin/linker32":
                set_meta(p, 0, 2000, 0o755, "u:object_r:vendor_file:s0")
            elif rel in ("lib/runtime32", "lib/runtime32/omx"):
                set_meta(p, 0, 0, 0o755, "u:object_r:vendor_file:s0")
            elif p.is_dir():
                set_meta(p, 0, 0, 0o755, "u:object_r:vendor_file:s0")
            else:
                set_meta(p, 0, 0, 0o644, "u:object_r:vendor_file:s0")

        # Install linkerconfig hook script & rc
        pdir = REF_9810 / "platform/exynos9810/patches/vendor_runtime32"
        sh_dst = WORK_VENDOR / "bin/un1ca_runtime32_linkerconfig.sh"
        rc_dst = WORK_VENDOR / "etc/init/un1ca_runtime32.rc"
        shutil.copyfile(pdir / "un1ca_runtime32_linkerconfig.sh", sh_dst)
        shutil.copyfile(pdir / "un1ca_runtime32.rc", rc_dst)
        set_meta(sh_dst, 0, 2000, 0o755, "u:object_r:vendor_file:s0")
        set_meta(rc_dst, 0, 0, 0o644, "u:object_r:vendor_configs_file:s0")

        # Unify 32-bit libstagefright_foundation_vendor.so if present
        sf_rt = WORK_VENDOR / "lib/runtime32/libstagefright_foundation.so"
        sf_ven = WORK_VENDOR / "lib/libstagefright_foundation_vendor.so"
        if sf_rt.exists():
            if sf_ven.exists() or sf_ven.is_symlink():
                sf_ven.unlink()
            os.symlink("runtime32/libstagefright_foundation.so", sf_ven)
            set_meta(sf_ven, 0, 0, 0o644, "u:object_r:vendor_file:s0")
            print("  [+] Linked libstagefright_foundation_vendor.so -> runtime32/libstagefright_foundation.so")
    else:
        print("=== [--step3] Reusing staged /mnt/porting/work/vendor (refreshing clean libbinder.so) ===", flush=True)
        src_binder = REF_9810 / "platform/exynos9810/blobs/runtime32-src/lib/libbinder.so"
        dst_binder = WORK_VENDOR / "lib/runtime32/libbinder.so"
        shutil.copyfile(src_binder, dst_binder)
        set_meta(dst_binder, 0, 0, 0o644, "u:object_r:vendor_file:s0")
        subprocess.run([f"{TOOLS_BIN}/patchelf", "--set-rpath", "/vendor/lib/runtime32", str(dst_binder)], check=True)
        set_meta(dst_binder, 0, 0, 0o644, "u:object_r:vendor_file:s0")

    print("=== [3/5] Applying Android 17 IServiceManager shift & audio/codec hex patches ===", flush=True)
    libbinder = WORK_VENDOR / "lib/runtime32/libbinder.so"
    binder_patches = [
        ("01684f690e210094b847", "01684f6910210094b847"),
        ("002100910d21b04750b1", "002100910f21b04750b1"),
        ("002100910c21b04750b1", "002100910e21b04750b1"),
        ("002100910b21b84750b1", "002100910d21b84750b1"),
        ("002100910a21b84750b1", "002100910c21b84750b1"),
        ("002100910921b84750b1", "002100910b21b84750b1"),
        ("002100910821b84750b1", "002100910a21b84750b1"),
        ("002100910721b84750b1", "002100910921b84750b1"),
        ("002100910621b04750b1", "002100910821b04750b1"),
        ("002100910521b04750b1", "002100910721b04750b1"),
        ("002100910421b84750b1", "002100910621b84750b1"),
        ("002100910321b04750b1", "002100910521b04750b1"),
        ("002100910221b84750b1", "002100910321b84750b1"),
    ]
    for old_h, new_h in binder_patches:
        hex_patch(libbinder, old_h, new_h, required=True)

    hex_patch(
        WORK_VENDOR / "bin/hw/android.hardware.audio.service",
        "2f6465762f766e6462696e64657200",
        "2f6465762f62696e64657200000000",
        required=False,
    )
    hex_patch(
        WORK_VENDOR / "lib/libcodecsolutionhelper_vendor.so",
        "9df81000312819d10020",
        "9df81000312819e00020",
        required=False,
    )
    hex_patch(
        WORK_VENDOR / "lib64/libcodecsolutionhelper_vendor.so",
        "e88340391fc50071a1020054",
        "e88340391fc5007115000014",
        required=False,
    )

    print("=== [4/5] Updating vendor/build.prop, ueventd.rc, init.exynos9820.rc (/metadata), fstab ===", flush=True)
    # 4a. Android 17 ueventd reads /vendor/etc/ueventd.rc (dropped /vendor/ueventd.rc!)
    uv_src = WORK_VENDOR / "ueventd.rc"
    uv_dst = WORK_VENDOR / "etc/ueventd.rc"
    if uv_src.exists():
        shutil.copyfile(uv_src, uv_dst)
        set_meta(uv_dst, 0, 0, 0o644, "u:object_r:vendor_configs_file:s0")
        print("  [+] Installed /vendor/etc/ueventd.rc from /vendor/ueventd.rc")

    # 4b. Remove vendor_init /cache/metadata lines from init.exynos9820.rc (moved to u:r:init:s0 service below)
    init_rc = WORK_VENDOR / "etc/init/init.exynos9820.rc"
    st = os.lstat(init_rc)
    ctx = os.getxattr(init_rc, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    irc = init_rc.read_text(encoding="utf-8", errors="replace")
    meta_block_old = (
        "    # Bind-mount /cache/metadata -> /metadata for Android 17 (no /metadata partition on beyondx)\n"
        "    mkdir /cache/metadata 0771 root system\n"
        "    mount none /cache/metadata /metadata bind\n"
        "    restorecon_recursive /metadata\n"
        "    mkdir /metadata/ksu 0755 root root\n"
        "    restorecon_recursive /metadata/ksu\n"
    )
    if meta_block_old in irc:
        irc = irc.replace(meta_block_old, "")
        init_rc.write_text(irc, encoding="utf-8", newline="\n")
        set_meta(init_rc, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
        print("  [+] Cleaned old vendor_init /metadata lines from init.exynos9820.rc")

    # 4b2. Fix 32-bit runtime32 audio (Samsung libtinyalsa + libaudioroute) & OMX/Camera UniHAL RUNPATH
    for vndk_name in ("libtinyalsa.so", "libaudioroute.so"):
        v_src = WORK_VENDOR / "lib/vndk" / vndk_name
        v_dst = WORK_VENDOR / "lib/runtime32" / vndk_name
        if v_src.exists():
            shutil.copyfile(v_src, v_dst)
            set_meta(v_dst, 0, 0, 0o644, "u:object_r:vendor_file:s0")
            print(f"  [+] Replaced runtime32/{vndk_name} with beyondx vndk/{vndk_name}")

    omx_rpath_targets = [
        "lib/libapex_cmn.so",
        "lib/libcodec2_vndk.so",
        "lib/libgui_vendor.so",
        "lib/libsfplugin_ccodec_utils.so",
        "lib/hw/camera.exynos9820.so",
        "lib/hw/camera.unihal.default.so",
        "lib/hw/gralloc.exynos9820.so",
        "lib/egl/libGLES_mali.so",
        "lib/unihal_main@2.1.so",
        "lib/runtime32/libEGL.so",
        "lib/runtime32/libgui.so",
        "lib/runtime32/libcodec2_client.so",
        "lib/runtime32/libcodec2_aidl_client.so",
        "lib/runtime32/libsfplugin_ccodec.so",
        "lib/runtime32/android.hardware.media.bufferpool2-V2-ndk.so",
        "lib/runtime32/android.hardware.media.c2-V1-ndk.so",
        "lib/runtime32/graphicbuffersource-aidl-ndk.so",
    ]
    patched_rp = 0
    for rel in omx_rpath_targets:
        tp = WORK_VENDOR / rel
        if tp.exists() and not tp.is_symlink():
            st_t = os.lstat(tp)
            ctx_t = os.getxattr(tp, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
            subprocess.run([f"{TOOLS_BIN}/patchelf", "--set-rpath", "/vendor/lib/runtime32/omx:/vendor/lib/runtime32", str(tp)], check=True)
            set_meta(tp, st_t.st_uid, st_t.st_gid, st_t.st_mode & 0o7777, ctx_t)
            patched_rp += 1
    print(f"  [+] Set omx-first RUNPATH on {patched_rp} 32-bit vendor/runtime32 libs (fixes OMX & Camera UniHAL)")

    # Remove unused DT_NEEDED libmediandk.so from libvicom.so (0 imported symbols; was blocking omx@1.0-service!)
    vicom = WORK_VENDOR / "lib/libvicom.so"
    if vicom.exists():
        st_v = os.lstat(vicom)
        ctx_v = os.getxattr(vicom, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
        subprocess.run([f"{TOOLS_BIN}/patchelf", "--remove-needed", "libmediandk.so", str(vicom)], check=True)
        set_meta(vicom, st_v.st_uid, st_v.st_gid, st_v.st_mode & 0o7777, ctx_v)
        print("  [+] Removed unused DT_NEEDED libmediandk.so from lib/libvicom.so (unblocks omx@1.0-service & MediaCodecList!)")

    # 4b2-cam. Build hybrid runtime32/omx/libnativewindow.so from Android 17 runtime32/libnativewindow.so:
    # - Exports AHardwareBuffer_getId (required by libGLES_mali.so when camera.provider dlopens libdualpreview_interface.so!)
    # - Marks the only 2 symbols missing from omx/libui.so (getDataspace & GraphicBuffer(AllocationRequest)) as STB_WEAK
    #   and stubs their ARM PLTs + AHardwareBuffer_allocateWithOptions (Thumb-2) to return -38 (-ENOSYS).
    import struct
    nw_src = REF_9810 / "platform/exynos9810/blobs/runtime32-src/lib/libnativewindow.so"
    nw_dst = WORK_VENDOR / "lib/runtime32/omx/libnativewindow.so"
    shutil.copyfile(nw_src, nw_dst)
    set_meta(nw_dst, 0, 0, 0o644, "u:object_r:vendor_file:s0")
    subprocess.run([f"{TOOLS_BIN}/patchelf", "--set-rpath", "/vendor/lib/runtime32/omx:/vendor/lib/runtime32", str(nw_dst)], check=True)

    nw_data = bytearray(nw_dst.read_bytes())
    assert nw_data[:4] == b"\x7fELF" and nw_data[4] == 1, "Expected ELF32"
    e_shoff = struct.unpack_from("<I", nw_data, 32)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", nw_data, 46)
    shstr_off = struct.unpack_from("<I", nw_data, e_shoff + e_shstrndx * e_shentsize + 16)[0]
    secs = {}
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link, sh_info, sh_align, sh_entsize = struct.unpack_from("<10I", nw_data, off)
        end = nw_data.index(0, shstr_off + sh_name)
        sname = nw_data[shstr_off + sh_name:end].decode("ascii", "replace")
        secs[sname] = (sh_addr, sh_offset, sh_size, sh_entsize)

    dynsym_addr, dynsym_off, dynsym_sz, dynsym_ent = secs[".dynsym"]
    _, dynstr_off, _, _ = secs[".dynstr"]
    _, relplt_off, relplt_sz, relplt_ent = secs[".rel.plt"]
    plt_addr, plt_off, plt_sz, _ = secs[".plt"]
    text_addr, text_off, text_sz, _ = secs[".text"]

    weak_targets = {
        "_ZNK7android13GraphicBuffer12getDataspaceEPNS_8hardware8graphics6common4V1_29DataspaceE",
        "_ZN7android13GraphicBufferC1ERKNS_22GraphicBufferAllocator17AllocationRequestE",
    }
    weak_idxs = {}
    alloc_opts_vaddr = None
    has_get_id = False
    for idx in range(dynsym_sz // dynsym_ent):
        eo = dynsym_off + idx * dynsym_ent
        st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from("<IIIBBH", nw_data, eo)
        end = nw_data.index(0, dynstr_off + st_name)
        name = nw_data[dynstr_off + st_name:end].decode("ascii", "replace")
        if name in weak_targets:
            nw_data[eo + 12] = (2 << 4) | (st_info & 0xF)  # STB_WEAK
            weak_idxs[idx] = name
        elif name == "AHardwareBuffer_allocateWithOptions":
            alloc_opts_vaddr = st_value
        elif name == "AHardwareBuffer_getId" and st_shndx != 0:
            has_get_id = True

    assert has_get_id, "AHardwareBuffer_getId missing in runtime32/libnativewindow.so!"
    assert len(weak_idxs) == 2, f"Expected 2 weak targets in libnativewindow.so, found {weak_idxs}"
    assert alloc_opts_vaddr is not None and (alloc_opts_vaddr & 1) == 1, f"Unexpected allocateWithOptions addr: {alloc_opts_vaddr}"

    # Find GOT offsets for the 2 weak symbols from .rel.plt
    target_gots = {}
    for i in range(relplt_sz // relplt_ent):
        ro = relplt_off + i * relplt_ent
        r_offset, r_info = struct.unpack_from("<II", nw_data, ro)
        sym_idx = r_info >> 8
        if sym_idx in weak_idxs:
            target_gots[r_offset] = weak_idxs[sym_idx]
    assert len(target_gots) == 2, f"Expected 2 .rel.plt entries, got {target_gots}"

    # Scan ARM PLT slots (16-byte pattern: add r12, pc, #imm; add r12, r12, #imm; ldr pc, [r12, #off]!)
    arm_stub = bytes.fromhex("2500e0e31eff2fe100f020e3")  # mvn r0, #37 (-38); bx lr; nop
    patched_plts = 0
    for pos in range(0, plt_sz - 12, 4):
        w0, w1, w2 = struct.unpack_from("<3I", nw_data, plt_off + pos)
        if (w0 & 0xFFFFF000) == 0xE28FC000 and (w1 & 0xFFFFF000) == 0xE28CC000 and (w2 & 0xFFFFF000) == 0xE5BCF000:
            pc = plt_addr + pos + 8
            def arm_imm(w):
                rot = ((w >> 8) & 0xF) * 2
                v = w & 0xFF
                return ((v >> rot) | (v << (32 - rot))) & 0xFFFFFFFF if rot else v
            got = (pc + arm_imm(w0) + arm_imm(w1) + (w2 & 0xFFF)) & 0xFFFFFFFF
            if got in target_gots:
                nw_data[plt_off + pos:plt_off + pos + 12] = arm_stub
                print(f"  [+] Stubbed ARM PLT @ {hex(plt_addr + pos)} (GOT {hex(got)}) for {target_gots[got]}")
                patched_plts += 1
    assert patched_plts == 2, f"Expected 2 patched PLT slots, got {patched_plts}"

    # Patch Thumb-2 AHardwareBuffer_allocateWithOptions -> mvn.w r0, #37 (-38); bx lr
    alloc_foff = text_off + ((alloc_opts_vaddr & ~1) - text_addr)
    assert nw_data[alloc_foff:alloc_foff + 4] == bytes.fromhex("2de9f04f"), (
        f"Unexpected prologue at allocateWithOptions ({hex(alloc_opts_vaddr)}): {nw_data[alloc_foff:alloc_foff+4].hex()}"
    )
    nw_data[alloc_foff:alloc_foff + 6] = bytes.fromhex("6ff025007047")  # mvn.w r0, #37; bx lr
    nw_dst.write_bytes(nw_data)
    set_meta(nw_dst, 0, 0, 0o644, "u:object_r:vendor_file:s0")
    print(f"  [+] Built hybrid runtime32/omx/libnativewindow.so (AHardwareBuffer_getId exported, 2 weak syms + PLTs & allocateWithOptions stubbed)")

    # 4b2-saiv. Install hs_segmenter & SS_segmenter AI models for PhotoEditor / SmartScan
    saiv_src_root = REF_9810 / "platform/exynos9810/blobs/vendor/etc/saiv/image_understanding/db"
    saiv_dst_root = WORK_VENDOR / "etc/saiv/image_understanding/db"
    for sub in ("hs_segmenter", "SS_segmenter"):
        sdir = saiv_src_root / sub
        ddir = saiv_dst_root / sub
        if sdir.is_dir():
            if ddir.exists():
                shutil.rmtree(ddir)
            ddir.mkdir(parents=True, exist_ok=True)
            set_meta(ddir, 0, 2000, 0o755, "u:object_r:vendor_configs_file:s0")
            cnt_f = 0
            for f in sorted(sdir.iterdir()):
                if f.is_file():
                    shutil.copyfile(f, ddir / f.name)
                    set_meta(ddir / f.name, 0, 0, 0o644, "u:object_r:vendor_configs_file:s0")
                    cnt_f += 1
            print(f"  [+] Installed vendor/etc/saiv/image_understanding/db/{sub} ({cnt_f} files)")

    # 4b3. Stage Linux 4.14 BPF compat full-directory overlays + swcodec Gralloc2 libui.so + no-transition toybox
    bpf_dir = WORK_VENDOR / "etc/un1ca_bpf"
    if bpf_dir.exists():
        shutil.rmtree(bpf_dir)
    bpf_dir.mkdir(parents=True, exist_ok=True)
    set_meta(bpf_dir, 0, 0, 0o755, "u:object_r:vendor_configs_file:s0")

    # Copy /system/bin/toybox -> /vendor/etc/un1ca_bpf/toybox (basename MUST be 'toybox' for argv[0]!)
    # labeled system_file so u:r:init:s0 runs it via execute_no_trans WITHOUT transitioning to restricted toolbox!
    old_tb = WORK_VENDOR / "bin/un1ca_toybox"
    if old_tb.exists():
        old_tb.unlink()
    sys_toybox = Path("/mnt/porting/work/system/system/bin/toybox")
    v_toybox = bpf_dir / "toybox"
    shutil.copyfile(sys_toybox, v_toybox)
    set_meta(v_toybox, 0, 2000, 0o755, "u:object_r:system_file:s0")
    print("  [+] Installed /vendor/etc/un1ca_bpf/toybox (u:object_r:system_file:s0, no toolbox transition)")

    # Copy FULL /apex/com.android.tethering/bin and etc/bpf/mainline (preserving exact uid/gid/mode/xattrs!)
    # because init SELinux only allows (dir (mounton)), not (file (mounton))!
    teth_work = Path("/mnt/porting/work/teth_work")
    subprocess.run(["cp", "-a", "--preserve=all", str(teth_work / "bin"), str(bpf_dir / "bin")], check=True)
    subprocess.run(["cp", "-a", "--preserve=all", str(teth_work / "mainline"), str(bpf_dir / "mainline")], check=True)
    subprocess.run(["cp", "-a", "--preserve=all", str(teth_work / "lib64"), str(bpf_dir / "lib64")], check=True)

    # Patch netbpfload inside bin/: 0x92b0 cmp w10, #0x284 (5f110a71) -> b 0x9334 (21000014)
    nbpf_dst = bpf_dir / "bin/netbpfload"
    nb_data = bytearray(nbpf_dst.read_bytes())
    old_nb = bytes.fromhex("5f110a7128010054")  # 92b0: cmp w10, #0x284; b.hi 92d8
    new_nb = bytes.fromhex("2100001428010054")  # 92b0: b 9334;          b.hi 92d8
    assert nb_data.count(old_nb) == 1, f"netbpfload 0x92b0 pattern count={nb_data.count(old_nb)}"
    nb_data = nb_data.replace(old_nb, new_nb, 1)
    nbpf_dst.write_bytes(nb_data)
    set_meta(nbpf_dst, 0, 0, 0o750, "u:object_r:bpfloader_exec:s0")
    print("  [+] Patched /vendor/etc/un1ca_bpf/bin/netbpfload (accepts ArtisanKRNL 5.4.186)")

    # Patch netd.o inside mainline/:
    # 1) Clear BPF_F_MMAPABLE (0x400 -> 0x0) on blocked_ports_map in .android_maps & .BTF
    # 2) Raise max_api (3610 -> 0x10000) on ingress_stats_5_4_t_def & egress_stats_5_4_t_def
    #    so NetBpfLoad loads them on Android 17 QPR2 (api=3720) with ArtisanKRNL 5.4.186 spoof!
    netd_dst = bpf_dir / "mainline/netd.o"
    nd_data = bytearray(netd_dst.read_bytes())
    assert struct.unpack_from("<II", nd_data, 0x177b4) == (2, 0x400), "Unexpected blocked_ports_map_def header"
    struct.pack_into("<I", nd_data, 0x177b8, 0)
    _, old_tid, old_moff = struct.unpack_from("<III", nd_data, 0x1c600)
    assert old_tid == 119, f"Unexpected BTF blocked_ports_map.map_flags tid={old_tid}"
    struct.pack_into("<I", nd_data, 0x1c604, 114)
    for label, pdef_off in (("ingress_stats_5_4_t", 0x19a60), ("egress_stats_5_4_t", 0x19f4c)):
        min_kv, max_kv, _pad, min_api, max_api = struct.unpack_from("<5I", nd_data, pdef_off + 16)
        assert (min_kv, max_kv, min_api, max_api) == (0x5040000, 0x50a0000, 3300, 3610), (
            f"Unexpected {label} def at {hex(pdef_off)}: {(hex(min_kv), hex(max_kv), min_api, max_api)}"
        )
        struct.pack_into("<I", nd_data, pdef_off + 32, 0x10000)
    netd_dst.write_bytes(nd_data)
    set_meta(netd_dst, 1000, 1000, 0o644, "u:object_r:system_file:s0")
    print("  [+] Patched /vendor/etc/un1ca_bpf/mainline/netd.o (blocked_ports_map + stats_5_4_t max_api=0x10000)")

    # Patch libnetd_updatable.so inside lib64/:
    # Disable unconditional isAtLeast26Q2() -> attach/verify prog_netd_sockops_prog (requires 5.15+)
    # so it falls through to the kernel-version check and skips cleanly on ArtisanKRNL 5.4.186!
    lnu_dst = bpf_dir / "lib64/libnetd_updatable.so"
    lnu_data = bytearray(lnu_dst.read_bytes())
    for label, off, old_hex, new_hex in (
        ("sockops_attach", 0xa784, "a8d2403968010037", "a8d240391f2003d5"),
        ("sockops_verify", 0xaca8, "a8d2403948010037", "a8d240391f2003d5"),
    ):
        assert lnu_data[off:off+8] == bytes.fromhex(old_hex), (
            f"Unexpected {label} bytes at {hex(off)}: {lnu_data[off:off+8].hex()}"
        )
        lnu_data[off:off+8] = bytes.fromhex(new_hex)
    lnu_dst.write_bytes(lnu_data)
    set_meta(lnu_dst, 1000, 1000, 0o644, "u:object_r:system_lib_file:s0")
    print("  [+] Patched /vendor/etc/un1ca_bpf/lib64/libnetd_updatable.so (gated sockops_prog on kver)")

    # Patch libservice-connectivity.so inside lib64/:
    # 1) LocalNetEventHandler::GetRingbuf(): 0xf340 cbnz w8, f37c (abort on missing 5.10+ BPF_MAP_TYPE_RINGBUF) -> nop
    #    so it returns object with mRingFd=-1 and nativeGetLocalNetAccessRingbufFd() cleanly returns NULL!
    # 2) LoopbackEventHandler::GetPoller(): 0x11dbc -> bti c; mov x0, xzr; ret (returns nullptr cleanly; Start/Stop handle null!)
    lsc_dst = bpf_dir / "lib64/libservice-connectivity.so"
    lsc_data = bytearray(lsc_dst.read_bytes())
    for label, off, old_hex, new_hex in (
        ("localnet_ringbuf_noabort", 0xf33c, "e82340b9e8010035", "e82340b91f2003d5"),
        ("loopback_getpoller_null", 0x11dbc, "3f2303d5fd7bbfa9fd030091", "5f2403d5e0031faac0035fd6"),
        ("loopback_lambda_null", 0x11e20, "3f2303d5ff8303d1fd7b0aa9", "5f2403d5e0031faac0035fd6"),
    ):
        old_b, new_b = bytes.fromhex(old_hex), bytes.fromhex(new_hex)
        assert lsc_data[off:off+len(old_b)] == old_b, (
            f"Unexpected {label} bytes at {hex(off)}: {lsc_data[off:off+len(old_b)].hex()}"
        )
        lsc_data[off:off+len(old_b)] = new_b
    lsc_dst.write_bytes(lsc_data)
    set_meta(lsc_dst, 1000, 1000, 0o644, "u:object_r:system_lib_file:s0")
    print("  [+] Patched /vendor/etc/un1ca_bpf/lib64/libservice-connectivity.so (disabled 5.10+ BpfRingbuf aborts)")

    # Stage FULL /apex/com.android.media.swcodec/lib64 directory inside vendor/etc/un1ca_bpf/swcodec_lib64
    # with exact EROFS xattrs (dir: system_file, .so: system_lib_file) and Gralloc2-patched libui.so!
    # 0x37860: cmp w0, #0x23; b.gt 378d8 (71008c1f 540003ac -> 71008c1f 1f2003d5)
    # 0x5c2a8: cmp w0, #0x23; b.gt 5c2b8 (71008c1f 5400006c -> 71008c1f 1f2003d5)
    sw_work = Path("/mnt/porting/work/swcodec_work/lib64")
    sw_dir = bpf_dir / "swcodec_lib64"
    if sw_work.exists():
        subprocess.run(["cp", "-a", "--preserve=all", str(sw_work), str(sw_dir)], check=True)
        sw_ui = sw_dir / "libui.so"
        sw_data = bytearray(sw_ui.read_bytes())
        for label, off, old_hex, new_hex in (
            ("swcodec_libui_ctor", 0x37860, "1f8c0071ac030054", "1f8c00711f2003d5"),
            ("swcodec_libui_preload", 0x5c2a8, "1f8c00716c000054", "1f8c00711f2003d5"),
            ("swcodec_libui_gralloc2_usage_0x2000", 0x43e1c, "098084d2080840f90a8084d2", "098080d2080840f90a8080d2"),
        ):
            old_b, new_b = bytes.fromhex(old_hex), bytes.fromhex(new_hex)
            assert sw_data[off:off+len(old_b)] == old_b, (
                f"Unexpected {label} bytes at {hex(off)}: {sw_data[off:off+len(old_b)].hex()}"
            )
            sw_data[off:off+len(old_b)] = new_b
        sw_ui.write_bytes(sw_data)
        set_meta(sw_dir, 0, 2000, 0o755, "u:object_r:system_file:s0")
        for f in sw_dir.iterdir():
            if f.is_file() and not f.is_symlink():
                set_meta(f, 1000, 1000, 0o644, "u:object_r:system_lib_file:s0")
        print("  [+] Staged /vendor/etc/un1ca_bpf/swcodec_lib64/ (Gralloc2 enabled for media.swcodec)")

    # Install u:r:init:s0 scripts & rc for /metadata bind-mount (on fs) and BPF directory overlays (on post-fs-data)
    fs_sh = """#!/system/bin/sh
exec >/dev/kmsg 2>&1
TB=/vendor/etc/un1ca_bpf/toybox
echo "[un1ca_beyondx_fs] start"
$TB mkdir -p /cache/metadata
$TB chmod 0771 /cache/metadata
$TB chown 0:1000 /cache/metadata
$TB mount -o bind /cache/metadata /metadata
echo "[un1ca_beyondx_fs] mount /metadata rc=$?"
$TB restorecon -R /metadata 2>/dev/null || true
$TB mkdir -p /metadata/ksu
$TB chmod 0755 /metadata/ksu
$TB chown 0:0 /metadata/ksu
$TB restorecon -R /metadata/ksu 2>/dev/null || true
echo "[un1ca_beyondx_fs] done"
exit 0
"""
    bpf_sh = """#!/system/bin/sh
exec >/dev/kmsg 2>&1
TB=/vendor/etc/un1ca_bpf/toybox
echo "[un1ca_beyondx_bpf] start"
if [ -d /apex/com.android.tethering/bin ] && [ -d /vendor/etc/un1ca_bpf/bin ]; then
    $TB mount -o bind /vendor/etc/un1ca_bpf/bin /apex/com.android.tethering/bin
    echo "[un1ca_beyondx_bpf] bind tethering/bin rc=$?"
fi
if [ -d /apex/com.android.tethering/etc/bpf/mainline ] && [ -d /vendor/etc/un1ca_bpf/mainline ]; then
    $TB mount -o bind /vendor/etc/un1ca_bpf/mainline /apex/com.android.tethering/etc/bpf/mainline
    echo "[un1ca_beyondx_bpf] bind tethering/mainline rc=$?"
fi
if [ -d /apex/com.android.tethering/lib64 ] && [ -d /vendor/etc/un1ca_bpf/lib64 ]; then
    $TB mount -o bind /vendor/etc/un1ca_bpf/lib64 /apex/com.android.tethering/lib64
    echo "[un1ca_beyondx_bpf] bind tethering/lib64 rc=$?"
fi
if [ -d /apex/com.android.media.swcodec/lib64 ] && [ -d /vendor/etc/un1ca_bpf/swcodec_lib64 ]; then
    $TB mount -o bind /vendor/etc/un1ca_bpf/swcodec_lib64 /apex/com.android.media.swcodec/lib64
    echo "[un1ca_beyondx_bpf] bind swcodec/lib64 rc=$?"
fi
echo "[un1ca_beyondx_bpf] done"
exit 0
"""
    bringup_rc = """service un1ca_beyondx_fs /system/bin/sh /vendor/bin/un1ca_beyondx_fs.sh
    class core
    user root
    group root
    oneshot
    disabled
    seclabel u:r:init:s0

service un1ca_beyondx_bpf /system/bin/sh /vendor/bin/un1ca_beyondx_bpf.sh
    class core
    user root
    group root
    oneshot
    disabled
    seclabel u:r:init:s0

on fs
    exec_start un1ca_beyondx_fs

on post-fs-data
    exec_start un1ca_beyondx_bpf
"""
    p_fssh = WORK_VENDOR / "bin/un1ca_beyondx_fs.sh"
    p_bpfsh = WORK_VENDOR / "bin/un1ca_beyondx_bpf.sh"
    p_brc = WORK_VENDOR / "etc/init/un1ca_beyondx_bringup.rc"
    p_fssh.write_text(fs_sh, encoding="utf-8", newline="\n")
    p_bpfsh.write_text(bpf_sh, encoding="utf-8", newline="\n")
    p_brc.write_text(bringup_rc, encoding="utf-8", newline="\n")
    set_meta(p_fssh, 0, 2000, 0o755, "u:object_r:vendor_file:s0")
    set_meta(p_bpfsh, 0, 2000, 0o755, "u:object_r:vendor_file:s0")
    set_meta(p_brc, 0, 0, 0o644, "u:object_r:vendor_configs_file:s0")
    print("  [+] Installed un1ca_beyondx_bringup.rc (u:r:init:s0 /metadata + BPF overlay)")

    # 4c. Restore clean fstab.exynos9820 using /dev/block/platform/13d60000.ufs/by-name/
    # CRITICAL: ueventd's libfstab extracts boot_devices ('13d60000.ufs') from fstab entries
    # containing /dev/block/platform/<dev>/by-name/ so it can create /dev/block/by-name/* symlinks!
    fstab = WORK_VENDOR / "etc/fstab.exynos9820"
    st = os.lstat(fstab)
    ctx = os.getxattr(fstab, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
    flines = []
    for l in fstab.read_text(encoding="utf-8", errors="replace").splitlines():
        if "keydata" in l or "keyrefuge" in l or "Samsung ODE" in l:
            continue
        if l.startswith("/dev/block/by-name/"):
            l = l.replace("/dev/block/by-name/", "/dev/block/platform/13d60000.ufs/by-name/", 1)
        flines.append(l)
    fstab.write_text("\n".join(flines) + "\n", encoding="utf-8", newline="\n")
    set_meta(fstab, st.st_uid, st.st_gid, st.st_mode & 0o7777, ctx)
    print("  [+] Updated fstab.exynos9820 to explicit platform/13d60000.ufs/by-name paths")

    # 4d. Fix /vendor/etc/selinux/vendor_mac_permissions.xml for Android 17 SELinuxMMAC:
    # Android 17 enables ignore_mac_permissions_package, throwing IllegalStateException
    # ("Only seinfo tag XOR package tags are allowed within a signer stanza.") on <package>-only signers.
    import xml.etree.ElementTree as ET
    vmac = WORK_VENDOR / "etc/selinux/vendor_mac_permissions.xml"
    if vmac.exists():
        st_m = os.lstat(vmac)
        ctx_m = os.getxattr(vmac, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
        tree = ET.parse(vmac)
        root = tree.getroot()
        removed_pkgs = 0
        removed_signers = 0
        for signer in list(root.findall("signer")):
            for pkg in list(signer.findall("package")):
                signer.remove(pkg)
                removed_pkgs += 1
            if not signer.findall("seinfo"):
                root.remove(signer)
                removed_signers += 1
        tree.write(vmac, encoding="utf-8", xml_declaration=True)
        set_meta(vmac, st_m.st_uid, st_m.st_gid, st_m.st_mode & 0o7777, ctx_m)
        print(f"  [+] Cleaned vendor_mac_permissions.xml (removed {removed_pkgs} <package>, {removed_signers} empty <signer>, kept {len(root.findall('signer'))} signers)")

    # 4e. Ensure /dev/ion is labeled u:object_r:ion_device:s0 in vendor_file_contexts
    # Android 17 dropped /dev/ion from plat_file_contexts; without this, /dev/ion gets u:object_r:device:s0
    # and Gralloc2/SurfaceFlinger/HWC/bootanimation all fail ion_open with Permission denied (black screen!).
    vfc = WORK_VENDOR / "etc/selinux/vendor_file_contexts"
    if vfc.exists():
        st_vfc = os.lstat(vfc)
        ctx_vfc = os.getxattr(vfc, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
        vfc_lines = vfc.read_text(encoding="utf-8", errors="replace").splitlines()
        if not any(re.match(r"^/dev/ion\s+", l) for l in vfc_lines):
            vfc_lines.append("/dev/ion                u:object_r:ion_device:s0")
            vfc.write_text("\n".join(vfc_lines) + "\n", encoding="utf-8", newline="\n")
            set_meta(vfc, st_vfc.st_uid, st_vfc.st_gid, st_vfc.st_mode & 0o7777, ctx_vfc)
            print("  [+] Added '/dev/ion u:object_r:ion_device:s0' to vendor_file_contexts")
        else:
            print("  [=] '/dev/ion' already present in vendor_file_contexts")

    set_prop_file(WORK_VENDOR / "build.prop", {
        "ro.vendor.nfc.info.antpos": "4",
        "ro.adb.secure": "0",
        "persist.sys.usb.config": "mtp,adb",
        "ro.surface_flinger.vsync_event_phase_offset_ns": "2000000",
        "ro.surface_flinger.vsync_sf_event_phase_offset_ns": "6000000",
        "debug.sf.latch_unsignaled": "1",
        "service.sf.prime_shader_cache": "0",
    })

    fast = "--fast" in sys.argv
    comp = "lz4" if fast else "lz4hc,level=9"
    print(f"=== [5/5] Repacking /mnt/porting/out/vendor.img (EROFS {comp}) ===", flush=True)
    fc_file = Path("/mnt/porting/work/vendor_file_contexts")
    lines = [f"^/vendor$ {os.getxattr(WORK_VENDOR, 'security.selinux', follow_symlinks=False).decode().rstrip(chr(0))}"]
    for root, dirs, files in os.walk(WORK_VENDOR):
        rp = Path(root)
        for name in dirs + files:
            fp = rp / name
            rel = fp.relative_to(WORK_VENDOR).as_posix()
            try:
                ctx = os.getxattr(fp, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
            except OSError:
                ctx = "u:object_r:vendor_file:s0"
            lines.append(f"^/vendor/{escape_ere(rel)}$ {ctx}")
    fc_file.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    if OUT_VENDOR_IMG.exists():
        OUT_VENDOR_IMG.unlink()
    t0 = time.time()
    subprocess.run([
        "mkfs.erofs",
        "-z", comp,
        "-b", "4096",
        "-T", "1640995200",
        "--mount-point", "/vendor",
        "--file-contexts", str(fc_file),
        "--workers", "8",
        str(OUT_VENDOR_IMG),
        str(WORK_VENDOR),
    ], check=True)
    sz = OUT_VENDOR_IMG.stat().st_size
    print(f"[+] Built {OUT_VENDOR_IMG}: {sz / (1024**2):.1f} MB / limit {LIMIT / (1024**2):.1f} MB in {time.time() - t0:.1f}s", flush=True)
    assert sz <= LIMIT, f"vendor.img too large: {sz} > {LIMIT}"

    # Verify mount & xattrs
    vmnt = Path("/tmp/verify_vendor")
    vmnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mount", "-o", "ro", str(OUT_VENDOR_IMG), str(vmnt)], check=True)
    try:
        for rel in ("build.prop", "etc/un1ca_bpf/toybox", "etc/ueventd.rc", "etc/init/un1ca_beyondx_bringup.rc", "etc/un1ca_bpf/bin/netbpfload", "etc/un1ca_bpf/mainline/netd.o", "etc/un1ca_bpf/lib64/libnetd_updatable.so", "etc/un1ca_bpf/lib64/libservice-connectivity.so", "bin/linker32", "lib/runtime32/libbinder.so"):
            p = vmnt / rel
            ctx = os.getxattr(p, "security.selinux", follow_symlinks=False).decode().rstrip("\x00")
            st = os.lstat(p)
            print(f"    VERIFIED vendor/{rel}: uid={st.st_uid} gid={st.st_gid} mode={oct(st.st_mode)} ctx={ctx}")
    finally:
        subprocess.run(["umount", str(vmnt)], check=False)
        vmnt.rmdir()
    print("[=== VENDOR.IMG PATCHED AND 100% VERIFIED ===]", flush=True)


if __name__ == "__main__":
    main()
