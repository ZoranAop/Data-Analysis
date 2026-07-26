# -*- coding: utf-8 -*-
"""城市微场景 · 单片区 PM2.5 归因卡（监测站级 / 单指标 / 日频）。

M4 拆解：日均浓度 = Σ来源贡献(尾气/扬尘/工业/传输) → 加法拆解
        达标率 = 达标小时/总小时 → 比率拆解（辛普森盲区）
        决策树下钻：来源 × 站点 × 风向 定位污染根因

输入：城北监测站 本周 vs 上周 各污染来源 × 站点的浓度贡献 + 达标小时
输出：一张可直发生态环保科的空气质量归因卡

运行：
    pip install -e .
    python examples/case6_pm25_air_quality.py
"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

_SRC = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from data_mechanisms import anomaly_attribution as aa

# 各污染来源对各监测站点的日均浓度贡献 μg/m³（本周, 上周）
DATA = {
    "机动车尾气": {"城北站": (42, 28), "工业园站": (18, 16), "居民区站": (15, 12)},
    "扬尘":       {"城北站": (22, 18), "工业园站": (12, 10), "居民区站": (8, 7)},
    "工业排放":    {"城北站": (16, 22), "工业园站": (38, 30), "居民区站": (6, 5)},
    "区域传输":    {"城北站": (10, 10), "工业园站": (8, 8), "居民区站": (5, 5)},
}
# 各来源各站点达标小时数/总小时数（本周,上周）
COMPLIANCE = {
    "机动车尾气": (168, 180, 200, 200),   # (本周达标,上周达标,本周总,上周总小时)
    "扬尘":       (172, 180, 200, 200),
    "工业排放":    (155, 175, 200, 200),
    "区域传输":    (190, 192, 200, 200),
}

STATION = "城北监测站"
SIMPSON_LEVEL_WARN = -0.05


def _validate_keys():
    missing = set(COMPLIANCE) - set(DATA)
    if missing:
        raise KeyError(f"COMPLIANCE 中存在 DATA 未定义的来源: {missing}")
    extra = set(DATA) - set(COMPLIANCE)
    if extra:
        raise KeyError(f"DATA 中的来源缺少对应的 COMPLIANCE 条目: {extra}")


def build_inputs():
    _validate_keys()
    cur_by_src, prev_by_src = {}, {}
    records = []
    total_cur = total_prev = 0
    for source, stations in DATA.items():
        c = p = 0
        for station, (cc, pp) in stations.items():
            c += cc
            p += pp
            records.append(aa.Record(
                {"来源": source, "站点": station}, float(cc - pp)))
        cur_by_src[source] = c
        prev_by_src[source] = p
        total_cur += c
        total_prev += p
    return cur_by_src, prev_by_src, records, total_cur, total_prev


def resolution_dimensions():
    denom_total_cur = sum(v for src_data in DATA.values() for v in
                          (b[0] for b in src_data.values()))
    denom_total_prev = sum(v for src_data in DATA.values() for v in
                           (b[1] for b in src_data.values()))
    dims = []
    for source, (cc, cp, tc, tp) in COMPLIANCE.items():
        dims.append(aa.RatioDimension(
            name=source,
            ratio_cur=cc / tc if tc else 0.0,
            ratio_prev=cp / tp if tp else 0.0,
            denom_cur=tc,
            denom_prev=tp,
            denom_total_cur=denom_total_cur,
            denom_total_prev=denom_total_prev,
        ))
    overall_prev = sum(cp for _, cp, _, tp in COMPLIANCE.values()) / sum(tp for _, _, _, tp in COMPLIANCE.values()) if denom_total_prev else 0.0
    overall_cur = sum(cc for cc, _, tc, _ in COMPLIANCE.values()) / sum(tc for _, _, tc, _ in COMPLIANCE.values()) if denom_total_cur else 0.0
    return dims, overall_prev, overall_cur


def main():
    cur_by_src, prev_by_src, records, total_cur, total_prev = build_inputs()
    delta = total_cur - total_prev

    print("=" * 64)
    print(f"  {STATION} · 空气质量归因卡")
    print(f"  本周日均 PM2.5 {total_cur}μg/m³ / 上周 {total_prev}μg/m³  →  环比 {delta:+d}μg/m³")
    print("=" * 64)

    add = aa.additive_contribution(cur_by_src, prev_by_src)
    print("\n【1】哪个污染来源加重最严重（加法拆解）")
    ranked = sorted(add["contribution"].items(), key=lambda x: x[1], reverse=True)
    for source, c in ranked:
        if c > 0:
            print(f"   · {source:<8} +{int(c)}μg/m³  "
                  f"(占 Δ 的 {c / (total_prev or 1) * 100:.0f}%)")
    top_src, top_c = ranked[0]
    print(f"   →  headline：{top_src} 是污染加剧主因（+{int(top_c)}μg/m³）")

    paths = aa.attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=0.0)
    print("\n【2】根因路径（决策树下钻 · 来源 × 站点）")
    for abs_v, chain in paths:
        if abs_v < 1e-6:
            continue
        label = " → ".join(f"{d}={v}" for d, v in chain)
        print(f"   · |贡献|={abs_v:.0f}μg/m³  {label}")
    root = paths[0][1]
    root_label = " → ".join(f"{d}={v}" for d, v in root)
    print(f"   →  污染靶点：{root_label}")

    dims, overall_prev, overall_cur = resolution_dimensions()
    rc = aa.ratio_contribution(dims, overall_prev)
    trend = "整体上升" if overall_cur >= overall_prev else "整体下降"
    print("\n【3】达标率辛普森检查（比率拆解）")
    print(f"   片区达标率：上周 {overall_prev*100:.1f}% → 本周 {overall_cur*100:.1f}%"
          f"（{trend}）")
    warn = [(s, v["level"]) for s, v in rc.items()
            if v["level"] < SIMPSON_LEVEL_WARN]
    for source, lv in warn:
        print(f"   ⚠ {source} 自身达标率下降（水平效应 {lv:.2f}）"
              f" → 被整体掩盖！")
    if warn:
        print(f"   →  督办重点：{', '.join(s for s, _ in warn)} 排放源处置达标率恶化")
    else:
        print(f"   →  无辛普森盲区")

    print("\n" + "-" * 64)
    print("  📋 空气质量归因卡")
    print(f"   主因来源 : {top_src}（占增量 {top_c/(total_prev or 1)*100:.0f}%）")
    print(f"   污染靶点 : {root_label}")
    warn_cats = ', '.join(s for s, _ in warn) if warn else '无'
    print(f"   达标提醒 : {warn_cats} 达标率下降" if warn else f"   达标提醒 : 无")
    print(f"   建议动作 : 生态环保科核查 {root_label} 排放源 + 工地扬尘管控")
    print("=" * 64)


if __name__ == "__main__":
    main()
