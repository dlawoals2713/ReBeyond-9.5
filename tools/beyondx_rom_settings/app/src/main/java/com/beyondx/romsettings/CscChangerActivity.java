package com.beyondx.romsettings;

import android.app.WallpaperManager;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.text.Editable;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AlertDialog;
import androidx.appcompat.app.AppCompatActivity;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import dev.oneuiproject.oneui.layout.ToolbarLayout;
import dev.oneuiproject.oneui.widget.RoundedLinearLayout;
import dev.oneuiproject.oneui.widget.Separator;

public class CscChangerActivity extends AppCompatActivity {

    private static final List<String> KOREA_CODES = Arrays.asList("KOO", "SKC", "KTC", "LUC");
    private static final List<String> JAPAN_CODES = Arrays.asList("SJP", "DCM", "KDI", "SBM", "RKT");
    private static final List<String> NORTH_AMERICA_CODES = Arrays.asList(
            // US Unlocked & Major Carriers (OYM / OYN)
            "XAA", "ATT", "TMB", "VZW", "TMK", "AIO", "USC", "XAG", "CHA", "CCT",
            "DSH", "DSA", "DSG", "FKR", "TFN", "TRF", "ACG", "LRA", "XAR", "XAS", "SPR", "BST", "GCF", "VPP",
            // Canada Unlocked & Carriers (OYV)
            "XAC", "BMC", "RWC", "TLS", "KDO", "FMC", "BWA", "GLW", "PCM", "VMC", "VTR", "CHR", "ESK", "MTB", "SOL", "SPC", "SJR"
    );
    private static final List<String> CHINA_CODES = Arrays.asList("TGY", "BRI", "CHC");
    private static final List<String> POPULAR_GLOBAL = Arrays.asList(
            "EUX", "EUY", "INS", "THL", "XXV", "XSA", "XSG", "ZTO", "TUR", "XME", "XSP", "SER", "ILO", "KSA", "MXO", "GLB"
    );

    private static final String[] CARRIER_PROVISION_PKGS = {
            "com.samsung.android.sdm.config",
            "com.samsung.android.cidmanager"
    };

    private static final Map<String, String> CSC_LABELS_KO = new HashMap<>();
    private static final Map<String, String> CSC_LABELS_EN = new HashMap<>();

