package com.beyondx.romsettings;

import android.app.ActivityManager;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;

import androidx.annotation.Nullable;
import androidx.appcompat.app.AlertDialog;
import androidx.preference.Preference;
import androidx.preference.PreferenceFragmentCompat;
import androidx.preference.SwitchPreferenceCompat;

import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;

public class RomSettingsFragment extends PreferenceFragmentCompat {

    // ReBeyond Settings.Global keys (synced by BeyondXHooks in system_server)
    private static final String KEY_SECURE_SS       = "beyondx_allow_secure_ss";
    private static final String KEY_ALLOW_DOWNGRADE = "beyondx_allow_downgrade";
    private static final String KEY_ALLOW_SIG       = "beyondx_allow_sig_mismatch";
    private static final String KEY_PERF_MODE       = "beyondx_perf_mode";
    private static final String KEY_KEEP_APPS       = "beyondx_keep_apps";
    private static final String KEY_CHARGE_LIMIT    = "beyondx_charge_limit";
    private static final String KEY_CHARGE_BYPASS   = "beyondx_charge_bypass";
    private static final String KEY_SDHMS_RELAX     = "beyondx_sdhms_relax";
    private static final String KEY_PUNCHHOLE_VI    = "beyondx_punchhole_vi";
    private static final String KEY_HBM_BOOST       = "beyondx_hbm_boost";
    private static final String KEY_HBM_PREV_MODE   = "beyondx_hbm_prev_mode";
    private static final String KEY_HBM_PREV_BRIGHT = "beyondx_hbm_prev_bright";
    private static final String KEY_HBM_PREV_EXTRA  = "beyondx_hbm_prev_extra";
    private static final String KEY_SPOOF_GPHOTOS   = "beyondx_spoof_gphotos";
    private static final String KEY_SPOOF_GAMES     = "beyondx_spoof_games";
    private static final String KEY_BIXBY_ACT       = "beyondx_bixby_action";
    private static final String KEY_BIXBY_APP       = "beyondx_bixby_app";
    private static final String KEY_BIXBY_QS        = "beyondx_bixby_qs";
    private static final String KEY_POWER_CMD       = "beyondx_power_cmd";

    // Native Android / Samsung Settings keys
    private static final String KEY_SHUTTER_FORCE   = "csc_pref_camera_forced_shuttersound_key";
    private static final String KEY_DISABLE_BLURS   = "disable_window_blurs";
    private static final String KEY_REDUCE_TRANSP   = "accessibility_reduce_transparency";
    private static final String KEY_CLOCK_SECONDS   = "clock_seconds";
    private static final String KEY_TOUCH_SENS      = "auto_adjust_touch";
    private static final String KEY_FAST_CHARGE     = "adaptive_fast_charging";
    private static final String KEY_WFAST_CHARGE    = "wireless_fast_charging";
    private static final String KEY_PRIVATE_DNS_M   = "private_dns_mode";
    private static final String KEY_PRIVATE_DNS_S   = "private_dns_specifier";

    private final Handler mHandler = new Handler(Looper.getMainLooper());
    private int mAccentColor;

    @Override
    public void onCreatePreferences(@Nullable Bundle savedInstanceState, @Nullable String rootKey) {
        setPreferencesFromResource(R.xml.rebeyond_preferences, rootKey);
        mAccentColor = resolvePrimaryColor();
        bindAllPreferences();
    }

    @Override
    public void onResume() {
        super.onResume();
        Preference prefAot = findPreference("pref_aot_opt");
        if (prefAot != null && getContext() != null) {
            updateBoosterSummary(getContext().getContentResolver(), prefAot);
        }
    }

