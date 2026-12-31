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
| Kernel | `ReBeyondKRNL v1.9` (OpenELA Linux `4.14.356`, Clang 20 ThinLTO, `KernelSU-Next`) |
| CSC | Unified All-Region S26 Ultra Multi-CSC (`162` CSCs, `S948_ALL_ReBeyond`, bundled in ROM) |
| SELinux | Enforcing |
| Build | Port #103 |
| Root | **KernelSU-Next** (`legacy v3.4.0`, manual hooks, official `v3.4.2` Manager preinstalled) |

## Downloads

- **ReBeyond ROM (`ReBeyond.X-9.5_OneUI9.5_Beta3_ZZLC_Boot103.zip`, 7.89 GB)**: [Download](https://github.com/dlawoals2713/ReBeyond-9.5/releases/)
  - SHA-256: `7ef39b23692db65ea93c56aac06e0a86c8d2798b0361c487040f599138a180a1`
- **`beyondx` Repartitioner & Cleaner ZIP** *(required for first-time installation; please download directly from the original upstream projects)*:
  - ExtremeROM: [Installation Guide](https://github.com/ExtremeXT/ExtremeROM/wiki/Installation-Guide) / [Releases](https://github.com/ExtremeXT/ExtremeROM/releases)
  - ArtisanROM: [Wiki](https://github.com/ArtisanROM/ArtisanROM/wiki) / [Releases](https://github.com/ArtisanROM/ArtisanROM/releases)

## What's Included

### Kernel & Performance (`ReBeyondKRNL v1.9`)
- Custom OpenELA `4.14.356` kernel built with AOSP Clang 20 ThinLTO, **KernelSU-Next** (`legacy v3.4.0`, manual hooks), per-CPU EROFS decompression threads, `HZ=300`, and UI compositor `schedtune` boosts.
- Linux 4.14 runtime stability backports: `close_range(2)` syscall for Android 17 bionic, `cgroup_bpf_put()` reference balance in `cgroup_sk_clone()`, `dwc3`/`f_fs` USB gadget reconnect recovery, and unpowered wireless charger I2C guard.
- Stock ASV voltages kept untouched for stability across bins, with tuned TMU PID/OCP limits and Mali-G76 MP12 capped at a stable `806 MHz` with voltage-before-frequency DVFS ordering and stock 1-frame (`16 ms`) DVFS polling.
- 4 selectable performance profiles in ReBeyond Settings:
  - Power Save: `1.74 / 1.90 / 2.08 GHz` CPU, `572 MHz` GPU
  - Balanced: Stock clocks (`1.95 / 2.31 / 2.73 GHz` CPU, `702 MHz` GPU)
  - High Performance: `2.002 / 2.400 / 2.808 GHz` CPU, `806 MHz` GPU (`325 MHz` active floor via `MM_LOCK`)
  - Ultimate (Max Sustained): `2.106 / 2.400 / 2.808 GHz` CPU, `806 MHz` GPU (`377 MHz` active floor via `MM_LOCK`, `0 MHz` idle via Mali Runtime PM)
- Fast `5 GB` `lz4` zRAM (`page-cluster=0`, `watermark_scale_factor=30`, `swappiness=60/50`), post-boot `DeviceConfig` enforcement of `CUR_MAX_CACHED_PROCESSES` (`24` default / `36` keep-alive), persistent `dalvik.vm.dex2oat-cpu-set=0,1,2,3` (`4` threads) little-core isolation across `sys.dexopt.ctrl` resets, restored Linux 4.14 `schedtune` mapping, `OomAdjuster` protection keeping `SystemUI`, `One UI Home`, `Samsung Keyboard`, and `SpriteWallpaper` off little-only `restricted` cores, silenced `BSOHChargingDataCollector`/Wi-Fi log spam, and low-latency 60 Hz SurfaceFlinger timing.
- EROFS `lz4hc,level=9` image diet across `system`, `product`, and `vendor` (dead Qualcomm `SM8850` NPU `.dlc` models and unused binaries stripped with zero feature loss; stock S10 5G wallpapers and multipacks preserved).

### Unified All-Region Multi-CSC (162 Worldwide CSCs)
- Bundled directly inside the ROM installer (`optics` + `prism` included in the 7-partition ZIP — no separate CSC patch required).
- Merges all 12 regional Galaxy S26 Ultra (`SM-S948*`) CSC packages plus LatAm OXM fallback:
  - **Korea (`OKR`, `SM-S948N`)**: `KOO`, `SKC`, `KTC`, `LUC`
  - **Japan (all 5 carriers)**: `SJP` (SIM-Free), `DCM` (docomo), `KDI` (au), `SBM` (SoftBank), `RKT` (Rakuten)
  - **US & Canada (`OYM` / `OYN` / `OYV`)**: `XAA`, `ATT`, `TMB`, `VZW`, `TMK`, `AIO`, `USC`, `XAC`, `BMC`, `RWC`, `TLS`, `KDO`, and more
  - **Greater China (`OZS` / `CHC`)**: `TGY` (Hong Kong), `BRI` (Taiwan), `CHC` (China)
  - **Global / Europe / Asia / LatAm (`OXM`)**: `EUX`, `EUY`, `INS`, `THL`, `XXV`, `XSA`, `XSG`, `ZTO`, `MXO`, `GLB`, etc.
- Includes 35 carrier boot/shutdown QMG animations, carrier boot/shutdown audio, ringtones, CSC wallpapers, and multi-language keyboard/handwriting DBs with zero carrier adware APKs and `ro.omc.changetype=DATA_RESET_ON,FALSE` (no factory reset on SIM/CSC changes).

### Galaxy S10 5G Fixes
- Right-side pill cutout padding, pill punch-hole VI animation, and aligned battery icon positioning across Lockscreen, Normal AOD, and Full-Screen AOD.
- Native 4-step LPM AOD auto-brightness (`2 / 10 / 30 / 60 nits`), Auto AOD (flip-down / pocket / ambient turn-off), and all-brightness AOD burn-in shift protection.
- Balanced Mali-G76 window blur radius caps (`72` default / `40` lightweight) to keep One UI 9.5 glass effects smooth at 60 Hz.
- Logical resolution switching (`HD+` / `FHD+` / `QHD+`) with wallpaper crop sync, `*#0*#` HwModuleTest support, and stock S10 5G speaker audio calibration.
- OS-level Knox / Secure Folder bypass without needing patched APKs, plus `libgui` `Surface::disconnect` fix eliminating Google Photos video tile freezing.
- Android 17 `FLAG_NATIVE_SERVICE` compatibility fix for Linux 4.14 so Chrome and WebView render normally.
- Working Camera (Photo, Pro, Video, Pro Video), Gallery Video Editor, Screen Recorder, Face Unlock (including Alternative Appearance), Fingerprint, Mobile Hotspot, Galaxy AI, Personal Data Intelligence, and Now Brief.
- Fixed S26 interactive wallpaper previews and Color Palette, bundled stock S10 5G wallpapers, and restored the stock S10 5G `Default` (13-image Fluid Paint) and `Galaxy picks` multipacks in Galaxy Themes -> My Stuff -> Wallpapers with horizontal gyro tilt and lockscreen wake-up zoom-out animation.

### ReBeyond Settings
Built using `tribalfs/oneui-design` (`0.9.20+oneui8`) and SESL9 with English and Korean strings, plus an About ReBeyond screen:
- **Zero-Wipe CSC Changer (Preconfig)**: 5 regional sections covering all 162 CSCs, live carrier asset badges (`BootAnim` / `Audio` / `Wallpaper`), search filter, and an extra-options checklist before reboot (Boot/Shutdown Animation, Boot/Shutdown Audio, CSC Default Wallpaper, Carrier Provisioning Services, Network/IMS Path Reload)
- Allow screenshots and screen recording in secure apps (`FLAG_SECURE` bypass)
- Allow APK downgrades and mismatched-signature installs
- Force silent camera shutter (removes Korean region restriction)
- 4-tier performance profile switcher and SDHMS throttling relaxation
- Background app keep-alive (8 GB RAM tuning) and custom animation scale (presets + manual input)
- Custom charge limit (`75% / 80% / 85% / 90% / 100%`), charging pause/bypass, and fast charging toggle
- Punch-hole VI style (Pill / Circle / Off), manual HBM boost (restores previous brightness when disabled), lightweight blur toggle, and status bar clock seconds
- 8-way Bixby button remapping, touch sensitivity boost, and Private DNS quick switcher
- **ReBeyond App Booster**: Galaxy App Booster–style live ART AOT (`speed`) optimizer with 3 tabs (`Unoptimized`, `Optimized`, and `Cannot Optimize` showing exact `debuggable` / `vmSafeMode` / `useEmbeddedDex` badges with explanation dialogs), automatic post-boot/post-flash rescan (no stale 100% cache), Core UI priority ordering in batch runs, searchable app lists with real icons, instant per-app tab transfer during optimization, persistent elapsed timer across activity exits, Core UI fast mode, full unoptimized batch mode, and 1-tap individual app optimization
- Google Photos Pixel XL backup spoofing, high-FPS game spoofing (ROG Phone 8 Pro), and 8-way Advanced Power Menu

## Status & Known Issues

| Feature | Status |
|---|---|
| Boot / SELinux Enforcing | Working |
| Root (`KernelSU-Next`) | Working |
| All-Region Multi-CSC (162 CSCs + Zero-Wipe Preconfig) | Working |
| Display, Touch, Resolution Switch, Pill Cutout | Working |
| Wi-Fi, Bluetooth, NFC, SIM, Mobile Hotspot | Working (6 GHz hotspot not supported) |
| Audio, S10 5G Speaker Calibration, Mic, 3.5 mm Jack | Working |
| Fingerprint & Face Unlock (incl. Alternative Appearance) | Working |
| Camera, Screen Recorder, Gallery Video Editor | Working |
| Secure Folder (Knox OS-level bypass) | Working |
| Galaxy AI (Photo Eraser, Writing Assist, Now Brief, PDE) | Working |
| Chrome & WebView | Working |
| ReBeyond Settings | Working |
| Wireless DeX / Smart View | Not working (Android 17 64-bit `WFDVideoConverter` requires a 64-bit Codec2 hardware AVC encoder that Exynos 9820's legacy 32-bit OMX HAL does not provide; wired USB-C HDMI DeX works) |

## Installation

> **Warning:** Back up your data before flashing. First-time installation requires repartitioning because the stock S10 5G `system` partition is too small.

### Requirements
- Unlocked bootloader and TWRP 3.7+ for `beyondx`
- `beyondx` Repartitioner + Cleaner ZIP (see [Downloads](#downloads))
- Minimum partition sizes checked automatically by the installer:
  - `system` >= `5.68 GB` (`6,099,607,552 bytes`)
  - `product` >= `0.90 GB` (`965,447,680 bytes`)
  - `vendor` >= `0.76 GB` (`819,998,720 bytes`)
  - `optics` >= `16 MB`, `prism` >= `487 MB` (stock S10 5G sizes fit directly)

### Clean Install
1. Boot into TWRP.
2. Flash the `beyondx` Repartitioner + Cleaner ZIP, then Reboot -> Recovery.
3. Flash the ReBeyond ROM ZIP (installs all 7 partitions including `optics` and `prism`).
4. Go to Wipe -> Format Data -> type `yes`.
5. Reboot -> System (first boot takes around 1 to 2 minutes).

### Dirty Flash (from One UI 9.5 Beta 2 / Beta 3)
1. Boot into TWRP.
2. Flash the ReBeyond ROM ZIP (caches are cleared automatically).
3. Reboot -> System.

## Repository Structure

- `configs/`: Exynos 9820 `task_profiles.json`, `beyondx_smooth_b53.rc`, `init.ramplus.rc`, `un1ca_beyondx_perf.rc`, `un1ca_beyondx_perf.sh`, and Hyper HAL configs.
- `tools/`: Porting, patching, EROFS image builder, kernel build/patch scripts, CSC merger, and TWRP ZIP packager:
  - `tools/beyondx_rom_settings/`: ReBeyond Settings Android app source (Java + EN/KO resources + Preconfig CSC Changer).
  - `tools/s10_native_tilt/`: Stock S10 5G multipack tilt and wake-up zoom-out helper for `SpriteWallpaper.apk` and `SystemUI.apk`.
  - `tools/patch_rebeyond_kernel.py`, `tools/build_rebeyond_kernel.py`: `ReBeyondKRNL v1.9` (`KernelSU-Next` + stability backports) kernel source patcher and builder.
  - `tools/build_all_s948_csc_images.py`, `tools/apply_boot99_all_csc.py`: All-Region 162-CSC `optics`/`prism` merger and zero-wipe Preconfig hooks.
  - `tools/apply_boot96_smooth_lz4_mem.py`, `tools/patch_b100_smooth.py`, `tools/apply_boot100_smooth.py`, `tools/apply_boot101_app_booster.py`, `tools/apply_boot102_booster_smooth.py`, `tools/apply_boot103_diet_ksu_opt.py`: Memory/zRAM recovery, Boot #100–#103 smoothness/diet/KernelSU-Next optimizations, and ReBeyond App Booster.
  - `tools/patch_b68_aod_blur.py`, `tools/apply_boot68_aod_blur.py`: AOD auto-brightness, battery cutout alignment, and blur radius cap patchers.
  - `tools/beyondx_hooks/`, `tools/beyondx_fw_hooks/`: `services.jar` and `framework.jar` runtime hooks.
  - `tools/native/`: C shims (`cdsprpc_stub.c`, `face_frontimg_shim.c`).
- `LICENSE`: GNU General Public License v3.0 (GPLv3).

## Kernel Source & Credits

- **Linux Kernel (`ReBeyondKRNL v1.9`, GPLv2)**: Built from `Android-Artisan/android_kernel_samsung_exynos9820` (`OpenELA 4.14.356`) with `KernelSU-Next` (`legacy v3.4.0`). All source modifications applied for `ReBeyondKRNL v1.9` are included in `tools/patch_rebeyond_kernel.py` and `tools/build_rebeyond_kernel.py`.
- **KernelSU-Next (GPLv2 / GPLv3)**: Kernel-based root solution (`legacy` branch, manual hooks).
- **tribalfs (`oneui-design`, `sesl-androidx`, `sesl-material-components-android`, MIT / Apache 2.0)**: UI components used in ReBeyond Settings.
- **ArtisanROM / Android-Artisan (GPLv3 / Kernel: GPLv2)**: Exynos 9820 kernel source base, `KnoxPatchHooks` reference, and `beyondx` repartitioner/cleaner.
- **Creeeeger (`9820_kernel`, GPLv2)**: Exynos 9820 G3D / DVFS table extension reference.
- **ExtremeROM (GPLv3)**: `beyondx` repartitioner/cleaner ecosystem and Exynos 9820 vendor tuning reference.
- **UN1CA (GPLv3)**: One UI porting architecture and `runtime32` staging reference.
- **Samsung Electronics**: Base Galaxy S26 Ultra (`S948BXXU7ZZLC`) firmware, regional S26 Ultra CSC packages, and Galaxy S10 5G stock vendor.
- **TWRP Team**: Custom recovery for `beyondx`.

## Disclaimer

This is an **unofficial** community port and is **not affiliated with or endorsed by Samsung Electronics.** Samsung, Galaxy, One UI, and Exynos are trademarks of Samsung Electronics Co., Ltd. ***You flash this ROM at your own risk;*** the author is not responsible for bricked devices, data loss, or voided warranties.