    static {
        // Korea (OKR)
        putLabel("KOO", "한국 자급제 (Open / 추천)", "Korea Open / Unbranded (Recommended)");
        putLabel("SKC", "SK Telecom (SKT)", "Korea - SK Telecom (SKT)");
        putLabel("KTC", "KT (Olleh)", "Korea - KT");
        putLabel("LUC", "LG U+", "Korea - LG U+");

        // Japan (JP)
        putLabel("SJP", "일본 자급제 (SIM-Free)", "Japan Open / SIM-Free");
        putLabel("DCM", "일본 NTT docomo", "Japan - NTT docomo");
        putLabel("KDI", "일본 au (KDDI)", "Japan - au (KDDI)");
        putLabel("SBM", "일본 SoftBank", "Japan - SoftBank");
        putLabel("RKT", "일본 Rakuten Mobile", "Japan - Rakuten Mobile");

        // US & Canada (OYM / OYN / OYV)
        putLabel("XAA", "미국 자급제 (US Unlocked)", "USA Unlocked (Unbranded)");
        putLabel("ATT", "미국 AT&T", "USA - AT&T");
        putLabel("TMB", "미국 T-Mobile", "USA - T-Mobile");
        putLabel("VZW", "미국 Verizon", "USA - Verizon");
        putLabel("TMK", "미국 Metro by T-Mobile", "USA - Metro by T-Mobile");
        putLabel("AIO", "미국 Cricket Wireless", "USA - Cricket Wireless");
        putLabel("USC", "미국 UScellular", "USA - UScellular");
        putLabel("CHA", "미국 Spectrum Mobile", "USA - Spectrum Mobile");
        putLabel("CCT", "미국 Xfinity Mobile", "USA - Xfinity Mobile");
        putLabel("DSH", "미국 Boost / Dish", "USA - Boost / Dish");
        putLabel("TFN", "미국 Tracfone", "USA - Tracfone");
        putLabel("XAC", "캐나다 자급제 (Canada Unlocked)", "Canada Unlocked");
        putLabel("BMC", "캐나다 Bell Mobility", "Canada - Bell Mobility");
        putLabel("RWC", "캐나다 Rogers", "Canada - Rogers");
        putLabel("TLS", "캐나다 TELUS", "Canada - TELUS");
        putLabel("KDO", "캐나다 Koodo", "Canada - Koodo");
        putLabel("FMC", "캐나다 Fido", "Canada - Fido");
        putLabel("GLW", "캐나다 Freedom Mobile", "Canada - Freedom Mobile");
        putLabel("VTR", "캐나다 Videotron", "Canada - Videotron");

        // Greater China (OZS / CHC)
        putLabel("TGY", "홍콩 (Hong Kong)", "Hong Kong (Open)");
        putLabel("BRI", "대만 (Taiwan)", "Taiwan (Open)");
        putLabel("CHC", "중국 본토 (China Open)", "China Open");

        // Popular Global (OXM / LatAm)
        putLabel("EUX", "유럽 통합 (기본 글로벌)", "Europe Unified (Default Global)");
        putLabel("EUY", "유럽 (남동부/EEA)", "Europe (South-East / EEA)");
        putLabel("INS", "인도 (통화녹음 기본 지원)", "India (Native Call Recording)");
        putLabel("THL", "태국 (통화녹음 기본 지원)", "Thailand (Native Call Recording)");
        putLabel("XXV", "베트남 (통화녹음 기본 지원)", "Vietnam (Native Call Recording)");
        putLabel("XSA", "호주 자급제", "Australia Open");
        putLabel("XSG", "아랍에미리트 (UAE)", "United Arab Emirates");
        putLabel("ZTO", "브라질 자급제", "Brazil Open");
        putLabel("TUR", "튀르키예", "Turkey");
        putLabel("XME", "말레이시아", "Malaysia");
        putLabel("XSP", "싱가포르", "Singapore");
        putLabel("SER", "러시아", "Russia");
        putLabel("ILO", "이스라엘", "Israel");
        putLabel("KSA", "사우디아라비아", "Saudi Arabia");
        putLabel("MXO", "멕시코 자급제", "Mexico Open");
        putLabel("GLB", "필리핀 Globe", "Philippines - Globe");
        putLabel("XNZ", "뉴질랜드", "New Zealand");
        putLabel("XTC", "필리핀 자급제", "Philippines Open");
        putLabel("XFA", "남아프리카공화국", "South Africa");
        putLabel("EGY", "이집트", "Egypt");
        putLabel("ARO", "아르헨티나", "Argentina");
        putLabel("CHO", "칠레", "Chile");
        putLabel("COO", "콜롬비아", "Colombia");
        putLabel("TPA", "파나마", "Panama");
    }

    private static void putLabel(String code, String ko, String en) {
        CSC_LABELS_KO.put(code, ko);
        CSC_LABELS_EN.put(code, en);
    }

    private static final class CarrierAssets {
        final boolean hasBootAnim;
        final boolean hasBootAudio;
        final File wallpaperFile;

        CarrierAssets(boolean hasBootAnim, boolean hasBootAudio, File wallpaperFile) {
            this.hasBootAnim = hasBootAnim;
            this.hasBootAudio = hasBootAudio;
            this.wallpaperFile = wallpaperFile;
        }
    }

    private final Handler mHandler = new Handler(Looper.getMainLooper());
    private final List<String> mKoreaAvailable = new ArrayList<>();
    private final List<String> mJapanAvailable = new ArrayList<>();
    private final List<String> mNorthAmericaAvailable = new ArrayList<>();
    private final List<String> mChinaAvailable = new ArrayList<>();
    private final List<String> mGlobalAvailable = new ArrayList<>();
    private final Map<String, RadioButton> mRadioButtons = new HashMap<>();
    private final Map<String, CarrierAssets> mAssetCache = new HashMap<>();

    private String mCurrentCsc;
    private String mSelectedCsc;

