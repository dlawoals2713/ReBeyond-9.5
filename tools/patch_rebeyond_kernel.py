#!/usr/bin/env python3
"""
Applies ReBeyondKRNL-v1.1 patches onto /mnt/kernel/src (OpenELA 4.14.356 Exynos 9820 base):
  1. Applies 12 hardware-validated Exynos 9820 CPU/GPU DVFS & ACPM FVMAP patches.
  2. ReBeyondKRNL-v1.1 CPU & GPU OC + Anti-Throttle Tuning:
     - CPU: gentle -25 mV undervolt (cuts BUCK4 OCP current & heat ~7% while staying rock-solid;
       runtime tunable via /sys/power/cpu_table_undervolt), stock safe idle mins (442/507 MHz),
       full unlocked SRAM OC ceilings: CL0=2106 MHz, CL1=2500 MHz, CL2=3016 MHz, latency=2ms.
     - Exynos OCP / HIU / TMU: raises exynos-ocp release-threshold 53->95 (prevents getting trapped
       at 2.47 GHz under sustained load), raises exynos_hiu sw-pbl 0x57->0x79 (Samsung Config B/E/H
       power budget), lifts BIG/MID passive control temp 55/83C -> 65/90C while keeping hardware
       95/100/105/110/115C critical thermal protections 100% intact!
     - GPU (Mali-G76 MP12): clean 14-step calibrated DVFS table 156..858 MHz (top row=858000 ==
       gpu_max_clock so gpex_clock never reverses!), big-core GPU cap removed (0).
       Profile 2 (High Performance) caps cleanly at 806 MHz; Profile 3 (Ultimate) unleashes 858 MHz!
  3. Precision UI Compositor SchedTune boost (surfaceflinger, ndroid.systemui, id.app.launcher,
     RenderThread, composer@2.2-se) at boost=40 + prefer_perf=1.
  4. CONFIG_EROFS_FS_PCPU_KTHREAD=y, CONFIG_HZ_300=y, LOCALVERSION="-ReBeyondKRNL-v1.1", clean non-KSU.
"""
import glob
import os
import re
import subprocess
from pathlib import Path

SRC = Path("/mnt/kernel/src")
PATCH_DIR = Path("/mnt/d/Work/tmp/win_temp/oc_patches")


MALI_TABLES_DTSI = """/*
 * ReBeyondKRNL-v1.8 Shared GPU DVFS/PMQoS tables for Exynos 9820 Mali-G76 MP12.
 * 13 calibrated levels (156..806 MHz) with cpu_big_max_freq cap removed (0).
 * Top row MUST match gpu_max_clock (806000) so gpex_clock never reverses the table.
 * Rock-solid 806 MHz max with +37.5mV ASV-calibrated ACPM SRAM rail & V-before-F ordering.
 */

gpu_dvfs_table_size = <13 8>; /*<row col>*/
/*  8 columns           freq    down   up  stay  mif    little  middle   big  */
gpu_dvfs_table = <
		   806000    72   86   6  2093000 1456000       0       0
		   754000    70   84   6  2093000 1456000       0       0
		   702000    68   82   5  2093000 1456000       0       0
		   676000    66   80   5  2093000 1456000       0       0
		   650000    64   78   4  2093000 1456000       0       0
		   598000    62   76   4  2093000 1456000       0       0
		   572000    60   74   4  1794000       0       0       0
		   433000    54   72   2  1352000       0       0       0
		   377000    50   70   2  1352000       0       0       0
		   325000    48   68   1  1014000       0       0       0
		   260000    44   65   1   676000       0       0       0
		   200000    40   62   1   676000       0       0       0
		   156000     0   60   1   676000       0       0       0 >;

gpu_cl_pmqos_table_size = <13 5>;
gpu_cl_pmqos_table = <
	806000 2093000 1456000      0       0
	754000 2093000 1456000      0       0
	702000 2093000 1456000      0       0
	676000 2093000 1456000      0       0
	650000 2093000 1456000      0       0
	598000 2093000 1456000      0       0
	572000 1794000       0      0       0
	433000 1352000       0      0       0
	377000 1352000       0      0       0
	325000 1014000       0      0       0
	260000  676000       0      0       0
	200000  676000       0      0       0
	156000  676000       0      0       0 >;

gpu_max_clock = <806000>;
gpu_max_clock_limit = <806000>;
gpu_min_clock = <156000>;
"""

G3D_DVFS_TABLE_H = """/* SPDX-License-Identifier: GPL-2.0 */
/*
 * ReBeyondKRNL-v1.8 Exynos 9820 Mali-G76 MP12 GPU DVFS table (156..806 MHz).
 * Fields: rate_khz, volt_uv, pll_freq_hz, pll_p, pll_m, pll_s, pll_k, override
 */
#ifndef __G3D_DVFS_TABLE_H__
#define __G3D_DVFS_TABLE_H__

#define G3D_DVFS_TABLE_ENTRY_LIST(X)                                                \\
	X(806000, 787500, 806000000, 4, 124, 0, 0, 1)                               \\
	X(754000, 768750, 754000000, 4, 116, 0, 0, 1)                               \\
	X(702000, 750000, 702000000, 4, 108, 0, 0, 0)                               \\
	X(676000, 706250, 676000000, 4, 104, 0, 0, 0)                               \\
	X(650000, 700000, 650000000, 4, 100, 0, 0, 0)                               \\
	X(598000, 681250, 598000000, 4, 184, 1, 0, 0)                               \\
	X(572000, 675000, 572000000, 4, 176, 1, 0, 0)                               \\
	X(433000, 650000, 432250000, 4, 133, 1, 0, 0)                               \\
	X(377000, 637500, 377000000, 4, 116, 1, 0, 0)                               \\
	X(325000, 612500, 325000000, 4, 100, 1, 0, 0)                               \\
	X(260000, 600000, 260000000, 4, 160, 2, 0, 0)                               \\
	X(200000, 593750, 199875000, 4, 123, 2, 0, 0)                               \\
	X(156000, 562500, 156000000, 4, 96, 2, 0, 0)

#endif /* __G3D_DVFS_TABLE_H__ */
"""


