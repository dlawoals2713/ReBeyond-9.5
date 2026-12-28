# ReBeyond ROM (ReBeyond.X-9.5)

![ROM](https://img.shields.io/badge/ROM-ReBeyond.X--9.5-0381FE?style=flat-square)
![Android](https://img.shields.io/badge/Android-17%20(QPR2%20%2F%20SDK%2037)-3DDC84?style=flat-square&logo=android)
![One UI](https://img.shields.io/badge/One%20UI-9.5%20Beta%203-1428A0?style=flat-square&logo=samsung)
![Device](https://img.shields.io/badge/Device-Galaxy%20S10%205G%20(SM--G977N)-black?style=flat-square)
![SELinux](https://img.shields.io/badge/SELinux-Enforcing-brightgreen?style=flat-square)
![License](https://img.shields.io/badge/License-GPLv3-blue?style=flat-square)

One UI 9.5 Beta 3 (Android 17) ported from the Galaxy S26 Ultra (`SM-S948B`) to the Galaxy S10 5G (`SM-G977N` / `beyondx`, Exynos 9820).

| Lockscreen | Homescreen |
| :---: | :---: |
| <img src="screenshots/preview1.jpg" width="280" alt="Lockscreen preview" /> | <img src="screenshots/preview2.jpg" width="280" alt="Homescreen preview" /> |

## Build Info

| Field | Value |
|---|---|
| ROM | ReBeyond ROM (`ReBeyond.X-9.5`) |
| Device | Galaxy S10 5G (`beyondx` / `SM-G977N`, Exynos 9820) |
| Base Firmware | Galaxy S26 Ultra (`SM-S948B`), `S948BXXU7ZZLC` (One UI 9.5 Beta 3, non-hotfix) |
| Android / Patch | Android 17 QPR2 (SDK 37) / 2026-12-05 |
| Kernel | `ReBeyondKRNL v1.8` (OpenELA Linux `4.14.356`, Clang 20 ThinLTO) |
| SELinux | Enforcing |
| Build | Port #94 |
| Root | **NOT INCLUDED** |

## Downloads

- **ReBeyond ROM (`ReBeyond.X-9.5_OneUI9.5_Beta3_ZZLC_Boot94.zip`)**: [Download](https://gofile.io/d/NG5V8aaB)
  - SHA-256: `c9dfb8076449e54221f5c857af5d48d11844807bd20c6defdf2089e35cf7e11c`
  - Password: ReBEYOND95RELEASE94
- **`beyondx` Repartitioner & Cleaner ZIP** *(required for first-time installation; please download directly from the original upstream projects)*:
  - ExtremeROM: [Installation Guide](https://github.com/ExtremeXT/ExtremeROM/wiki/Installation-Guide) / [Releases](https://github.com/ExtremeXT/ExtremeROM/releases)
  - ArtisanROM: [Wiki](https://github.com/ArtisanROM/ArtisanROM/wiki) / [Releases](https://github.com/ArtisanROM/ArtisanROM/releases)

## What's Included

### Kernel & Performance (`ReBeyondKRNL v1.8`)
- Custom OpenELA `4.14.356` non-KSU kernel built with AOSP Clang 20 ThinLTO, per-CPU EROFS decompression threads, `HZ=300`, and UI compositor `schedtune` boosts. KernelSU is not included yet and will be added later.
- Stock ASV voltages kept untouched for stability across bins, with adjusted TMU PID/OCP limits and GPU capped at a stable 806 MHz with voltage-before-frequency DVFS ordering.
- 4 selectable performance profiles in ReBeyond Settings:
  - Power Save: `1.74 / 1.90 / 2.08 GHz` CPU, `572 MHz` GPU
  - Balanced: Stock clocks (`1.95 / 2.31 / 2.73 GHz` CPU, `702 MHz` GPU)
  - High Performance: `2.002 / 2.400 / 2.808 GHz` CPU, `806 MHz` GPU
  - Ultimate (Max OC): `2.106 / 2.400 / 2.808 GHz` CPU, `806 MHz` GPU
- Restored Linux 4.14 `schedtune` mapping in `/vendor/etc/task_profiles.json`, `zstd` zRAM compression, tuned 60 Hz SurfaceFlinger VSYNC budgets, and early-boot background task throttling to keep the UI responsive right after unlock.

### Galaxy S10 5G Fixes
- Right-side pill cutout padding, pill punch-hole VI animation, and aligned battery icon positioning across Lockscreen, Normal AOD, and Full-Screen AOD.
- 4-step LPM AOD auto-brightness (`2 / 10 / 30 / 60 nits`) ported for the S10 5G panel while keeping Full-Screen AOD working.
- Reduced Mali-G76 window blur radius limits to prevent frame drops on Lockscreen and SystemUI transitions.
- Logical resolution switching (`HD+` / `FHD+` / `QHD+`) and stock S10 5G speaker audio calibration.
- OS-level Knox / Secure Folder bypass without needing patched APKs.
- Android 17 `FLAG_NATIVE_SERVICE` compatibility fix for Linux 4.14 so Chrome and WebView render normally.
- Working Camera (Photo, Pro, Video, Pro Video), Gallery Video Editor, Screen Recorder, Face Unlock, Fingerprint, Mobile Hotspot, Galaxy AI, and Now Brief.
- Fixed S26 interactive wallpaper previews and Color Palette, bundled stock S10 5G wallpapers, and restored the stock S10 5G `Default` (13-image Fluid Paint) and `Galaxy picks` multipacks in Galaxy Themes -> My Stuff -> Wallpapers with horizontal gyro tilt and lockscreen wake-up zoom-out animation.

### ReBeyond Settings
Built using `tribalfs/oneui-design` (`0.9.20+oneui8`) and SESL9 with English and Korean strings, plus an About ReBeyond screen:
- Allow screenshots and screen recording in secure apps (`FLAG_SECURE` bypass)
- Allow APK downgrades and mismatched-signature installs
- Force silent camera shutter (removes Korean region restriction)
- 4-tier performance profile switcher and SDHMS throttling relaxation
- Background app keep-alive (8 GB RAM tuning) and custom animation scale (presets + manual input)
- Custom charge limit (`75% / 80% / 85% / 90% / 100%`), charging pause/bypass, and fast charging toggle
- Punch-hole VI style (Pill / Circle / Off), manual HBM boost (restores previous brightness when disabled), lightweight blur toggle, and status bar clock seconds
- 8-way Bixby button remapping, touch sensitivity boost, and Private DNS quick switcher
- Google Photos Pixel XL backup spoofing, high-FPS game spoofing (ROG Phone 8 Pro), on-demand Core UI AOT compile, and 8-way Advanced Power Menu

## Status & Known Issues

| Feature | Status |
|---|---|
| Boot / SELinux Enforcing | Working |
| Display, Touch, Resolution Switch, Pill Cutout | Working |
| Wi-Fi, Bluetooth, NFC, SIM, Mobile Hotspot | Working (6 GHz hotspot not supported) |
| Audio, S10 5G Speaker Calibration, Mic, 3.5 mm Jack | Working |
| Fingerprint & Face Unlock | Working |
| Camera, Screen Recorder, Gallery Video Editor | Working |
| Secure Folder (Knox OS-level bypass) | Working |
| Galaxy AI (Photo Eraser, Writing Assist, Now Brief) | Working |
| Chrome & WebView | Working |
| ReBeyond Settings | Working |
| Wireless DeX / Smart View | Not working (Android 17 64-bit `WFDVideoConverter` requires a 64-bit Codec2 hardware AVC encoder that Exynos 9820's legacy 32-bit OMX HAL does not provide; wired USB-C HDMI DeX works) |

## Installation

> **Warning:** Back up your data before flashing. First-time installation requires repartitioning because the stock S10 5G `system` partition is too small.

### Requirements
- Unlocked bootloader and TWRP 3.7+ for `beyondx`
- `beyondx` Repartitioner + Cleaner ZIP (see [Downloads](#downloads))
- Minimum partition sizes checked automatically by the installer:
  - `system` >= `6.51 GB` (`6,990,827,520 bytes`)
  - `product` >= `0.95 GB` (`1,020,887,040 bytes`)
  - `vendor` >= `0.81 GB` (`870,068,224 bytes`)

### Clean Install
1. Boot into TWRP.
2. Flash the `beyondx` Repartitioner + Cleaner ZIP, then Reboot -> Recovery.
3. Flash `ReBeyond.X-9.5_OneUI9.5_Beta3_ZZLC_Boot94.zip`.
4. Go to Wipe -> Format Data -> type `yes`.
5. Reboot -> System (first boot takes around 1 to 2 minutes).

### Dirty Flash (from One UI 9.5 Beta 2 / Beta 3)
1. Boot into TWRP.
2. Flash `ReBeyond.X-9.5_OneUI9.5_Beta3_ZZLC_Boot94.zip` (caches are cleared automatically).
3. Reboot -> System.

## Repository Structure

- `configs/`: Exynos 9820 `task_profiles.json`, `beyondx_smooth_b53.rc`, `init.ramplus.rc`, `un1ca_beyondx_perf.rc`, `un1ca_beyondx_perf.sh`, and Hyper HAL configs.
- `tools/`: Porting, patching, EROFS image builder, kernel build/patch scripts, and TWRP ZIP packager:
  - `tools/beyondx_rom_settings/`: ReBeyond Settings Android app source (Java + EN/KO resources).
  - `tools/s10_native_tilt/`: Stock S10 5G multipack tilt and wake-up zoom-out helper for `SpriteWallpaper.apk` and `SystemUI.apk`.
  - `tools/patch_rebeyond_kernel.py`, `tools/build_rebeyond_kernel.py`, `tools/apply_boot65_vendor_oc.py`: `ReBeyondKRNL v1.8` kernel source patcher, builder, and vendor OC profile setup.
  - `tools/patch_b68_aod_blur.py`, `tools/apply_boot68_aod_blur.py`: AOD auto-brightness, battery cutout alignment, and blur radius cap patchers.
  - `tools/beyondx_hooks/`, `tools/beyondx_fw_hooks/`: `services.jar` and `framework.jar` runtime hooks.
  - `tools/native/`: C shims (`cdsprpc_stub.c`, `face_frontimg_shim.c`).
- `LICENSE`: GNU General Public License v3.0 (GPLv3).

## Kernel Source & Credits

- **Linux Kernel (`ReBeyondKRNL v1.8`, GPLv2)**: Built from `Android-Artisan/android_kernel_samsung_exynos9820` (`OpenELA 4.14.356`). All source modifications applied for `ReBeyondKRNL v1.8` are included in `tools/patch_rebeyond_kernel.py` and `tools/build_rebeyond_kernel.py`.
- **tribalfs (`oneui-design`, `sesl-androidx`, `sesl-material-components-android`, MIT / Apache 2.0)**: UI components used in ReBeyond Settings.
- **ArtisanROM / Android-Artisan (GPLv3 / Kernel: GPLv2)**: Exynos 9820 kernel source base, `KnoxPatchHooks` reference, and `beyondx` repartitioner/cleaner.
- **Creeeeger (`9820_kernel`, GPLv2)**: Exynos 9820 G3D / DVFS table extension reference.
- **ExtremeROM (GPLv3)**: `beyondx` repartitioner/cleaner ecosystem and Exynos 9820 vendor tuning reference.
- **UN1CA (GPLv3)**: One UI porting architecture and `runtime32` staging reference.
- **Samsung Electronics**: Base Galaxy S26 Ultra (`S948BXXU7ZZLC`) firmware and Galaxy S10 5G stock vendor.
- **TWRP Team**: Custom recovery for `beyondx`.

## Disclaimer

This is an **unofficial** community port and is **not affiliated with or endorsed by Samsung Electronics.** Samsung, Galaxy, One UI, and Exynos are trademarks of Samsung Electronics Co., Ltd. ***You flash this ROM at your own risk;*** the author is not responsible for bricked devices, data loss, or voided warranties.
