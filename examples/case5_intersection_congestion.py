# -*- coding: utf-8 -*-
"""城市微场景 · 单路口拥堵归因卡（路口级 / 单指标 / 周频）。

M4 拆解：路口加权延误 = Σ方向（直行/左转/右转/掉头）→ 加法拆解
        通行率 = 通过量/到达量 → 比率拆解（辛普森盲区）
        决策树下钻：方向 × 时段 × 车型 定位拥堵根因

输入：中山路-解放路交叉口 本周 vs 上周 的各方向 × 时段 × 车型通行数据
输出：一张可直发交管科的拥堵归因卡

运行：
    pip install -e .
    python examples/case5_intersection_congestion.py
"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

_SRC = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from data_mechanisms import anomaly_attribution as aa

# 路口各方向延误时长 本周 vs 上周（秒/辆）
DELAY = {
    "直行": {"早高峰": (85, 52), "平峰": (45, 38), "晚高峰": (78, 55)},
    "左转": {"早高峰": (72, 48), "平峰": (38, 35), "晚高峰": (68, 50)},
    "右转": {"早高峰": (22, 18), "平峰": (15, 14), "晚高峰": (20, 17)},
    "掉头": {"早高峰": (95, 62), "平峰": (52, 48), "晚高峰": (88, 60)},
}
# 各方向通行量/到达量（本周,上周）
THROUGHPUT = {
    "直行": (5200, 5000, 5800, 5600),   # (本周通过,上周通过,本周到达,上周到达)
    "左转": (2800, 2900, 3100, 3100),
    "右转": (1800, 1750, 1850, 1800),
    "掉头": (620, 780, 800, 950),
}

INTERSECTION = "中山路-解放路交叉口"
SIMPSON_LEVEL_WARN = -0.05


def _validate_keys():
    missing = set(THROUGHPUT) - set(DELAY)
    if missing:
        raise KeyError(f"THROUGHPUT 中存在 DELAY 未定义的方向: {missing}")
    extra = set(DELAY) - set(THROUGHPUT)
    if extra:
        raise KeyError(f"DELAY 中的方向缺少对应的 THROUGHPUT 条目: {extra}")


def build_inputs():
    _validate_keys()
    cur_by_dir, prev_by_dir = {}, {}
    records = []
    total_cur = total_prev = 0
    for direction, periods in DELAY.items():
        c = p = 0
        for period, (cc, pp) in periods.items():
            c += cc
            p += pp
            records.append(aa.Record(
                {"方向": direction, "时段": period}, float(cc - pp)))
        cur_by_dir[direction] = c
        prev_by_dir[direction] = p
        total_cur += c
        total_prev += p
    return cur_by_dir, prev_by_dir, records, total_cur, total_prev


def resolution_dimensions():
    denom_total_cur = sum(v for dir_data in DELAY.values() for v in
                          (b[0] for b in dir_data.values()))
    denom_total_prev = sum(v for dir_data in DELAY.values() for v in
                           (b[1] for b in dir_data.values()))
    dims = []
    for direction, (tc, tp, ac, ap) in THROUGHPUT.items():
        dims.append(aa.RatioDimension(
            name=direction,
            ratio_cur=tc / ac if ac else 0.0,
            ratio_prev=tp / ap if ap else 0.0,
            denom_cur=ac,
            denom_prev=ap,
            denom_total_cur=denom_total_cur,
            denom_total_prev=denom_total_prev,
        ))
    overall_prev = sum(tp for _, tp, _, ap in THROUGHPUT.values()) / sum(ap for _, _, _, ap in THROUGHPUT.values()) if denom_total_prev else 0.0
    overall_cur = sum(tc for tc, _, _, _ in THROUGHPUT.values()) / sum(ac for _, _, ac, _ in THROUGHPUT.values()) if denom_total_cur else 0.0
    return dims, overall_prev, overall_cur


def main():
    cur_by_dir, prev_by_dir, records, total_cur, total_prev = build_inputs()
    delta = total_cur - total_prev

    print("=" * 64)
    print(f"  {INTERSECTION} · 周度拥堵归因卡")
    print(f"  本周总延误 {total_cur}s / 上周 {total_prev}s  →  环比 {delta:+d}s")
    print("=" * 64)

    add = aa.additive_contribution(cur_by_dir, prev_by_dir)
    print("\n【1】哪个方向加重最严重（加法拆解）")
    ranked = sorted(add["contribution"].items(), key=lambda x: x[1], reverse=True)
    for direction, c in ranked:
        if c > 0:
            print(f"   · {direction:<4} +{int(c)}s  "
                  f"(占 Δ 的 {c / (total_prev or 1) * 100:.0f}%)")
    top_dir, top_c = ranked[0]
    print(f"   →  headline：{top_dir} 方向延误恶化最重（+{int(top_c)}s）")

    paths = aa.attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=0.0)
    print("\n【2】根因路径（决策树下钻 · 方向 × 时段）")
    for abs_v, chain in paths:
        if abs_v < 1e-6:
            continue
        label = " → ".join(f"{d}={v}" for d, v in chain)
        print(f"   · |贡献|={abs_v:.0f}s  {label}")
    root = paths[0][1]
    root_label = " → ".join(f"{d}={v}" for d, v in root)
    print(f"   →  拥堵靶点：{root_label}")

    dims, overall_prev, overall_cur = resolution_dimensions()
    rc = aa.ratio_contribution(dims, overall_prev)
    trend = "整体上升" if overall_cur >= overall_prev else "整体下降"
    print("\n【3】通行率辛普森检查（比率拆解）")
    print(f"   路口通行率：上周 {overall_prev*100:.1f}% → 本周 {overall_cur*100:.1f}%"
          f"（{trend}）")
    warn = [(d, v["level"]) for d, v in rc.items()
            if v["level"] < SIMPSON_LEVEL_WARN]
    for direction, lv in warn:
        print(f"   ⚠ {direction} 自身通行率下滑（水平效应 {lv:.2f}）"
              f" → 被整体掩盖！")
    if warn:
        print(f"   →  督办重点：{', '.join(d for d, _ in warn)} 方向通行效率下降")
    else:
        print(f"   →  无辛普森盲区")

    print("\n" + "-" * 64)
    print("  📋 拥堵归因卡")
    print(f"   主因方向 : {top_dir}（占增量 {top_c/(total_prev or 1)*100:.0f}%）")
    print(f"   拥堵靶点 : {root_label}")
    warn_cats = ', '.join(d for d, _ in warn) if warn else '无'
    print(f"   通行提醒 : {warn_cats} 通行率下降" if warn else f"   通行提醒 : 无")
    print(f"   建议动作 : 交管科调优 {root_label} 信号配时 + 现场疏导")
    print("=" * 64)


if __name__ == "__main__":
    main()