    private Separator mSepKorea, mSepJapan, mSepNorthAmerica, mSepChina, mSepGlobal;
    private RoundedLinearLayout mCardKorea, mCardJapan, mCardNorthAmerica, mCardChina, mCardGlobal;
    private Button mBtnInstall;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_csc_changer);

        ToolbarLayout toolbarLayout = findViewById(R.id.csc_toolbar_layout);
        toolbarLayout.setTitle(getString(R.string.title_csc_changer));
        toolbarLayout.setShowNavigationButtonAsBack(true);

        mCurrentCsc = getSysProp("ro.csc.sales_code", "EUX").trim().toUpperCase(Locale.US);
        if (mCurrentCsc.isEmpty()) mCurrentCsc = "EUX";
        mSelectedCsc = mCurrentCsc;

        String countryIso = getSysProp("ro.csc.countryiso_code", "").trim();
        String omcVer = getSysProp("ro.omc.build.version", "Unknown").trim();
        String carrierId = getSysProp("ro.boot.carrierid", "").trim();

        TextView currentVal = findViewById(R.id.csc_current_value);
        currentVal.setText(countryIso.isEmpty() ? mCurrentCsc : (mCurrentCsc + " (" + countryIso + ")"));

        TextView omcInfo = findViewById(R.id.csc_omc_info);
        omcInfo.setText(getString(R.string.csc_omc_info_fmt, omcVer, carrierId.isEmpty() ? "-" : carrierId));

        mSepKorea = findViewById(R.id.csc_sep_korea);
        mCardKorea = findViewById(R.id.csc_card_korea);
        mSepJapan = findViewById(R.id.csc_sep_japan);
        mCardJapan = findViewById(R.id.csc_card_japan);
        mSepNorthAmerica = findViewById(R.id.csc_sep_north_america);
        mCardNorthAmerica = findViewById(R.id.csc_card_north_america);
        mSepChina = findViewById(R.id.csc_sep_china);
        mCardChina = findViewById(R.id.csc_card_china);
        mSepGlobal = findViewById(R.id.csc_sep_global);
        mCardGlobal = findViewById(R.id.csc_card_global);
        mBtnInstall = findViewById(R.id.btn_csc_install);

        loadAvailableCscs();
        renderLists("");

        EditText searchInput = findViewById(R.id.csc_search_input);
        searchInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                renderLists(s == null ? "" : s.toString().trim());
            }
            @Override public void afterTextChanged(Editable s) {}
        });

        findViewById(R.id.btn_csc_cancel).setOnClickListener(v -> finish());
        mBtnInstall.setOnClickListener(v -> showExtraOptionsAndApply());
        updateApplyButtonState();
    }

    private void loadAvailableCscs() {
        Set<String> found = new LinkedHashSet<>();

        // 1. Read /prism/etc/sales_code_list.dat (authoritative list for /system/bin/scs)
        File listFile = new File("/prism/etc/sales_code_list.dat");
        if (listFile.isFile() && listFile.canRead()) {
            try (BufferedReader br = new BufferedReader(new FileReader(listFile))) {
                String line;
                while ((line = br.readLine()) != null) {
                    String s = line.trim();
                    if (s.isEmpty()) continue;
                    int slash = s.lastIndexOf('/');
                    String code = (slash >= 0 ? s.substring(slash + 1) : s).trim().toUpperCase(Locale.US);
                    if (code.length() == 3) found.add(code);
                }
            } catch (Throwable ignored) {}
        }

        // 2. Also scan /optics/configs/carriers (root, single, exclude for JP DCM/KDI/SBM/RKT)
        scanDir(new File("/optics/configs/carriers"), found);
        scanDir(new File("/optics/configs/carriers/single"), found);
        scanDir(new File("/optics/configs/carriers/exclude"), found);

        if (found.isEmpty()) {
            found.addAll(KOREA_CODES);
            found.add("EUX");
        }

        mKoreaAvailable.clear();
        extractGroup(found, KOREA_CODES, mKoreaAvailable);

        mJapanAvailable.clear();
        extractGroup(found, JAPAN_CODES, mJapanAvailable);

        mNorthAmericaAvailable.clear();
        extractGroup(found, NORTH_AMERICA_CODES, mNorthAmericaAvailable);

        mChinaAvailable.clear();
        extractGroup(found, CHINA_CODES, mChinaAvailable);

        mGlobalAvailable.clear();
        extractGroup(found, POPULAR_GLOBAL, mGlobalAvailable);
        List<String> rest = new ArrayList<>(found);
        Collections.sort(rest);
        mGlobalAvailable.addAll(rest);
    }

    private static void extractGroup(Set<String> pool, List<String> order, List<String> out) {
        for (String code : order) {
            if (pool.remove(code)) {
                out.add(code);
            }
        }
    }

    private static void scanDir(File dir, Set<String> out) {
        if (!dir.isDirectory()) return;
        File[] children = dir.listFiles();
        if (children == null) return;
        for (File f : children) {
            if (f.isDirectory() && f.getName().length() == 3) {
                File conf = new File(f, "conf/omc.info");
                if (conf.isFile()) {
                    out.add(f.getName().toUpperCase(Locale.US));
                }
            }
        }
    }

    private CarrierAssets inspectCarrierAssets(String code) {
        CarrierAssets cached = mAssetCache.get(code);
        if (cached != null) return cached;

        File[] roots = {
                new File("/prism/media/carriers/" + code),
                new File("/prism/media/carriers/single/" + code),
                new File("/prism/media/carriers/exclude/" + code)
        };
        boolean hasAnim = false;
        boolean hasAudio = false;
        File wall = null;

        for (File root : roots) {
            if (!root.isDirectory()) continue;
            File mediaDir = new File(root, "media");
            if (mediaDir.isDirectory()) {
                if (new File(mediaDir, "bootsamsung.qmg").isFile()
                        || new File(mediaDir, "bootsamsungloop.qmg").isFile()
                        || new File(mediaDir, "bootsamsungcarrier.qmg").isFile()
                        || new File(mediaDir, "video/shutdown/shutdown.qmg").isFile()) {
                    hasAnim = true;
                }
                if (new File(mediaDir, "audio/ui/PowerOn.ogg").isFile()
                        || new File(mediaDir, "audio/ui/PowerOff.ogg").isFile()) {
                    hasAudio = true;
                }
            }
            if (wall == null) {
                wall = findFirstImage(new File(root, "wallpaper"));
            }
            if (wall == null) {
                wall = findFirstImage(new File(root, "media/wallpaper"));
            }
        }

        CarrierAssets res = new CarrierAssets(hasAnim, hasAudio, wall);
        mAssetCache.put(code, res);
        return res;
    }

    private static File findFirstImage(File dir) {
        if (!dir.isDirectory()) return null;
        File[] files = dir.listFiles();
        if (files == null) return null;
        Arrays.sort(files);
        for (File f : files) {
            if (f.isDirectory()) {
                File nested = findFirstImage(f);
                if (nested != null) return nested;
            } else {
                String n = f.getName().toLowerCase(Locale.US);
                if (n.endsWith(".jpg") || n.endsWith(".jpeg") || n.endsWith(".png") || n.endsWith(".webp")) {
                    return f;
                }
            }
        }
        return null;
    }

    private void renderLists(String query) {
        String q = query.toLowerCase(Locale.US);
        mRadioButtons.clear();

        renderSection(mSepKorea, mCardKorea, mKoreaAvailable, q);
        renderSection(mSepJapan, mCardJapan, mJapanAvailable, q);
        renderSection(mSepNorthAmerica, mCardNorthAmerica, mNorthAmericaAvailable, q);
        renderSection(mSepChina, mCardChina, mChinaAvailable, q);
        renderSection(mSepGlobal, mCardGlobal, mGlobalAvailable, q);
    }

    private void renderSection(Separator sep, RoundedLinearLayout card, List<String> codes, String queryLower) {
        card.removeAllViews();
        int count = populateCard(card, codes, queryLower);
        sep.setVisibility(count > 0 ? View.VISIBLE : View.GONE);
        card.setVisibility(count > 0 ? View.VISIBLE : View.GONE);
    }

    private int populateCard(RoundedLinearLayout container, List<String> codes, String queryLower) {
        int added = 0;
        for (String code : codes) {
            String desc = getCscRowDescription(code);
            if (!queryLower.isEmpty()) {
                boolean matchCode = code.toLowerCase(Locale.US).contains(queryLower);
                boolean matchDesc = desc.toLowerCase(Locale.US).contains(queryLower);
                if (!matchCode && !matchDesc) continue;
            }
            if (added > 0) {
                container.addView(makeDivider());
            }
            container.addView(makeCscRow(code, desc));
            added++;
        }
        return added;
    }

    private View makeCscRow(String code, String desc) {
        View row = getLayoutInflater().inflate(R.layout.item_csc_row, null, false);
        RadioButton rb = row.findViewById(R.id.csc_row_radio);
        TextView tvTitle = row.findViewById(R.id.csc_row_title);
        TextView tvDesc = row.findViewById(R.id.csc_row_desc);

        rb.setChecked(code.equals(mSelectedCsc));
        mRadioButtons.put(code, rb);

        String title = code.equals(mCurrentCsc)
                ? getString(R.string.csc_item_current_fmt, code)
                : code;
        tvTitle.setText(title);
        if (code.equals(mCurrentCsc)) {
            tvTitle.setTypeface(tvTitle.getTypeface(), android.graphics.Typeface.BOLD);
        }
        tvDesc.setText(desc);

        row.setOnClickListener(v -> selectCsc(code));
        return row;
    }

    private View makeDivider() {
        View v = new View(this);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 1);
        lp.setMarginStart(dp(56));
        lp.setMarginEnd(dp(18));
        v.setLayoutParams(lp);
        v.setBackgroundColor(0x22888888);
        return v;
    }

    private void selectCsc(String code) {
        mSelectedCsc = code;
        for (Map.Entry<String, RadioButton> e : mRadioButtons.entrySet()) {
            e.getValue().setChecked(e.getKey().equals(code));
        }
        updateApplyButtonState();
    }

    private void updateApplyButtonState() {
        boolean valid = mSelectedCsc != null && mSelectedCsc.length() == 3;
        mBtnInstall.setEnabled(valid);
        mBtnInstall.setAlpha(valid ? 1.0f : 0.45f);
        if (valid && mSelectedCsc.equals(mCurrentCsc)) {
            mBtnInstall.setText(R.string.csc_btn_reapply_options);
        } else {
            mBtnInstall.setText(R.string.csc_btn_apply_reboot);
        }
    }

    private boolean isCarrierProvisioningEnabled() {
        PackageManager pm = getPackageManager();
        for (String pkg : CARRIER_PROVISION_PKGS) {
            try {
                int st = pm.getApplicationEnabledSetting(pkg);
                if (st == PackageManager.COMPONENT_ENABLED_STATE_DEFAULT
                        || st == PackageManager.COMPONENT_ENABLED_STATE_ENABLED) {
                    return true;
                }
            } catch (Throwable ignored) {}
        }
        return false;
    }

    private void showExtraOptionsAndApply() {
        if (mSelectedCsc == null || mSelectedCsc.length() != 3) {
            return;
        }
        final String target = mSelectedCsc;
        final CarrierAssets assets = inspectCarrierAssets(target);

        boolean curBootAnim = !"0".equals(getSysProp("persist.sys.rebeyond.csc_bootanim", "1"));
        boolean curSound = !"0".equals(getSysProp("persist.sys.rebeyond.csc_sound", "1"));
        boolean curCarrierSvc = isCarrierProvisioningEnabled();

        final CharSequence[] items = {
                getString(R.string.csc_opt_bootanim,
                        getString(assets.hasBootAnim ? R.string.csc_tag_has_anim : R.string.csc_tag_stock_anim)),
                getString(R.string.csc_opt_sound,
                        getString(assets.hasBootAudio ? R.string.csc_tag_has_sound : R.string.csc_tag_stock_sound)),
                getString(R.string.csc_opt_wallpaper,
                        getString(assets.wallpaperFile != null ? R.string.csc_tag_has_wall : R.string.csc_tag_no_wall)),
                getString(R.string.csc_opt_carrier_svc),
                getString(R.string.csc_opt_reset_net)
        };

        final boolean[] checked = {
                curBootAnim,
                curSound,
                assets.wallpaperFile != null,
                curCarrierSvc,
                true
        };

        new AlertDialog.Builder(this)
                .setTitle(getString(R.string.csc_options_title, mCurrentCsc, target))
                .setMultiChoiceItems(items, checked, (dialog, which, isChecked) -> checked[which] = isChecked)
                .setNegativeButton(R.string.btn_cancel, null)
                .setPositiveButton(R.string.csc_btn_apply_reboot, (d, w) ->
                        applyCscWithOptionsAndReboot(
                                target,
                                assets,
                                checked[0], // bootanim
                                checked[1], // sound
                                checked[2], // wallpaper
                                checked[3], // carrier provisioning services
                                checked[4]  // reset network/IMS OMC cache
                        ))
                .show();
    }

    private void applyCscWithOptionsAndReboot(
            final String target,
            final CarrierAssets assets,
            final boolean applyBootAnim,
            final boolean applyBootSound,
            final boolean applyWallpaper,
            final boolean enableCarrierSvc,
            final boolean resetNetPath) {
        mBtnInstall.setEnabled(false);
        Toast.makeText(this, getString(R.string.csc_toast_applying, target), Toast.LENGTH_LONG).show();

        new Thread(() -> {
            // 1. Optional CSC default wallpaper application (before reboot)
            if (applyWallpaper && assets.wallpaperFile != null && assets.wallpaperFile.isFile()) {
                try {
                    Bitmap bmp = BitmapFactory.decodeFile(assets.wallpaperFile.getAbsolutePath());
                    if (bmp != null) {
                        WallpaperManager wm = WallpaperManager.getInstance(getApplicationContext());
                        wm.setBitmap(bmp);
                        bmp.recycle();
                    }
                } catch (Throwable ignored) {}
            }

            // 2. Optional Carrier Provisioning System Apps (SDMConfig / CIDManager)
            PackageManager pm = getPackageManager();
            int targetState = enableCarrierSvc
                    ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED
                    : PackageManager.COMPONENT_ENABLED_STATE_DISABLED_USER;
            for (String pkg : CARRIER_PROVISION_PKGS) {
                try {
                    pm.setApplicationEnabledSetting(pkg, targetState, 0);
                } catch (Throwable ignored) {}
            }

            // 3. Persist extra option flags & trigger root init action!
            setSysProp("persist.sys.rebeyond.csc_bootanim", applyBootAnim ? "1" : "0");
            setSysProp("persist.sys.rebeyond.csc_sound", applyBootSound ? "1" : "0");
            setSysProp("persist.sys.rebeyond.csc_reset_net", resetNetPath ? "1" : "0");
            setSysProp("persist.sys.rebeyond.csc_target", target);
            setSysProp("persist.sys.rebeyond.csc_apply", "1");

            // 4. Safe fallback direct write to /efs/imei/mps_code.dat
            try (FileOutputStream fos = new FileOutputStream("/efs/imei/mps_code.dat", false)) {
                fos.write(target.getBytes(StandardCharsets.US_ASCII));
                fos.getFD().sync();
            } catch (Throwable ignored) {}

            // 5. Wait for root init triggers to finish, then reboot cleanly
            mHandler.postDelayed(() -> {
                try {
                    PowerManager pmgr = (PowerManager) getSystemService(Context.POWER_SERVICE);
                    if (pmgr != null) {
                        pmgr.reboot(null);
                        return;
                    }
                } catch (Throwable ignored) {}
                setSysProp("sys.powerctl", "reboot");
            }, 1100);
        }).start();
    }

    private String getCscRowDescription(String code) {
        boolean isKo = "ko".equalsIgnoreCase(Locale.getDefault().getLanguage());
        String base = isKo ? CSC_LABELS_KO.get(code) : CSC_LABELS_EN.get(code);
        if (base == null) {
            if (NORTH_AMERICA_CODES.contains(code)) {
                base = isKo ? "북미 통신사/지역 CSC" : "North America Carrier / Region CSC";
            } else {
                base = isKo ? "글로벌 멀티 CSC (OXM)" : "Global Multi-CSC (OXM)";
            }
        }
        CarrierAssets assets = inspectCarrierAssets(code);
        List<String> tags = new ArrayList<>();
        if (assets.hasBootAnim) tags.add(isKo ? "부팅애니" : "BootAnim");
        if (assets.hasBootAudio) tags.add(isKo ? "사운드" : "Audio");
        if (assets.wallpaperFile != null) tags.add(isKo ? "배경화면" : "Wallpaper");
        if (tags.isEmpty()) return base;

        StringBuilder sb = new StringBuilder(base).append(" · ");
        for (int i = 0; i < tags.size(); i++) {
            if (i > 0) sb.append("/");
            sb.append(tags.get(i));
        }
        return sb.toString();
    }

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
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
}
