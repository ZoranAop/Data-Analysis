# -*- coding: utf-8 -*-
"""城市微场景 · 单公交线路准点率归因卡（线路级 / 单指标 / 周频）。

M4 拆解：准点率 = 准点班次/总班次 → 比率型拆解
        各方向/时段准点 = Σ(准点班次) → 加法拆解
        决策树下钻：方向 × 时段 定位准点率下滑根因

输入：602 路公交 本周 vs 上周 各方向 × 时段的准点/总班次数据
输出：一张可直发公交运营科的准点率归因卡

运行：
    pip install -e .
    python examples/case7_bus_punctuality.py
"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

_SRC = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from data_mechanisms import anomaly_attribution as aa

# 各方向 × 时段 准点班次/总班次（本周准点,上周准点,本周总,上周总）
DATA = {
    "上行": {
        "早高峰": (42, 48, 60, 60),
        "平峰":   (55, 52, 60, 60),
        "晚高峰": (38, 45, 60, 60),
    },
    "下行": {
        "早高峰": (44, 46, 60, 60),
        "平峰":   (50, 50, 60, 60),
        "晚高峰": (40, 42, 60, 60),
    },
}

ROUTE = "602路"
SIMPSON_LEVEL_WARN = -0.05


def build_inputs():
    cur_by_dir, prev_by_dir = {}, {}
    records = []
    total_cur_on = total_prev_on = total_cur_total = total_prev_total = 0
    for direction, periods in DATA.items():
        c_on = p_on = 0
        for period, (cc_on, cp_on, cc_total, cp_total) in periods.items():
            cur_rate = cc_on / cc_total if cc_total else 0.0
            prev_rate = cp_on / cp_total if cp_total else 0.0
            records.append(aa.Record(
                {"方向": direction, "时段": period},
                float(cur_rate - prev_rate)))
            c_on += cc_on
            p_on += cp_on
            total_cur_on += cc_on
            total_prev_on += cp_on
            total_cur_total += cc_total
            total_prev_total += cp_total
        cur_by_dir[direction] = c_on
        prev_by_dir[direction] = p_on
    return cur_by_dir, prev_by_dir, records, total_cur_on, total_prev_on, total_cur_total, total_prev_total


def resolution_dimensions():
    denom_total_cur = sum(cp_total for periods in DATA.values()
                          for _, _, cp_total, _ in periods.values())
    denom_total_prev = sum(cp_total for periods in DATA.values()
                           for _, _, _, cp_total in periods.values())
    dims = []
    for direction, periods in DATA.items():
        dir_cur_on = sum(cc_on for cc_on, _, _, _ in periods.values())
        dir_prev_on = sum(cp_on for _, cp_on, _, _ in periods.values())
        dir_cur_total = sum(cc_total for _, _, cc_total, _ in periods.values())
        dir_prev_total = sum(cp_total for _, _, _, cp_total in periods.values())
        dims.append(aa.RatioDimension(
            name=direction,
            ratio_cur=dir_cur_on / dir_cur_total if dir_cur_total else 0.0,
            ratio_prev=dir_prev_on / dir_prev_total if dir_prev_total else 0.0,
            denom_cur=dir_cur_total,
            denom_prev=dir_prev_total,
            denom_total_cur=denom_total_cur,
            denom_total_prev=denom_total_prev,
        ))
    overall_prev = sum(cp_on for periods in DATA.values()
                       for _, cp_on, _, _ in periods.values()) / denom_total_prev if denom_total_prev else 0.0
    overall_cur = sum(cc_on for periods in DATA.values()
                      for cc_on, _, _, _ in periods.values()) / denom_total_cur if denom_total_cur else 0.0
    return dims, overall_prev, overall_cur


def main():
    cur_by_dir, prev_by_dir, records, total_cur_on, total_prev_on, total_cur_total, total_prev_total = build_inputs()
    cur_rate = total_cur_on / total_cur_total if total_cur_total else 0.0
    prev_rate = total_prev_on / total_prev_total if total_prev_total else 0.0

    print("=" * 64)
    print(f"  {ROUTE} · 准点率归因卡")
    print(f"  本周准点率 {cur_rate*100:.1f}% / 上周 {prev_rate*100:.1f}%  "
          f"→  {'↑' if cur_rate >= prev_rate else '↓'}{abs(cur_rate-prev_rate)*100:.1f}pp")
    print("=" * 64)

    add = aa.additive_contribution(cur_by_dir, prev_by_dir)
    print("\n【1】哪个方向准点下滑最大（加法拆解）")
    ranked = sorted(add["contribution"].items(), key=lambda x: x[1])
    for direction, c in ranked:
        if c < 0:
            print(f"   · {direction:<4} {int(c):+d} 次  "
                  f"(占 Δ 的 {c / (total_prev_on or 1) * 100:.0f}%)")
    worst_dir, worst_c = min(ranked, key=lambda x: x[1])
    print(f"   →  headline：{worst_dir} 准点班次减少最多（{int(worst_c)}次）")

    paths = aa.attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=0.0)
    print("\n【2】根因路径（决策树下钻 · 方向 × 时段）")
    for abs_v, chain in paths:
        if abs_v < 1e-6:
            continue
        label = " → ".join(f"{d}={v}" for d, v in chain)
        print(f"   · |贡献|={abs_v:.3f}pp  {label}")
    root = paths[0][1]
    root_label = " → ".join(f"{d}={v}" for d, v in root)
    print(f"   →  晚点靶点：{root_label}")

    dims, overall_prev, overall_cur = resolution_dimensions()
    rc = aa.ratio_contribution(dims, overall_prev)
    trend = "整体上升" if overall_cur >= overall_prev else "整体下降"
    print("\n【3】准点率辛普森检查（比率拆解）")
    print(f"   线路准点率：上周 {overall_prev*100:.1f}% → 本周 {overall_cur*100:.1f}%"
          f"（{trend}）")
    warn = [(d, v["level"]) for d, v in rc.items()
            if v["level"] < SIMPSON_LEVEL_WARN]
    for direction, lv in warn:
        print(f"   ⚠ {direction} 自身准点率恶化（水平效应 {lv:.2f}）"
              f" → 被整体掩盖！")
    if warn:
        print(f"   →  督办重点：{', '.join(d for d, _ in warn)} 方向准点保障不足")
    else:
        print(f"   →  无辛普森盲区")

    print("\n" + "-" * 64)
    print("  📋 准点率归因卡")
    print(f"   主因方向 : {worst_dir}（准点减少 {int(abs(worst_c))} 次）")
    print(f"   晚点靶点 : {root_label}")
    warn_cats = ', '.join(d for d, _ in warn) if warn else '无'
    print(f"   督办提醒 : {warn_cats} 准点率恶化" if warn else f"   督办提醒 : 无")
    print(f"   建议动作 : 公交运营科加密 {root_label} 班次 + 优化发车间隔")
    print("=" * 64)


if __name__ == "__main__":
    main()