    private void updateBoosterSummary(ContentResolver cr, Preference prefAot) {
        // If cached scan predates current boot (e.g. after ROM flash/update), auto-rescan instead of showing stale 100%!
        long bootEpochSec = (System.currentTimeMillis() - SystemClock.elapsedRealtime()) / 1000L;
        long lastScanTs = Settings.Global.getLong(cr, AppBoosterActivity.KEY_AOT_SCAN_TS, 0L);
        if (lastScanTs > 0L && lastScanTs < bootEpochSec) {
            Settings.Global.putString(cr, AppBoosterActivity.KEY_AOT_COUNTS, "");
            prefAot.setSummary(R.string.booster_scanning);
            setSysProp("sys.rebeyond.aot.cmd", "scan");
            mHandler.postDelayed(() -> {
                if (isAdded() && getContext() != null) {
                    updateBoosterSummary(getContext().getContentResolver(), prefAot);
                }
            }, 2500L);
            return;
        }
        String counts = Settings.Global.getString(cr, AppBoosterActivity.KEY_AOT_COUNTS);
        if (counts != null && !counts.isEmpty()) {
            String[] p = counts.split("\\|");
            if (p.length >= 2) {
                try {
                    int opt = Integer.parseInt(p[0].trim());
                    int unopt = Integer.parseInt(p[1].trim());
                    if (opt + unopt > 0) {
                        applyAccentSummary(prefAot, getString(R.string.booster_pref_summary_fmt, opt, unopt));
                        return;
                    }
                } catch (Throwable ignored) {}
            }
        }
        String raw = Settings.Global.getString(cr, AppBoosterActivity.KEY_AOT_LIST);
        if (raw == null || raw.isEmpty()) {
            prefAot.setSummary(R.string.desc_aot_opt);
            return;
        }
        int opt = 0, unopt = 0;
        for (String ln : raw.split("\n")) {
            int eq = ln.indexOf('=');
            if (eq <= 0 || eq >= ln.length() - 1) continue;
            String st = ln.substring(eq + 1).trim();
            if ("unknown".equals(st)) continue;
            if (AppBoosterActivity.isOptimizedStatus(st)) opt++;
            else unopt++;
        }
        if (opt + unopt > 0) {
            applyAccentSummary(prefAot, getString(R.string.booster_pref_summary_fmt, opt, unopt));
        } else {
            prefAot.setSummary(R.string.desc_aot_opt);
        }
    }

    private void bindAllPreferences() {
        final Context ctx = requireContext();
        final ContentResolver cr = ctx.getContentResolver();

        // 1. Security & App Install
        bindSwitch("pref_secure_capture",
                Settings.Global.getInt(cr, KEY_SECURE_SS, 0) == 1,
                on -> {
                    Settings.Global.putInt(cr, KEY_SECURE_SS, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_secure_on : R.string.toast_secure_off));
                });

