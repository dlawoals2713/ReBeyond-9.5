# ReBeyond.X-9.5 포팅 개발 일지 (`SM-G977N` / `beyondx`)

작업 노트다.

---

# Attempt 1 (부팅 안됨)
- S26 Ultra(`SM-S948B`) One UI 9.5 초기 베이스(`system`, `product`) 추출 후 S10 5G(`beyondx`) `vendor` + `ArtisanKRNL v3.1.5+`와 결합해 첫 EROFS 이미지 빌드 및 플래시.
- 부팅 로고에서 멈춤. `boot1_logcat.txt` 확인 결과 `vendor_property_contexts` 누락(`vendor_wvkprov_prop`) 및 Linux 4.14 cgroup v1/v2 불일치로 초기 init 단계에서 중단.

# Attempt 2 (부팅 안됨)
- cgroup 마운트 설정(`cgroups.json` / `init.rc`)을 Exynos 9820 Linux 4.14 환경에 맞게 수정 후 재시도 (`boot2_after_cgroups.txt`).
- `apexd-bootstrap`까지 진입했으나 TEEGRIS / keymaster / SELinux 정책 충돌로 재부팅 반복.

# Attempt 3 (부팅 안됨)
- TEEGRIS 보안 데몬 및 `vendor_property_contexts` / SELinux 매핑 보완 후 재시도 (`boot3_after_teegris.txt`).
- `network_config` 단계까지 통과했으나 `ro.vendor.init_dev_config.path` 미정의 및 early init 서비스 실패로 무한 부팅.

# Attempt 4 (부팅 안됨)
- `init_dev_config` 경로 및 early init 서비스 의존성 정리 (`boot4_last_boot.txt`).
- 여전히 시스템 서버 진입 전 init 크래시 발생, `last_kmsg`/`pmsg` 수집하며 원인 추적.

# Attempt 5 (부팅 안됨)
- `plat_sepolicy.cil` 및 `vendor_sepolicy` Android 17(API 37) ↔ Vendor API 31 매핑 테이블 보정 (`boot5_last_kmsg.txt`).
- 카메라 렌즈 초기화 소리가 들리기 시작했으나(초기 HAL 기동 확인) 무한 재부팅 지속.

# Attempt 6 (부팅 안됨)
- `boot5` pmsg 분석 결과 남아있던 SELinux 도메인 불일치 및 HAL 서비스 크래시 수정 (`boot6_last_kmsg.txt`).
- 부팅 로고에서 재부팅 반복, TWRP 복귀 후 커널 로그 재추출.

# Attempt 7 (부팅 안됨)
- 32비트 벤더 바이너리용 `runtime32`(`/vendor/lib/runtime32`) 의존성 라이브러리 및 링커 설정 추가 (`boot7_last_kmsg.txt`).
- 부팅 진행도는 더 올라갔으나 `netd` / `surfaceflinger` 단계 전 실패.

# Attempt 8 (부팅 안됨)
- Linux 4.14 BPF 미지원으로 인한 `bpfloader` / `netd` 크래시 우회 rc(`un1ca_beyondx_bpf`) 추가 (`boot8_pmsg.txt`).
- 여전히 `netd` SIGABRT로 프레임워크 기동 실패.

# Attempt 9 (부팅 안됨)
- `boot9_tombstone_00/01.txt`에서 `/system/bin/netd` `SIGABRT` 정확한 스택 확인.
- `netd`가 Linux 4.14에서 지원하지 않는 BPF/cgroup 소켓 호출 시 abort하는 경로 수정 준비.

# Attempt 10 (부팅 안됨)
- `netd` Linux 4.14 호환 패치 및 `vendor_property_contexts` 정리 후 재시도 (`boot10_tombstone_01.txt`).
- `netd`는 통과 직전까지 갔으나 추가적인 소켓/BPF 체크에서 `SIGABRT` 재발.

# Attempt 11 (부팅 안됨)
- `netd` 크래시 해결 후 드디어 `surfaceflinger` 기동 단계 도달.
- `boot11_tombstone_00.txt` 확인 결과 `surfaceflinger`: `Abort message: 'gralloc-mapper is missing'` + `vendor.media.omx` status 1 종료로 부팅 실패.

# Attempt 12 (부팅 안됨)
- S10 5G `gralloc` / `mapper@2.0` HIDL 등록 복구로 `'gralloc-mapper is missing'` 해결.
- `boot12_tombstone_00/05.txt`에서 `surfaceflinger`: `Abort message: 'output buffer not gpu writeable'` + `secure_storage_daemon` `SIGSEGV` 발생.

# Attempt 13 (부팅 안됨)
- `surfaceflinger` `output buffer not gpu writeable` 원인 분석(Exynos Mali gralloc usage flag 불일치) 및 `secure_storage_daemon` 32비트 런타임 보정 시도.
- 여전히 `surfaceflinger` 초기화 직전 실패로 부팅 안됨.

# Attempt 14 (부팅 안됨)
- `surfaceflinger` / `libgui` / `hwcomposer` Exynos 9820 버퍼 usage 플래그 패치 적용.
- `adb` 감지는 되기 시작했으나 화면 출력 없음(검은 화면) + 진동만 반응, `scrcpy` 무응답.

# Attempt 15 (첫 Android 17 부팅 성공)
- `surfaceflinger` 디스플레이 출력 파이프라인 및 `HWC2` 초기화 수정 완료.
- **최초 Android 17 / One UI 9.5 홈 화면 정상 부팅 성공.**
- 확인 결과: 화면/터치/소리/Wi-Fi/지문/밝기/블루투스/NFC/근접센서/진동/이어폰 정상.
- 남은 문제: 모든 카메라 크래시, 해상도 변경 시 최소 너비 폭주 버그, 배경화면 검은 화면/설정 불가, 빅스비 버튼 미작동, S10 5G 우측 알약 컷아웃 가림, Galaxy AI 지우개 선택 불가, 마이크 음질 불량.

# Attempt 16 (부팅 안됨)
- 카메라 HAL / 배경화면(`DressRoom`) / 컷아웃 등 7종 대형 수정 패치(`apply_7fixes_sys_prod.py`) 적용.
- 초기 부팅 중 무한 재부팅 발생 (C드라이브 용량 부족 이슈와 겹쳐 임시 경로를 D드라이브로 완전 이관).

# Attempt 17 (부팅 안됨)
- `apply_7fixes` 중 충돌한 `services.jar` / `framework.jar` DEX 헤더(v041→v040) 점검 및 재패킹(`fix_dex_v040_and_repack.py`).
- 여전히 부팅 중 프레임워크 크래시로 무한 부팅.

# Attempt 18 (일부 수정 — 안전모드 부팅)
- DEX v040 체크섬(SHA-1 / Adler-32) 및 `zipalign -p 4` 무결성 수정으로 부팅 성공(초기 안전모드 진입).
- S10 5G 컷아웃 위치가 오른쪽으로 치우친 문제(`Screenshot_20261213_005701_Settings.jpg`) 확인.

# Attempt 19 (대부분 핵심 기능 수정 성공)
- `apply_mega_fixes.py` + `patch_mega_apks.py` 적용:
  - 일반 부팅 정상화, 배경화면 적용 정상, `SecSettings` `1440×3040` 논리 해상도 전환 정상화(최소 너비 폭주 해결), 빅스비 물리 버튼 복구, 카메라 일반 사진 촬영 작동.
- 남은 문제: 카메라 동영상/프로 모드 튕김, AOD 배경화면 미표시, AI 지우개 저장 시 튕김, S26 전용 배경 1개만 표시, 얼굴 인식 응답 없음, Now Brief 누락, 컷아웃 위치 미세 조정 필요.

# Attempt 20 (일부 수정)
- `apply_mega_fixes_v2.py` + `patch_mega_apks_v2.py` 적용:
  - `SystemUI.apk` `IndicatorGardenAlgorithmNoCutout` 동적 컷아웃 패딩 보정 → S10 5G 알약 컷아웃 완벽 정렬.
  - `DressRoom.apk` `isCmfSupported()` 및 1개 제한 패치, `Now Brief` 활성화, 카메라 동영상/프로모드/AOD 배경화면/마이크 음질 정상화.
  - AI 지우개 실행은 되나 저장 시 실패, 얼굴 인식 등록 시 튕김, Geekbench 7 싱글 869 / 멀티 2244 / Vulkan 3959 기록.

# Attempt 21 (부팅 안됨)
- 얼굴 인식 + AI 지우개 저장 + 60Hz `debug.sf.early_app_phase_offset_ns` 최적화 패치 적용.
- `framework.jar` / `SystemUI` 서명/DEX 충돌로 부팅 실패.

# Attempt 22 (부팅 안됨)
- `Boot #22` 크래시 로그 분석: 시스템 서비스 초기화 중 영구 서비스 크래시로 무한 부팅.

# Attempt 23 (일부 수정)
- 크래시 유발 패치 롤백 및 AI 지우개 저장 권한/임시 경로 수정.
- AI 지우개 저장 정상화, S26 전용 배경화면 전체 표시 정상화.

# Attempt 24 (일부 수정)
- 9종 종합 수정 패스 적용(얼굴 인식 HAL 연결 시도, 컷아웃/AOD/배경/성능 점검).
- 얼굴 인식 등록 화면 진입까지는 성공했으나 카메라 프리뷰가 검은 화면으로 나오고 펀치홀 VI 모양이 S10 5G 알약형이 아닌 문제 확인.

# Attempt 25 (부팅 안됨)
- 얼굴 인식 프리뷰 + `BiometricSetting` 패치 후 부팅 시도 → `odrefresh` 타임아웃으로 `sys.boot_completed=1` 미도달.

# Attempt 26 (일부 수정)
- `apply_boot26_face_and_perf.py`: `SEC_FLOATING_FEATURE_LOCKSCREEN_CONFIG_PUNCHHOLE_VI` 알약 타입 수정 및 얼굴 인식 크래시 패치.
- 부팅 성공, Geekbench 7 싱글 885 / 멀티 2141 / Vulkan 3924.

# Attempt 27 (일부 수정)
- `apply_boot27_all.py`: `/system/lib64/libface_frontimg_shim.so` 최초 도입(`LD_PRELOAD` 방식으로 전면 카메라 프레임 전달 시도) + `/system/bin/surfaceflinger` HWC2 로그 스팸 억제 NOP 패치.
- 부팅 및 일반 사용 정상, 펀치홀 VI 알약형 정상화.

# Attempt 28 (디스플레이 컷아웃 이상 발생)
- 얼굴 인식 패치 추가 적용 중 디스플레이 상/하단 컷아웃 영역이 비정상적으로 깨지는 현상 발생.
- 얼굴 인식 프리뷰는 나오기 시작했으나 뿌옇고 세로로 길게 늘어나는 비율 오류 발견.

# Attempt 29 (디스플레이 복구 및 얼굴 AF 수정)
- `apply_boot29_all.py`: 디스플레이 컷아웃 이상 원복 및 정상화, 전면 카메라 `CONTROL_AF_MODE`를 `CONTINUOUS_PICTURE(4)`로 수정.
- Geekbench 7 싱글 894 / 멀티 2170 / Vulkan 3831.

# Attempt 30 (얼굴 인식 shim v3 및 SELinux 규칙)
- `apply_boot30_all.py`: `libface_frontimg_shim.so` v3 (`memfd` → `ashmem` → `fr_tmpfile` 3단계 버퍼) + `system_ext_sepolicy.cil` `faced` 규칙 추가.
- 등록 화면에서 얼굴 %가 올라가지 않고 멈추는 현상 확인. Geekbench 7 싱글 892 / 멀티 2139 / Vulkan 3809.

# Attempt 31 (동영상 녹화 SIGABRT 원인 발견)
- `apply_boot31_video.py`: 동영상 녹화/화면 녹화/갤러리 편집 불가 원인 추적 중 `libstagefright.so` `ACodec::reconfigEncoder4OtherApps`에서 255바이트 스택 버퍼에 `fread(512)` FORTIFY `SIGABRT` 버그 발견 및 패치.
- 1차 대규모 작업(스피커 보정 + OS단 Knox 우회 + ROM 설정 + 동영상 수정) 설계 완료.

# Attempt 32 (1차 통합 — 스피커/Knox/ROM 설정 뼈대)
- `apply_boot32_all.py` + `build_boot32_artifacts.py`:
  - OS단 Knox 우회(`KnoxPatchHooks` in `framework.jar`, `knoxsdk.jar`, `samsungkeystoreutils.jar`, `services.jar`) 적용 → **APK 무패치 보안 폴더 생성 성공.**
  - 순정 S10 5G 스피커 사운드 보정 프로파일 이식 시작.
  - `BeyondXRomSettings.apk` 1차 빌드(`FLAG_SECURE` 우회, 8종 고급 재시작, 성능 프로파일, 카메라 무음, 빅스비 리매핑).

