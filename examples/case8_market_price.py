# -*- coding: utf-8 -*-
"""城市微场景 · 单菜场菜价归因卡（菜场级 / 单指标 / 周频）。

M4 拆解：综合菜价指数 = Σ(品类均价 × 权重) → 加法加权拆解
        价格合规率 = 未超限价品类/总品类 → 比率拆解（辛普森盲区）
        决策树下钻：品类 × 摊位 × 时段 定位涨价根因

输入：幸福里菜市场 本周 vs 上周 各品类 × 摊位的均价 + 政府指导限价
输出：一张可直发市场监管所的菜价归因卡

运行：
    pip install -e .
    python examples/case8_market_price.py
"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

_SRC = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from data_mechanisms import anomaly_attribution as aa

# CPI 篮子权重
WEIGHTS = {"蔬菜": 0.30, "猪肉": 0.25, "禽蛋": 0.15, "水产": 0.15, "水果": 0.15}
# 各品类 × 摊位 均价 元/斤（本周, 上周）
DATA = {
    "蔬菜": {"摊位A": (3.8, 3.2), "摊位B": (3.5, 3.0), "摊位C": (3.6, 3.1)},
    "猪肉": {"摊位A": (18.5, 16.0), "摊位B": (18.0, 16.5), "摊位C": (19.0, 17.0)},
    "禽蛋": {"摊位A": (6.5, 6.2), "摊位B": (6.8, 6.5), "摊位C": (6.3, 6.0)},
    "水产": {"摊位A": (15.0, 14.5), "摊位B": (15.5, 15.0), "摊位C": (14.8, 14.2)},
    "水果": {"摊位A": (7.2, 6.8), "摊位B": (7.5, 7.0), "摊位C": (7.0, 6.5)},
}
# 政府指导限价 元/斤（超过即为不合规）
PRICE_CAP = {"蔬菜": 4.5, "猪肉": 20.0, "禽蛋": 7.5, "水产": 16.0, "水果": 8.0}
# 合规摊位数/总摊位（本周,上周）——按品类
COMPLIANCE = {
    "蔬菜": (3, 3, 3, 3),
    "猪肉": (3, 3, 3, 3),
    "禽蛋": (3, 3, 3, 3),
    "水产": (2, 3, 3, 3),
    "水果": (3, 3, 3, 3),
}

MARKET = "幸福里菜市场"
SIMPSON_LEVEL_WARN = -0.05


def _validate_keys():
    for name, d in [("WEIGHTS", WEIGHTS), ("PRICE_CAP", PRICE_CAP), ("COMPLIANCE", COMPLIANCE)]:
        missing = set(d) - set(DATA)
        if missing:
            raise KeyError(f"{name} 中存在 DATA 未定义的品类: {missing}")
        extra = set(DATA) - set(d)
        if extra:
            raise KeyError(f"DATA 中的品类缺少对应的 {name} 条目: {extra}")


def build_inputs():
    _validate_keys()
    # 加权均价：每个品类按摊位平均后乘以权重
    cur_wavg, prev_wavg = {}, {}
    records = []
    for cat, stalls in DATA.items():
        cur_avg = sum(sc for sc, _ in stalls.values()) / len(stalls)
        prev_avg = sum(sp for _, sp in stalls.values()) / len(stalls)
        w = WEIGHTS[cat]
        cur_wavg[cat] = cur_avg * w
        prev_wavg[cat] = prev_avg * w
        for stall, (sc, sp) in stalls.items():
            records.append(aa.Record(
                {"品类": cat, "摊位": stall}, float(sc - sp) * w))
    total_cur = sum(cur_wavg.values())
    total_prev = sum(prev_wavg.values())
    return cur_wavg, prev_wavg, records, total_cur, total_prev


def resolution_dimensions():
    denom_total_cur = sum(len(stalls) for stalls in DATA.values())
    denom_total_prev = sum(len(stalls) for stalls in DATA.values())
    dims = []
    for cat, (cc, cp, tc, tp) in COMPLIANCE.items():
        dims.append(aa.RatioDimension(
            name=cat,
            ratio_cur=cc / tc if tc else 0.0,
            ratio_prev=cp / tp if tp else 0.0,
            denom_cur=tc,
            denom_prev=tp,
            denom_total_cur=denom_total_cur,
            denom_total_prev=denom_total_prev,
        ))
    overall_prev = sum(cp for _, cp, _, tp in COMPLIANCE.values()) / sum(tp for _, _, _, tp in COMPLIANCE.values())
    overall_cur = sum(cc for cc, _, tc, _ in COMPLIANCE.values()) / sum(tc for _, _, tc, _ in COMPLIANCE.values())
    return dims, overall_prev, overall_cur


def main():
    cur_wavg, prev_wavg, records, total_cur, total_prev = build_inputs()
    delta = total_cur - total_prev

    print("=" * 64)
    print(f"  {MARKET} · 菜价归因卡")
    print(f"  本周加权菜价指数 {total_cur:.2f} / 上周 {total_prev:.2f}  →  环比 {delta:+.2f}")
    print("=" * 64)

    add = aa.additive_contribution(cur_wavg, prev_wavg)
    print("\n【1】哪个品类涨价最多（加权加法拆解）")
    ranked = sorted(add["contribution"].items(), key=lambda x: x[1], reverse=True)
    for cat, c in ranked:
        if c > 0.001:
            print(f"   · {cat:<4} +{c:.2f}  "
                  f"(占 Δ 的 {c / (total_prev or 1) * 100:.0f}%)")
    top_cat, top_c = ranked[0]
    print(f"   →  headline：{top_cat} 是涨价主因（+{top_c:.2f}）")

    paths = aa.attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=0.0)
    print("\n【2】根因路径（决策树下钻 · 品类 × 摊位）")
    for abs_v, chain in paths:
        if abs_v < 1e-6:
            continue
        label = " → ".join(f"{d}={v}" for d, v in chain)
        print(f"   · |贡献|={abs_v:.2f}  {label}")
    root = paths[0][1]
    root_label = " → ".join(f"{d}={v}" for d, v in root)
    print(f"   →  涨价靶点：{root_label}")

    dims, overall_prev, overall_cur = resolution_dimensions()
    rc = aa.ratio_contribution(dims, overall_prev)
    trend = "整体上升" if overall_cur >= overall_prev else "整体下降"
    print("\n【3】限价合规率辛普森检查（比率拆解）")
    print(f"   菜场合规率：上周 {overall_prev*100:.0f}% → 本周 {overall_cur*100:.0f}%"
          f"（{trend}）")
    warn = [(c, v["level"]) for c, v in rc.items()
            if v["level"] < SIMPSON_LEVEL_WARN]
    for cat, lv in warn:
        print(f"   ⚠ {cat} 自身合规率下降（水平效应 {lv:.2f}）"
              f" → 被整体掩盖！")
    if warn:
        print(f"   →  督办重点：{', '.join(c for c, _ in warn)} 存在超限价摊位")
    else:
        print(f"   →  无辛普森盲区")

    print("\n" + "-" * 64)
    print("  📋 菜价归因卡")
    print(f"   主因品类 : {top_cat}（占增量 {top_c/(total_prev or 1)*100:.0f}%）")
    print(f"   涨价靶点 : {root_label}")
    warn_cats = ', '.join(c for c, _ in warn) if warn else '无'
    print(f"   合规提醒 : {warn_cats} 超限价摊位" if warn else f"   合规提醒 : 无")
    print(f"   建议动作 : 市场监管所核查 {root_label} 价格 + 比对进货凭证")
    print("=" * 64)


if __name__ == "__main__":
    main()
