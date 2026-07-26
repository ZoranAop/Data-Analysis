"""L1 → L2 场景适配器：为每个微归因卡补上共享坐标（zone / org / domain）。

每个适配器函数：
  输入：场景原始 DATA（与 case4–case8 的 DATA 结构一致）
  输出：ScenarioCard — 统一格式，含根因路径 + 辛普森盲区 + 共享坐标

共享坐标的作用：
  zone  — 地理空间坐标，供 combine.py 按片区聚合
  org   — 责任部门坐标，供 combine.py 生成跨部门协调单
  domain— 领域标签，供 combine.py 做跨域综合征兆检测

仅依赖标准库。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

try:
    from .anomaly_attribution import (
        additive_contribution, ratio_contribution,
        RatioDimension, Record, attribute_anomaly,
    )
except ImportError:
    import os as _os, sys as _sys
    _SRC = _os.path.realpath(_os.path.join(_os.path.dirname(__file__), ".."))
    if _SRC not in _sys.path:
        _sys.path.insert(0, _SRC)
    from data_mechanisms.anomaly_attribution import (
        additive_contribution, ratio_contribution,
        RatioDimension, Record, attribute_anomaly,
    )
    del _os, _sys, _SRC


@dataclass
class ScenarioCard:
    """统一归因卡：无论哪个领域，L1 输出全部收敛到此结构。"""

    zone: str                # 地理坐标  如 "城北片区"
    org: str                 # 责任部门  如 "交管科"
    domain: str              # 领域标签  如 "交通"
    card_name: str           # 卡片名称  如 "中山路-解放路拥堵归因"
    headline: str            # 一句话头条
    root_cause: str          # 根因路径  如 "早高峰→直行"
    root_contrib: float      # 根因贡献绝对值
    simpson_warns: List[str]       # 辛普森盲区项
    delta: float             # 指标总变动
    trend: str               # "worsen" / "improve" / "stable"
    metrics: Dict[str, float] = field(default_factory=dict)


# ============================================================================
# 5 个 L1 适配器（每个对应一个 case）
# ============================================================================

def scenario_community_card(
    data: dict,
    resolved: dict,
    zone: str = "幸福里",
    org: str = "街道办",
) -> ScenarioCard:
    """适配 case4：社区工单归因卡。"""
    cur_by_cat, prev_by_cat = {}, {}
    records = []
    total_cur = total_prev = 0
    for cat, blocks in data.items():
        c = p = 0
        for bld, (cc, pp) in blocks.items():
            c += cc; p += pp
            records.append(Record({"诉求": cat, "楼栋": bld}, float(cc - pp)))
        cur_by_cat[cat] = c; prev_by_cat[cat] = p
        total_cur += c; total_prev += p

    add = additive_contribution(cur_by_cat, prev_by_cat)
    ranked = sorted(add["contribution"].items(), key=lambda x: -x[1])
    top_cat, top_c = ranked[0]
    headline = f"{top_cat} +{int(top_c)}件，占增量{top_c/(total_prev or 1)*100:.0f}%"

    paths = attribute_anomaly(records, max_depth=2, top_n=1, ccp_alpha=0.0)
    root = paths[0][1] if paths else ()
    root_label = " → ".join(f"{d}={v}" for d, v in root) if root else "无显著根因"
    root_contrib = paths[0][0] if paths else 0.0

    # 辛普森检查
    total_c = sum(b[0] for blocks in data.values() for b in blocks.values())
    total_p = sum(b[1] for blocks in data.values() for b in blocks.values())
    resolved_c = sum(r[0] for r in resolved.values())
    resolved_p = sum(r[1] for r in resolved.values())
    dims = []
    for cat, (rc, rp) in resolved.items():
        dc = sum(b[0] for b in data[cat].values())
        dp = sum(b[1] for b in data[cat].values())
        dims.append(RatioDimension(
            name=cat,
            ratio_cur=rc / dc if dc else 0.0,
            ratio_prev=rp / dp if dp else 0.0,
            denom_cur=dc, denom_prev=dp,
            denom_total_cur=total_c, denom_total_prev=total_p,
        ))
    overall_prev = resolved_p / total_p if total_p else 0.0
    rc_data = ratio_contribution(dims, overall_prev)
    simpson_warns = [f"{cat}(水平{rc_data[cat]['level']:.1f})"
                     for cat, v in rc_data.items() if v["level"] < -0.05]

    trend = "worsen" if total_cur > total_prev else ("improve" if total_cur < total_prev else "stable")
    return ScenarioCard(
        zone=zone, org=org, domain="社区治理",
        card_name=f"{zone}社区工单归因", headline=headline,
        root_cause=root_label, root_contrib=root_contrib,
        simpson_warns=simpson_warns, delta=total_cur - total_prev, trend=trend,
        metrics={"工单量": float(total_cur), "解决率": resolved_c / total_c * 100 if total_c else 0.0},
    )


def scenario_intersection_card(
    delay: dict,
    throughput: dict,
    zone: str = "城北片区",
    org: str = "交管科",
) -> ScenarioCard:
    """适配 case5：路口拥堵归因卡。"""
    cur_by_dir, prev_by_dir = {}, {}
    records = []
    total_cur = total_prev = 0
    for direction, periods in delay.items():
        c = p = 0
        for period, (cc, pp) in periods.items():
            c += cc; p += pp
            records.append(Record({"方向": direction, "时段": period}, float(cc - pp)))
        cur_by_dir[direction] = c; prev_by_dir[direction] = p
        total_cur += c; total_prev += p

    add = additive_contribution(cur_by_dir, prev_by_dir)
    ranked = sorted(add["contribution"].items(), key=lambda x: -x[1])
    top_dir, top_c = ranked[0]
    headline = f"{top_dir}方向 +{int(top_c)}s，占增量{top_c/(total_prev or 1)*100:.0f}%"

    paths = attribute_anomaly(records, max_depth=2, top_n=1, ccp_alpha=0.0)
    root = paths[0][1] if paths else ()
    root_label = " → ".join(f"{d}={v}" for d, v in root) if root else "无显著根因"
    root_contrib = paths[0][0] if paths else 0.0

    dc_total = sum(b[0] for periods in delay.values() for b in periods.values())
    dp_total = sum(b[1] for periods in delay.values() for b in periods.values())
    dims = []
    for direction, (tc, tp, ac, ap) in throughput.items():
        dims.append(RatioDimension(
            name=direction,
            ratio_cur=tc / ac if ac else 0.0, ratio_prev=tp / ap if ap else 0.0,
            denom_cur=ac, denom_prev=ap,
            denom_total_cur=dc_total, denom_total_prev=dp_total,
        ))
    overall_prev = sum(tp for _, tp, _, ap in throughput.values()) / sum(ap for _, _, _, ap in throughput.values())
    rc_data = ratio_contribution(dims, overall_prev)
    simpson_warns = [f"{d}(水平{rc_data[d]['level']:.1f})"
                     for d, v in rc_data.items() if v["level"] < -0.05]

    trend = "worsen" if total_cur > total_prev else ("improve" if total_cur < total_prev else "stable")
    return ScenarioCard(
        zone=zone, org=org, domain="交通",
        card_name=f"{zone}路口拥堵归因", headline=headline,
        root_cause=root_label, root_contrib=root_contrib,
        simpson_warns=simpson_warns, delta=total_cur - total_prev, trend=trend,
        metrics={"延误(s)": float(total_cur)},
    )


def scenario_pm25_card(
    data: dict,
    compliance: dict,
    zone: str = "城北片区",
    org: str = "环保科",
) -> ScenarioCard:
    """适配 case6：PM2.5 空气质量归因卡。"""
    cur_by_src, prev_by_src = {}, {}
    records = []
    total_cur = total_prev = 0
    for source, stations in data.items():
        c = p = 0
        for station, (cc, pp) in stations.items():
            c += cc; p += pp
            records.append(Record({"来源": source, "站点": station}, float(cc - pp)))
        cur_by_src[source] = c; prev_by_src[source] = p
        total_cur += c; total_prev += p

    add = additive_contribution(cur_by_src, prev_by_src)
    ranked = sorted(add["contribution"].items(), key=lambda x: -x[1])
    top_src, top_c = ranked[0]
    headline = f"{top_src} +{int(top_c)}μg/m³，占增量{top_c/(total_prev or 1)*100:.0f}%"

    paths = attribute_anomaly(records, max_depth=2, top_n=1, ccp_alpha=0.0)
    root = paths[0][1] if paths else ()
    root_label = " → ".join(f"{d}={v}" for d, v in root) if root else "无显著根因"
    root_contrib = paths[0][0] if paths else 0.0

    denom_cur = sum(b[0] for src in data.values() for b in src.values())
    denom_prev = sum(b[1] for src in data.values() for b in src.values())
    dims = []
    for source, (cc, cp, tc, tp) in compliance.items():
        dims.append(RatioDimension(
            name=source,
            ratio_cur=cc / tc if tc else 0.0, ratio_prev=cp / tp if tp else 0.0,
            denom_cur=tc, denom_prev=tp,
            denom_total_cur=denom_cur, denom_total_prev=denom_prev,
        ))
    overall_prev = sum(cp for _, cp, _, tp in compliance.values()) / sum(tp for _, _, _, tp in compliance.values())
    rc_data = ratio_contribution(dims, overall_prev)
    simpson_warns = [f"{s}(水平{rc_data[s]['level']:.1f})"
                     for s, v in rc_data.items() if v["level"] < -0.05]

    trend = "worsen" if total_cur > total_prev else ("improve" if total_cur < total_prev else "stable")
    return ScenarioCard(
        zone=zone, org=org, domain="环保",
        card_name=f"{zone}空气质量归因", headline=headline,
        root_cause=root_label, root_contrib=root_contrib,
        simpson_warns=simpson_warns, delta=total_cur - total_prev, trend=trend,
        metrics={"PM2.5(μg/m³)": float(total_cur)},
    )


def scenario_bus_card(
    data: dict,
    zone: str = "城北片区",
    org: str = "公交运营科",
) -> ScenarioCard:
    """适配 case7：公交准点率归因卡。"""
    cur_by_dir, prev_by_dir = {}, {}
    records = []
    total_cur_on = total_prev_on = total_cur_total = total_prev_total = 0
    for direction, periods in data.items():
        c_on = p_on = 0
        for period, (cc_on, cp_on, cc_total, cp_total) in periods.items():
            cur_rate = cc_on / cc_total if cc_total else 0.0
            prev_rate = cp_on / cp_total if cp_total else 0.0
            records.append(Record({"方向": direction, "时段": period},
                            float(cur_rate - prev_rate)))
            c_on += cc_on; p_on += cp_on
        cur_by_dir[direction] = c_on; prev_by_dir[direction] = p_on
        total_cur_on += c_on; total_prev_on += p_on
        total_cur_total += sum(cp_total for _, _, cp_total, _ in periods.values())
        total_prev_total += sum(cp_total for _, _, _, cp_total in periods.values())

    add = additive_contribution(cur_by_dir, prev_by_dir)
    worst_dir, worst_c = min(add["contribution"].items(), key=lambda x: x[1])
    headline = f"{worst_dir}方向 {int(worst_c)}次"

    paths = attribute_anomaly(records, max_depth=2, top_n=1, ccp_alpha=0.0)
    root = paths[0][1] if paths else ()
    root_label = " → ".join(f"{d}={v}" for d, v in root) if root else "无显著根因"
    root_contrib = paths[0][0] if paths else 0.0

    denom_cur = sum(cp_total for periods in data.values() for _, _, cp_total, _ in periods.values())
    denom_prev = sum(cp_total for periods in data.values() for _, _, _, cp_total in periods.values())
    dims = []
    for direction, periods in data.items():
        dc_on = sum(cc_on for cc_on, _, _, _ in periods.values())
        dp_on = sum(cp_on for _, cp_on, _, _ in periods.values())
        dc_total = sum(cc_total for _, _, cc_total, _ in periods.values())
        dp_total = sum(cp_total for _, _, _, cp_total in periods.values())
        dims.append(RatioDimension(
            name=direction,
            ratio_cur=dc_on / dc_total if dc_total else 0.0,
            ratio_prev=dp_on / dp_total if dp_total else 0.0,
            denom_cur=dc_total, denom_prev=dp_total,
            denom_total_cur=denom_cur, denom_total_prev=denom_prev,
        ))
    overall_prev = sum(cp_on for periods in data.values() for _, cp_on, _, _ in periods.values()) / denom_prev
    rc_data = ratio_contribution(dims, overall_prev)
    simpson_warns = [f"{d}(水平{rc_data[d]['level']:.1f})"
                     for d, v in rc_data.items() if v["level"] < -0.05]

    cur_rate = total_cur_on / total_cur_total if total_cur_total else 0.0
    prev_rate = total_prev_on / total_prev_total if total_prev_total else 0.0
    trend = "worsen" if cur_rate < prev_rate else ("improve" if cur_rate > prev_rate else "stable")
    return ScenarioCard(
        zone=zone, org=org, domain="公交",
        card_name=f"{zone}公交准点归因", headline=headline,
        root_cause=root_label, root_contrib=root_contrib,
        simpson_warns=simpson_warns,
        delta=(cur_rate - prev_rate) * 100,
        trend=trend,
        metrics={"准点率(%)": cur_rate * 100},
    )


def scenario_market_card(
    data: dict,
    price_cap: dict,
    compliance: dict,
    weights: dict = None,
    zone: str = "幸福里",
    org: str = "市场监管所",
) -> ScenarioCard:
    """适配 case8：菜场菜价归因卡。"""
    if weights is None:
        weights = {k: 1.0 / len(data) for k in data}
    cur_wavg, prev_wavg = {}, {}
    records = []
    for cat, stalls in data.items():
        cur_avg = sum(sc for sc, _ in stalls.values()) / len(stalls)
        prev_avg = sum(sp for _, sp in stalls.values()) / len(stalls)
        w = weights.get(cat, 1.0 / len(data))
        cur_wavg[cat] = cur_avg * w; prev_wavg[cat] = prev_avg * w
        for stall, (sc, sp) in stalls.items():
            records.append(Record({"品类": cat, "摊位": stall}, float(sc - sp) * w))
    total_cur = sum(cur_wavg.values()); total_prev = sum(prev_wavg.values())

    add = additive_contribution(cur_wavg, prev_wavg)
    ranked = sorted(add["contribution"].items(), key=lambda x: -x[1])
    top_cat, top_c = ranked[0]
    headline = f"{top_cat} +{top_c:.2f}"

    paths = attribute_anomaly(records, max_depth=2, top_n=1, ccp_alpha=0.0)
    root = paths[0][1] if paths else ()
    root_label = " → ".join(f"{d}={v}" for d, v in root) if root else "无显著根因"
    root_contrib = paths[0][0] if paths else 0.0

    dc_total = sum(len(stalls) for stalls in data.values())
    dp_total = sum(len(stalls) for stalls in data.values())
    dims = []
    for cat, (cc, cp, tc, tp) in compliance.items():
        dims.append(RatioDimension(
            name=cat,
            ratio_cur=cc / tc if tc else 0.0, ratio_prev=cp / tp if tp else 0.0,
            denom_cur=tc, denom_prev=tp,
            denom_total_cur=dc_total, denom_total_prev=dp_total,
        ))
    overall_prev = sum(cp for _, cp, _, tp in compliance.values()) / sum(tp for _, _, _, tp in compliance.values())
    rc_data = ratio_contribution(dims, overall_prev)
    simpson_warns = [f"{c}(水平{rc_data[c]['level']:.1f})"
                     for c, v in rc_data.items() if v["level"] < -0.05]

    trend = "worsen" if total_cur > total_prev else ("improve" if total_cur < total_prev else "stable")
    return ScenarioCard(
        zone=zone, org=org, domain="物价",
        card_name=f"{zone}菜场菜价归因", headline=headline,
        root_cause=root_label, root_contrib=root_contrib,
        simpson_warns=simpson_warns,
        delta=total_cur - total_prev, trend=trend,
        metrics={"加权菜价指数": float(total_cur)},
    )


# ============================================================================
# 内置演示
# ============================================================================
if __name__ == "__main__":
    import io, sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    print("=" * 64)
    print("L1 场景适配器自检：5 个微卡输出统一 ScenarioCard")
    print("=" * 64)

    cards = []

    # case4 社区工单
    c4 = scenario_community_card(
        data={
            "物业": {"1栋": (15, 5), "2栋": (12, 4), "3栋": (9, 5), "4栋": (6, 4)},
            "停车": {"1栋": (4, 3), "2栋": (3, 3), "3栋": (4, 3), "4栋": (4, 3)},
            "噪声": {"1栋": (3, 2), "2栋": (2, 2), "3栋": (2, 2), "4栋": (2, 2)},
            "供暖": {"1栋": (2, 1), "2栋": (1, 2), "3栋": (2, 1), "4栋": (1, 1)},
            "环境": {"1栋": (2, 2), "2栋": (2, 2), "3栋": (2, 1), "4栋": (1, 1)},
            "其他": {"1栋": (3, 3), "2栋": (3, 3), "3栋": (3, 2), "4栋": (2, 2)},
        },
        resolved={"物业": (30, 16), "停车": (14, 10), "噪声": (9, 7), "供暖": (6, 4), "环境": (7, 5), "其他": (11, 8)},
    )
    cards.append(c4)

    # case5 路口拥堵
    c5 = scenario_intersection_card(
        delay={
            "直行": {"早高峰": (85, 52), "平峰": (45, 38), "晚高峰": (78, 55)},
            "左转": {"早高峰": (72, 48), "平峰": (38, 35), "晚高峰": (68, 50)},
            "右转": {"早高峰": (22, 18), "平峰": (15, 14), "晚高峰": (20, 17)},
            "掉头": {"早高峰": (95, 62), "平峰": (52, 48), "晚高峰": (88, 60)},
        },
        throughput={"直行": (5200, 5000, 5800, 5600), "左转": (2800, 2900, 3100, 3100),
                     "右转": (1800, 1750, 1850, 1800), "掉头": (620, 780, 800, 950)},
    )
    cards.append(c5)

    # case6 PM2.5
    c6 = scenario_pm25_card(
        data={
            "机动车尾气": {"城北站": (42, 28), "工业园站": (18, 16), "居民区站": (15, 12)},
            "扬尘":       {"城北站": (22, 18), "工业园站": (12, 10), "居民区站": (8, 7)},
            "工业排放":    {"城北站": (16, 22), "工业园站": (38, 30), "居民区站": (6, 5)},
            "区域传输":    {"城北站": (10, 10), "工业园站": (8, 8), "居民区站": (5, 5)},
        },
        compliance={"机动车尾气": (168, 180, 200, 200), "扬尘": (172, 180, 200, 200),
                     "工业排放": (155, 175, 200, 200), "区域传输": (190, 192, 200, 200)},
    )
    cards.append(c6)

    # case7 公交
    c7 = scenario_bus_card(data={
        "上行": {"早高峰": (42, 48, 60, 60), "平峰": (55, 52, 60, 60), "晚高峰": (38, 45, 60, 60)},
        "下行": {"早高峰": (44, 46, 60, 60), "平峰": (50, 50, 60, 60), "晚高峰": (40, 42, 60, 60)},
    })
    cards.append(c7)

    # case8 菜价
    c8 = scenario_market_card(
        data={
            "蔬菜": {"摊位A": (3.8, 3.2), "摊位B": (3.5, 3.0), "摊位C": (3.6, 3.1)},
            "猪肉": {"摊位A": (18.5, 16.0), "摊位B": (18.0, 16.5), "摊位C": (19.0, 17.0)},
            "禽蛋": {"摊位A": (6.5, 6.2), "摊位B": (6.8, 6.5), "摊位C": (6.3, 6.0)},
            "水产": {"摊位A": (15.0, 14.5), "摊位B": (15.5, 15.0), "摊位C": (14.8, 14.2)},
            "水果": {"摊位A": (7.2, 6.8), "摊位B": (7.5, 7.0), "摊位C": (7.0, 6.5)},
        },
        price_cap={"蔬菜": 4.5, "猪肉": 20.0, "禽蛋": 7.5, "水产": 16.0, "水果": 8.0},
        compliance={"蔬菜": (3, 3, 3, 3), "猪肉": (3, 3, 3, 3), "禽蛋": (3, 3, 3, 3),
                     "水产": (2, 3, 3, 3), "水果": (3, 3, 3, 3)},
        weights={"蔬菜": 0.30, "猪肉": 0.25, "禽蛋": 0.15, "水产": 0.15, "水果": 0.15},
    )
    cards.append(c8)

    for c in cards:
        print(f"\n  [{c.domain}] {c.card_name}  zone={c.zone}  org={c.org}")
        print(f"    headline  : {c.headline}")
        print(f"    root_cause: {c.root_cause}  (|contrib|={c.root_contrib:.2f})")
        print(f"    simpson   : {c.simpson_warns or '无盲区'}")
        print(f"    trend     : {c.trend}  Δ={c.delta:+.2f}")