# Attempt 33 (libgui 패치 — 동영상/화면녹화 추적)
- `apply_boot33_all.py`: `libgui.so` `V1_0::H2BGraphicBufferProducer::queueBuffer` 패치 보강.
- 디스플레이 상태 일시 이상 재발 확인 및 원인 추적.

# Attempt 34 (ROM 설정 시스템 특권 허용 + 벤더 SLMK/오디오)
- `apply_boot34_all.py`: `/system/etc/sysconfig/allowed-system-preload-apps.xml`에 `com.beyondx.romsettings` 등록하여 정식 시스템 특권 앱으로 스캔되도록 수정 + 벤더 스피커 보정 재적용.
- 보안 폴더 생성 정상, 다만 동영상 녹화 멈춤/갤러리 편집 오류와 전반적 버벅임(렉) 잔존.

# Attempt 35 (One UI 디자인 ROM 설정 + runtime32 OMX 패치)
- `apply_boot35_all.py`: `BeyondXRomSettings` UI를 One UI 9.5 네이티브 스타일로 전면 개편 + 순정 S10 5G 스피커 사운드 보정 완성(**스피커 음질 뚜렷하게 개선.**) + `runtime32/omx` 패치 시도.
- 부작용: 카메라 앱 실행 시 "카메라 앱을 실행하지 못했습니다" 크래시 발생 + 렉 심화.

# Attempt 36 (ART 부트 이미지 / 프리옵트 정리)
- `apply_boot36_art_and_ui.py`: S26 Ultra(ARMv9) 프리빌트 dexpreopt가 Exynos 9820(ARMv8.2) `odrefresh`를 오염시켜 ART가 인터프리터 모드로 떨어지던 문제 제거.

# Attempt 37 (카메라 + 동영상 녹화 + 갤러리 편집 동시 정상화)
- `apply_boot37_vendor.py` + `apply_boot37_system.py`:
  - `/vendor/lib/runtime32/omx/`를 카메라 호환 상태로 복원하고 동영상 인코더용 격리 런타임(`omx_v31`) 분리 적용.
  - TWRP ARM64 `profman`으로 생성한 체크섬 일치 `boot-image.prof`(32,899 핫 메서드) 설치.
  - **카메라, 동영상 녹화, 프로동영상, 갤러리 영상 편집 모두 정상 작동 확인.**

# Attempt 38 (60Hz VSync Phase 수정)
- `apply_boot38a_vendor.py`: 프레임 간격 0ms를 강제하던 잘못된 `debug.sf.early_*`/`late_*` 6줄 제거하여 잠금해제/애니메이션 버벅임 1차 완화.

# Attempt 39 (얼굴 인식 ION 힙 shim v4)
- `apply_boot39_system.py`: `libface_frontimg_shim.so` v4 — Exynos 9820 `/dev/ion` `secure_camera_heap` 물리 연속 DMA 버퍼 할당 구현.
- 얼굴 등록 화면에서 %가 빠르게 올라가는 것 최초 확인, 다만 설정 진입 경로에서 로딩 멈춤 잔존.

# Attempt 40 (ArcSoft 딥러닝 얼굴 인식 엔진 v5 + Qualcomm FastRPC 스텁)
- `apply_boot40_system.py` + `apply_boot40_vendor.py`:
  - 삼성 프리인스톨 32MB ArcSoft 딥러닝 엔진(`libface_recognition.arcsoft.so`) 연동 `libface_frontimg_shim.so` v5 적용.
  - `Samsung Language Core`용 `libcdsprpc.so` 스텁 추가.

# Attempt 41 (얼굴 인식 cancel 핸들링 + SF VSync 재튜닝)
- `apply_boot41_system.py` + `apply_boot41_vendor.py`: `FaceService::cancel()`이 `FACE_ERROR_CANCELED(5)`를 반환하도록 수정해 `BiometricScheduler` 락업 방지 + 60Hz VSync phase duration 튜닝.

# Attempt 42 (FaceunlockFixHidl cancel + AV1 영상 편집 우회)
- `apply_boot42_system.py` + `patch_services_face_cancel.py`: `services.jar` `FaceunlockFixHidl.cancel()` 수정 + `Cat.mp4`(AV1 코덱) 갤러리 기본 편집 지원 + Mali Booster 수정.

# Attempt 43 (얼굴 인식 등록 완료 + AV1 편집 완료)
- `apply_boot43_system.py`: `libface_frontimg_shim.so` 최종 보정으로 얼굴 등록 100% 완료.
- Geekbench 7 싱글 898 / 멀티 2241 / Vulkan 3933.
- 남은 문제: 잠금화면 얼굴 인식 해제 시 `getFeatures` 오류, 배경화면 블러 깨짐 발생.

# Attempt 44 (얼굴 인식 잠금해제 + QSAnimView 패치)
- `patch_services_b44.py`: `HidlToAidlSessionAdapter.getFeatures()` 패치로 **얼굴 인식 잠금해제 완성** + `SystemUI` `QSAnimView` 디버그 호출자 제거.
- 부작용: 잠금화면 PIN/앱 서랍 배경 블러 깨짐 현상 발생(`kawase` 블러 설정 영향).

# Attempt 45 (배경 블러 정상화)
- `ro.hwui.use_vulkan=false` + `SkiaGL` 고정으로 잠금화면 PIN 및 앱 서랍 배경 블러 완벽 복구.
- 얼굴 인식 잠금해제 정상, 철자/문법 검사 정상. 모바일 핫스팟 미작동 확인.

# Attempt 46 (2차 통합 — 핫스팟 + ROM 설정 v2.0 + 코어 UI AOT)
- `build_boot46_artifacts.py`:
  - **모바일 핫스팟(`netd`/테더링) 정상화.**
  - **ROM 설정 v2.0 (24종 기능)** 탑재(8방향 빅스비 리매핑, APK 다운그레이드/서명 불일치 `CorePatch`, 앱 리프레시 방지, 충전 상한/바이패스, SDHMS 완화, HBM 부스트, 구글 포토/게임 스푸핑, 코어 UI AOT 즉시 최적화).
  - 부팅 후 코어 UI `speed` AOT 자동 컴파일(`un1ca_beyondx_perf.sh`) 추가.
  - Geekbench 7 싱글 888 / 멀티 2131 / Vulkan 3954.

# Attempt 47 (부팅 안됨 — One UI 9.5 Beta 3 `S948BXXU7ZZLC` 업그레이드)
- `sync_beta3_files.py` + `build_beta3_jars_apks.py`: 베이스 펌웨어를 Beta 2(`ZZKU`)에서 **One UI 9.5 Beta 3(`S948BXXU7ZZLC / CP4A.261205.010`)**로 업그레이드.
- `services.jar` 메서드 65,535 한계 초과를 `DarManagerService` → `classes6.dex` 분리로 해결.
- 무한 부팅 발생: Beta 3에서 `libprotobuf-cpp-lite-6.33.5.so`가 `libprotobuf-cpp-lite-6.33.5-absl20260526.so`로 변경되면서 기존 Beta 2 `surfaceflinger`가 링크 에러로 종료됨.

# Attempt 48 (One UI 9.5 Beta 3 첫 부팅 성공)
- `apply_boot48_sf_fix.py`: Beta 3 네이티브 `/system/bin/surfaceflinger`에 HWC2 스팸 억제 NOP(`0x54796c`, `0x62533c`) 재적용.
- **One UI 9.5 Beta 3 (`S948BXXU7ZZLC`) `SELinux=Enforcing` 첫 정상 부팅 성공.**

# Attempt 49 (Beta 3 SystemUI 5-DEX 복구 & 보증/케어 수정)
- `fix_beta3_sysui_apk.py`: Beta 3 `SystemUI.apk` 5개 DEX(`classes.dex`~`classes5.dex`) 전부 포함하도록 수정.
- `설정 → 보증 및 케어` 모델 이미지 누락 문제(구 SCPM 토큰 정리) 해결.

# Attempt 50 (Beta 3 S10 5G 컷아웃 복구 & 무선 DeX HDCP 크래시 수정)
- `apply_boot50_cutout_wfd.py` + `patch_beta3_sysui_cutout.py`:
  - Beta 3 `SystemUI.apk`에 S10 5G 우측 알약 컷아웃 패딩 복구.
  - `/system/build.prop`에 `wlan.wfd.hdcp=disable` 추가 → 무선 DeX 연결 시 Qualcomm `qseecom sshdcp2` 크래시("Smart View를 열 수 없어요" 토스트) 해결.

# Attempt 51 (무선 DeX 64비트 SW 인코더 전환 시도)
- `apply_boot51_wfd_ccodec.py`: `/system/lib64/libremotedisplay_wfd.so` (`0x10e1a4`: `tbnz` → `tbz`) 패치로 64비트 `c2.android.avc.encoder` 선택 강제.
- 태블릿 연결은 성공했으나 화면이 검은 화면으로 출력됨.

# Attempt 52 (Beta 3 SecSettings 이식 & 패키지 캐시 꼬임 해결)
- `apply_boot52_settings_wfd.py` + `patch_beta3_secsettings.py`:
  - Beta 3 4-DEX `SecSettings.apk`(+ S10 5G `1440×3040` 해상도 패치) 이식 → 첫 부팅 `"%1$s 시작 중"` 리소스 ID 불일치 해결.
  - `libremotedisplay_wfd.so` `prepend-sps-pps-to-idr-frames` 키 우회로 `c2.android.avc.encoder` `configure()` `-22` 오류 해결(186프레임 인코딩 성공, 1080p CPU 1.8fps 및 검은 화면 잔존).
  - 설정 앱 아이콘/타이틀이 녹음 앱으로 꼬이던 현상 원인(동일 EROFS 타임스탬프로 인한 `/data/system/package_cache` 캐시 미갱신) 해결 및 `build_erofs_images.py` 현재 타임스탬프 적용.

# Attempt 53 (`vendor.img` UI 부드러움 1차 대개편)
- `apply_boot53_vendor_smooth.py`: `/vendor/build.prop` 60Hz SurfaceFlinger VSYNC duration(`10.5ms + 6.1ms = 16.6ms`, `auto_latch_unsignaled=true`, `disable_backpressure=1`) 및 8GB RAM SLMK 튜닝 + `beyondx_smooth_b53.rc` 추가.
- `SystemUI` GPU p50 `10ms → 6ms` 단축 및 렉 대폭 감소.

# Attempt 54 (`vendor.img` Exynos 9820 `schedtune` 브리지 복원)
- `apply_boot54_vendor_schedtune.py`: Android 17 `task_profiles.json`이 Linux 4.14 미지원 `uclamp`만 써서 OS 전체 3,512개 스레드가 루트 `/dev/stune/`(`boost=0`)에 갇혀있던 핵심 원인 발견.
- `/vendor/etc/task_profiles.json` 추가로 `top-app`/`foreground`/`background`/`rt` `schedtune` cgroup 복원.

# Attempt 55 (`vendor.img` Hyper HAL 크로스-SoC 클럭 제한 해제)
- `apply_boot55_vendor_hyper_fix.py`: `/vendor/etc/hyper/config_vendor.json` & `config_chipset.json`에서 S26U용 `GPUMaxFreq`/`CPUMaxFreq` 클램프 무력화 + `GPUMinFreq` `260 MHz` 하한 유지 + `foreground` `schedtune` 균형 조정.

# Attempt 56 (`vendor.img` Mali-G76 `156 MHz` 고정 버그 완전 해결)
- Exynos 9820 Mali 드라이버에서 `dvfs_max_lock -1`이 해제가 아니라 최소 클럭(`156 MHz`)으로 고정시키는 버그(`dvfs_max_lock_status=[1:156000]`) 규명.
- `dvfs_max_lock 0` + `gpu_max_clock 702000`으로 교체하여 풀 클럭 `702 MHz` 해금.
- 실측 결과: `SystemUI` legacy jank `75.88% → 16.90%` (표준 `10.80%`), GPU p99 `4950ms → 18ms` (스톨 0건), Geekbench 7 멀티 `2233` / GPU Vulkan `4233` 달성.
- TWRP 플래시용 ZIP(`BeyondX_OneUI9.5_Beta3_ZZLC_Boot56.zip`, 8.23 GB) 패키징 및 순정 `ArtisanKRNL` `boot_artisan_backup.img` 백업 완료.

