package com.beyondx.romsettings;

import android.content.ContentResolver;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.appcompat.app.AlertDialog;
import androidx.appcompat.app.AppCompatActivity;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import dev.oneuiproject.oneui.layout.ToolbarLayout;

public class AppBoosterActivity extends AppCompatActivity {

    public static final String KEY_AOT_LIST      = "rebeyond_aot_list";
    public static final String KEY_AOT_STATE     = "rebeyond_aot_state";
    public static final String KEY_AOT_MODE      = "rebeyond_aot_mode";
    public static final String KEY_AOT_TARGET    = "rebeyond_aot_target";
    public static final String KEY_AOT_QUEUE     = "rebeyond_aot_queue";
    public static final String KEY_AOT_CANCEL    = "rebeyond_aot_cancel";
    public static final String KEY_AOT_START_SEC = "rebeyond_aot_start_sec";
    public static final String KEY_AOT_LAST_DONE = "rebeyond_aot_last_done";
    public static final String KEY_AOT_COUNTS    = "rebeyond_aot_counts";
    public static final String KEY_AOT_SCAN_TS   = "rebeyond_aot_scan_ts";

    private static final String[] CORE_PRIORITY_PKGS = new String[] {
            "com.android.systemui",
            "com.sec.android.app.launcher",
            "com.android.settings",
            "com.samsung.android.honeyboard",
            "com.samsung.android.app.aodservice",
            "com.samsung.android.wallpaper.live",
            "com.sec.android.app.camera",
            "com.sec.android.gallery3d",
            "com.android.chrome"
    };

    private static final int TAB_UNOPT   = 0;
    private static final int TAB_OPT     = 1;
    private static final int TAB_BLOCKED = 2;

    private static final int COLOR_OPT     = 0xFF0381FE;
    private static final int COLOR_UNOPT   = 0xFFFF9800;
    private static final int COLOR_BLOCKED = 0xFFE57373;

    private static final int PRIVATE_FLAG_USE_EMBEDDED_DEX = 0x02000000;

    private static final class AppItem {
        final String pkg;
        final String label;
        final String status; // verify/speed/speed-profile OR debuggable/vmSafeMode/useEmbeddedDex
        final int category;  // TAB_UNOPT, TAB_OPT, TAB_BLOCKED
        Drawable icon;

        AppItem(String pkg, String label, String status, int category) {
            this.pkg = pkg;
            this.label = label;
            this.status = status;
            this.category = category;
        }
    }

    private final Handler mHandler = new Handler(Looper.getMainLooper());
    private final List<AppItem> mAllUnopt = new ArrayList<>();
    private final List<AppItem> mAllOpt = new ArrayList<>();
    private final List<AppItem> mAllBlocked = new ArrayList<>();
    private final List<AppItem> mDisplayed = new ArrayList<>();
    private final Map<String, String> mLabelCache = new HashMap<>();
    private final Map<String, Drawable> mIconCache = new HashMap<>();
    private final Map<String, String> mBlockReasonCache = new HashMap<>();

    private PackageManager mPm;
    private ContentResolver mCr;

    private View mIdleHeader;
    private View mRunningHeader;
    private TextView mTvPercentBig;
    private TextView mTvHeroTitle;
    private TextView mTvHeroCounts;
    private ImageView mIvCurIcon;
    private TextView mTvCurTitle;
    private TextView mTvCurPkg;
    private ProgressBar mProgressBar;
    private TextView mTvProgressText;
    private Button mBtnTabUnopt;
    private Button mBtnTabOpt;
    private Button mBtnTabBlocked;
    private Button mBtnPrimary;
    private Button mBtnSecondary;
    private TextView mTvEmpty;
    private RecyclerView mRecycler;
    private AppAdapter mAdapter;

    private int mActiveTab = TAB_UNOPT;
    private boolean mIsRunning = false;
    private String mQuery = "";
    private String mLastRawList = "";
    private String mLastStateStr = "";
    private String mLastDoneToken = "";
    private long mRunStartSec = 0L;
    private boolean mWaitingFreshScan = false;
    private String mPreScanTs = "";
    private long mScanTriggerMs = 0L;

