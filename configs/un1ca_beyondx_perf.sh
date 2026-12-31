#!/system/bin/sh
# ReBeyond.X-9.5 Boot #102 Post-Boot Helper & ReBeyond App Booster Engine v4.6
MODE="${1:-auto}"

CORE_PKGS="
com.android.systemui
com.sec.android.app.launcher
com.android.settings
com.samsung.android.honeyboard
com.samsung.android.app.aodservice
com.samsung.android.wallpaper.live
com.samsung.android.app.dressroom
com.sec.android.gallery3d
com.sec.android.app.camera
com.beyondx.romsettings
com.android.phone
com.samsung.android.incallui
com.samsung.android.messaging
com.sec.android.app.myfiles
com.samsung.android.lool
com.samsung.android.biometrics.app.setting
com.samsung.android.sidegesturepad
com.samsung.android.multistar
com.samsung.android.app.smartcapture
com.sec.android.app.sbrowser
com.android.chrome
com.samsung.android.smartsuggestions
com.samsung.android.app.contacts
com.samsung.android.calendar
com.sec.android.app.clockpackage
com.sec.android.app.popupcalculator
com.samsung.android.app.notes
com.android.vending
"

scan_dexopt() {
    OUT="$(dumpsys package dexopt 2>/dev/null | awk '
      /^  \[/ { gsub(/[\[\]]/, "", $1); pkg=$1; st="" }
      /arm64: \[status=/ && st == "" {
        if (match($0, /\[status=[^]]+\]/)) {
          st = substr($0, RSTART+8, RLENGTH-9)
          print pkg "=" st
        }
      }
    ')"
    if [ -n "$OUT" ]; then
        settings put global rebeyond_aot_list "$OUT" >/dev/null 2>&1 || true
        settings put global rebeyond_aot_scan_ts "$(date +%s)" >/dev/null 2>&1 || true
    fi
}

get_pkg_status() {
    dumpsys package "$1" 2>/dev/null | awk '
      /arm64: \[status=/ {
        if (match($0, /\[status=[^]]+\]/)) {
          print substr($0, RSTART+8, RLENGTH-9)
          exit
        }
      }
    '
}

if [ "$MODE" = "restart_sysui" ]; then
    /system/bin/cmd activity crash --user 0 com.android.systemui >/dev/null 2>&1 || true
    exit 0
fi

if [ "$MODE" = "scan" ]; then
    scan_dexopt
    exit 0
fi

if [ "$MODE" = "booster" ]; then
    RUN_MODE="$(settings get global rebeyond_aot_mode 2>/dev/null)"
    [ -z "$RUN_MODE" ] || [ "$RUN_MODE" = "null" ] && RUN_MODE="unopt"
    TARGET_ONE="$(settings get global rebeyond_aot_target 2>/dev/null)"
    SAVED_QUEUE="$(settings get global rebeyond_aot_queue 2>/dev/null)"
    settings put global rebeyond_aot_cancel 0 >/dev/null 2>&1 || true

    START_SEC="$(settings get global rebeyond_aot_start_sec 2>/dev/null)"
    if [ -z "$START_SEC" ] || [ "$START_SEC" = "null" ] || [ "$START_SEC" = "0" ]; then
        settings put global rebeyond_aot_start_sec "$(date +%s)" >/dev/null 2>&1 || true
    fi

    QUEUE=""
    FORCE_FLAG=""
    if [ "$RUN_MODE" = "single" ] && [ -n "$TARGET_ONE" ] && [ "$TARGET_ONE" != "null" ]; then
        QUEUE="$TARGET_ONE"
        FORCE_FLAG="-f"
    elif [ "$RUN_MODE" = "queue" ] && [ -n "$SAVED_QUEUE" ] && [ "$SAVED_QUEUE" != "null" ]; then
        QUEUE="$SAVED_QUEUE"
        FORCE_FLAG=""
    elif [ "$RUN_MODE" = "queue_force" ] && [ -n "$SAVED_QUEUE" ] && [ "$SAVED_QUEUE" != "null" ]; then
        QUEUE="$SAVED_QUEUE"
        FORCE_FLAG="-f"
    elif [ "$RUN_MODE" = "core" ]; then
        scan_dexopt
        RAW_LIST="$(settings get global rebeyond_aot_list 2>/dev/null)"
        for p in $CORE_PKGS; do
            if printf '%s\n' "$RAW_LIST" | grep -q "^${p}="; then
                QUEUE="${QUEUE}${p}
"
            fi
        done
        FORCE_FLAG="-f"
    else
        scan_dexopt
        RAW_LIST="$(settings get global rebeyond_aot_list 2>/dev/null)"
        QUEUE="$(printf '%s\n' "$RAW_LIST" | awk -F= '$2 != "speed" && $2 != "speed-profile" && $2 != "everything" && $2 != "everything-profile" && $2 != "unknown" && $1 != "" { print $1 }')"
    fi

    TOTAL="$(printf '%s' "$QUEUE" | awk 'NF { c++ } END { print c+0 }')"
    DONE=0
    CANCELED=0

    log -t beyondx_perf "ReBeyond App Booster v4.6 started: mode=${RUN_MODE}, total=${TOTAL}"
    for pkg in $QUEUE; do
        [ -z "$pkg" ] && continue
        CFLAG="$(settings get global rebeyond_aot_cancel 2>/dev/null)"
        if [ "$CFLAG" = "1" ]; then
            CANCELED=1
            break
        fi
        settings put global rebeyond_aot_state "running|${DONE}|${TOTAL}|${pkg}|speed" >/dev/null 2>&1 || true
        if [ -n "$FORCE_FLAG" ]; then
            nice -n 19 cmd package compile -m speed -f "$pkg" >/dev/null 2>&1 || true
        else
            nice -n 19 cmd package compile -m speed "$pkg" >/dev/null 2>&1 || true
        fi
        DONE=$((DONE + 1))
        POST_ST="$(get_pkg_status "$pkg")"
        [ -z "$POST_ST" ] && POST_ST="speed"
        # Signal UI to IMMEDIATELY move this exact app from Unoptimized -> Optimized tab!
        settings put global rebeyond_aot_last_done "${DONE}|${pkg}|${POST_ST}" >/dev/null 2>&1 || true
        if [ $((DONE % 15)) -eq 0 ]; then
            scan_dexopt
        fi
    done

    scan_dexopt
    settings put global rebeyond_aot_start_sec 0 >/dev/null 2>&1 || true
    if [ "$CANCELED" = "1" ]; then
        settings put global rebeyond_aot_state "canceled|${DONE}|${TOTAL}||speed" >/dev/null 2>&1 || true
        log -t beyondx_perf "ReBeyond App Booster canceled at ${DONE}/${TOTAL}"
    else
        settings put global rebeyond_aot_state "done|${DONE}|${TOTAL}||speed" >/dev/null 2>&1 || true
        log -t beyondx_perf "ReBeyond App Booster finished ${DONE}/${TOTAL} apps!"
    fi
    exit 0
fi

# Wait briefly on boot so DeviceConfig service is fully up before enforcing CUR_MAX_CACHED_PROCESSES!
if [ "$MODE" = "auto" ]; then
    sleep 8
fi

KEEP_APPS="$(getprop persist.sys.beyondx.keep_apps)"
if [ "$KEEP_APPS" = "1" ]; then
    MAX_CACHED=36
else
    MAX_CACHED=24
fi
device_config set_sync_disabled_for_tests persistent >/dev/null 2>&1 || true
device_config put activity_manager use_compaction false >/dev/null 2>&1 || true
device_config put activity_manager max_cached_processes "${MAX_CACHED}" >/dev/null 2>&1 || true
settings put global activity_manager_constants "max_cached_processes=${MAX_CACHED}" >/dev/null 2>&1 || true
log -t beyondx_perf "Applied CUR_MAX_CACHED_PROCESSES=${MAX_CACHED} (keep_apps=${KEEP_APPS})"

if [ "$MODE" = "auto" ]; then
    # Refresh live ART dexopt status after every boot so ReBeyond Settings never shows stale pre-flash counts!
    settings put global rebeyond_aot_counts "" >/dev/null 2>&1 || true
    scan_dexopt
    exit 0
fi

if [ "$MODE" != "force" ]; then
    exit 0
fi

settings put global rebeyond_aot_mode "unopt" >/dev/null 2>&1 || true
exec /system/bin/sh /system/bin/un1ca_beyondx_perf.sh booster