# Attempt 57 (일부 수정 — ReBeyond 설정 개편, 시계 초, 충전 상한, zstd, 720p DeX)
- `build_boot57_artifacts.py` + `apply_boot57_rebeyond.py`:
  - ROM 브랜딩 **`ReBeyond ROM` (`ReBeyond.X-9.5`)** 및 **`ReBeyond 설정` / `ReBeyond Settings`** 한/영 전면 다국어화, 가운데 점(`·`) 전부 쉼표(`,`)로 교체, 개발자 옵션 중복(강제 다크/DPI) 제거, 애니메이션 배속 직접 숫자 입력 지원, 하단 문구 `ReBeyond.X-9.5 - One UI 9.5 Beta 3 Port #57` 통일.
  - **충전 상한 커스텀 제한 수정**(`protect_battery=3` → `1` 최대 보호 모드 + `battery_protection_threshold` 실측 `battFullCapacity=85` 확인), **블러 경량화 수정**(`disable_window_blurs` + `accessibility_reduce_transparency` 동시 적용), **HBM 수동 부스트** 기존 밝기/자동밝기 저장·복구 구현.
  - **상단바 시계 초(Second) 표시 완성**(`SystemUI.apk` `QSClockQuickStarHelper` + `QSClockIndicatorView` 훅 → 상단바 `12:31:17` 실시간 초 표시 확인).
  - **무선 DeX 720p30 강제 패치**(`libremotedisplay_wfd.so` `VideoFormats` CEA[5] `1280×720@30fps` 상한 + QHD/HEVC 비활성화).
  - `zram0` 압축 알고리즘 `lz4 → zstd` 전환 및 `foreground` cpuset `0-7` 확장 성공.
- 실측에서 발견된 3가지 잔여 이슈:
  1. Chrome: `AppZygote`만 비활성화했더니 Chrome이 Java 클래스가 없는 `NativeOnlySandboxedProcessService0`을 그대로 호출해 `ClassNotFoundException` 발생 → `ActiveServices.retrieveServiceLocked`에서 `FLAG_NATIVE_SERVICE(0x20)`을 숨기면 Chrome 내장 폴백(`SandboxedProcessService0`)이 발동하는 것 확인.
  2. `beyondx_restart_sysui`: `/system/bin/am`이 쉘 스크립트라 init에서 status 127 종료 → 네이티브 ELF `/system/bin/cmd activity crash --user 0 com.android.systemui`로 교체 필요.
  3. SurfaceFlinger duration을 `16.6ms + 10.5ms`로 늘리자 Mali `4950ms` 스톨 재발 → Boot #56 무스톨 값(`10.5ms + 6.1ms`)으로 원복 필요.


# Attempt 58 (일부 수정 — GPU 무스톨 원복 + 펀치홀/충전/초시계 검증, Chrome·SystemUI 재시작 추가 수정 필요)
- 수정 사항:
  - `vendor.img`: SurfaceFlinger 60Hz VSYNC 예산을 Boot #56 무스톨 값(`late.app=10500000`, `late.sf=6100000`, `early.app=10100000`, `early.sf=6500000`)으로 원복하면서 `zram0=[zstd]` + `foreground cpus=0-7` 유지.
  - `services.jar`: `ActiveServices.retrieveServiceLocked`에서 `FLAG_NATIVE_SERVICE(0x20)` 마스크 제거 시도.
  - `un1ca_beyondx_perf.rc`: `beyondx_restart_sysui`를 `/system/bin/cmd activity crash --user 0 com.android.systemui`로 교체.
- 실측 결과:
  - 부팅 성공(`SELinux=Enforcing`), `gfxinfo` **4950ms GPU 스톨 `0`건** 복구 완료 (`SystemUI` 표준 쟁크 `10.57%`).
  - 충전 상한 커스텀 제한(`mProtectBatteryMode=1`, `battFullCapacity=85`) 및 상태바 시계 초(Second) 실시간 동작 확인.
- 잔여 이슈 2건 발견:
  1. Chrome: `FLAG_NATIVE_SERVICE`를 숨겨 `bindService`가 `false`를 반환했지만 Chrome 내부 `fallback = null`이라 자동 폴백되지 않음.
  2. `beyondx_restart_sysui`: `u:r:shell:s0`에서 `/system/bin/cmd` 직접 `exec`도 status 127 종료 → `/system/bin/sh /system/bin/un1ca_beyondx_perf.sh restart_sysui` 경유 필요.

# Attempt 59 (일부 수정 — SystemUI 즉시 재시작·펀치홀 VI 완전 해결, Chrome SDK_INT 훅 실패)
- 수정 사항:
  - `un1ca_beyondx_perf.rc` + `un1ca_beyondx_perf.sh`: `beyondx_restart_sysui`를 `/system/bin/sh /system/bin/un1ca_beyondx_perf.sh restart_sysui` (`shell_exec`)로 변경.
  - `framework.jar`: `BeyondXFrameworkHooks`로 Chrome 프로세스 시작 시 `Build.VERSION.SDK_INT`를 36으로 리플렉션 스푸핑 시도.
- 실측 결과:
  - 부팅 성공, **고급 재시작 → SystemUI 재시작** 및 **펀치홀 VI 스타일 즉시 재적용** 100% 성공 확인 (SystemUI PID `2580 → 8439` 즉시 리로드, S10 5G 알약 VI 애니메이션 라이브 확인).
  - Chrome: ART 부트 이미지의 `static final int SDK_INT` 리플렉션 변경이 무시되어 여전히 `NativeOnlySandboxedProcessService0` 호출.
  - 해결책 도출: `cmd package query-services` 분석 결과 `NativeOnlySandboxedProcessService0`(`flags=0x2a`)와 `SandboxedProcessService0`(`flags=0xa`)는 패키지·권한·`isolatedProcess`·`useAppZygote`가 100% 동일하고 `FLAG_NATIVE_SERVICE`만 다름 → `ActiveServices.retrieveServiceLocked` 진입부에서 `Intent` 컴포넌트 클래스명을 `.NativeOnlySandboxedProcessService` → `.SandboxedProcessService`로 직접 리다이렉트하기로 결정.

# Attempt 60 (ReBeyond.X-9.5 최종 완성 — Chrome 웹페이지 렌더링 완전 해결 + 9개 항목 전부 완료)
- 수정 사항:
  - `services.jar` (`BeyondXHooks.rewriteNativeServiceIntent` + `ActiveServices.retrieveServiceLocked` 진입 훅): Chrome/WebView가 요청하는 `org.chromium.content.app.NativeOnlySandboxedProcessService*` 인텐트를 `SandboxedProcessService*`로 투명하게 리다이렉트 (Chrome APK 무수정).
  - `BeyondXRomSettings.apk` (ReBeyond Settings v3.0): 하단 문구 `ReBeyond.X-9.5 - One UI 9.5 Beta 3 Port #60` 반영.
- 실측 결과:
  - 부팅 성공 (`SELinux=Enforcing`), `BeyondXHooks` 리다이렉트 로그 및 `com.android.chrome:sandboxed_process0:org.chromium.content.app.SandboxedProcessService0:0` 프로세스 크래시 0건 생존 확인.
  - **Chrome에서 `https://example.com` 웹페이지 정상 렌더링 스크린샷 최종 확인 완료.**
  - ReBeyond 설정(한글/영어, 가운뎃점 0개, 개발자 옵션 중복 제거, 애니메이션 직접 입력, HBM 이전 밝기 자동 복구, 충전 상한, 펀치홀 VI 즉시 리로드, 블러 경량화, 상태바 초시계, SystemUI 즉시 재시작) 전부 실기기 검증 완료.
  - `vendor.img`(`zram0=[zstd]` + `foreground cpus=0-7` + 60Hz 무스톨 SF + Mali `702 MHz`) 및 `libremotedisplay_wfd.so`(무선 DeX 720p30 강제 패치) 포함 최종 TWRP 플래시 가능 ZIP (`ReBeyond.X-9.5_OneUI9.5_Beta3_ZZLC_Boot60.zip`) 패키징 완료.


# Attempt 61 (S26 인터랙티브 배경화면 미리보기 수정 + 순정 S10 5G 기본 배경화면 3종 추가)
- 원인 분석:
  - S26 인터랙티브 배경화면 적용 시 `SpriteWallpaper.apk`(`InfinityProvider.makeThumbnailBitmap`)가 1440x3120 90fps 10-bit HEVC 영상에서 `MediaMetadataRetriever.getFrameAtIndex`로 썸네일을 추출할 때 Exynos 9820 `OMX.Exynos.hevc.dec`가 컬러 포맷 54를 지원하지 않아 `err -1010`으로 실패하면서 잠금화면 검정, 홈화면 회색 미리보기가 발생함.
- 수정 사항:
  - `SpriteWallpaper.apk`(`InfinityProvider.makeThumbnailBitmap` 및 `InfinityWallpaperEngine.getVideoFrame`)에서 프레임 추출 실패 시 `com.samsung.android.wallpaper.res`의 대응 고해상도 정적 리소스(`wallpaper_001~006.webp`)를 폴백 반환하도록 패치.
  - `wallpaper-res.apk`에 순정 S10 5G 기본 배경화면 3종(크라운 실버, 마제스틱 블랙, 로열 골드)을 추가해 추천 목록에 표시되도록 구성.
- 실측 결과:
  - 부팅 성공(`SELinux=Enforcing`), S26 인터랙티브 배경화면의 잠금화면, 홈화면 및 편집 화면 미리보기 정상 표시 확인.
  - `배경화면 변경 -> 추천` 목록에 순정 S10 5G 기본 배경화면 3종 정상 표시 확인.
  - 순정 S10 5G `MultipleWallpaperResource.apk`는 `targetSdkVersion=21`이라 Android 17 패키지 매니저에서 거부됨을 확인.

# Attempt 62 (순정 S10 5G One UI 4.1 13종 잠금화면 멀티팩 1:1 TiltColorController 이식 및 ReBeyond 설정 직접 적용)
- 원인 분석:
  - 순정 S10 5G(One UI 4.1) `MultipleWallpaperResource.apk`(66.8 MB, `com.samsung.android.beyondx.p00.wallpapermulti`) 및 `SystemUI.apk`(`KeyguardImageWallpaper`, `TiltColorController`, `GyroDetector`)를 역분석한 결과, 순정 13종 잠금화면 멀티팩은 삼성 전용 인터럽트 자이로(`0x1002b = 65579`)의 Y축(`values[1]`)만 적분해 수평 이동과 `±30°` 색상 변화(`PathInterpolator(0.17, 0.17, 0.0, 1.0)`) 및 1000ms 기상 애니메이션을 수행함을 확인.
  - 초기 v2.0 프로토타입에서는 `1.055f` 추가 줌과 상하 이동이 들어가 순정과 크롭 및 움직임이 달랐고, Android 11+ 패키지 가시성(`<queries>`) 누락으로 `com.samsung.android.beyondx.p00.wallpapermulti` 조회가 `NameNotFoundException`으로 실패해 썸네일 폴백만 반복 출력되어 순환이 진행되지 않던 문제를 확인.
- 수정 사항:
  - 순정 S10 5G One UI 4.1 `MultipleWallpaperResource.apk`를 `versionCode=30`, `targetSdkVersion=34`로 리패킹 및 서명해 `/system/app/MultipleWallpaperResource/`에 배치.
  - `S10PrismLiveWallpaper.apk` v4.0(`/system/app/S10PrismLiveWallpaper/`)을 순정 `KeyguardImageWallpaper` 및 `TiltColorController` 1:1 로직으로 전면 재작성. 추가 줌 제거(`inScaled=false`, 원본 2560x2560 정중앙 크롭), 상하 이동 완전 제거(`canvas.translate(tx, 0f)`), 커스텀 설정 액티비티 및 `android:settingsActivity` 전면 삭제, `<queries>` 선언 추가, `ACTION_SCREEN_OFF`/`ACTION_SCREEN_ON`/`onVisibilityChanged` 통합 13종 백그라운드 프리로드 순환 구현.
  - `ReBeyond 설정` 최상단(`S10 5G 배경화면 -> S10 5G 잠금화면 멀티팩`)에 갤럭시 테마 스타일 미리보기 시트를 추가하고, `privapp-permissions-com.beyondx.romsettings.xml`에 `SET_WALLPAPER_COMPONENT` 권한을 부여해 `WallpaperManager.setWallpaperComponentWithFlags(FLAG_LOCK)`로 홈 화면을 건드리지 않고 잠금화면에만 즉시 적용되도록 구현(`Port #62`).
- 실측 결과:
  - 부팅 성공(`SELinux=Enforcing`), `ReBeyond 설정` 최상단에서 원탭 적용 시 홈 화면(`InfinityWallpaper`)은 유지되고 잠금화면(`which=0x6`)에만 `S10MultipackTiltService`가 적용됨을 확인.
  - 실기기에서 삼성 인터럽트 자이로 `0x1002b` 활성화 및 화면 끄기/켜기 3회 연속 테스트 시 `wallpaper_5 -> 6 -> 7` 순정 2560x2560 이미지가 오류 없이 즉시 전환되고 정품 비율로 렌더링됨을 확인.