    private final Runnable mPollTask = new Runnable() {
        @Override
        public void run() {
            pollStateAndList();
            mHandler.postDelayed(this, (mIsRunning || mWaitingFreshScan) ? 300 : 1200);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_app_booster);

        mPm = getPackageManager();
        mCr = getContentResolver();

        ToolbarLayout toolbar = findViewById(R.id.booster_toolbar_layout);
        toolbar.setTitle(getString(R.string.title_app_booster));
        toolbar.setShowNavigationButtonAsBack(true);

        mIdleHeader = findViewById(R.id.booster_idle_header);
        mRunningHeader = findViewById(R.id.booster_running_header);
        mTvPercentBig = findViewById(R.id.booster_percent_big);
        mTvHeroTitle = findViewById(R.id.booster_hero_title);
        mTvHeroCounts = findViewById(R.id.booster_hero_counts);
        mIvCurIcon = findViewById(R.id.booster_cur_icon);
        mTvCurTitle = findViewById(R.id.booster_cur_title);
        mTvCurPkg = findViewById(R.id.booster_cur_pkg);
        mProgressBar = findViewById(R.id.booster_progress_bar);
        mTvProgressText = findViewById(R.id.booster_progress_text);
        mBtnTabUnopt = findViewById(R.id.btn_tab_unopt);
        mBtnTabOpt = findViewById(R.id.btn_tab_opt);
        mBtnTabBlocked = findViewById(R.id.btn_tab_blocked);
        mBtnPrimary = findViewById(R.id.btn_booster_primary);
        mBtnSecondary = findViewById(R.id.btn_booster_secondary);
        mTvEmpty = findViewById(R.id.booster_empty_text);
        mRecycler = findViewById(R.id.booster_recycler);

        mRecycler.setLayoutManager(new LinearLayoutManager(this));
        mAdapter = new AppAdapter();
        mRecycler.setAdapter(mAdapter);

        mBtnTabUnopt.setOnClickListener(v -> switchTab(TAB_UNOPT));
        mBtnTabOpt.setOnClickListener(v -> switchTab(TAB_OPT));
        mBtnTabBlocked.setOnClickListener(v -> switchTab(TAB_BLOCKED));

        EditText search = findViewById(R.id.booster_search_input);
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                mQuery = s == null ? "" : s.toString().trim().toLowerCase(Locale.US);
                applyFilter();
            }
            @Override public void afterTextChanged(Editable s) {}
        });

        mBtnPrimary.setOnClickListener(v -> {
            if (mIsRunning) {
                Settings.Global.putInt(mCr, KEY_AOT_CANCEL, 1);
                mBtnPrimary.setEnabled(false);
            } else if (!mAllUnopt.isEmpty()) {
                startOptimizationWithQueue("queue", buildQueueFrom(mAllUnopt), "");
            } else {
                startOptimizationWithQueue("queue_force", buildQueueFrom(mAllOpt), "");
            }
        });

        mBtnSecondary.setOnClickListener(v -> {
            if (mIsRunning) return;
            if (mAllUnopt.isEmpty() && mAllOpt.isEmpty() && mAllBlocked.isEmpty()) {
                triggerScan();
            } else {
                startOptimizationWithQueue("core", "", "");
            }
        });

        updateTabVisuals();
        String initState = Settings.Global.getString(mCr, KEY_AOT_STATE);
        if (initState != null && initState.startsWith("running|")) {
            pollStateAndList();
        } else {
            // Never flash stale pre-reboot/pre-flash 100% cache before fresh scan completes!
            String prevTs = Settings.Global.getString(mCr, KEY_AOT_SCAN_TS);
            mPreScanTs = prevTs == null ? "" : prevTs;
            mScanTriggerMs = System.currentTimeMillis();
            mWaitingFreshScan = true;
            mIdleHeader.setVisibility(View.VISIBLE);
            mRunningHeader.setVisibility(View.GONE);
            mTvPercentBig.setText("--%");
            mTvHeroTitle.setText(R.string.booster_scanning);
            mTvHeroCounts.setText("");
            mBtnPrimary.setEnabled(false);
            triggerScan();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        mHandler.removeCallbacks(mPollTask);
        mHandler.post(mPollTask);
    }

    @Override
    protected void onPause() {
        super.onPause();
        mHandler.removeCallbacks(mPollTask);
    }

    private void switchTab(int tab) {
        mActiveTab = tab;
        updateTabVisuals();
        applyFilter();
    }

    private void triggerScan() {
        mTvHeroTitle.setText(R.string.booster_scanning);
        setSysProp("sys.rebeyond.aot.cmd", "scan");
    }

    private String buildQueueFrom(List<AppItem> items) {
        List<String> ordered = new ArrayList<>(items.size());
        for (String core : CORE_PRIORITY_PKGS) {
            for (AppItem it : items) {
                if (core.equals(it.pkg)) {
                    ordered.add(it.pkg);
                    break;
                }
            }
        }
        for (AppItem it : items) {
            if (!ordered.contains(it.pkg)) {
                ordered.add(it.pkg);
            }
        }
        StringBuilder sb = new StringBuilder();
        for (String pkg : ordered) {
            if (sb.length() > 0) sb.append('\n');
            sb.append(pkg);
        }
        return sb.toString();
    }

    private void startOptimizationWithQueue(String mode, String queue, String targetPkg) {
        long nowSec = System.currentTimeMillis() / 1000L;
        mRunStartSec = nowSec;
        mLastDoneToken = "";
        Settings.Global.putLong(mCr, KEY_AOT_START_SEC, nowSec);
        Settings.Global.putInt(mCr, KEY_AOT_CANCEL, 0);
        Settings.Global.putString(mCr, KEY_AOT_MODE, mode);
        Settings.Global.putString(mCr, KEY_AOT_QUEUE, queue);
        Settings.Global.putString(mCr, KEY_AOT_TARGET, targetPkg);
        Settings.Global.putString(mCr, KEY_AOT_LAST_DONE, "");
        int estTotal = "single".equals(mode) ? 1 : (queue.isEmpty() ? 0 : queue.split("\n").length);
        Settings.Global.putString(mCr, KEY_AOT_STATE, "running|0|" + estTotal + "|" + targetPkg + "|speed");
        setSysProp("sys.rebeyond.aot.cmd", "run");
        mIsRunning = true;
        updateRunningUi(0, estTotal, targetPkg, "speed");
        mHandler.removeCallbacks(mPollTask);
        mHandler.postDelayed(mPollTask, 300);
    }

    private void pollStateAndList() {
        String stateStr = Settings.Global.getString(mCr, KEY_AOT_STATE);
        if (stateStr == null) stateStr = "";

        if (mWaitingFreshScan && !stateStr.startsWith("running|")) {
            String curTs = Settings.Global.getString(mCr, KEY_AOT_SCAN_TS);
            if (curTs == null) curTs = "";
            boolean tsUpdated = !curTs.isEmpty() && !curTs.equals(mPreScanTs);
            boolean timedOut = (System.currentTimeMillis() - mScanTriggerMs) > 4500L;
            if (!tsUpdated && !timedOut) {
                mTvPercentBig.setText("--%");
                mTvHeroTitle.setText(R.string.booster_scanning);
                return;
            }
            mWaitingFreshScan = false;
            mLastRawList = ""; // Force fresh parse of latest scan output
        }

        String rawList = Settings.Global.getString(mCr, KEY_AOT_LIST);
        if (rawList != null && !rawList.isEmpty() && !rawList.equals(mLastRawList)) {
            mLastRawList = rawList;
            parseListAsync(rawList);
        }

        // Real-time single-app move from Unoptimized -> Optimized as each app finishes!
        String lastDone = Settings.Global.getString(mCr, KEY_AOT_LAST_DONE);
        if (lastDone != null && !lastDone.isEmpty() && !lastDone.equals(mLastDoneToken)) {
            mLastDoneToken = lastDone;
            applyInstantCompletedMove(lastDone);
        }

        if (stateStr.startsWith("running|")) {
            String[] parts = stateStr.split("\\|", -1);
            int done = parseIntSafe(parts, 1);
            int total = parseIntSafe(parts, 2);
            String curPkg = parts.length > 3 ? parts[3] : "";
            String filter = parts.length > 4 ? parts[4] : "speed";
            if (!mIsRunning || mRunStartSec <= 0L) {
                mIsRunning = true;
                long savedStart = Settings.Global.getLong(mCr, KEY_AOT_START_SEC, 0L);
                if (savedStart > 0L) {
                    mRunStartSec = savedStart;
                } else {
                    mRunStartSec = System.currentTimeMillis() / 1000L;
                    Settings.Global.putLong(mCr, KEY_AOT_START_SEC, mRunStartSec);
                }
            }
            updateRunningUi(done, total, curPkg, filter);
        } else {
            boolean wasRunning = mIsRunning;
            mIsRunning = false;
            mRunStartSec = 0L;
            if (wasRunning && !stateStr.equals(mLastStateStr)) {
                String[] parts = stateStr.split("\\|", -1);
                int done = parseIntSafe(parts, 1);
                int total = parseIntSafe(parts, 2);
                if (stateStr.startsWith("done|")) {
                    Toast.makeText(this, getString(R.string.booster_toast_done, done), Toast.LENGTH_LONG).show();
                } else if (stateStr.startsWith("canceled|")) {
                    Toast.makeText(this, getString(R.string.booster_toast_canceled, done, total), Toast.LENGTH_SHORT).show();
                }
            }
            updateIdleUi();
        }
        mLastStateStr = stateStr;
    }

    private void applyInstantCompletedMove(String token) {
        // Format: "<done>|<pkg>|<newStatus>"
        String[] p = token.split("\\|", -1);
        if (p.length < 3) return;
        String pkg = p[1].trim();
        String newSt = p[2].trim();
        if (pkg.isEmpty() || !isOptimizedStatus(newSt)) return;

        AppItem moved = null;
        Iterator<AppItem> it = mAllUnopt.iterator();
        while (it.hasNext()) {
            AppItem item = it.next();
            if (pkg.equals(item.pkg)) {
                it.remove();
                moved = new AppItem(item.pkg, item.label, newSt, TAB_OPT);
                moved.icon = item.icon;
                break;
            }
        }
        if (moved != null) {
            boolean exists = false;
            for (int i = 0; i < mAllOpt.size(); i++) {
                if (pkg.equals(mAllOpt.get(i).pkg)) {
                    mAllOpt.set(i, moved);
                    exists = true;
                    break;
                }
            }
            if (!exists) {
                mAllOpt.add(moved);
                Collections.sort(mAllOpt, Comparator.comparing(a -> a.label, String.CASE_INSENSITIVE_ORDER));
            }
            persistCounts();
            updateTabVisuals();
            applyFilter();
        }
    }

    private void parseListAsync(final String rawList) {
        new Thread(() -> {
            List<AppItem> unopt = new ArrayList<>();
            List<AppItem> opt = new ArrayList<>();
            List<AppItem> blocked = new ArrayList<>();

            String[] lines = rawList.split("\n");
            for (String ln : lines) {
                int eq = ln.indexOf('=');
                if (eq <= 0 || eq >= ln.length() - 1) continue;
                String pkg = ln.substring(0, eq).trim();
                String st = ln.substring(eq + 1).trim();
                if (pkg.isEmpty() || "unknown".equals(st)) continue;

                String label = resolveLabel(pkg);
                if (isOptimizedStatus(st)) {
                    opt.add(new AppItem(pkg, label, st, TAB_OPT));
                } else {
                    String blockReason = getArtBlockReason(pkg);
                    if (blockReason != null) {
                        blocked.add(new AppItem(pkg, label, blockReason, TAB_BLOCKED));
                    } else {
                        unopt.add(new AppItem(pkg, label, st, TAB_UNOPT));
                    }
                }
            }
            Comparator<AppItem> cmp = Comparator.comparing(a -> a.label, String.CASE_INSENSITIVE_ORDER);
            Collections.sort(unopt, cmp);
            Collections.sort(opt, cmp);
            Collections.sort(blocked, cmp);

            mHandler.post(() -> {
                mAllUnopt.clear();
                mAllUnopt.addAll(unopt);
                mAllOpt.clear();
                mAllOpt.addAll(opt);
                mAllBlocked.clear();
                mAllBlocked.addAll(blocked);
                persistCounts();
                updateTabVisuals();
                if (!mIsRunning) updateIdleUi();
                applyFilter();
            });
        }).start();
    }

    private void persistCounts() {
        Settings.Global.putString(mCr, KEY_AOT_COUNTS,
                mAllOpt.size() + "|" + mAllUnopt.size() + "|" + mAllBlocked.size());
    }

    private String getArtBlockReason(String pkg) {
        if (mBlockReasonCache.containsKey(pkg)) {
            String v = mBlockReasonCache.get(pkg);
            return (v != null && !v.isEmpty()) ? v : null;
        }
        String reason = "";
        try {
            ApplicationInfo ai = mPm.getApplicationInfo(pkg, PackageManager.MATCH_UNINSTALLED_PACKAGES);
            if ((ai.flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0) {
                reason = "debuggable";
            } else if ((ai.flags & ApplicationInfo.FLAG_VM_SAFE_MODE) != 0) {
                reason = "vmSafeMode";
            } else if (isEmbeddedDexUsed(ai)) {
                reason = "useEmbeddedDex";
            }
        } catch (Throwable ignored) {}
        mBlockReasonCache.put(pkg, reason);
        return reason.isEmpty() ? null : reason;
    }

    private static boolean isEmbeddedDexUsed(ApplicationInfo ai) {
        try {
            Method m = ApplicationInfo.class.getMethod("isEmbeddedDexUsed");
            Object res = m.invoke(ai);
            if (res instanceof Boolean && (Boolean) res) return true;
        } catch (Throwable ignored) {}
        try {
            Field f = ApplicationInfo.class.getField("privateFlags");
            int pf = f.getInt(ai);
            if ((pf & PRIVATE_FLAG_USE_EMBEDDED_DEX) != 0) return true;
        } catch (Throwable ignored) {}
        return false;
    }

    public static boolean isOptimizedStatus(String st) {
        return "speed".equals(st) || "speed-profile".equals(st)
                || "everything".equals(st) || "everything-profile".equals(st);
    }

    private void updateIdleUi() {
        mIdleHeader.setVisibility(View.VISIBLE);
        mRunningHeader.setVisibility(View.GONE);
        int optN = mAllOpt.size();
        int unoptN = mAllUnopt.size();
        int tot = optN + unoptN;

        if (tot == 0 && mAllBlocked.isEmpty()) {
            mTvPercentBig.setText("--%");
            mTvHeroTitle.setText(R.string.booster_scanning);
            mTvHeroCounts.setText("");
        } else {
            int pct = tot > 0 ? Math.round((optN * 100f) / tot) : 100;
            mTvPercentBig.setText(pct + "%");
            mTvHeroTitle.setText(unoptN == 0
                    ? getString(R.string.booster_all_done_title)
                    : getString(R.string.booster_need_opt_title, unoptN));
            mTvHeroCounts.setText(getString(R.string.booster_summary_fmt, optN, unoptN));
        }

        mBtnPrimary.setEnabled(tot > 0);
        mBtnPrimary.setText(unoptN > 0 ? R.string.booster_btn_optimize_all : R.string.booster_btn_reoptimize_all);
        mBtnSecondary.setEnabled(true);
        mBtnSecondary.setText(R.string.booster_btn_core_fast);
    }

    private void updateRunningUi(int done, int total, String curPkg, String filter) {
        mIdleHeader.setVisibility(View.GONE);
        mRunningHeader.setVisibility(View.VISIBLE);

        String label = curPkg.isEmpty() ? getString(R.string.title_app_booster) : resolveLabel(curPkg);
        mTvCurTitle.setText(getString(R.string.booster_running_title, label));
        mTvCurPkg.setText(curPkg.isEmpty() ? filter : (curPkg + " (" + filter + ")"));

        Drawable ic = curPkg.isEmpty() ? null : resolveIcon(curPkg);
        if (ic != null) {
            mIvCurIcon.setImageDrawable(ic);
        } else {
            mIvCurIcon.setImageResource(R.drawable.ic_rom_settings);
        }

        int pct = total > 0 ? Math.min(100, Math.round((done * 100f) / total)) : 0;
        mProgressBar.setIndeterminate(total <= 0);
        if (total > 0) {
            mProgressBar.setMax(total);
            mProgressBar.setProgress(done);
        }
        long nowSec = System.currentTimeMillis() / 1000L;
        long elapsedSec = mRunStartSec > 0L ? Math.max(0L, nowSec - mRunStartSec) : 0L;
        String elapsed = String.format(Locale.US, "%02d:%02d", elapsedSec / 60, elapsedSec % 60);
        mTvProgressText.setText(getString(R.string.booster_running_progress_fmt, done, total, pct, elapsed));

        mBtnPrimary.setEnabled(true);
        mBtnPrimary.setText(R.string.booster_btn_stop);
        mBtnSecondary.setEnabled(false);
    }

    private void updateTabVisuals() {
        mBtnTabUnopt.setText(getString(R.string.booster_tab_unopt_fmt, mAllUnopt.size()));
        mBtnTabOpt.setText(getString(R.string.booster_tab_opt_fmt, mAllOpt.size()));
        mBtnTabBlocked.setText(getString(R.string.booster_tab_blocked_fmt, mAllBlocked.size()));
        mBtnTabUnopt.setAlpha(mActiveTab == TAB_UNOPT ? 1.0f : 0.45f);
        mBtnTabOpt.setAlpha(mActiveTab == TAB_OPT ? 1.0f : 0.45f);
        mBtnTabBlocked.setAlpha(mActiveTab == TAB_BLOCKED ? 1.0f : 0.45f);
    }

    private void applyFilter() {
        List<AppItem> src;
        int emptyRes;
        if (mActiveTab == TAB_UNOPT) {
            src = mAllUnopt;
            emptyRes = R.string.booster_empty_unopt;
        } else if (mActiveTab == TAB_OPT) {
            src = mAllOpt;
            emptyRes = R.string.booster_empty_opt;
        } else {
            src = mAllBlocked;
            emptyRes = R.string.booster_empty_blocked;
        }

        mDisplayed.clear();
        for (AppItem it : src) {
            if (mQuery.isEmpty()
                    || it.label.toLowerCase(Locale.US).contains(mQuery)
                    || it.pkg.toLowerCase(Locale.US).contains(mQuery)
                    || it.status.toLowerCase(Locale.US).contains(mQuery)) {
                mDisplayed.add(it);
            }
        }
        mAdapter.notifyDataSetChanged();
        if (mDisplayed.isEmpty()) {
            mTvEmpty.setVisibility(View.VISIBLE);
            mTvEmpty.setText(emptyRes);
        } else {
            mTvEmpty.setVisibility(View.GONE);
        }
    }

    private void showBlockedInfoDialog(AppItem item) {
        int msgRes;
        if ("debuggable".equals(item.status)) {
            msgRes = R.string.booster_blocked_msg_debuggable;
        } else if ("vmSafeMode".equals(item.status)) {
            msgRes = R.string.booster_blocked_msg_vmsafemode;
        } else {
            msgRes = R.string.booster_blocked_msg_embedded;
        }
        new AlertDialog.Builder(this)
                .setTitle(R.string.booster_blocked_title)
                .setMessage(getString(msgRes, item.label, item.pkg))
                .setPositiveButton(R.string.btn_ok, null)
                .show();
    }

    private String resolveLabel(String pkg) {
        String cached = mLabelCache.get(pkg);
        if (cached != null) return cached;
        String out = pkg;
        try {
            ApplicationInfo ai = mPm.getApplicationInfo(pkg, PackageManager.MATCH_UNINSTALLED_PACKAGES);
            CharSequence lbl = mPm.getApplicationLabel(ai);
            if (lbl != null && lbl.length() > 0) out = lbl.toString();
        } catch (Throwable ignored) {}
        mLabelCache.put(pkg, out);
        return out;
    }

    private Drawable resolveIcon(String pkg) {
        if (mIconCache.containsKey(pkg)) return mIconCache.get(pkg);
        Drawable d = null;
        try {
            d = mPm.getApplicationIcon(pkg);
        } catch (Throwable ignored) {}
        if (mIconCache.size() < 240) mIconCache.put(pkg, d);
        return d;
    }

    private static int parseIntSafe(String[] arr, int idx) {
        if (idx >= arr.length) return 0;
        try {
            return Integer.parseInt(arr[idx].trim());
        } catch (Throwable ignored) {
            return 0;
        }
    }

    private static void setSysProp(String key, String val) {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Method set = sp.getMethod("set", String.class, String.class);
            set.invoke(null, key, val);
        } catch (Throwable ignored) {}
    }

    private final class AppAdapter extends RecyclerView.Adapter<AppAdapter.VH> {
        @NonNull
        @Override
        public VH onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
            View v = LayoutInflater.from(parent.getContext()).inflate(R.layout.item_booster_app, parent, false);
            return new VH(v);
        }

        @Override
        public void onBindViewHolder(@NonNull VH h, int pos) {
            final AppItem item = mDisplayed.get(pos);
            h.tvLabel.setText(item.label);
            h.tvPkg.setText(item.pkg);
            h.tvStatus.setText(item.status);
            if (item.category == TAB_OPT) {
                h.tvStatus.setTextColor(COLOR_OPT);
            } else if (item.category == TAB_BLOCKED) {
                h.tvStatus.setTextColor(COLOR_BLOCKED);
            } else {
                h.tvStatus.setTextColor(COLOR_UNOPT);
            }

            Drawable ic = item.icon != null ? item.icon : resolveIcon(item.pkg);
            item.icon = ic;
            if (ic != null) {
                h.ivIcon.setImageDrawable(ic);
            } else {
                h.ivIcon.setImageResource(R.drawable.ic_rom_settings);
            }

            h.itemView.setOnClickListener(v -> {
                if (item.category == TAB_BLOCKED) {
                    showBlockedInfoDialog(item);
                    return;
                }
                if (mIsRunning) return;
                new AlertDialog.Builder(AppBoosterActivity.this)
                        .setTitle(R.string.booster_single_title)
                        .setMessage(getString(R.string.booster_single_msg, item.label, item.pkg))
                        .setNegativeButton(R.string.btn_cancel, null)
                        .setPositiveButton(R.string.booster_btn_optimize_now,
                                (d, w) -> startOptimizationWithQueue("single", "", item.pkg))
                        .show();
            });
        }

        @Override
        public int getItemCount() {
            return mDisplayed.size();
        }

        final class VH extends RecyclerView.ViewHolder {
            final ImageView ivIcon;
            final TextView tvLabel;
            final TextView tvPkg;
            final TextView tvStatus;

            VH(View v) {
                super(v);
                ivIcon = v.findViewById(R.id.booster_item_icon);
                tvLabel = v.findViewById(R.id.booster_item_label);
                tvPkg = v.findViewById(R.id.booster_item_pkg);
                tvStatus = v.findViewById(R.id.booster_item_status);
            }
        }
    }
}