        bindSwitch("pref_apk_downgrade",
                Settings.Global.getInt(cr, KEY_ALLOW_DOWNGRADE, 0) == 1,
                on -> {
                    Settings.Global.putInt(cr, KEY_ALLOW_DOWNGRADE, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_downgrade_on : R.string.toast_downgrade_off));
                });

        bindSwitch("pref_sig_bypass",
                Settings.Global.getInt(cr, KEY_ALLOW_SIG, 0) == 1,
                on -> {
                    Settings.Global.putInt(cr, KEY_ALLOW_SIG, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_sig_on : R.string.toast_sig_off));
                });

        bindSwitch("pref_camera_mute",
                Settings.System.getInt(cr, KEY_SHUTTER_FORCE, 0) == 0,
                muteAllowed -> {
                    Settings.System.putInt(cr, KEY_SHUTTER_FORCE, muteAllowed ? 0 : 1);
                    showToast(getString(muteAllowed ? R.string.toast_mute_on : R.string.toast_mute_off));
                });

        // 2. Performance, Thermal & Battery
        final String[] perfLabels = {
                getString(R.string.perf_opt_0),
                getString(R.string.perf_opt_1),
                getString(R.string.perf_opt_2),
                getString(R.string.perf_opt_3)
        };
        final String[] perfValues = {"0", "1", "2", "3"};
        Preference prefPerf = findPreference("pref_perf_profile");
        if (prefPerf != null) {
            applyAccentSummary(prefPerf, labelFor(perfValues, perfLabels, getGlobalStr(cr, KEY_PERF_MODE, "1")));
            prefPerf.setOnPreferenceClickListener(p -> {
                showSingleChoiceDialog(getString(R.string.title_perf_profile), perfLabels, perfValues,
                        getGlobalStr(cr, KEY_PERF_MODE, "1"), (val, label) -> {
                            Settings.Global.putString(cr, KEY_PERF_MODE, val);
                            applyAccentSummary(prefPerf, label);
                            showToast(getString(R.string.toast_perf_set, label));
                        });
                return true;
            });
        }

        bindSwitch("pref_keep_apps",
                Settings.Global.getInt(cr, KEY_KEEP_APPS, 1) == 1,
                on -> {
                    Settings.Global.putInt(cr, KEY_KEEP_APPS, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_keep_apps_on : R.string.toast_keep_apps_off));
                });

        Preference prefAnim = findPreference("pref_anim_scale");
        if (prefAnim != null) {
            applyAccentSummary(prefAnim, getAnimDisplayLabel(cr));
            prefAnim.setOnPreferenceClickListener(p -> {
                showAnimationScaleDialog(cr, prefAnim);
                return true;
            });
        }

        final String[] chgLabels = {
                getString(R.string.chg_opt_75),
                getString(R.string.chg_opt_80),
                getString(R.string.chg_opt_85),
                getString(R.string.chg_opt_90),
                getString(R.string.chg_opt_100)
        };
        final String[] chgValues = {"75", "80", "85", "90", "100"};
        Preference prefChg = findPreference("pref_charge_limit");
        if (prefChg != null) {
            applyAccentSummary(prefChg, labelFor(chgValues, chgLabels, getCurrentChargeLimitValue(cr)));
            prefChg.setOnPreferenceClickListener(p -> {
                showSingleChoiceDialog(getString(R.string.title_charge_limit), chgLabels, chgValues,
                        getCurrentChargeLimitValue(cr), (val, label) -> {
                            Settings.Global.putString(cr, KEY_CHARGE_LIMIT, val);
                            if ("100".equals(val)) {
                                Settings.Global.putInt(cr, "battery_protection_threshold", 100);
                                Settings.Global.putInt(cr, "protect_battery", 0);
                            } else {
                                try {
                                    int limit = Integer.parseInt(val);
                                    Settings.Global.putInt(cr, "battery_protection_threshold", limit);
                                    Settings.Global.putInt(cr, "protect_battery", 1);
                                } catch (Throwable ignored) {}
                            }
                            applyAccentSummary(prefChg, label);
                            showToast(getString(R.string.toast_chg_set, label));
                        });
                return true;
            });
        }

        bindSwitch("pref_charge_bypass",
                Settings.Global.getInt(cr, KEY_CHARGE_BYPASS, 0) == 1,
                on -> {
                    Settings.Global.putInt(cr, KEY_CHARGE_BYPASS, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_bypass_on : R.string.toast_bypass_off));
                });

        bindSwitch("pref_sdhms_relax",
                Settings.Global.getInt(cr, KEY_SDHMS_RELAX, 0) == 1,
                on -> {
                    Settings.Global.putInt(cr, KEY_SDHMS_RELAX, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_sdhms_on : R.string.toast_sdhms_off));
                });

        bindSwitch("pref_fast_charge",
                Settings.System.getInt(cr, KEY_FAST_CHARGE, 1) == 1,
                on -> {
                    Settings.System.putInt(cr, KEY_FAST_CHARGE, on ? 1 : 0);
                    Settings.System.putInt(cr, KEY_WFAST_CHARGE, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_fast_on : R.string.toast_fast_off));
                });

        // 3. Display & UI
        final String[] viLabels = {
                getString(R.string.vi_opt_bx),
                getString(R.string.vi_opt_circle),
                getString(R.string.vi_opt_off)
        };
        final String[] viValues = {"bx", "circle", "off"};
        Preference prefVi = findPreference("pref_punchhole");
        if (prefVi != null) {
            applyAccentSummary(prefVi, labelFor(viValues, viLabels, getGlobalStr(cr, KEY_PUNCHHOLE_VI, "bx")));
            prefVi.setOnPreferenceClickListener(p -> {
                showSingleChoiceDialog(getString(R.string.title_punchhole), viLabels, viValues,
                        getGlobalStr(cr, KEY_PUNCHHOLE_VI, "bx"), (val, label) -> {
                            Settings.Global.putString(cr, KEY_PUNCHHOLE_VI, val);
                            applyAccentSummary(prefVi, label);
                            showToast(getString(R.string.toast_vi_applying));
                            mHandler.postDelayed(this::restartSystemUiQuietly, 350);
                        });
                return true;
            });
        }

        bindSwitch("pref_hbm",
                Settings.Global.getInt(cr, KEY_HBM_BOOST, 0) == 1,
                on -> {
                    try {
                        if (on) {
                            int prevMode = Settings.System.getInt(cr, Settings.System.SCREEN_BRIGHTNESS_MODE,
                                    Settings.System.SCREEN_BRIGHTNESS_MODE_AUTOMATIC);
                            int prevBright = Settings.System.getInt(cr, Settings.System.SCREEN_BRIGHTNESS, 128);
                            int prevExtra = Settings.System.getInt(cr, "screen_extra_brightness", 0);
                            Settings.Global.putInt(cr, KEY_HBM_PREV_MODE, prevMode);
                            Settings.Global.putInt(cr, KEY_HBM_PREV_BRIGHT, prevBright);
                            Settings.Global.putInt(cr, KEY_HBM_PREV_EXTRA, prevExtra);

                            Settings.Global.putInt(cr, KEY_HBM_BOOST, 1);
                            Settings.System.putInt(cr, Settings.System.SCREEN_BRIGHTNESS_MODE,
                                    Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL);
                            Settings.System.putInt(cr, Settings.System.SCREEN_BRIGHTNESS, 255);
                            Settings.System.putInt(cr, "high_brightness_mode_pms_enter", 1);
                            Settings.System.putInt(cr, "screen_extra_brightness", 1);
                        } else {
                            Settings.Global.putInt(cr, KEY_HBM_BOOST, 0);
                            Settings.System.putInt(cr, "high_brightness_mode_pms_enter", 0);
                            int prevExtra = Settings.Global.getInt(cr, KEY_HBM_PREV_EXTRA, 0);
                            int prevBright = Settings.Global.getInt(cr, KEY_HBM_PREV_BRIGHT, 128);
                            int prevMode = Settings.Global.getInt(cr, KEY_HBM_PREV_MODE,
                                    Settings.System.SCREEN_BRIGHTNESS_MODE_AUTOMATIC);
                            Settings.System.putInt(cr, "screen_extra_brightness", prevExtra);
                            Settings.System.putInt(cr, Settings.System.SCREEN_BRIGHTNESS, prevBright);
                            Settings.System.putInt(cr, Settings.System.SCREEN_BRIGHTNESS_MODE, prevMode);
                        }
                    } catch (Throwable ignored) {}
                    showToast(getString(on ? R.string.toast_hbm_on : R.string.toast_hbm_off));
                });

        boolean blurLightOn = Settings.Global.getInt(cr, KEY_REDUCE_TRANSP, 0) == 1
                || Settings.Global.getInt(cr, KEY_DISABLE_BLURS, 0) == 1
                || "1".equals(getSysProp("persist.sys.rebeyond.light_blur", "0"));
        bindSwitch("pref_blur_light", blurLightOn, on -> {
            Settings.Global.putInt(cr, KEY_DISABLE_BLURS, on ? 1 : 0);
            Settings.Global.putInt(cr, KEY_REDUCE_TRANSP, on ? 1 : 0);
            setSysProp("persist.sys.rebeyond.light_blur", on ? "1" : "0");
            showToast(getString(on ? R.string.toast_blur_on : R.string.toast_blur_off));
        });

        bindSwitch("pref_clock_seconds",
                Settings.Secure.getInt(cr, KEY_CLOCK_SECONDS, 0) == 1,
                on -> {
                    Settings.Secure.putInt(cr, KEY_CLOCK_SECONDS, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_clock_on : R.string.toast_clock_off));
                    mHandler.postDelayed(this::restartSystemUiQuietly, 300);
                });

        // 4. Sound & Hardware
        final String[] bixLabels = {
                getString(R.string.bixby_opt_0),
                getString(R.string.bixby_opt_1),
                getString(R.string.bixby_opt_2),
                getString(R.string.bixby_opt_3),
                getString(R.string.bixby_opt_4),
                getString(R.string.bixby_opt_5),
                getString(R.string.bixby_opt_6),
                getString(R.string.bixby_opt_7)
        };
        final String[] bixValues = {"0", "1", "2", "3", "4", "5", "6", "7"};
        Preference prefBixby = findPreference("pref_bixby_remap");
        if (prefBixby != null) {
            applyAccentSummary(prefBixby, getBixbyDisplayLabel(cr, bixValues, bixLabels));
            prefBixby.setOnPreferenceClickListener(p -> {
                showSingleChoiceDialog(getString(R.string.bixby_dialog_title), bixLabels, bixValues,
                        getGlobalStr(cr, KEY_BIXBY_ACT, "0"), (val, label) -> {
                            Settings.Global.putString(cr, KEY_BIXBY_ACT, val);
                            if ("6".equals(val)) {
                                showAppPickerDialog((pkg, appName) -> {
                                    Settings.Global.putString(cr, KEY_BIXBY_APP, pkg);
                                    applyAccentSummary(prefBixby, getString(R.string.bixby_app_fmt, appName));
                                    showToast(getString(R.string.toast_bixby_arrow, appName));
                                });
                            } else if ("7".equals(val)) {
                                showQuickSettingPickerDialog((qsVal, qsName) -> {
                                    Settings.Global.putString(cr, KEY_BIXBY_QS, qsVal);
                                    applyAccentSummary(prefBixby, getString(R.string.bixby_qs_fmt, qsName));
                                    showToast(getString(R.string.toast_bixby_arrow, qsName));
                                });
                            } else {
                                applyAccentSummary(prefBixby, label);
                                showToast(getString(R.string.toast_bixby_set, label));
                            }
                        });
                return true;
            });
        }

        bindSwitch("pref_touch_sens",
                Settings.System.getInt(cr, KEY_TOUCH_SENS, 0) == 1,
                on -> {
                    Settings.System.putInt(cr, KEY_TOUCH_SENS, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_touch_on : R.string.toast_touch_off));
                });

        final String[] dnsLabels = {
                getString(R.string.dns_opt_auto),
                getString(R.string.dns_opt_off),
                getString(R.string.dns_opt_adguard),
                getString(R.string.dns_opt_cf),
                getString(R.string.dns_opt_google)
        };
        final String[] dnsValues = {
                "opportunistic", "off", "dns.adguard-dns.com",
                "1dot1dot1dot1.cloudflare-dns.com", "dns.google"
        };
        Preference prefDns = findPreference("pref_private_dns");
        if (prefDns != null) {
            applyAccentSummary(prefDns, getPrivateDnsLabel(cr, dnsValues, dnsLabels));
            prefDns.setOnPreferenceClickListener(p -> {
                showSingleChoiceDialog(getString(R.string.title_private_dns), dnsLabels, dnsValues,
                        getPrivateDnsValue(cr), (val, label) -> {
                            if ("off".equals(val) || "opportunistic".equals(val)) {
                                Settings.Global.putString(cr, KEY_PRIVATE_DNS_M, val);
                            } else {
                                Settings.Global.putString(cr, KEY_PRIVATE_DNS_M, "hostname");
                                Settings.Global.putString(cr, KEY_PRIVATE_DNS_S, val);
                            }
                            applyAccentSummary(prefDns, label);
                            showToast(getString(R.string.toast_dns_set, label));
                        });
                return true;
            });
        }

        // 5. Spoofing, Power & Maintenance
        bindSwitch("pref_gphotos_spoof",
                Settings.Global.getInt(cr, KEY_SPOOF_GPHOTOS, 0) == 1,
                on -> {
                    Settings.Global.putInt(cr, KEY_SPOOF_GPHOTOS, on ? 1 : 0);
                    forceStopQuietly("com.google.android.apps.photos");
                    showToast(getString(on ? R.string.toast_gphotos_on : R.string.toast_gphotos_off));
                });

        bindSwitch("pref_game_fps_spoof",
                Settings.Global.getInt(cr, KEY_SPOOF_GAMES, 0) == 1,
                on -> {
                    Settings.Global.putInt(cr, KEY_SPOOF_GAMES, on ? 1 : 0);
                    showToast(getString(on ? R.string.toast_game_on : R.string.toast_game_off));
                });

        Preference prefCsc = findPreference("pref_csc_changer");
        if (prefCsc != null) {
            String curCsc = getSysProp("ro.csc.sales_code", "EUX");
            String curIso = getSysProp("ro.csc.countryiso_code", "");
            String cscSum = curIso.isEmpty()
                    ? getString(R.string.desc_csc_changer_fmt, curCsc)
                    : getString(R.string.desc_csc_changer_fmt, curCsc + " (" + curIso + ")");
            applyAccentSummary(prefCsc, cscSum);
            prefCsc.setOnPreferenceClickListener(p -> {
                startActivity(new Intent(requireContext(), CscChangerActivity.class));
                return true;
            });
        }

        Preference prefAot = findPreference("pref_aot_opt");
        if (prefAot != null) {
            updateBoosterSummary(cr, prefAot);
            prefAot.setOnPreferenceClickListener(p -> {
                startActivity(new Intent(requireContext(), AppBoosterActivity.class));
                return true;
            });
        }

        Preference prefPower = findPreference("pref_power_menu");
        if (prefPower != null) {
            prefPower.setOnPreferenceClickListener(p -> {
                showAdvancedPowerMenu();
                return true;
            });
        }

        // 6. Bottom About ReBeyond
        Preference prefAbout = findPreference("pref_about_rebeyond");
        if (prefAbout != null) {
            prefAbout.setOnPreferenceClickListener(p -> {
                startActivity(new Intent(requireContext(), AboutReBeyondActivity.class));
                return true;
            });
        }
    }

    // =========================================================================
    // Preference & SESL9 Dialog Helpers
    // =========================================================================

    private interface ToggleCallback {
        void onToggle(boolean on);
    }

    private interface ChoiceCallback {
        void onSelect(String value, String label);
    }

    private void bindSwitch(String key, boolean initial, ToggleCallback cb) {
        SwitchPreferenceCompat sw = findPreference(key);
        if (sw == null) return;
        sw.setChecked(initial);
        sw.setOnPreferenceChangeListener((pref, newValue) -> {
            boolean on = Boolean.TRUE.equals(newValue);
            cb.onToggle(on);
            return true;
        });
    }

    private void showSingleChoiceDialog(String title, String[] labels, String[] values,
                                        String currentVal, ChoiceCallback cb) {
        int checked = 0;
        for (int i = 0; i < values.length; i++) {
            if (values[i].equals(currentVal)) {
                checked = i;
                break;
            }
        }
        new AlertDialog.Builder(requireContext())
                .setTitle(title)
                .setSingleChoiceItems(labels, checked, (dialog, which) -> {
                    dialog.dismiss();
                    cb.onSelect(values[which], labels[which]);
                })
                .setNegativeButton(R.string.btn_cancel, null)
                .show();
    }

    private void showAnimationScaleDialog(ContentResolver cr, Preference prefAnim) {
        View view = LayoutInflater.from(requireContext()).inflate(R.layout.dialog_animation_scale, null);
        LinearLayout presetRow = view.findViewById(R.id.anim_preset_row);
        EditText input = view.findViewById(R.id.anim_scale_input);

        String curRaw = getRawAnimScaleStr(cr);
        input.setText(curRaw);
        input.setSelection(curRaw.length());

        AlertDialog dialog = new AlertDialog.Builder(requireContext())
                .setTitle(R.string.anim_dialog_title)
                .setView(view)
                .setNegativeButton(R.string.btn_cancel, null)
                .setPositiveButton(R.string.btn_apply, null)
                .create();

        final String[] presets = {"0", "0.25", "0.5", "0.75", "1"};
        for (int i = 0; i < presets.length; i++) {
            final String p = presets[i];
            Button chip = new Button(requireContext(), null, androidx.appcompat.R.attr.borderlessButtonStyle);
            chip.setText("0".equals(p) ? "0x" : (p + "x"));
            chip.setAllCaps(false);
            chip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
            chip.setMinWidth(0);
            chip.setMinimumWidth(0);
            chip.setPadding(dp(6), dp(6), dp(6), dp(6));
            chip.setOnClickListener(v -> {
                applyAnimScale(cr, p, prefAnim);
                dialog.dismiss();
            });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            presetRow.addView(chip, lp);
        }

        dialog.setOnShowListener(d -> {
            Button applyBtn = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
            applyBtn.setOnClickListener(v -> {
                String txt = input.getText() != null ? input.getText().toString().trim() : "";
                try {
                    float f = Float.parseFloat(txt);
                    if (Float.isNaN(f) || Float.isInfinite(f) || f < 0f || f > 5.0f) {
                        showToast(getString(R.string.anim_invalid));
                        return;
                    }
                    applyAnimScale(cr, formatAnimFloat(f), prefAnim);
                    dialog.dismiss();
                } catch (Throwable ignored) {
                    showToast(getString(R.string.anim_invalid));
                }
            });
        });

        dialog.show();
    }

    private void showAppPickerDialog(ChoiceCallback cb) {
        PackageManager pm = requireContext().getPackageManager();
        Intent main = new Intent(Intent.ACTION_MAIN, null);
        main.addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> apps = pm.queryIntentActivities(main, 0);
        Collections.sort(apps, Comparator.comparing(a -> String.valueOf(a.loadLabel(pm)), String.CASE_INSENSITIVE_ORDER));

        List<String> names = new ArrayList<>();
        List<String> pkgs = new ArrayList<>();
        for (ResolveInfo ri : apps) {
            if (ri.activityInfo == null) continue;
            String pkg = ri.activityInfo.packageName;
            if (!pkgs.contains(pkg)) {
                names.add(String.valueOf(ri.loadLabel(pm)));
                pkgs.add(pkg);
            }
        }
        String curPkg = getGlobalStr(requireContext().getContentResolver(), KEY_BIXBY_APP, "");
        showSingleChoiceDialog(
                getString(R.string.bixby_pick_app),
                names.toArray(new String[0]),
                pkgs.toArray(new String[0]),
                curPkg,
                cb);
    }

    private void showQuickSettingPickerDialog(ChoiceCallback cb) {
        String[] qsLabels = {
                getString(R.string.bixby_qs_0),
                getString(R.string.bixby_qs_1),
                getString(R.string.bixby_qs_2),
                getString(R.string.bixby_qs_3),
                getString(R.string.bixby_qs_4),
                getString(R.string.bixby_qs_5),
                getString(R.string.bixby_qs_6)
        };
        String[] qsValues = {"0", "1", "2", "3", "4", "5", "6"};
        String curQs = getGlobalStr(requireContext().getContentResolver(), KEY_BIXBY_QS, "0");
        showSingleChoiceDialog(getString(R.string.bixby_pick_qs), qsLabels, qsValues, curQs, cb);
    }

    private void showAdvancedPowerMenu() {
        String[] titles = {
                getString(R.string.power_opt_0),
                getString(R.string.power_opt_1),
                getString(R.string.power_opt_2),
                getString(R.string.power_opt_3),
                getString(R.string.power_opt_4),
                getString(R.string.power_opt_5),
                getString(R.string.power_opt_6),
                getString(R.string.power_opt_7)
        };
        new AlertDialog.Builder(requireContext())
                .setTitle(R.string.power_dialog_title)
                .setItems(titles, (dialog, which) -> executePowerAction(which))
                .setNegativeButton(R.string.btn_cancel, null)
                .show();
    }

    private void executePowerAction(int which) {
        Context ctx = requireContext();
        PowerManager pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
        try {
            switch (which) {
                case 0:
                    pm.reboot(null);
                    break;
                case 1:
                    Settings.Global.putString(ctx.getContentResolver(), KEY_POWER_CMD, "soft_reboot");
                    showToast(getString(R.string.toast_power_soft));
                    break;
                case 2:
                    restartSystemUiQuietly();
                    showToast(getString(R.string.toast_power_sysui));
                    break;
                case 3:
                    pm.reboot("recovery");
                    break;
                case 4:
                    pm.reboot("download");
                    break;
                case 5:
                    pm.reboot("upload");
                    break;
                case 6:
                    Settings.Global.putString(ctx.getContentResolver(), KEY_POWER_CMD, "safe_mode");
                    showToast(getString(R.string.toast_power_safe));
                    break;
                case 7:
                    Intent i = new Intent("com.android.internal.intent.action.REQUEST_SHUTDOWN");
                    i.putExtra("android.intent.extra.KEY_CONFIRM", false);
                    i.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                    break;
            }
        } catch (Throwable t) {
            Toast.makeText(ctx, getString(R.string.toast_power_failed, String.valueOf(t.getMessage())),
                    Toast.LENGTH_LONG).show();
        }
    }

    // =========================================================================
    // Value & System Helpers
    // =========================================================================

    private void applyAnimScale(ContentResolver cr, String val, Preference prefAnim) {
        Settings.Global.putString(cr, Settings.Global.WINDOW_ANIMATION_SCALE, val);
        Settings.Global.putString(cr, Settings.Global.TRANSITION_ANIMATION_SCALE, val);
        Settings.Global.putString(cr, Settings.Global.ANIMATOR_DURATION_SCALE, val);
        String label = formatAnimDisplay(val);
        applyAccentSummary(prefAnim, label);
        showToast(getString(R.string.toast_anim_set, label));
    }

    private String getRawAnimScaleStr(ContentResolver cr) {
        String v = Settings.Global.getString(cr, Settings.Global.ANIMATOR_DURATION_SCALE);
        if (v == null || v.isEmpty()) return "1.0";
        try {
            return formatAnimFloat(Float.parseFloat(v));
        } catch (Throwable ignored) {
            return "1.0";
        }
    }

    private String getAnimDisplayLabel(ContentResolver cr) {
        return formatAnimDisplay(getRawAnimScaleStr(cr));
    }

    private String formatAnimFloat(float f) {
        if (f <= 0.001f) return "0";
        String s = String.format(Locale.US, "%.2f", f);
        while (s.contains(".") && (s.endsWith("0") || s.endsWith("."))) {
            s = s.substring(0, s.length() - 1);
        }
        return s;
    }

    private String formatAnimDisplay(String raw) {
        try {
            float f = Float.parseFloat(raw);
            if (f <= 0.001f) return getString(R.string.anim_val_off);
            return getString(R.string.anim_val_fmt, formatAnimFloat(f));
        } catch (Throwable ignored) {
            return getString(R.string.anim_val_fmt, "1");
        }
    }

    private String getCurrentChargeLimitValue(ContentResolver cr) {
        int mode = Settings.Global.getInt(cr, "protect_battery", 0);
        if (mode == 1) {
            int th = Settings.Global.getInt(cr, "battery_protection_threshold", 80);
            if (th == 75 || th == 80 || th == 85 || th == 90) {
                return String.valueOf(th);
            }
        }
        return getGlobalStr(cr, KEY_CHARGE_LIMIT, "100");
    }

    private String getBixbyDisplayLabel(ContentResolver cr, String[] vals, String[] labels) {
        String cur = getGlobalStr(cr, KEY_BIXBY_ACT, "0");
        if ("6".equals(cur)) {
            String pkg = getGlobalStr(cr, KEY_BIXBY_APP, "");
            if (!pkg.isEmpty()) {
                try {
                    PackageManager pm = requireContext().getPackageManager();
                    CharSequence lbl = pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0));
                    return getString(R.string.bixby_app_fmt, String.valueOf(lbl));
                } catch (Throwable ignored) {
                    return getString(R.string.bixby_app_fmt, pkg);
                }
            }
        } else if ("7".equals(cur)) {
            String[] qsLabels = {
                    getString(R.string.bixby_qs_short_0),
                    getString(R.string.bixby_qs_short_1),
                    getString(R.string.bixby_qs_short_2),
                    getString(R.string.bixby_qs_short_3),
                    getString(R.string.bixby_qs_short_4),
                    getString(R.string.bixby_qs_short_5),
                    getString(R.string.bixby_qs_short_6)
            };
            String qs = getGlobalStr(cr, KEY_BIXBY_QS, "0");
            try {
                int idx = Integer.parseInt(qs);
                if (idx >= 0 && idx < qsLabels.length) {
                    return getString(R.string.bixby_qs_fmt, qsLabels[idx]);
                }
            } catch (Throwable ignored) {}
        }
        return labelFor(vals, labels, cur);
    }

    private String getPrivateDnsValue(ContentResolver cr) {
        String mode = Settings.Global.getString(cr, KEY_PRIVATE_DNS_M);
        if ("off".equals(mode)) return "off";
        if ("hostname".equals(mode)) {
            String host = Settings.Global.getString(cr, KEY_PRIVATE_DNS_S);
            return host != null ? host : "opportunistic";
        }
        return "opportunistic";
    }

    private String getPrivateDnsLabel(ContentResolver cr, String[] vals, String[] labels) {
        String cur = getPrivateDnsValue(cr);
        for (int i = 0; i < vals.length; i++) {
            if (vals[i].equals(cur)) return labels[i];
        }
        return getString(R.string.dns_custom_fmt, cur);
    }

    private void forceStopQuietly(String pkg) {
        try {
            ActivityManager am = (ActivityManager) requireContext().getSystemService(Context.ACTIVITY_SERVICE);
            Method forceStop = ActivityManager.class.getMethod("forceStopPackage", String.class);
            forceStop.invoke(am, pkg);
        } catch (Throwable ignored) {}
    }

    private void restartSystemUiQuietly() {
        try {
            if (getContext() != null) {
                Settings.Global.putString(getContext().getContentResolver(), KEY_POWER_CMD, "restart_sysui");
            }
        } catch (Throwable ignored) {}
    }

    private void applyAccentSummary(Preference pref, String text) {
        pref.setSummary(text);
        try {
            Method m = Preference.class.getMethod("seslSetSummaryColor", int.class);
            m.invoke(pref, mAccentColor);
        } catch (Throwable ignored) {}
    }

    private int resolvePrimaryColor() {
        TypedValue tv = new TypedValue();
        if (requireContext().getTheme().resolveAttribute(androidx.appcompat.R.attr.colorPrimaryDark, tv, true)) {
            return tv.data;
        }
        return 0xFF0381FE;
    }

    private static String getGlobalStr(ContentResolver cr, String key, String def) {
        String v = Settings.Global.getString(cr, key);
        return (v == null || v.isEmpty()) ? def : v;
    }

    private static String getSysProp(String key, String def) {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Method get = sp.getMethod("get", String.class, String.class);
            String val = (String) get.invoke(null, key, def);
            return val != null ? val : def;
        } catch (Throwable ignored) {
            return def;
        }
    }

    private static void setSysProp(String key, String val) {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Method set = sp.getMethod("set", String.class, String.class);
            set.invoke(null, key, val);
        } catch (Throwable ignored) {}
    }

    private static String labelFor(String[] vals, String[] labels, String cur) {
        for (int i = 0; i < vals.length; i++) {
            if (vals[i].equals(cur)) return labels[i];
        }
        return labels[0];
    }

    private void showToast(String msg) {
        if (getContext() != null) {
            Toast.makeText(getContext(), msg, Toast.LENGTH_SHORT).show();
        }
    }

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }
}