# Attempt 63 (갤럭시 테마 네이티브 S10 5G 멀티팩 Default + Galaxy picks 완전 복원 및 UnifiedWallpaperService 순정 Tilt 이식)
- 원인 분석:
  - 별도 라이브 배경화면 방식(`S10PrismLiveWallpaper.apk`)은 잠금화면 기상 시 `alpha 0 -> 1` 페이드와 별도 프로세스 렌더링으로 간헐적 검정 화면 및 AOD와 잠금화면 전환 시 버벅임을 유발함.
  - 순정 S10 5G 및 One UI 9.5 Beta 3(`ThemeCenter.apk`, `SystemUI.apk`, `SpriteWallpaper.apk`)을 정밀 분석한 결과, One UI 9.5에도 네이티브 멀티팩 구조가 그대로 남아 있음을 확인.
  - `ThemeCenter`는 `wallpaper-res.apk`의 `MULTIPLE=com.samsung.android.beyondx.p00.wallpapermulti:tilt`로 `Default` 팩을, `/system/etc/theme/wallpaper/stub.xml` 및 `GalaxyPick_thumb.jpg`로 `Galaxy picks`를 갤럭시 테마 `내 콘텐츠 -> 배경화면`에 자동 노출함.
  - Android 17 `PackageManagerService`가 `/system/etc/sysconfig/allowed-system-preload-apps.xml`에 없는 프리로드 앱을 스캔에서 제외해 `/system/priv-app/MultipleWallpaperResource`가 무시되던 원인을 확인.
  - One UI 9.5에서 `multipack://...?tilt=true` 잠금화면 렌더링은 `SpriteWallpaper.apk`의 `UnifiedWallpaperService`(`MultipackEngine -> i3.f`)가 담당하며, 이 엔진에 순정 틸트 색상 변화만 빠져 있음을 확인.
- 수정 사항:
  - 별도 `S10PrismLiveWallpaper.apk` 및 `ReBeyond 설정` 임시 메뉴를 전면 제거(`Port #63`).
  - 순정 S10 5G `MultipleWallpaperResource.apk`를 순정 경로 `/system/priv-app/MultipleWallpaperResource/`에 배치하고 `/system/etc/sysconfig/allowed-system-preload-apps.xml`에 화이트리스트 등록.
  - 순정 S10 5G의 `/system/etc/theme/wallpaper/stub.xml`과 `GalaxyPick_thumb.jpg`를 이식해 `Galaxy picks`를 갤럭시 테마에 정식 복원.
  - `SpriteWallpaper.apk`의 `UnifiedWallpaperService` 이미지 엔진(`i3.f`) 및 `SystemUI.apk` `ImageEngine`에 순정 S10 5G 1:1 `TiltColorController`(`BeyondXUnifiedTiltHelper`, 삼성 인터럽트 자이로 `0x1002b`, 수평 이동 전용, `±30°` 색조 변화)를 직접 이식. `DisplayState`가 `ON`이 아닐 때(AOD/화면 꺼짐) 즉시 자이로 중단 및 280ms 기상 지연으로 AOD 전환 버벅임과 검정 화면을 원천 제거.
- 실측 결과:
  - 부팅 성공(`SELinux=Enforcing`), `갤럭시 테마 -> 내 콘텐츠 -> 배경화면`에 `Default`(Multi-pack)와 `Galaxy picks`(Multi-pack) 2종이 순정 S10 5G와 동일하게 표시되고 갤럭시 스토어 다운로드 및 잠금화면 전용 적용 정상 동작 확인.
  - `UnifiedWallpaperService`(`mWpType=3`, `uri=multipack://...?tilt=true`)로 네이티브 전환되며 `BeyondXUnifiedTilt`(`interrupt_gyro=true`) 활성화, 화면 끄기/켜기 자동 순환, 전체화면 AOD 전환 및 홈 화면 유지 정상 확인.

# Attempt 64 (잠금화면 기상 줌아웃 애니메이션 복원 및 부팅 직후 초반 버벅임 최적화)
- 원인 분석:
  - 순정 S10 5G `TiltColorController`는 전체화면 AOD가 아닌 상태(`OFF`, `AOD_WITHOUT_WALLPAPER`)에서 잠금화면(`ON`)으로 기상할 때 `PathInterpolator(0.17, 0.17, 0.0, 1.0)` 곡선으로 `1000ms` 동안 `scale 1.1 -> 1.0`, `hue -30° -> 0°`, `saturation 1.2 -> 1.0` 진입 애니메이션을 수행하고 종료 직후 자이로를 재개하나, Attempt 63에서는 수평 자이로 틸트만 이식되어 진입 줌아웃이 누락됨.
  - 또한 `SpriteWallpaper.apk`의 `i3.f`가 매 프레임 직후 `surface.hwuiDestroy()`를 호출해 60fps 줌아웃 첫 프레임에서 HWUI 재생성 지연을 유발할 수 있었고, `com.samsung.android.wallpaper.live` 패키지 자체가 `run-from-apk`(미컴파일) 상태여서 프레임 준비 시간이 620ms 이상 소요됨.
  - 부팅 직후 실측 프로파일링 결과 잠금 해제(`USER_UNLOCKED`) 후 60초 동안 348개 프로세스가 동시에 기동되며 CPU idle `4%`, I/O wait `186%`, `kswapd0 48%`까지 치솟았고, 백그라운드 `BOOT_COMPLETED` 리시버와 포그라운드 서비스(`spay`, `routines`, `rubin` 등)가 빅 코어(6-7)까지 점유하면서 UI 버벅임을 유발함.
  - 기존 `un1ca_beyondx_perf.sh`도 플래시 직후 12초 만에 26개 대형 앱을 `-f`로 강제 재컴파일하며 `dex2oat-cpu-set` 미지정으로 빅 코어까지 점유했고, `un1ca_beyondx_perf.rc`에 SELinux `Permission denied`가 발생하는 6개 노드가 남아 있었음.
- 수정 사항:
  - `SpriteWallpaper.apk`(`i3/BeyondXUnifiedTiltHelper.java` + `i3/f.smali` 5개 훅): `onDisplayStateChanged(newState, oldState)` 양쪽 상태를 모두 전달해 `OFF`/`AOD_WITHOUT_WALLPAPER` 진입 시 `1.1x / -30° / 1.2`를 사전 배치(화면 켜질 때 튐 현상 방지)하고 `ON` + `visible=true` 시점에 순정 1000ms 줌아웃 애니메이션(`alpha=255` 유지로 검정 깜빡임 없음) 실행 후 수평 자이로 자동 재개. `AOD_WITH_WALLPAPER` 전환 시에는 줌아웃을 스킵하고 1.0x 유지. `isTiltActive()` 가드로 틸트 활성 중 `surface.hwuiDestroy()` 스킵.
  - `/system/build.prop`: `dalvik.vm.dex2oat-cpu-set=0,1,2,3`, `dalvik.vm.dex2oat-threads=4`, `dalvik.vm.background-dex2oat-cpu-set=0,1,2`, `dalvik.vm.background-dex2oat-threads=2` 추가로 컴파일 작업이 미드/빅 코어(4-7)를 침범하지 못하도록 격리.
  - `/system/etc/init/un1ca_beyondx_perf.rc` & `/system/bin/un1ca_beyondx_perf.sh`: `post-fs-data` 단계부터 UFS `read_ahead_kb=128` 조기 적용, SELinux 거부 노드 제거, 부팅 후 70초 **Early-Boot Storm Shield**(`debug.beyondx.early_boot_shield=1`: `background`/`system-background` `0-1`, `foreground` `0-5`, `top-app` `0-7` + `boost=35`로 빅 코어 6-7을 UI에 독점 보장 후 70초 뒤 `0`으로 자동 복원) 추가.
  - Core UI AOT 목록에 `com.samsung.android.wallpaper.live`를 추가하고, `auto` 모드에서는 70초 실드 해제 이후 `renice 19`로 미컴파일/변경된 앱만 증분 컴파일하도록 개선(`BeyondXRomSettings.apk` `Port #64`).
- 실측 결과:
  - 부팅 성공(`SELinux=Enforcing`, `boot_completed` 27초), Early-Boot Storm Shield 진입(`shield=1`, `fg=0-5`, `bg=0-1`, `boost=35`) 및 70초 후 자동 복귀(`shield=0`, `fg=0-7`, `bg=0-2`, `boost=30`) 100% 확인.
  - 잠금 해제 직후 CPU idle `4% -> 75%`, I/O wait `186% -> 21%`로 초반 병목 대폭 완화, `com.samsung.android.wallpaper.live` `status=speed` 적용 및 증분 AOT 1.7초 완료 확인.
  - AOD 끔(`OFF -> ON`, 1002ms) 및 시계만 AOD(`AOD_WITHOUT_WALLPAPER -> ON`, 1008ms) 기상 시 `1.1x -> 1.0x` 줌아웃 + 색상 복원 정상 동작(스크린샷 전/후 비교 확인), 전체화면 AOD(`AOD_WITH_WALLPAPER -> ON`)에서는 줌아웃 스킵 및 틸트 재개 정상 동작 확인.

# Attempt 65 (자체 빌드 커스텀 커널 ReBeyondKRNL-v1.0 제작, CPU/GPU 안전 오버클럭 및 vendor 프로파일 연동)
- 사전 작업:
  - TWRP에서 실기기 원본 `boot`, `dtb`, `dtbo` 3종 파티션을 `kernel_backup/`으로 전량 백업 및 SHA-256 검증 완료.
  - 한국판 `SM-G977N` 원본 `dtbo`에는 Mali 오버라이드가 없고 `dtb`가 GPU DVFS를 전담함을 확인해 `dtbo`는 순정 그대로 보존하고 `boot.img` + `dtb.img`만 교체하는 안전 전략 확정.
  - C드라이브를 사용하지 않고 D드라이브 전용 리눅스 `ext4` 루프 이미지(`kernel_ext4.img`)에 `Android-Artisan/android_kernel_samsung_exynos9820` OpenELA `4.14.356` 소스 및 공식 AOSP Clang 20(`clang-r547379`) 툴체인 구축.
- 커널 패치 및 빌드(`patch_rebeyond_kernel.py` + `build_rebeyond_kernel.py`):
  - Exynos 9820 CPU(`exynos-acme.c`, `exynos_tmu.c`) 및 Mali-G76 MP12 GPU(`fvmap.c`, `vclk.c`, `cmucal`, `acpm_dvfs`, `exynos9820-mali_tables.dtsi`) DVFS 확장 패치 12종 적용.
  - 안전성 최우선 튜닝: `cpu_undervolt = 0`으로 순정 삼성 ASV 전압 100% 유지, 유휴 최소 클럭 순정 유지(`442/507 MHz`), CPU 안전 OC 상한 `2002 / 2400 / 2808 MHz`, `TRANSITION_LATENCY 5ms -> 2ms` 단축.
  - Mali-G76 MP12 안전 OC `806 MHz`(+14.8%, `156 ~ 806 MHz` 13단계) 적용 및 GPU 고부하 시 빅 코어를 `1.82 GHz`로 제한하던 `cpu_big_max_freq` 족쇄 제거(`0`).
  - `CONFIG_EROFS_FS_PCPU_KTHREAD=y`(8코어 병렬 EROFS `lz4` 압축 해제), `CONFIG_HZ_300=y`, 클린 비-KSU 빌드(`CONFIG_KSU` 미포함), `kernel/sched/tune.c` UI 컴포지터(`surfaceflinger`, `ndroid.systemui`, `id.app.launcher`, `RenderThread`, `composer@2.2-se`) 정밀 `boost=40` 적용.
  - Clang 20 ThinLTO로 `Image`(50.40 MB) 및 `exynos9820.dtb`(233 KB) 컴파일 후 실기기 원본 램디스크(692,285 bytes)를 그대로 결합해 `boot_rebeyond_v1.img` + `dtb_rebeyond_v1.img` 생성.
- 1차 부팅 진단 및 즉시 수정(`apply_boot65_vendor_oc.py`):
  - 첫 부팅 21초 만에 `4.14.356-openela-rc1-ReBeyondKRNL-v1.0+` 정상 부팅(`SELinux=Enforcing`, EROFS 워커 8개, CPU `2002/2400/2808 MHz` 해금).
  - 초기 `mali_tables.dtsi` 최상단 행(`858000`)이 `gpu_max_clock(806000)`보다 커 `gpex_clock`이 테이블을 역순으로 뒤집던 버그를 즉시 수정(`806000` 일치)하고, `vendor/etc/init/beyondx_smooth_b53.rc`가 `scaling_max_freq`를 순정 값으로 고정하던 부분을 `perf_mode` 0/1/2(절전 `1.74/1.90/2.08 + 572`, 균형 순정 `1.95/2.31/2.73 + 702`, 고성능 OC `2.00/2.40/2.81 + 806`)와 정식 연동해 `dtb.img` + `vendor.img` 재플래시.
- 실측 결과:
  - 부팅 성공(`SELinux=Enforcing`, `boot_completed` 21초), 커널 로그 G3D 오류/어설션/Oops 0건.
  - 고성능 프로파일(`perf_mode=2`)에서 CPU `2002 / 2400 / 2808 MHz` 및 Mali-G76 MP12 `dvfs_table` `156 ~ 806 MHz`(`gpu_max_clock=806000`, `dvfs_max_lock=-1`) 정상 해금 및 안정 구동 확인.
  - 사용자 실측 벤치마크(Geekbench 7): GPU Vulkan은 `4690`점으로 역대 최고 기록을 달성했으나(기존 최고 4233, 평소 ~3950), CPU 싱글 `870` / 멀티 `2176`에 머무는 현상 확인.