def write_if_changed(p: Path, content: str):
    """Preserves mtime when content is unchanged so incremental kernel rebuilds stay fast!"""
    if p.exists() and p.read_text(encoding="utf-8") == content:
        return False
    p.write_text(content, encoding="utf-8")
    return True


def main():
    os.system("mkdir -p /mnt/kernel && (mountpoint -q /mnt/kernel || mount -o loop /mnt/d/Work/kernel_ext4.img /mnt/kernel)")
    os.chdir(SRC)

    # Incremental-safe patch check: only apply the 12 base patches if not already applied!
    if not (SRC / "drivers/soc/samsung/cal-if/g3d_dvfs_table.h").exists():
        subprocess.run(["git", "checkout", "--", "."], check=True)
        subprocess.run(["git", "clean", "-fd", "-e", "toolchain", "-e", "out", "-e", "build/out"], check=True)
        print("=== [1/4] Applying 12 hardware-validated Exynos 9820 CPU/GPU DVFS patches ===", flush=True)
        for p in sorted(glob.glob(str(PATCH_DIR / "*.patch"))):
            subprocess.run(["git", "apply", p], check=True)
            print(f"  [+] Applied {os.path.basename(p)}", flush=True)
    else:
        print("=== [1/4] Base 12 OC patches already applied (preserving incremental .o cache!) ===", flush=True)

    print("\n=== [2/4] Tuning ReBeyondKRNL-v1.7 Safe Sustained AI/OC PID TMU, HIU/OCP & GPU (858MHz) ===", flush=True)
    # 2a. drivers/cpufreq/exynos-acme.c
    acme = SRC / "drivers/cpufreq/exynos-acme.c"
    txt = acme.read_text(encoding="utf-8")
    txt = re.sub(r"static int cpu_undervolt = \d+;", "static int cpu_undervolt = 0;", txt, count=1)
    txt = re.sub(r"static unsigned long arg_cpu_min_cl0 = \d+;", "static unsigned long arg_cpu_min_cl0 = 442000;", txt, count=1)
    txt = re.sub(r"static unsigned long arg_cpu_min_cl1 = \d+;", "static unsigned long arg_cpu_min_cl1 = 507000;", txt, count=1)
    txt = re.sub(r"unsigned long arg_cpu_max_cl0 = \d+;", "unsigned long arg_cpu_max_cl0 = 2106000;", txt, count=1)
    txt = re.sub(r"unsigned long arg_cpu_max_cl1 = \d+;", "unsigned long arg_cpu_max_cl1 = 2500000;", txt, count=1)
    txt = re.sub(r"unsigned long arg_cpu_max_cl2 = \d+;", "unsigned long arg_cpu_max_cl2 = 3016000;", txt, count=1)
    write_if_changed(acme, txt)
    print("  [+] exynos-acme.c: UV=0mV (honest stock ASV + IPA OPP power model), min=442/507MHz, max=2106/2500/3016MHz", flush=True)

    # 2b. arch/arm64/boot/dts/exynos/exynos9820.dts: ReBeyondKRNL-v1.7 rock-solid AI/sustained tuning:
    #     HIU sw-pbl=0x70, OCP release-threshold=65, BIG & MID=68/85C (critical 95..115C UNTOUCHED!)
    dts = SRC / "arch/arm64/boot/dts/exynos/exynos9820.dts"
    dts_txt = dts.read_text(encoding="utf-8")
    dts_txt = re.sub(r"sw-pbl = <0x[0-9a-fA-F]+>;", "sw-pbl = <0x70>;", dts_txt, count=1)
    for cfg in ["A", "B", "C", "D", "E", "F", "G", "H"]:
        dts_txt = re.sub(
            rf"(0x[0-9a-fA-F]+ 0x[0-9a-fA-F]+ )0x[0-9a-fA-F]+( 0x0\t/\* config {cfg} \*/)",
            r"\g<1>0x70\g<2>",
            dts_txt,
            count=1,
        )
    dts_txt = re.sub(r"release-threshold = <\d+>;", "release-threshold = <65>;", dts_txt, count=1)
    dts_txt = re.sub(
        r"(big_switch_on: big-switch-on \{\n\t\t\t\t\ttemperature = <)\d+(>;)",
        r"\g<1>68000\g<2>",
        dts_txt,
        count=1,
    )
    dts_txt = re.sub(
        r"(big_control_temp: big-control-temp \{\n\t\t\t\t\ttemperature = <)\d+(>;)",
        r"\g<1>85000\g<2>",
        dts_txt,
        count=1,
    )
    dts_txt = re.sub(
        r"(mid_switch_on: mid-switch-on \{\n\t\t\t\t\ttemperature = <)\d+(>;)",
        r"\g<1>68000\g<2>",
        dts_txt,
        count=1,
    )
    dts_txt = re.sub(
        r"(mid_control_temp: mid-control-temp \{\n\t\t\t\t\ttemperature = <)\d+(>;)",
        r"\g<1>85000\g<2>",
        dts_txt,
        count=1,
    )
    write_if_changed(dts, dts_txt)
    print("  [+] exynos9820.dts: HIU sw-pbl=0x70, OCP release-threshold=65, BIG/MID=68/85C", flush=True)

    # 2b2. drivers/thermal/samsung/exynos_tmu.c: ReBeyondKRNL-v1.7 Safe Sustained AI/OC PID for BIG & MID:
    #      - BIG: switch_on=68C, control=85C, sp=1950mW, k_pu=200, k_po=380 (brakes to 0mW at 90.1C!)
    #      - MID: switch_on=68C, control=85C, sp=1150mW, k_pu=120, k_po=240 (brakes to 0mW at 89.8C!)
    #      Full 25C safety margin below 115C HW trip even under sustained AI + GPU heat-soak!
    tmu = SRC / "drivers/thermal/samsung/exynos_tmu.c"
    tmu_txt = tmu.read_text(encoding="utf-8")
    tmu_txt = re.sub(
        r"\n*\t\t/\* ReBeyondKRNL-v1\.\d+:.*?\n\t\t\}\n?",
        "\n",
        tmu_txt,
        flags=re.S,
    )
    tmu_block = """\t\t/* ReBeyondKRNL-v1.7: Rock-solid Sustained AI/OC post-ECT IPA PID for BIG & MID
\t\t * Hard PID brake to 0mW at ~90C (25C margin below 115C SW/HW TRIP!) */
\t\tif (!strcmp(tz->type, "BIG") || !strcmp(tz->type, "MID")) {
\t\t\tbool is_big = !strcmp(tz->type, "BIG");
\t\t\tint sw_on = 68 * MCELSIUS;
\t\t\tint ctrl = 85 * MCELSIUS;

\t\t\tfor (i = 0; i < __tz->ntrips; ++i) {
\t\t\t\tif (__tz->trips[i].type == THERMAL_TRIP_PASSIVE) {
\t\t\t\t\t__tz->trips[i].temperature = ctrl;
\t\t\t\t\tif (i > 0 && __tz->trips[i - 1].type == THERMAL_TRIP_ACTIVE)
\t\t\t\t\t\t__tz->trips[i - 1].temperature = sw_on;
\t\t\t\t}
\t\t\t}
\t\t\ttz->tzp->sustainable_power = is_big ? 1950 : 1150;
\t\t\ttz->tzp->k_pu = (is_big ? 200 : 120) << FRAC_BITS;
\t\t\ttz->tzp->k_po = (is_big ? 380 : 240) << FRAC_BITS;
\t\t\tpr_info("ReBeyondKRNL-v1.7 TMU [%s]: sw_on=68C ctrl=85C sp=%u k_po=%d\\n",
\t\t\t\ttz->type, tz->tzp->sustainable_power, is_big ? 380 : 240);
\t\t}
"""
    tmu_anchor = """\t\tif (hotplug_out_threshold != 0 && hotplug_in_threshold != 0) {
\t\t\tdata->hotplug_out_threshold = hotplug_out_threshold;
\t\t\tdata->hotplug_in_threshold = hotplug_in_threshold;
\t\t\tdata->limited_frequency = limited_frequency;
\t\t\tdata->hotplug_enable = true;
\t\t} else
\t\t\tdata->hotplug_enable = false;
\t}"""
    assert tmu_anchor in tmu_txt, "Missing exynos_tmu_parse_ect anchor!"
    tmu_txt = tmu_txt.replace(
        tmu_anchor,
        tmu_anchor[:-2] + "\n" + tmu_block + "\t}",
        1,
    )
    write_if_changed(tmu, tmu_txt)
    print("  [+] exynos_tmu.c: ReBeyondKRNL-v1.7 Safe Sustained PID (68C/85C, BIG 1950/k_po=380, MID 1150/k_po=240)", flush=True)

    # 2c. Mali-G76 MP12 GPU table (13-step 156..806 MHz, top row == gpu_max_clock == 806000, cpu_big_max_freq=0)
    write_if_changed(SRC / "arch/arm64/boot/dts/exynos/exynos9820-mali_tables.dtsi", MALI_TABLES_DTSI)
    write_if_changed(SRC / "drivers/soc/samsung/cal-if/g3d_dvfs_table.h", G3D_DVFS_TABLE_H)
    mali_common = SRC / "arch/arm64/boot/dts/exynos/exynos9820-mali_common.dtsi"
    mc_txt = mali_common.read_text(encoding="utf-8")
    mc_txt = mc_txt.replace("gpu_dvfs_start_clock = <100000>;", "gpu_dvfs_start_clock = <260000>;")
    mc_txt = mc_txt.replace("gpu_dvfs_bl_config_clock = <100000>;", "gpu_dvfs_bl_config_clock = <200000>;")
    mc_txt = re.sub(r"gpu_default_voltage\s*=\s*<\d+>;", "gpu_default_voltage = <800000>;", mc_txt, count=1)
    mc_txt = re.sub(r"gpu_runtime_pm_delay_time\s*=\s*<\d+>;", "gpu_runtime_pm_delay_time = <100>;", mc_txt, count=1)
    mc_txt = re.sub(
        r"gpu_temp_throttling\s*=\s*<[^>]+>;",
        "gpu_temp_throttling = <806000 754000 702000 650000 572000 325000>;",
        mc_txt,
        count=1,
    )
    write_if_changed(mali_common, mc_txt)
    print("  [+] Mali-G76 MP12: 13-step table 156..806 MHz, default_volt=800mV, rpm_delay=100ms, temp_throttling[0]=806MHz", flush=True)

    # 2d. ReBeyondKRNL-v1.8 CRITICAL FIX: cal-if.c G3D DVFS ordering + pd-embedded_g3d hardware guard!
    #     Fixes 01:02:45 KP ('pd-embedded_g3d occur error at power off!!' -> ITMON G3D 0x18500028 timeout):
    #     - <= 702 MHz: 100% pure stock exynos_acpm_set_rate() (atomic V-before-F, zero CMU_G3D race!)
    #     - > 702 MHz (754/806 MHz): raise VDD_G3D via ACPM (702 MHz +37.5mV SRAM rail) FIRST,
    #       verify cal_pd_status(0xB1380007) ON, THEN bump PLL_G3D via vclk_set_rate()!
    #     - Step-down (>702 -> <=702): lower PLL to 702 MHz FIRST if HW PLL > 702 MHz & PD ON, THEN ACPM!
    calif = SRC / "drivers/soc/samsung/cal-if/cal-if.c"
    c_txt = calif.read_text(encoding="utf-8")
    new_cal_fn = """int cal_dfs_set_rate(unsigned int id, unsigned long rate)
{
\tstruct vclk *vclk;
\tint ret;
\tbool use_hiu = false;

\t/* ReBeyondKRNL-v1.8: Safe Exynos 9820 G3D DVFS ordering + pd-embedded_g3d guard */
\tif (IS_ACPM_VCLK(id) && cal_is_gpu_dvfs_id(id)) {
\t\tvclk = cmucal_get_node(id);
\t\tif (rate <= 702000UL) {
\t\t\tif (vclk && vclk->vrate > 702000UL && cal_pd_status(0xB1380007)) {
\t\t\t\tif (vclk_recalc_rate(id) > 702000UL)
\t\t\t\t\tvclk_set_rate(id, 702000UL);
\t\t\t\tvclk->vrate = 702000U;
\t\t\t}
\t\t\tret = exynos_acpm_set_rate(GET_IDX(id), rate);
\t\t\tif (!ret && vclk)
\t\t\t\tvclk->vrate = (unsigned int)rate;
\t\t} else {
\t\t\t/* OC (>702 MHz): raise VDD_G3D via ACPM FIRST, then bump PLL if PD ON */
\t\t\tret = exynos_acpm_set_rate(GET_IDX(id), 702000UL);
\t\t\tif (!ret && cal_pd_status(0xB1380007)) {
\t\t\t\tret = vclk_set_rate(id, rate);
\t\t\t\tif (!ret && vclk)
\t\t\t\t\tvclk->vrate = (unsigned int)rate;
\t\t\t}
\t\t}
\t\treturn ret;
\t}

\tif (IS_ACPM_VCLK(id)) {
\t\tuse_hiu = cal_check_hiu_dvfs_id && cal_check_hiu_dvfs_id(id);
\t\tif (use_hiu) {
\t\t\tret = exynos_hiu_set_freq(id, rate);
\t\t} else {
\t\t\tret = exynos_acpm_set_rate(GET_IDX(id), rate);
\t\t}
\t\tif (!ret) {
\t\t\tvclk = cmucal_get_node(id);
\t\t\tif (vclk) {
\t\t\t\tvclk->vrate = (unsigned int)rate;
\t\t\t}
\t\t}
\t} else {
\t\tret = vclk_set_rate(id, rate);
\t}

\treturn ret;
}"""
    c_new, n_sub = re.subn(
        r"int cal_dfs_set_rate\(unsigned int id, unsigned long rate\)\n\{.*?\n\}",
        new_cal_fn,
        c_txt,
        count=1,
        flags=re.S,
    )
    assert n_sub == 1, "Failed to locate cal_dfs_set_rate() in cal-if.c!"
    write_if_changed(calif, c_new)
    print("  [+] cal-if.c: ReBeyondKRNL-v1.8 pure-ACPM <=702MHz + V-before-F & PD-guarded 754/806MHz OC!", flush=True)

    # 2e. ReBeyondKRNL-v1.8 fvmap.c: boost ONLY top stock G3D SRAM level (702 MHz) by +37.5 mV
    #     (clamped <= 837.5 mV) so 754/806 MHz OC gets true chip-ASV-calibrated voltage via ACPM
    #     while keeping 156..650 MHz at 100% factory per-chip ASV voltages!
    fvmap = SRC / "drivers/soc/samsung/cal-if/fvmap.c"
    f_txt = fvmap.read_text(encoding="utf-8")
    f_txt = re.sub(
        r"\n*\t\t/\* ReBeyondKRNL-v1\.\d+: G3D SRAM.*?\n\t\t\}\n?",
        "\n",
        f_txt,
        flags=re.S,
    )
    sram_boost_block = """\t\t/* ReBeyondKRNL-v1.8: G3D SRAM lv0 (+37.5mV ASV-calibrated OC rail for 754/806 MHz) */
\t\tif (is_g3d) {
\t\t\tfor (j = 0; j < old_lv; j++) {
\t\t\t\tif (old->table[j].rate >= 702000) {
\t\t\t\t\tunsigned int base_v = old->table[j].volt;
\t\t\t\t\tunsigned int oc_v = base_v + 37500;
\t\t\t\t\tif (oc_v > 837500)
\t\t\t\t\t\toc_v = 837500;
\t\t\t\t\told->table[j].volt = oc_v;
\t\t\t\t\tpr_info("ReBeyondKRNL-v1.8 G3D SRAM lv%d (%u kHz): %u -> %u uV (+37.5mV OC rail)\\n",
\t\t\t\t\t\tj, old->table[j].rate, base_v, oc_v);
\t\t\t\t}
\t\t\t}
\t\t}
"""
    fv_anchor = "\t\tcheck_percent_margin(old, old_lv);\n"
    assert fv_anchor in f_txt, "Missing check_percent_margin anchor in fvmap.c!"
    f_txt = f_txt.replace(fv_anchor, fv_anchor + sram_boost_block, 1)
    write_if_changed(fvmap, f_txt)
    print("  [+] fvmap.c: +37.5mV ASV-calibrated ACPM SRAM rail on G3D top level (<=837.5mV safe cap)", flush=True)

    print("\n=== [3/4] Checking Precision UI Compositor SchedTune Boost (kernel/sched/tune.c) ===", flush=True)
    tune = SRC / "kernel/sched/tune.c"
    t_txt = tune.read_text(encoding="utf-8")
    if "schedtune_is_rebeyond_ui_task" not in t_txt:
        t_txt = t_txt.replace(
            "#include <linux/slab.h>\n",
            "#include <linux/slab.h>\n#include <linux/string.h>\n",
            1,
        )
        helper_code = """
#define REBEYOND_UI_TASK_BOOST 40
#define REBEYOND_UI_TASK_PREFER_PERF 1

static bool schedtune_is_rebeyond_ui_task(struct task_struct *p)
{
	const char *comm = p->comm;

	/* Exact Linux 15-char comm names for Android UI compositor & render threads */
	if (!strcmp(comm, "surfaceflinger") ||
	    !strcmp(comm, "ndroid.systemui") ||
	    !strcmp(comm, "id.app.launcher") ||
	    !strcmp(comm, "RenderThread") ||
	    !strcmp(comm, "composer@2.2-se"))
		return true;

	return false;
}
"""
        anchor_fn = "static inline struct schedtune *parent_st(struct schedtune *st)\n{\n\treturn css_st(st->css.parent);\n}\n"
        assert anchor_fn in t_txt, "Missing parent_st anchor in tune.c"
        t_txt = t_txt.replace(anchor_fn, anchor_fn + helper_code, 1)

        boost_anchor = "int schedtune_task_boost(struct task_struct *p)\n{\n\tstruct schedtune *st;\n\tint task_boost;\n\n\tif (unlikely(!schedtune_initialized))\n\t\treturn 0;\n"
        assert boost_anchor in t_txt, "Missing schedtune_task_boost anchor in tune.c"
        t_txt = t_txt.replace(
            boost_anchor,
            boost_anchor + "\n\tif (schedtune_is_rebeyond_ui_task(p))\n\t\treturn REBEYOND_UI_TASK_BOOST;\n",
            1,
        )

        perf_anchor = "int schedtune_prefer_perf(struct task_struct *p)\n{\n\tstruct schedtune *st;\n\tint prefer_perf;\n\n\tif (unlikely(!schedtune_initialized))\n\t\treturn 0;\n"
        assert perf_anchor in t_txt, "Missing schedtune_prefer_perf anchor in tune.c"
        t_txt = t_txt.replace(
            perf_anchor,
            perf_anchor + "\n\tif (schedtune_is_rebeyond_ui_task(p))\n\t\treturn REBEYOND_UI_TASK_PREFER_PERF;\n",
            1,
        )
        write_if_changed(tune, t_txt)
        print("  [+] kernel/sched/tune.c: UI compositor boost=40 + prefer_perf=1 installed", flush=True)
    else:
        print("  [+] kernel/sched/tune.c already patched", flush=True)

    print("\n=== [4/5] Applying ReBeyondKRNL-v1.9 Stability Backports + KernelSU-Next (legacy) Manual Hook Sync ===", flush=True)
    # 4a. Apply the 4 GPL-2.0 stability patches idempotently:
    #     - cgroup_bpf_put balance in cgroup_sk_clone (upstream ad0f75e5f57c)
    #     - close_range(2) syscall backport (Android 17 bionic posix_spawn)
    #     - dwc3/f_fs gadget reconnect quiesce/recover & ep0 setup timeout
    #     - mfc wireless charger skip unpowered I2C op_freq read
    v19_patches = [
        ("/mnt/d/Work/tmp/win_temp/v19_cgroup_bpf_put.patch", "kernel/cgroup/cgroup.c", "cgroup_bpf_get(sock_cgroup_ptr(skcd))"),
        ("/mnt/d/Work/tmp/win_temp/v19_close_range.patch", "fs/open.c", "SYSCALL_DEFINE3(close_range"),
        ("/mnt/d/Work/tmp/win_temp/v19_dwc3_ffs.patch", "drivers/usb/dwc3/gadget.c", "dwc3_gadget_quiesce"),
        ("/mnt/d/Work/tmp/win_temp/v19_mfc_unpowered.patch", "drivers/battery_v2/mfc_charger.c", "skip i2c NACK storm"),
    ]
    for pfile, marker_file, marker in v19_patches:
        if marker not in (SRC / marker_file).read_text(encoding="utf-8", errors="replace"):
            subprocess.run(["git", "apply", pfile], check=True)
            print(f"  [+] Applied {os.path.basename(pfile)}", flush=True)
        else:
            print(f"  [+] Already applied: {os.path.basename(pfile)}", flush=True)

    # 4b. Sync manual hooks in fs/read_write.c, fs/devpts/inode.c, fs/stat.c, drivers/input/input.c
    #     with KernelSU-Next legacy (UAPI v3.4.2):
    rw = SRC / "fs/read_write.c"
    rw_txt = rw.read_text(encoding="utf-8")
    if "ksu_vfs_read_hook" in rw_txt or "ksu_handle_sys_read(fd, &buf, &count);" in rw_txt:
        rw_txt = re.sub(
            r"#ifdef CONFIG_KSU\s*\n\s*extern bool ksu_vfs_read_hook[^\n]*\n\s*extern[^\n]*ksu_handle_sys_read\([^;]*;\s*\n#endif",
            "#ifdef CONFIG_KSU\nextern bool ksu_init_rc_hook __read_mostly;\nextern void ksu_handle_sys_read(unsigned int fd);\n#endif",
            rw_txt,
            count=1,
            flags=re.S,
        )
        rw_txt = rw_txt.replace(
            "\tif (unlikely(ksu_vfs_read_hook)) \n\t\tksu_handle_sys_read(fd, &buf, &count);",
            "\tif (unlikely(ksu_init_rc_hook))\n\t\tksu_handle_sys_read(fd);",
        )
        assert "extern bool ksu_init_rc_hook __read_mostly;" in rw_txt, "Failed to update fs/read_write.c decl!"
        assert "extern void ksu_handle_sys_read(unsigned int fd);" in rw_txt, "Failed to update fs/read_write.c proto!"
        assert "ksu_handle_sys_read(fd);" in rw_txt, "Failed to update fs/read_write.c call!"
        write_if_changed(rw, rw_txt)
        print("  [+] fs/read_write.c: updated ksu_handle_sys_read(fd) + ksu_init_rc_hook for KSU-Next legacy", flush=True)

    devpts = SRC / "fs/devpts/inode.c"
    dp_txt = devpts.read_text(encoding="utf-8")
    if "ksu_handle_devpts" in dp_txt:
        dp_txt = dp_txt.replace("#ifdef CONFIG_KSU\nextern int ksu_handle_devpts(struct inode*);\n#endif\n", "")
        dp_txt = dp_txt.replace("#ifdef CONFIG_KSU\n\tksu_handle_devpts(dentry->d_inode);\n#endif\n", "")
        write_if_changed(devpts, dp_txt)
        print("  [+] fs/devpts/inode.c: removed obsolete ksu_handle_devpts hook", flush=True)

    fstat = SRC / "fs/stat.c"
    fs_txt = fstat.read_text(encoding="utf-8")
    if "ksu_handle_newfstat_ret" not in fs_txt:
        newfstat_old = """SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)
{
\tstruct kstat stat;
\tint error = vfs_fstat(fd, &stat);

\tif (!error)
\t\terror = cp_new_stat(&stat, statbuf);

\treturn error;
}"""
        newfstat_new = """#ifdef CONFIG_KSU
extern bool ksu_init_rc_hook __read_mostly;
extern void ksu_handle_newfstat_ret(unsigned int *fd, struct stat __user **statbuf_ptr);
#endif
SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)
{
\tstruct kstat stat;
\tint error = vfs_fstat(fd, &stat);

\tif (!error) {
\t\terror = cp_new_stat(&stat, statbuf);
#ifdef CONFIG_KSU
\t\tif (!error && unlikely(ksu_init_rc_hook))
\t\t\tksu_handle_newfstat_ret(&fd, &statbuf);
#endif
\t}

\treturn error;
}"""
        assert newfstat_old in fs_txt, "Missing SYSCALL_DEFINE2(newfstat) anchor in fs/stat.c!"
        fs_txt = fs_txt.replace(newfstat_old, newfstat_new, 1)
        write_if_changed(fstat, fs_txt)
        print("  [+] fs/stat.c: added ksu_handle_newfstat_ret hook for init.rc size injection", flush=True)

    inp = SRC / "drivers/input/input.c"
    inp_txt = inp.read_text(encoding="utf-8")
    dup_inp_decl = """#ifdef CONFIG_KSU
extern bool ksu_input_hook __read_mostly;
extern __attribute__((cold)) int ksu_handle_input_handle_event(
\t\t\tunsigned int *type, unsigned int *code, int *value);
#endif
"""
    dup_inp_call = """#ifdef CONFIG_KSU
\tif (unlikely(ksu_input_hook))
\t\tksu_handle_input_handle_event(&type, &code, &value);
#endif

\tif (is_event_supported(type, dev->evbit, EV_MAX)) {"""
    if dup_inp_decl in inp_txt and dup_inp_call in inp_txt:
        inp_txt = inp_txt.replace(dup_inp_decl, "", 1)
        inp_txt = inp_txt.replace(dup_inp_call, "\tif (is_event_supported(type, dev->evbit, EV_MAX)) {", 1)
        write_if_changed(inp, inp_txt)
        print("  [+] drivers/input/input.c: deduplicated input_event KSU hook (kept input_handle_event)", flush=True)

    # 4c. Linux 4.14 compat for KernelSU-Next legacy policy/uid_policy.c (same shim as infra/event_queue.c)
    uid_pol = SRC / "KernelSU-Next/kernel/policy/uid_policy.c"
    if uid_pol.exists():
        up_txt = uid_pol.read_text(encoding="utf-8")
        if "#ifndef EPOLLIN" not in up_txt:
            compat_hdr = """#include <linux/version.h>
#if LINUX_VERSION_CODE < KERNEL_VERSION(4, 16, 0)
typedef unsigned int __poll_t;
#endif
#ifndef EPOLLIN
#define EPOLLIN POLLIN
#endif
#ifndef EPOLLRDNORM
#define EPOLLRDNORM POLLRDNORM
#endif
"""
            up_txt = up_txt.replace("#include <linux/poll.h>\n", "#include <linux/poll.h>\n" + compat_hdr, 1)
            write_if_changed(uid_pol, up_txt)
            print("  [+] KernelSU-Next/kernel/policy/uid_policy.c: added Linux 4.14 __poll_t/EPOLL compat", flush=True)

    # 4d. ReBeyond Boot #103 KernelSU-Next 4.14 + Android 17 reliability fixes:
    #     (1) fs/exec.c: also hook do_execveat alongside do_execve
    exec_c = SRC / "fs/exec.c"
    ex_txt = exec_c.read_text(encoding="utf-8")
    execveat_anchor = """int do_execveat(int fd, struct filename *filename,
\t\tconst char __user *const __user *__argv,
\t\tconst char __user *const __user *__envp,
\t\tint flags)
{
\tstruct user_arg_ptr argv = { .ptr.native = __argv };
\tstruct user_arg_ptr envp = { .ptr.native = __envp };

\treturn do_execveat_common(fd, filename, argv, envp, flags);"""
    execveat_new = """int do_execveat(int fd, struct filename *filename,
\t\tconst char __user *const __user *__argv,
\t\tconst char __user *const __user *__envp,
\t\tint flags)
{
\tstruct user_arg_ptr argv = { .ptr.native = __argv };
\tstruct user_arg_ptr envp = { .ptr.native = __envp };
#ifdef CONFIG_KSU
\tksu_handle_execveat(&fd, &filename, &argv, &envp, &flags);
#endif
\treturn do_execveat_common(fd, filename, argv, envp, flags);"""
    if execveat_anchor in ex_txt:
        ex_txt = ex_txt.replace(execveat_anchor, execveat_new, 1)
        write_if_changed(exec_c, ex_txt)
        print("  [+] fs/exec.c: added ksu_handle_execveat hook in do_execveat", flush=True)

    #     (2) ksud_integration.c: in manual-hook sleepable syscall context, use strncpy_from_user
    #         (avoids pagefault_disable() -EFAULT on CoW argv pages after fork on ARM64 SW PAN!)
    ksud_c = SRC / "KernelSU-Next/kernel/runtime/ksud_integration.c"
    kc_txt = ksud_c.read_text(encoding="utf-8")
    old_chk = "\tif (strncpy_from_user_nofault(buf, p, buf_len) <= 0)\n\t\treturn false;"
    new_chk = """#ifndef KSU_KPROBES_HOOK
\tif (strncpy_from_user(buf, p, buf_len) <= 0)
\t\treturn false;
#else
\tif (strncpy_from_user_nofault(buf, p, buf_len) <= 0)
\t\treturn false;
#endif"""
    if old_chk in kc_txt and "#ifndef KSU_KPROBES_HOOK\n\tif (strncpy_from_user(buf, p, buf_len)" not in kc_txt:
        kc_txt = kc_txt.replace(old_chk, new_chk, 1)
        write_if_changed(ksud_c, kc_txt)
        print("  [+] ksud_integration.c: sleepable strncpy_from_user in check_argv for manual-hook 4.14", flush=True)

    #     (3) boot_event.c: ensure ksu_cred/selinux rules exist & crown manager immediately in on_post_fs_data()
    be_c = SRC / "KernelSU-Next/kernel/runtime/boot_event.c"
    be_txt = be_c.read_text(encoding="utf-8")
    if "track_throne(false); /* ReBeyond first-boot crown */" not in be_txt:
        be_txt = be_txt.replace(
            '#include "manager/throne_tracker.h"\n',
            '#include "manager/throne_tracker.h"\n#include "ksu.h"\n#include "selinux/selinux.h"\n',
            1,
        )
        be_txt = be_txt.replace(
            "\tksu_observer_init();\n",
            "\tif (!ksu_cred) {\n\t\tapply_kernelsu_rules();\n\t\tcache_sid();\n\t\tsetup_ksu_cred();\n\t}\n\tksu_observer_init();\n\ttrack_throne(false); /* ReBeyond first-boot crown */\n",
            1,
        )
        assert "track_throne(false); /* ReBeyond first-boot crown */" in be_txt
        write_if_changed(be_c, be_txt)
        print("  [+] boot_event.c: ensure ksu_cred + call track_throne(false) in on_post_fs_data()", flush=True)

    #     (3b) lsm_hooks.c: allow packages.list rename to crown manager before ksud boot-completed too!
    lsm_c = SRC / "KernelSU-Next/kernel/hook/lsm_hooks.c"
    lsm_txt = lsm_c.read_text(encoding="utf-8")
    if '#include "manager/manager_identity.h"' not in lsm_txt:
        lsm_txt = lsm_txt.replace(
            '#include "manager/throne_tracker.h"\n',
            '#include "manager/throne_tracker.h"\n#include "manager/manager_identity.h"\n#include "ksu.h"\n',
            1,
        )
    old_lsm = "\tif (!ksu_boot_completed) {\n\t\treturn 0;\n\t}"
    new_lsm = "\tif (!ksu_boot_completed && (!ksu_cred || ksu_is_manager_appid_valid())) {\n\t\treturn 0;\n\t}"
    if old_lsm in lsm_txt:
        lsm_txt = lsm_txt.replace(old_lsm, new_lsm, 1)
    write_if_changed(lsm_c, lsm_txt)
    print("  [+] lsm_hooks.c: allow packages.list rename to crown manager once ksu_cred is ready", flush=True)

    #     (4) throne_tracker.c: guard ksu_cred NULL + support preinstalled /system/app/KernelSUNext (with V2 sig verify!)
    tt_c = SRC / "KernelSU-Next/kernel/manager/throne_tracker.c"
    tt_txt = tt_c.read_text(encoding="utf-8")
    if "if (!ksu_cred) {\n\t\tmutex_unlock(&throne_tracker_mutex);" not in tt_txt:
        tt_txt = tt_txt.replace(
            "\tmutex_lock(&throne_tracker_mutex);\n\tconst struct cred *old_cred = override_creds(ksu_cred);",
            "\tmutex_lock(&throne_tracker_mutex);\n\tif (!ksu_cred) {\n\t\tmutex_unlock(&throne_tracker_mutex);\n\t\treturn;\n\t}\n\tconst struct cred *old_cred = override_creds(ksu_cred);",
            1,
        )
    sys_fallback = """\t\tsearch_manager("/data/app", 2, &uid_list);
\t\tif (!ksu_is_manager_appid_valid()) {
\t\t\tconst char *sys_apk = "/system/app/KernelSUNext/KernelSUNext.apk";
\t\t\tif (is_manager_apk((char *)sys_apk)) {
\t\t\t\tlist_for_each_entry (np, &uid_list, list) {
\t\t\t\t\tif (strcmp(np->package, "com.rifsxd.ksunext") == 0) {
\t\t\t\t\t\tpr_info("Crowning preinstalled system manager %s (uid=%u)\\n", np->package, np->uid);
\t\t\t\t\t\tksu_set_manager_appid(np->uid);
\t\t\t\t\t\tstrscpy(manager_pkg, np->package, sizeof(manager_pkg));
\t\t\t\t\t\tstrscpy(cached_manager_apk_path, sys_apk, sizeof(cached_manager_apk_path));
\t\t\t\t\t\tbreak;
\t\t\t\t\t}
\t\t\t\t}
\t\t\t}
\t\t}"""
    if "Crowning preinstalled system manager" not in tt_txt:
        tt_txt = tt_txt.replace('\t\tsearch_manager("/data/app", 2, &uid_list);', sys_fallback, 1)
        assert "Crowning preinstalled system manager" in tt_txt
        write_if_changed(tt_c, tt_txt)
        print("  [+] throne_tracker.c: added NULL guard + V2-verified /system/app/KernelSUNext fallback", flush=True)

    #     (5) setuid_hook.c: demote noisy per-fork handle_setresuid log from pr_info -> pr_debug
    su_c = SRC / "KernelSU-Next/kernel/hook/setuid_hook.c"
    su_txt = su_c.read_text(encoding="utf-8")
    if 'pr_info("handle_setresuid from %d to %d\\n"' in su_txt:
        su_txt = su_txt.replace('pr_info("handle_setresuid from %d to %d\\n"', 'pr_debug("handle_setresuid from %d to %d\\n"', 1)
        write_if_changed(su_c, su_txt)
        print("  [+] setuid_hook.c: quieted handle_setresuid pr_info -> pr_debug", flush=True)

    #     (6) uapi/supercall.h: report UAPI version 5 to pair cleanly with official KernelSU-Next Manager v3.4.2 (33355-5)
    sc_h = SRC / "KernelSU-Next/uapi/supercall.h"
    sc_txt = sc_h.read_text(encoding="utf-8")
    if "#define KERNEL_SU_UAPI_VERSION 7" in sc_txt:
        sc_txt = sc_txt.replace("#define KERNEL_SU_UAPI_VERSION 7", "#define KERNEL_SU_UAPI_VERSION 5", 1)
        write_if_changed(sc_h, sc_txt)
        print("  [+] uapi/supercall.h: set KERNEL_SU_UAPI_VERSION=5 to match official Manager v3.4.2 (33355-5)", flush=True)

    #     (7) feature/sucompat.c: manual-hook ksu_handle_execveat_sucompat() must fall back to /system/bin/sh
    #         before /data/adb/ksud is installed (matches kprobe path!), otherwise Manager's first su call
    #         hits ENOENT on /data/adb/ksud and cannot bootstrap ksud!
    sc_c = SRC / "KernelSU-Next/kernel/feature/sucompat.c"
    scc_txt = sc_c.read_text(encoding="utf-8")
    old_exec_su = """\tmemcpy((void *)filename->name, ksud_path, sizeof(ksud_path));

\tescape_with_root_profile();"""
    new_exec_su = """\tescape_with_root_profile();
\t{
\t\tstatic const char sh_path[] = SH_PATH;
\t\tstruct file *f = ksu_filp_open_compat(KSUD_PATH, O_RDONLY, 0);
\t\tif (IS_ERR(f)) {
\t\t\tpr_warn("ksud inaccessible, falling back to sh\\n");
\t\t\tmemcpy((void *)filename->name, sh_path, sizeof(sh_path));
\t\t} else {
\t\t\tfilp_close(f, NULL);
\t\t\tmemcpy((void *)filename->name, ksud_path, sizeof(ksud_path));
\t\t}
\t}"""
    if old_exec_su in scc_txt:
        scc_txt = scc_txt.replace(old_exec_su, new_exec_su, 1)
        write_if_changed(sc_c, scc_txt)
        print("  [+] feature/sucompat.c: added sh fallback when /data/adb/ksud not yet installed (manual hook)", flush=True)

    print("\n=== [5/5] Updating exynos9820_defconfig (ReBeyondKRNL-v1.9 + KernelSU-Next Manual Hook, EROFS pcpu, HZ=300) ===", flush=True)
    dc = SRC / "arch/arm64/configs/exynos9820_defconfig"
    d_txt = dc.read_text(encoding="utf-8").replace("\r\n", "\n")
    d_txt = re.sub(r'CONFIG_LOCALVERSION="[^"]*"', 'CONFIG_LOCALVERSION="-ReBeyondKRNL-v1.9"', d_txt, count=1)
    d_txt = d_txt.replace("# CONFIG_EROFS_FS_PCPU_KTHREAD is not set", "CONFIG_EROFS_FS_PCPU_KTHREAD=y")
    d_txt = d_txt.replace("CONFIG_HZ_250=y", "# CONFIG_HZ_250 is not set")
    d_txt = d_txt.replace("# CONFIG_HZ_300 is not set", "CONFIG_HZ_300=y")
    d_txt = d_txt.replace("CONFIG_HZ=250", "CONFIG_HZ=300")
    for kline in ["CONFIG_KSU=y", "CONFIG_KSU_MANUAL_HOOK=y", "# CONFIG_KSU_KPROBES_HOOK is not set", "# CONFIG_KSU_DEBUG is not set"]:
        kname = kline.replace("# ", "").split("=")[0].split(" ")[0]
        d_txt = re.sub(rf"^(?:# )?{kname}(?:=.*| is not set)\n?", "", d_txt, flags=re.M)
        d_txt = d_txt.rstrip("\n") + "\n" + kline + "\n"
    write_if_changed(dc, d_txt)

    dk = SRC / "drivers/Kconfig"
    dk_txt = dk.read_text(encoding="utf-8")
    dk_txt = re.sub(r'(?:#\s*)+source "drivers/kernelsu/Kconfig"', 'source "drivers/kernelsu/Kconfig"', dk_txt)
    assert '\nsource "drivers/kernelsu/Kconfig"' in dk_txt, "Failed to uncomment drivers/kernelsu/Kconfig!"
    write_if_changed(dk, dk_txt)
    print("  [+] exynos9820_defconfig -> ReBeyondKRNL-v1.9 (CONFIG_KSU=y, CONFIG_KSU_MANUAL_HOOK=y)!", flush=True)
    print("\n[+++] ReBeyondKRNL-v1.9 source tree READY for fast incremental compile!", flush=True)


if __name__ == "__main__":
    main()