# Attempt 66 (ReBeyondKRNL-v1.1 CPU 쓰로틀링 해제 및 4단계 성능 프로파일 최고성능 3.016 GHz / 858 MHz 신설)
- 원인 정밀 분석(Boot #65 실기기 텔레메트리):
  - `time_in_state` 및 `dmesg` 분석 결과 벤치마크 도중 빅 코어(`cpu6`)가 `2.47 ~ 2.53 GHz` 구간에 285초 이상 묶여 있었음을 확인.
  - 3중 CPU 쓰로틀링 원인 식별: `cpu_undervolt=0` 상태에서 `s2mps19_buck_ocp_irq: BUCK[4] OCP IRQ` 10회 발동, `exynos-ocp`의 `release-threshold=53%`가 100% 벤치마크 부하에서 OCP 해제를 차단, `exynos_hiu` 전력 예산(`sw-pbl=0x57`) 및 `BIG_THERMAL` `55/83°C`가 M4 코어를 조기 감속.
- 커널 개선(`ReBeyondKRNL-v1.1`, `patch_rebeyond_kernel.py` + `build_rebeyond_kernel.py`):
  - CPU 완만한 언더볼트 `-25 mV`(`cpu_undervolt = 25000`) 적용으로 `BUCK4` 과전류 및 발열 약 7% 절감, SRAM 최대 클럭 해금(`CL0 2106 MHz` / `CL1 2400 MHz` / `CL2 3016 MHz`).
  - `exynos9820.dts` 쓰로틀링 완화: `exynos_hiu` `sw-pbl` `0x57 -> 0x79`, `exynos-ocp` `release-threshold` `53 -> 95`, `BIG`/`MID` 패시브 서멀 `switch_on/control_temp` `55/83°C -> 65/90°C` 상향(하드웨어 보호용 크리티컬 `95 ~ 115°C`는 순정 100% 유지).
  - Mali-G76 MP12 GPU 테이블 `156 ~ 858 MHz` 14단계 확장(`gpu_max_clock = 858000` 일치, `cpu_big_max_freq = 0`).
- 4단계 성능 프로파일 및 UI 통합(`apply_boot65_vendor_oc.py` + `apply_boot64_zoom_perf.py` + `BeyondXRomSettings.apk` Port #66):
  - 기존 `고성능(perf_mode=2)`(`2002 / 2400 / 2808 MHz` + GPU `806 MHz`)은 그대로 유지하고, 4번째 단계 `최고성능 (최대 OC)` / `Ultimate (Max OC)`(`perf_mode=3`, CPU `2106 / 2400 / 3016 MHz` + GPU `858 MHz`, `dvfs_max_lock=0`, `min_lock=377000`, `top-app boost=35`) 신설.
  - `un1ca_beyondx_perf.rc`의 `sdhms_relax=1`이 `dvfs_max_lock`을 `702000`으로 되돌리던 충돌 제거.
- 실측 결과:
  - `ReBeyondKRNL-v1.1`(`boot` + `dtb` + `vendor` + `system`) 정상 부팅(`SELinux=Enforcing`, 21초 부팅, 커널/G3D 오류 0건).
  - `고성능`(`2002/2400/2808 MHz`, GPU `806 MHz`)과 `최고성능`(`2106/2400/3016 MHz`, GPU `858 MHz`, `dvfs_max_lock=-1`) 실시간 전환 및 ReBeyond 설정 4단계 UI 정상 동작 확인.
  - 사용자 실측 벤치마크(Geekbench 7): 고성능 싱글 `885` / 멀티 `2209` / Vulkan `4632`, 최고성능 싱글 `883` / 멀티 `2090` / Vulkan `4909`(역대 최고점, GPU `858 MHz` 완전 안정).

# Attempt 67 (ReBeyondKRNL-v1.2 ~ v1.4 부트로더 ECT 서멀 덮어쓰기 원인 규명 및 균형 PID 튜닝)
- 원인 정밀 분석(실기기 1/2/8코어 부하 테스트 + `/proc/last_kmsg`):
  - `exynos_tmu.c`의 `exynos_tmu_parse_ect()`가 부팅 시 삼성 부트로더 순정 ECT(`PIDTM`) 테이블(`BIG: 60/83°C, sustainable_power=1000 mW`, `MID: 60/83°C, sustainable_power=500 mW`)로 DTS 서멀 설정을 100% 덮어쓰고 있었음을 확인. 이로 인해 `최고성능` 8코어 부하에서 `cpu6`가 2초 만에 `1.14 GHz`까지 추락하던 현상 규명.
  - `v1.2`/`v1.3` 시험 빌드에서 `sustainable_power=6000~6500 mW`만 올리고 `k_po=120`을 그대로 두자, `114°C`에서도 PID 출력이 `+3120 mW`로 제동이 걸리지 않아 `115°C` 하드웨어 보호 컷오프(`PIN_RESET`)가 발동함을 수학적으로 규명.
- 최종 수정(`ReBeyondKRNL-v1.4` + `vendor.img` Profile 3 `2.912 GHz`):
  - `exynos-acme.c`: `cpu_undervolt = 0`으로 순정 삼성 ASV 전압 100% 복구.
  - `exynos9820.dts`: `exynos_hiu` `sw-pbl=0x79` 유지, `exynos-ocp` `release-threshold=75`(1코어 50% 부하 시 즉시 해제, 2코어 100% 부하 시 PMIC 과전류 보호 유지).
  - `exynos_tmu.c`: ECT 파싱 직후 `BIG`(`70/88°C`, `sustainable_power=1800 mW`, `k_pu=180`, `k_po=300`) 및 `MID`(`70/88°C`, `sustainable_power=1000 mW`, `k_pu=100`, `k_po=180`) 균형 PID 적용(`94°C`에서 `0 mW` 완전 제동으로 `115°C` 컷오프 원천 차단).
  - `vendor.img`: `최고성능(perf_mode=3)` CPU `2106 / 2400 / 2912 MHz` + GPU `858 MHz` 적용.
- 실측 결과:
  - `ReBeyondKRNL-v1.4` 부팅 성공(`SELinux=Enforcing`), 1코어 / 2코어 / 8코어 연속 풀로드 스트레스 테스트 100% 무리셋 통과 확인.
  - 사용자 실측 벤치마크(Geekbench 7): 고성능 싱글 `935` / 멀티 `2265` / Vulkan `4637`, 최고성능 싱글 `928` / 멀티 `2253` / Vulkan `4853` 기록.

# Attempt 68 (AOD 4단계 자동 밝기 복구, AOD 배터리 컷아웃 정렬, 멀티팩 줌인 깜빡임 제거 및 잠금화면 블러 GPU 최적화)
- 원인 정밀 분석:
  1. AOD 과밝기 고정: `SEC_FLOATING_FEATURE_LCD_CONFIG_AOD_FULLSCREEN=1` 활성화 시 `AODService_v80.apk`의 `BrightnessManager.l()`이 `true`를 반환해 S26 Ultra 전용 연속 히스테리시스 모드로 진입했고, `SemContextMonitor`가 S10 5G 센서허브가 지원하지 않는 `(9, -2, -2)` 속성을 전송하면서 `mCurrentPlatformBrightness`가 `-1`로 영구 고착되어 패널이 `HLPM 60nit` 최대 밝기에 묶여 있었음. S10 5G 커널 패널 테이블(`s6e3ha9_beyondx_a3_s0_panel_aod_dimming.h`)은 `<40 -> 2nit`, `<71 -> 10nit`, `<94 -> 30nit`, `>=94 -> 60nit`의 4단계 LPM 밝기를 사용함.
  2. AOD 배터리 아이콘 컷아웃 침범: `AODService_v80.apk`의 `Laod/qf2;->a()`(`FaceWidgetStatusBarBatteryController`)가 `common_statusbar_battery_container` 너비를 `455px`(`aod_battery_status_bar_container_width`)로 고정한 상태에서 잠금화면 `marginEnd=467px`을 적용하면서 내부 뷰 폭이 0으로 찌그러져 배터리 아이콘이 `x=985..1090` 우측 알약 컷아웃 영역으로 밀려 짤림.
  3. 잠금화면 및 AOD 전환 버벅임: `dumpsys SurfaceFlinger` 실측 결과 잠금화면(`VRI-NotificationShade`)이 매 프레임 4개의 윈도우 블러 영역(좌/우 단축키 `300`, 유리 시계 `200`, Now Bar `300`)을 동시 렌더링하며 Mali-G76 MP12 GPU 프레임 시간을 `35~84ms`까지 끌어올리고 있었음.
  4. 멀티팩 기상 줌인 깜빡임: 화면 소등(`OFF` / `AOD_WITHOUT_WALLPAPER`) 시 `1.1x` 사전 상태만 메모리에 기록하고 실제 숨겨진 Surface 버퍼를 미리 그리지 않아, 기상 첫 프레임에 `1.0x` 잔상이 보인 뒤 `1.1x`로 튀어 잠깐 줌인되는 깜빡임이 간헐적으로 발생함.
  5. Now Bar 색상 분석: 잠금화면 Now Brief 카드(`늦은 밤 브리핑` / `깊은 밤이에요`)는 One UI 9.5 순정 시간대별 보라색 야간 그라데이션과 초박형 유리 블러(`preset=116`) 조합이며, 일반 AOD에서는 순정 코드(`facewidget/presentation/a.q()`)가 `#FF2B2B2B` 회색 배경을 고정 사용하는데 기존 AOD `60nit` 고정 버그로 인해 지나치게 밝게 떠 보이던 현상임을 확인함.
- 수정 사항(`patch_b68_aod_blur.py`, `apply_boot68_aod_blur.py`, `BeyondXUnifiedTiltHelper.java`):
  - `AODService_v80.apk`: `BrightnessManager.l()`을 `false`로 패치해 전체화면 AOD는 유지하면서 S10 5G 네이티브 4단계 LPM 밝기 및 센서허브 `CarryingDetection(11,0)`을 복원하고, `Laod/a2;->l()` 밝기 매핑 테이블을 S10 5G 커널 임계치 `{ 10, 55, 82, 120 }`으로 교체함. `AODLightSensorModel` 진입 시 `TCS3701` 조도 센서 1회성 측정을 활성화해 AOD 진입 직후 즉시 주변 밝기를 반영한 뒤 자동 해제되도록 구성함.
  - `AODService_v80.apk`: `Laod/qf2;->a()`의 `common_statusbar_battery_container` 너비를 `MATCH_PARENT(-1)`로 변경해 잠금화면과 동일한 `marginEnd=467px` 정렬이 정상 적용되도록 수정함.
  - `framework.jar`(`SemBlurInfo$Builder.setRadius`): `BLUR_MODE_WINDOW(0)` 블러 반경 상한을 기본 `100`, ReBeyond 설정 `블러 경량화`(`persist.sys.rebeyond.light_blur`) 활성화 시 `48`로 제한해 유리 질감을 유지하면서 Mali GPU 블러 패스를 대폭 축소함.
  - `SpriteWallpaper.apk`(`BeyondXUnifiedTiltHelper.java`): `OFF` 및 `AOD_WITHOUT_WALLPAPER` 진입 시 즉시 `1.1x / -30° / 1.2` 상태로 숨겨진 Surface 프론트 버퍼를 강제 사전 렌더링(`redrawCachedFrameForce`)하고, 기상 진입 애니메이션 시작 전까지 `1.1x` 고정 및 메인 루퍼 동기 실행으로 `1.0x -> 1.1x` 깜빡임을 원천 차단함.
- 실측 결과:
  - 부팅 성공(`SELinux=Enforcing`), `AODService_v80.apk`에서 `isHysteresis: false`, 진입 50ms 내 `TCS3701` 1회성 조도 측정 -> `NitMode[10NIT]`(`brightness=0.216`) 전환 및 자동 센서 해제, 이후 센서허브 `CarryingDetection(11,0)` 이벤트(`REASON_SEMCONTEXT_BRIGHTNESS_CHANGE`) 실시간 수신 확인.
  - 일반 AOD 및 전체화면 AOD 양쪽 모두 배터리 아이콘 우측 끝이 `973px`(`868..973`)로 잠금화면과 1px 오차 없이 일치하며 알약 컷아웃을 완전히 회피함을 실기기 스크린샷과 뷰 계층으로 검증함.
  - `SurfaceFlinger` `Blur Regions` 4개 영역 모두 `blur=100` 상한 적용 및 `50th gpu percentile` `35~84ms -> 2ms` 단축 확인.
  - `BeyondXUnifiedTilt` 연속 기상 테스트에서 `1.1 -> 1.0` 1000ms 줌아웃 애니메이션과 자이로 복귀 정상 동작 확인.

# Attempt 69 (ReBeyondKRNL-v1.5 ~ v1.6 최종 오버클럭 완성, 최고성능 프로파일 유휴 발열 제거 및 D드라이브 용량 정리)
- 사전 작업:
  - D드라이브 구형 임시 빌드 파일(Boot #60 ZIP, Beta 3 원본 압축해제본, `b57..b68` 작업 폴더 등) 정리로 여유 공간 `10.52 GB -> 34.56 GB` 확보.
- 원인 정밀 분석(`v1.4` 1/2/8코어 텔레메트리 및 `v1.5` 2코어 리셋 규명):
  - `v1.4` 실측에서 최고성능(`perf_mode=3`, 928 / 2253)이 고성능(`perf_mode=2`, 935 / 2265)보다 소폭 낮았던 원인은 `exynos_tmu` `BIG 1800mW / MID 1000mW` (`88°C`) 제약으로 8코어 부하 5초 만에 `MID`가 `1.222 GHz`, `BIG`가 `1.248 GHz`까지 하락한 점, `gpu_temp_throttling[0]`이 `806 MHz`로 묶여 있던 점, 그리고 `perf_mode=3`의 `down_rate_limit_us=60ms` 및 `gpu_min_clock=377MHz`가 벤치마크 사이 공회전 발열을 유발한 점임을 확인함.
  - 중간 시험 빌드 `v1.5`에서 `exynos-acme.c`의 `cpu_undervolt=18750`을 적용했을 때 2코어 빅코어 풀로드 1초 만에 리셋이 발생했고, 코드 추적 결과 해당 변수가 실제 ACPM PMIC 전압을 낮추는 것이 아니라 IPA 전력 계산표(`dev_pm_opp`)에서만 값을 빼서 실전압은 순정 그대로인 채 전력 소비를 과소평가하게 만들고 있었음을 규명함.
- 최종 수정(`ReBeyondKRNL-v1.6` + `vendor.img` `beyondx_smooth_b53.rc`):
  - `exynos-acme.c`: `cpu_undervolt = 0`으로 순정 ASV 전압과 정직한 IPA 전력 모델 유지.
  - `exynos9820.dts`: `exynos_hiu` `sw-pbl=0x79`, `exynos-ocp` `release-threshold=75` 유지.
  - `exynos_tmu.c`: `BIG`(`72/89°C`, `sustainable_power=2400 mW`, `k_pu=220`, `k_po=360`) 및 `MID`(`72/89°C`, `sustainable_power=1400 mW`, `k_pu=140`, `k_po=220`) 최종 스윗스팟 PID 적용(`v1.4` 대비 지속 전력 +33~40%, 약 `95.5°C`에서 `0 mW` 완전 제동으로 `115°C` 하드웨어 컷오프까지 `19.5°C` 안전 마진 확보).
  - `exynos9820-mali_common.dtsi`: `gpu_temp_throttling` 1단계를 `806 MHz -> 858 MHz`로 상향(`858 / 806 / 754 / 702 / 572 / 325 MHz`).
  - `vendor.img`: `perf_mode=3`(최고성능)에서 `down_rate_limit_us 60ms -> 20ms`, `gpu_min_clock 377 -> 260 MHz`, `top-app boost 30 / foreground boost 15`로 유휴 예열 제거 및 프로파일 전환 시 `schedutil` 설정값 깔끔한 초기화 추가.
- 실측 결과:
  - `ReBeyondKRNL-v1.6` (`boot` + `dtb` + `vendor`) 부팅 성공(`SELinux=Enforcing`, 45초 부팅).
  - 연속 1코어(8초, `2.912 -> 2.808 GHz`) + 2코어 빅코어(8초, `2.60 -> 2.47 GHz` 안정 유지) + 8코어 풀로드(12초, `MID 2.31~2.40 GHz` 끝까지 유지 — 기존 `1.222 GHz` 대비 약 +1000 MHz 향상, `BIG 1.56~1.98 GHz`) 스트레스 테스트 100% 무리셋 통과 확인.
  - 사용자 실측 벤치마크(Geekbench 7, 최고성능): 1차(최초 잠금 해제 직후) 싱글 `930` / 멀티 `2208` / Vulkan `4833`, 2차(부팅 3시간 후 안정화 상태) 싱글 `942` / 멀티 `2304`로 역대 최고 CPU 점수 경신 확인.

# Attempt 70 (ReBeyond 설정 앱 tribalfs/oneui-design + SESL9 전면 리디자인 및 About 크레딧 화면 추가)
- 수정 사항(`tools/beyondx_rom_settings/` Gradle 프로젝트 전환, `apply_boot70_settings.py`):
  - 기존 수동 UI 기반 `BeyondXRomSettings.apk`를 `tribalfs/oneui-design:0.9.20+oneui8` 및 `sesl9`(One UI 9) 최소 의존성 Gradle 프로젝트로 전면 재작성함. 불필요한 전이 의존성(GMS, Firebase, MLKit, ZXing, CameraX, Compose 중복 모듈)을 전부 제외하고 R8(`minifyEnabled=true`, `shrinkResources=true`)으로 코드 및 리소스를 최적화함(`5.23 MB`, 플랫폼 키 서명).
  - 메인 설정 화면(`RomSettingsActivity` + `RomSettingsFragment`): `ToolbarLayout` 루트 + `RoundedFrameLayout` + `PreferenceScreen`(`PreferenceCategory`, `SwitchPreferenceCompat`, `Preference`, SESL9 하단 유리 블러 `AlertDialog`) 구조로 모든 18개 기존 설정과 `persist.sys.rebeyond.light_blur` 연동을 1:1 이식함.
  - 하단 `ReBeyond 정보`(`About ReBeyond`) 항목 신설 및 `AboutReBeyondActivity` 추가: 기존 하단 버전 문구(`ReBeyond.X-9.5 - One UI 9.5 Beta 3 Port #70`)를 About 화면 헤더로 이동하고, 라이선스(GPLv3), ReBeyond 설정 디자인(`tribalfs/oneui-design`), ROM 전체 크레딧(ArtisanROM, Creeeeger, ExtremeROM, UN1CA, Samsung Electronics, TWRP Team) 및 하단 GitHub 버튼(`https://github.com/dlawoals2713/ReBeyond-9.5`)을 구성함.
- 실측 결과:
  - Boot #70 `system.img`(`6.51 GB`) 플래시 및 부팅 성공(`SELinux=Enforcing`, `ReBeyondKRNL-v1.6`, `versionCode=4`, `android.uid.system`).
  - 실기기 스크린샷으로 `ToolbarLayout` 확장 헤더, SESL9 카드/스위치/파란색 요약 텍스트, SESL9 블러 하단 다이얼로그, 하단 `ReBeyond 정보` 항목 및 `AboutReBeyondActivity` 정상 렌더링 및 크래시 0건 검증 완료.

# Attempt 71 (불필요 앱 정리 + 극한 최적화)
- S10 5G 하드웨어에 없는 기능 APK 14종 제거(UWB/DigitalKey/CarKey, S-Pen, eSIM/Euicc, Samsung FOTA/Beta/Telemetry 등, 약 103MB 디스크, 380MB 이상 RAM). Link to Windows, SmartThings, Bixby 음성 호출, Galaxy AI, Now Brief, 보안 폴더, 카메라, 얼굴 인식, S10 5G 멀티팩은 유지.
- 문제: 이후 Mali-G76 SHAREABILITY_FAULT에서 ITMON, CLUSTER0_WDTRESET 커널 패닉 발생. 또 커널 패닉, GPU 쪽 코드 고쳐서 재시도.

# Attempt 72 (안정성 수정 + 잠금 해제 후 렉 수정)
- Mali highspeed_delay, highspeed_clock, dvfs_period=10 같은 공격적 설정 제거하고 순정 governor 4 램프(dvfs_period=16)로 복원.
- early_boot_shield=1이 SELinux에 걸려 백그라운드가 2코어에 갇히던 문제 제거, cpuset 정리(background 0-3, foreground 0-5, top-app 0-7).
- 부팅 후 dex2oat 폭풍 제거. KnoxGuard 앱과 관련 권한 XML 제거(usap64 SIGABRT 루프 해결).

# Attempt 73 (KnoxGuard30 비활성화)
- services.jar의 KnoxGuard30Service를 비활성화해 knox.kg.state=Error 및 "기기 제공 회사에 의해 기기가 잠겼습니다" 문구, AVC 거부, wakelock 제거.
- use_compaction=false 고정(부팅 후 CPU 106% 점유하던 CachedAppOptimizer zRAM 스래싱 제거).

# Attempt 74 (저지연 파이프라인 시도 + 데드 APK 43종 정리)
- SurfaceFlinger 더블 버퍼, HWUI Vulkan, RenderEngine GLES, zRAM lz4 전환, 프라이버시 디스플레이 제거, 데드 APK 43종 제거(약 189MB, RAM 550MB 이상).
- 문제: HWUI Vulkan에서 SystemUI Vulkan fence 4950ms 타임아웃 발생. 다음에서 Vulkan 되돌림.

# Attempt 75 (안정성 + VRR 수정)
- HWUI를 SkiaGL로 되돌리고 최고성능 GPU를 858MHz에서 806MHz로 제한(SHAREABILITY_FAULT, TRANSLATION_FAULT 패닉 제거).
- S26U 120Hz PassiveMode 끄기(persist.sys.sf.hs_mode=0), max_frame_buffer_acquired_buffers=3 복원.
- SecSettings의 프라이버시 디스플레이 숨김(설정 진입 시 튕김은 이후 수정).

# Attempt 76 (터치 지연 3~4프레임 목표 + *#0*# 복구)
- 순정 One UI 4.1 및 ExtremeROM과 같은 SurfaceFlinger 설정(disable_backpressure=1, latch_unsignaled=1, 1ms 위상 오프셋)으로 터치 반응 4프레임까지 단축(실측 0프레임 터치 후 4프레임 반응).
- *#0*# HwModuleTest 실행 복구. 이후 비교 기준이 되는 기준 부팅.

# Attempt 77 (최근 앱/홈 전환, AOD 끊김 개선 시도)
- SpriteWallpaper, SecLauncher, SystemUI가 AOD와 전환 중 restricted cpuset(0-2 little 코어)에 갇히는 문제를 확인하고 restricted/cpus 0-7로 확장.
- 문제: 큰 코어까지 열리면서 발열, 전력 회귀 발생. 롤백 필요.

# Attempt 78 (77 롤백 + 멀티팩 전체 해상도 틸트 + RAM 캐시 상한)
- HyPer 설정 파일을 Attempt 70 순정으로 복원(SurfaceFlinger가 2초마다 SF_GPU_MINLOCK 갱신하여 GPU 572MHz, MIF 1.35GHz 상시 고정되던 문제 제거).
- restricted/cpus, foreground prefer_perf 변경 되돌림. 멀티팩 틸트를 전체 해상도로 수정. 8GB RAM 캐시 프로세스 상한 설정.
- zRAM은 lz4 유지.

# Attempt 79 (일반 AOD, 전체화면 AOD 전환 부드럽게)
- SpriteWallpaper: 무손실 뷰포트 크롭(다운스케일 없음), GPU 상주 HARDWARE 비트맵으로 60~103ms 스왑 지연 제거, 일반 AOD 스왑을 600ms 뒤로 미룸.
- AODService: ClockAreaChangedCallback 중복 호출 방지.
- 당시 전체화면 AOD 복귀 시 TransitionEngine을 우회했는데, 이후 Attempt 82에서 되돌림.

# Attempt 80 (AOD 마무리 보정)
- drawWithTilt가 원본 2560x2560 비트맵을 매번 올리던 버그 수정(스왑마다 49.5ms 텍스처 업로드 제거).
- 줌 아웃 애니메이션 꼬리 구간을 0.985에서 정리해 ClockBlurManager와 겹치던 430ms 제거.

# Attempt 81 (AOD 전환 중 Binder 동기 호출 제거)
- AODManagerService.writeAODCommand가 SystemUI 메인 스레드를 57~65ms 막던 문제 확인. writeAODCommandInternal을 mAODLogHandler에서 비동기 실행하도록 수정.

# Attempt 82 (전체화면 AOD 전환 효과 복구 + 스케줄링)
- TransitionEngine을 다시 살려 전체화면 AOD에서 잠금화면으로 갈 때 순정 크로스페이드 복구(79의 우회로 효과가 사라졌던 문제 수정).
- services.jar: SystemUI와 배경화면 프로세스가 schedtune foreground에서 대기하거나 restricted cpuset으로 밀리는 문제를 OomAdjuster 콜백에서 보정.

# Attempt 83~86 (잠금화면, AOD 전환 미세 조정)
- 잠금화면 줌 아웃, 이전 배경 잔상, 전환 시 끊김에 대한 반복 보정과 실기 확인. 상세 기록은 보강 예정.

# Attempt 87 (AOD 번인 방지 + 얼굴 추가 등록 수정)
- AODService BrightnessManager.k(isBrightEnoughToMove)가 밝기 95 이하에서 위치 이동을 건너뛰어 시계, 알림, 배터리가 밤새 고정되던 문제 수정. 이제 모든 밝기에서 번인 방지 이동 수행.
- services.jar: 얼굴 인식 설정의 "인식률 향상을 위해 내 얼굴 추가로 등록" 작동하지 않던 문제 수정(maxEnrollmentsPerUser를 2 이상으로 보정, "Reached enrollment limit" 제거).

# Attempt 88 (자동 AOD 복구)
- AOD 설정이 자동일 때 항상 켜져 있던 문제 수정. OVER_TURN_DURATION이 0을 넘기던 버그 수정, dispatchAutoOnOff 추가.
- S26U와 같은 동작 구현: 화면 아래로 뒤집으면 3초 확인 후 AOD 꺼짐, 주머니나 가려짐 감지 시 AOD 꺼짐, 주변 밝기 반영. 실기에서 밝기 감소와 꺼짐 확인.

# Attempt 89~90 (자동 AOD 밝기, 센서 반영 보정)
- 밝기 갱신 지연, 센서 이벤트 처리 보정 후 실기 확인. 상세 기록은 보강 예정.

# Attempt 91 (메모리/스왑 개편 + 커널 v1.7 + 개인 데이터 관리)
- ReBeyondKRNL v1.7: TMU PID(BIG 68/85도, 1950mW, MID 1150mW), HIU sw-pbl 0x70, OCP release 65로 SW/HW TRIP, ACPM 락업 제거.
- zRAM 6GB zstd(page-cluster=0, 압축률 4~5배), swappiness 80/100, watermark_scale_factor 200, 삼성 SLMK 8GB 튜닝, 프로파일 3 CL2 2808MHz 제한.
- SamsungSmartSuggestions 패치로 개인 데이터 관리 버튼 노출.
- 문제: SamsungSmartSuggestions:search 프로세스 Lucene99 크래시(META-INF/services 제거 탓).

# Attempt 92 (Lucene99 크래시 수정)
- 서명 파일만 제거하고 META-INF/services 49개 SPI 파일 보존. 크래시 0건, 개인 데이터 관리에서 데이터 입력 가능 확인.

# Attempt 93 (구글 포토 프리징 수정)
- libgui.so Surface::disconnect(offset 0x0f488c)의 mGenerationNumber 초기화 명령을 nop으로 패치. Exynos OMX 디코더에서 generation mismatch로 영상 타일마다 2초씩 멈추던 문제 해결.

# Attempt 94 (ReBeyondKRNL-v1.8 G3D 패닉 수정 + libgui 구글 포토 프리징 수정 + ReBeyond 설정 v4.1)
- 01:02:45 커널 패닉 분석: `EXYNOS-PD: pd-embedded_g3d occur error at power off`, 178ms 뒤 `kbase_pm_clock_on`이 `0x18500028`에 쓰기 시도하여 ITMON G3D 타임아웃 패닉. 발열, ZRAM, Freecess는 원인 아님.
- 원인: OC 패치의 `cal_dfs_set_rate`가 모든 G3D 클럭 변경에서 `vclk_set_rate`(PLL 직접 변경)를 먼저 실행하고 전압(ACPM)을 나중에 올림. 유휴 전원 차단과 경합.
- 수정(`patch_rebeyond_kernel.py`): 702MHz 이하는 순정 ACPM 경로만 사용, 754/806MHz는 ACPM으로 전압 먼저 올리고 `cal_pd_status` 확인 후 PLL 변경. `fvmap.c`에서 ACPM SRAM 702MHz 레일에 +37.5mV(상한 837.5mV). GPU 테이블 858MHz 제거, 156~806MHz 13단계. `gpu_default_voltage=800000`, `gpu_runtime_pm_delay_time=100`.
- 구글 포토 2초 프리징: `libgui.so` `Surface::disconnect`의 `mGenerationNumber=0` 초기화 명령을 nop으로 패치(offset `0x0f488c`). generation mismatch 0건, 2000ms 프레임 0건.
- ReBeyond 설정 v4.1: 고성능/최고성능 표기를 CPU 2.81GHz / GPU 806MHz로 정정, 커널 v1.8, Port #94.
- 실측: 부팅 성공(Enforcing, ZRAM 6GB, 크래시 0). 고부하 게임 장시간 검증은 진행 예정.

# Attempt 95 (해상도 전환 배경화면 크롭/확대 수정 및 카메라 사진 촬영 크래시 수정)
- 해상도 전환(`QHD+` <-> `FHD+` <-> `HD+`) 시 홈/잠금화면 배경화면이 직전 해상도 비율로 크롭되거나 확대되던 문제 분석 및 수정.
- 카메라 사진 촬영 직후 크래시 원인(`floating_feature.xml` S26U 전용 `hifills.mpi.v1` 멀티프레임 파이프라인 불일치) 제거로 사진/동영상 촬영 정상 복구.
- 실측: `HD+` / `FHD+` / `QHD+` 연속 전환 시 배경화면 비율 정상 유지, 카메라 촬영 크래시 0건 확인.

# Attempt 96 (메모리/ZRAM 스래싱 해소 및 부드러움 복구)
- 원인 분석: Attempt 91에서 적용한 `zstd` 6GB ZRAM + `watermark_scale_factor=200` + `swappiness=100` 조합이 `kswapd` 과다 스캔(32.7GB)과 직접 회수 스톨(`allocstall` 1,424건)을 유발했고, `device_config`만으로는 삼성 One UI 9.5의 `CUR_MAX_CACHED_PROCESSES`(542)가 줄어들지 않고 있었음.
- 수정(`apply_boot96_smooth_lz4_mem.py`): `vendor.img` ZRAM을 고속 `lz4` 5GB(`page-cluster=0`)로 전환, `watermark_scale_factor=30`, `swappiness=60/50`으로 완화, `settings put global activity_manager_constants`로 8GB RAM 실효 상한(`24` 기본 / `36` 앱 리프레시 방지) 적용.
- 실측: 런처 쟁크 `14.25% -> 8.71%` (`95th 150ms -> 42ms`, `99th 1400ms -> 113ms`), SystemUI `99th 650ms -> 200ms`, `allocstall` 스트레스 중 `+6`건, 크래시 0건.

# Attempt 97 (ReBeyondKRNL-v1.9 — KernelSU-Next 통합 및 Linux 4.14 안정성 패치 4종)
- `ReBeyondKRNL v1.9` 커널 빌드(`patch_rebeyond_kernel.py`, `build_rebeyond_kernel.py`):
  - `KernelSU-Next` `legacy` 브랜치(`v3.4.0-legacy`, `CONFIG_KSU=y`, `CONFIG_KSU_MANUAL_HOOK=y`) 통합 및 Linux 4.14 수동 훅/호환 심 적용.
  - 안정성 패치 4종 추가: `close_range(2)` 시스템콜 백포트, `cgroup_sk_clone()` 내 `cgroup_bpf_put()` 레퍼런스 밸런스 수정, `dwc3/f_fs` USB 재연결 복구, 무선충전 칩 미전원 상태 I2C 읽기 방지.
- 실측: `4.14.356-openela-rc1-ReBeyondKRNL-v1.9+` 60초 정상 부팅(`SELinux=Enforcing`, `CONFIG_KSU=y`, `CONFIG_KSU_MANUAL_HOOK=y`, `pstore` 비어 있음, 크래시 0건).

# Attempt 98 (S26 Ultra 통합 CSC 최초 도입 및 ReBeyond 설정 v4.2 Preconfig UI 추가)
- `SM-S948B`(OXM) + `SM-S948N`(OKR) 기반 통합 `optics.img` + `prism.img`(111종 CSC, `ro.omc.changetype=DATA_RESET_ON,FALSE`) 구성 및 `build_twrp_flashable_zip.py` 7파티션(`boot/dtb/vendor/product/optics/prism/system`) 통합.
- `BeyondXRomSettings` v4.2에 One UI 네이티브 Preconfig 스타일 `CscChangerActivity`와 root `init` 무초기화 CSC 전환 훅(`persist.sys.rebeyond.csc_apply=1`) 추가.
- 실측: 설정 UI에서 `KOO` 전환 후 자동 재부팅 72초, `ro.csc.sales_code=KOO (KR)` 적용 및 사용자 앱 63/63 100% 보존(초기화 없음) 확인.

# Attempt 99 (전 세계 S26 Ultra 162개 CSC 올인원 병합 및 ReBeyond 설정 v4.3 추가 변경 옵션 팝업)
- 전 세계 갤럭시 S26 Ultra 12개 지역 CSC 패키지(`SM-S948B` OXM, `SM-S948N` OKR, `SM-S948U1` OYM, `SM-S948U` OYN, `SM-S948W` OYV, `SM-S9480` OZS/CHC, 일본 5사 `S948Q`/`SC-53G`/`SCG37`/`S948Z`/`S948C`) + 중남미 폴백을 단일 `optics.img`(16.0 MiB) + `prism.img`(487.0 MiB)으로 병합(`build_all_s948_csc_images.py`).
- 총 162개 고유 CSC(`ro.omc.build.version=S948_ALL_ReBeyond`), 통신사 부팅/종료 애니메이션 QMG 35종, 부팅/종료 사운드, 벨소리, CSC 기본 배경화면 보존(통신사 광고 블로트 APK 33종 제외). `exclude/` 경로로 표기된 일본 통신사(`DCM/KDI/SBM/RKT`) 및 `XAA` 경로 충돌 해결.
- `BeyondXRomSettings` v4.3(`CscChangerActivity`) 및 `apply_boot99_all_csc.py`: 5개 권역 카드(한국/일본/북미/중화권/글로벌), `/prism/media/carriers` 실시간 자산 배지 표시, 적용 시 5종 추가 변경 체크박스 팝업(부팅/종료 애니메이션 `/omr/res/media` 제어, 부팅/종료 사운드 무음 Ogg 제어, CSC 기본 배경화면, 통신사 프로비저닝 앱 SDM/CID, 네트워크/IMS 경로 재적용) 구현.
- 실측: `SKC -> KOO` 전환 및 부팅 애니메이션 해제 시 TWRP에서 `/omr/res/media`에 순정 QMG 자동 배치 검증, 162개 CSC 실기기 경로 확인, 사용자 앱 63/63 보존, 크래시 0건.

# Attempt 100 (실기기 UI 프레임 프로파일링 기반 체감 부드러움 집중 최적화)
- Boot #99 실기기 제스처 프로파일링에서 4가지 병목 확인:
  1. `beyondx_smooth_b53.rc`에 Mali-G76 `dvfs_period=32`가 남아 2프레임(32ms)마다 GPU 부하를 측정해 블러 구간에서 `325 MHz`에 머무름.
  2. `com.sec.android.app.launcher`(One UI 홈)가 비활성 시 `cpuset/restricted`(리틀 3코어 `0-2`)로 강등되어 홈/최근 앱 복귀 시 UI 스레드 지연 발생.
  3. `cpuset/foreground`에서 `cpu3`이 빠져 있었고(`0-2,4-7`), 기본 창 블러 반경 상한 `100`이 QHD+ 다중 블러 시 Mali GPU 부하를 가중시킴.
  4. `Chrome`, `SBrowser`, `SmartSuggestions`, `Gallery` 등 일부 주요 앱이 `verify`(미컴파일) 상태였음.
- 수정(`patch_b100_smooth.py`, `apply_boot100_smooth.py`, `BeyondXRomSettings` v4.4 Port #100):
  - `vendor.img`: Mali `dvfs_period 32 -> 16`(순정 S10 5G 1프레임 주기) 복원 및 실측 A/B 비교를 통해 Exynos HWC2에서 가장 낮은 누락 프레임과 4프레임 터치 응답을 보인 `1ms/1ms` + `latch_unsignaled=1` 파이프라인 확정.
  - `system.img`: `services.jar` `OomAdjusterCallback`에 `com.sec.android.app.launcher`와 `com.samsung.android.honeyboard` 보호 추가(`restricted`/`background` 강등 방지 -> `foreground 0-7`), `un1ca_beyondx_perf.rc` `foreground cpus=0-7` 복원, `framework.jar` `SemBlurInfo$Builder` 기본 블러 반경 상한 `100 -> 72`(경량화 `48 -> 40`) 조정.
- 실측 비교(동일 15초 홈/앱서랍/퀵패널/설정/최근앱 제스처 벤치마크):
  - SurfaceFlinger 누적 누락 프레임: `843 / 3658 (23.0%) -> 19 / 3080 (0.62%)`, 제스처 구간 HWC 누락 `+25 -> +5 (0.9%)`, GPU 누락 `+23 -> +4 (4.2%)`.
  - `SystemUI`: 쟁크 `20.18% -> 12.65%`, `90th 77ms -> 46ms`, `95th 97ms -> 61ms`.
  - `One UI 홈`: 쟁크 `9.66% -> 9.23%`, `90th 32ms -> 26ms`, `95th 77ms -> 53ms`, `99th 200ms -> 129ms`, `99th GPU 20ms -> 16ms`, 앱 전환 후에도 `fg` 유지 확인.
  - `설정`: `99th GPU 4950ms -> 9ms` (스톨 해소), 크래시 0건.

# Attempt 101 (ReBeyond App Booster — Galaxy App Booster 스타일 실시간 앱 최적화 화면 추가 및 전 앱 speed 사전 컴파일)
- 배경: Boot #100에서 `framework.jar`/`services.jar` 부트클래스패스 갱신 후 전체 471개 앱 중 438개가 `verify`(미컴파일) 상태로 초기화됨을 확인했고, 프로필이 없는 앱에는 `-m speed-profile`이 `verify`를 유지하므로 실제 ARM64 네이티브 컴파일을 위해 `-m speed`가 필요함을 검증함.
- 수정(`BeyondXRomSettings` v4.5 Port #101, `AppBoosterActivity.java`, `apply_boot101_app_booster.py`):
  - ReBeyond 설정에 One UI 네이티브 `ReBeyond App Booster` 화면 신설: 전체 최적화 비율(%) 및 완료/미최적화 개수 카드, `미최적화` / `최적화 완료` 탭 전환, 실시간 검색, 실제 앱 아이콘/이름/`verify`·`speed` 배지 표시, 개별 앱 원탭 최적화.
  - `un1ca_beyondx_perf.rc` 및 `un1ca_beyondx_perf.sh`: `sys.rebeyond.aot.cmd=scan|run` 훅과 `Settings.Global`(`rebeyond_aot_list`, `rebeyond_aot_state`) 기반 실시간 진행 상태 브리지를 구현해 `SELinux=Enforcing` 환경에서 현재 컴파일 중인 앱 아이콘·이름·진행 바·경과 시간 및 중지 기능을 실시간 표시함.
- 실측: `R3CM509QPEB`에서 `ReBeyond App Booster` UI 스캔 및 실시간 진행 화면(`미최적화` 카운트 감소 및 `최적화 완료` 카운트 증가) 정상 동작 확인, 코어 UI·시스템·사용자 앱 전체 ART `speed` 컴파일 완료(크래시 0건).

# Attempt 102 (ReBeyond App Booster v4.6 3탭·실시간 이동·타이머 유지 및 남은 버벅임 3종 해소)
- 배경: Boot #101 실사용 중 (1) ART 구조상 컴파일이 불가능한 7개 앱(`FLAG_DEBUGGABLE` 1종, `FLAG_VM_SAFE_MODE` 4종, `android:useEmbeddedDex="true"` 2종)이 미최적화 탭에 남아있던 문제, (2) 개별 완료 시 즉시 탭 이동 및 화면 이탈 후 재진입 시 경과 시간 유지 요구, (3) 실기기 프로파일링에서 확인된 잔여 버벅임 3종(`CUR_MAX_CACHED_PROCESSES` 부팅 후 542 복귀, `HyPer` 터치 해제 시 GPU 하한 260MHz 복귀, `sys.dexopt.ctrl=false` 트리거의 `dex2oat-cpu-set` 초기화)을 함께 해결.
- 수정(`BeyondXRomSettings` v4.6 Port #102, `apply_boot102_booster_smooth.py`):
  - `AppBoosterActivity`: `미최적화` / `완료` / `최적화 불가` 3탭 구조 도입. `최적화 불가` 탭 우측 배지에 정확한 사유(`debuggable` / `vmSafeMode` / `useEmbeddedDex`) 표시 및 탭 시 안내 팝업 제공. 일괄 최적화 시 불가 앱 자동 제외로 `미최적화 (0)` 도달.
  - `un1ca_beyondx_perf.sh`: 각 앱 컴파일 직후 `rebeyond_aot_last_done` 신호로 미최적화 -> 완료 탭 즉시 이동, `rebeyond_aot_start_sec` 저장으로 화면 이탈/재진입 시 경과 시간 유지.
  - `un1ca_beyondx_perf.sh`: 부팅 8초 지연 후 `device_config set_sync_disabled_for_tests persistent` 및 `device_config put activity_manager max_cached_processes 24`(앱 리프레시 방지 시 `36`) 영구 적용.
  - `un1ca_beyondx_perf.rc`: `on property:sys.dexopt.ctrl=false` 오버라이드로 `dalvik.vm.dex2oat-cpu-set="0,1,2,3"` 및 `threads=4` 영구 고정.
  - `vendor.img` (`beyondx_smooth_b53.rc`): 삼성 `HyPer`가 터치 후 덮어쓰는 `gpu_min_clock`(슬롯 1) 대신 독립 커널 슬롯 `/sys/kernel/gpu/gpu_mm_min_clock`(`MM_LOCK`, 슬롯 5)을 사용해 고성능 `325 MHz` / 최고성능 `377 MHz` 활성 하한 유지(절전·균형 `0` 해제, 유휴 시 Mali Runtime PM `0 MHz` 차단 유지).
- 실측(`R3CM509QPEB`, `SELinux=Enforcing`, 크래시 0건):
  - App Booster v4.6: `100%` (`미최적화 (0)` / `완료 (388)` / `최적화 불가 (7)`), `debuggable`/`vmSafeMode`/`useEmbeddedDex` 배지 표시, 단일 앱(`com.android.bookmarkprovider`) 최적화 직후 즉시 탭 이동, 화면 이탈 후 재진입 시 경과 시간(`00:02 -> 00:34`) 정상 유지 검증.
  - 런타임 3종: `CUR_MAX_CACHED_PROCESSES=24`, `dalvik.vm.dex2oat-cpu-set=0,1,2,3` (`threads=4`), 터치 후 `dvfs_min_lock_status=[0:0][1:325000][2:0][3:0][4:0][5:377000]` 유지 및 화면 꺼짐 시 `clock=0` 확인.
  - 안정화 15초 QHD+ 제스처 벤치마크: SurfaceFlinger 누락 프레임 `+11`건, `Launcher` 99th GPU `15ms`, `SystemUI` 99th GPU `11ms`, `allocstall` 증가 `+0`건.

# Attempt 103 (ROM 다이어트 EROFS lz4hc, KernelSU-Next v3.4.2 내장 및 완전 동작 검증, 배터리·로그 스팸 정리, Boot #103 최종 패키징)
- 배경: (1) 전체 파티션 용량 다이어트 및 백그라운드 배터리·로그 낭비 요소 점검, (2) 공식 `KernelSU-Next` 매니저 앱을 시스템 기본 앱으로 내장해 플래싱 직후 별도 설치 없이 바로 루트와 모듈 기능을 사용할 수 있도록 구성, (3) D드라이브 임시 폴더 정리 후 Boot #103 7파티션 TWRP ZIP 패키징.
- ROM 다이어트 및 백그라운드 정리(`apply_boot103_diet_ksu_opt.py`):
  - `system.img` / `product.img` / `vendor.img`에서 S10 5G(Exynos 9820)에서 동작 불가능한 퀄컴 `SM8850` Hexagon NPU `.dlc` 모델·라이브러리 및 미사용 파일(`hidden/SmartTutor`, `hidden/INTERNAL_SDCARD`, `priv-app/PayNow`, `priv-app/AREmoji_stub`, `vendor/recovery-from-boot.p`, `google_aicore_QC_SM8850.xml`) 약 532MB 제거 (`wallpaper-res.apk` 846MB 및 정상 동작 기능은 모두 보존).
  - `vendor.img` / `product.img` / `system.img` 3개 파티션을 EROFS `lz4hc,level=9` 압축으로 재빌드(동일한 Linux 4.14 LZ4 압축 해제 경로 유지, 런타임 CPU 부담 없음):
    - `system.img`: `6.32 GB -> 5.68 GB` (`6,099,607,552 bytes`)
    - `product.img`: `0.95 GB -> 0.90 GB` (`965,447,680 bytes`)
    - `vendor.img`: `0.81 GB -> 0.76 GB` (`819,998,720 bytes`)
  - 1초 주기 `BSOHChargingDataCollector` 로그 스팸 및 Wi-Fi `dhd_rpm_state_t` 커널 경고 출력 억제(`printk 3 4 1 3`), `beyondx_smooth_b53.rc`·`un1ca_beyondx_perf.rc`의 `schedutil/up_rate_limit_us`를 `4000/5000 us`로 조정, 실사용 불가한 `SamsungPay`(`com.samsung.android.spay` / `spayfw`) 정리.
  - `BeyondXRomSettings` v4.8 (`versionCode=12`, `Port #103`) 빌드 및 플랫폼 서명 적용:
    - ROM 플래시·재부팅 직후 `Settings.Global`에 남은 이전 캐시(`388개 완료 · 0개 미최적화`)가 잘못 표시되던 타이밍 버그 수정(`AppBoosterActivity` 진입 시 새 `rebeyond_aot_scan_ts` 갱신 완료 전 스캔 중 표시 유지, `RomSettingsFragment` 부팅 이전 스캔 타임스탬프 감지 시 자동 재스캔, `un1ca_beyondx_perf.sh` 부팅 `auto` 모드 자동 `scan_dexopt` 실행).
    - 전체 미최적화 일괄 컴파일 시 코어 UI 앱(`SystemUI`, `One UI 홈`, `설정`, `키보드`, `AOD`, `카메라`, `갤러리`, `크롬`)을 큐 최우선으로 컴파일하도록 정렬 개선.
- 공식 `KernelSU-Next v3.4.2` 내장 및 Linux 4.14 + Android 17 커널 연동 수정(`patch_rebeyond_kernel.py`, `ReBeyondKRNL v1.9`):
  - 공식 `KernelSU_Next_v3.4.2_33355-release.apk`를 `/system/app/KernelSUNext/KernelSUNext.apk`에 내장하고, 추출된 `lib/arm64/*.so`(`libksud.so` 포함)에 `0755` 실행 권한 부여 및 `/system/etc/sysconfig/allowed-system-preload-apps.xml`에 `com.rifsxd.ksunext` 등록.
  - Linux 4.14 수동 훅 환경에서 매니저 미인식·UAPI 불일치·초기 `ksud` 부트스트랩 실패 원인 7건 수정:
    1. `fs/exec.c`: `do_execve`와 함께 `do_execveat`에도 `ksu_handle_execveat` 훅 연결.
    2. `ksud_integration.c`: 수동 훅 모드 `check_argv`에서 `strncpy_from_user` 사용(ARM64 SW PAN `pagefault_disable` `-EFAULT` 해소).
    3. `boot_event.c`: `on_post_fs_data()`에서 `ksu_cred` 보장 후 즉시 `track_throne(false)` 호출.
    4. `lsm_hooks.c`: `ksud boot-completed` 이전 `packages.list` 갱신 시에도 매니저 크라우닝 허용.
    5. `throne_tracker.c`: `ksu_cred` NULL 가드 및 V2 서명 검증 기반 `/system/app/KernelSUNext/KernelSUNext.apk` 폴백 추가.
    6. `setuid_hook.c` / `uapi/supercall.h`: `handle_setresuid` 로그 `pr_debug` 하향 및 `KERNEL_SU_UAPI_VERSION`을 공식 매니저 `v3.4.2 (33355-5)`와 일치하는 `5`로 정합.
    7. `feature/sucompat.c`: 수동 훅 `ksu_handle_execveat_sucompat()`에 `/data/adb/ksud` 미설치 시 `/system/bin/sh` 폴백 추가(매니저 최초 실행 시 `libksud.so install`로 `/data/adb/ksud` 자동 부트스트랩 성공).
- 실측(`R3CM509QPEB`, `SELinux=Enforcing`, `FATAL EXCEPTION=0`):
  - `ReBeyondKRNL-v1.9` + `lz4hc,level=9` 3파티션 정상 부팅, `BSOHChargingDataCollector` 로그 0건, 카메라·갤러리 정상 실행.
  - `KernelSU-Next v3.4.2` 매니저 실행 시 `작동 중 / BUILT-IN (LEGACY) / v3.4.0-legacy (33337-5) / Hook 모드: Manual / 슈퍼유저 0 / 모듈 0` 정상 표시, 경고 배너 0건, 커널 로그 `ksud installed, su goes to ksud` 및 `KsuCli: install result: true` 확인.
  - `com.rifsxd.ksunext`, `com.beyondx.romsettings` 모두 ART `speed` 컴파일 적용 완료.
- D드라이브 정리 및 패키징: `D:\Work\tmp` 구 임시 산출물 정리로 여유 공간 확보(`Boot70.zip`, `Boot94.zip` 원본 보존), 7파티션 `ReBeyond.X-9.5_OneUI9.5_Beta3_ZZLC_Boot103.zip` 패키징 완료.
