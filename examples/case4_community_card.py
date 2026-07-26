# -*- coding: utf-8 -*-
"""微场景：社区「接诉即办」周度工单激增归因卡（单社区 / 单指标 / 周频）。

只调用 enterprise-data-mechanisms 的 M4 真实函数：
  - additive_contribution  : 加法拆解，定位哪个诉求类别增量最大
  - attribute_anomaly      : 决策树下钻，定位 诉求×楼栋 根因路径
  - ratio_contribution     : 比率拆解，识别"整体解决率升、某类自身恶化"的辛普森盲区

输入：幸福里社区 本周 vs 上周 的各「诉求类别×楼栋」工单数 + 解决数
输出：一张可直接转派单的「归因卡」

运行：
    pip install -e .
    python examples/case4_community_card.py
"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

_SRC = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from data_mechanisms import anomaly_attribution as aa

# ---------------------------------------------------------------------------
# 输入：幸福里社区 上周 / 本周 工单（诉求类别 × 楼栋）
#    格式：{诉求: {楼栋: (本周, 上周)}}
# ---------------------------------------------------------------------------
DATA = {
    "物业": {"1栋": (15, 5), "2栋": (12, 4), "3栋": (9, 5), "4栋": (6, 4)},
    "停车": {"1栋": (4, 3), "2栋": (3, 3), "3栋": (4, 3), "4栋": (4, 3)},
    "噪声": {"1栋": (3, 2), "2栋": (2, 2), "3栋": (2, 2), "4栋": (2, 2)},
    "供暖": {"1栋": (2, 1), "2栋": (1, 2), "3栋": (2, 1), "4栋": (1, 1)},
    "环境": {"1栋": (2, 2), "2栋": (2, 2), "3栋": (2, 1), "4栋": (1, 1)},
    "其他": {"1栋": (3, 3), "2栋": (3, 3), "3栋": (3, 2), "4栋": (2, 2)},
}
# 解决数（用于辛普森悖论检测）：{诉求: (本周解决, 上周解决)}
RESOLVED = {
    "物业": (30, 16), "停车": (14, 10), "噪声": (9, 7),
    "供暖": (6, 4), "环境": (7, 5), "其他": (11, 8),
}

COMMUNITY = "幸福里社区"


def build_inputs():
    """把 DATA 摊平成三层输入：类别级、记录级、比率级。"""
    cur_by_cat, prev_by_cat = {}, {}
    records = []
    total_cur = total_prev = 0
    for cat, blocks in DATA.items():
        c = p = 0
        for bld, (cc, pp) in blocks.items():
            c += cc
            p += pp
            records.append(
                aa.Record({"诉求": cat, "楼栋": bld}, float(cc - pp))
            )
        cur_by_cat[cat] = c
        prev_by_cat[cat] = p
        total_cur += c
        total_prev += p
    return cur_by_cat, prev_by_cat, records, total_cur, total_prev


def resolution_dimensions():
    """构造比率拆解所需的 RatioDimension（解决率 = 解决数 / 工单数）。"""
    denom_total_cur = sum(v for cat in DATA.values() for v in
                          (b[0] for b in cat.values()))
    denom_total_prev = sum(v for cat in DATA.values() for v in
                           (b[1] for b in cat.values()))
    resolved_cur_total = sum(r[0] for r in RESOLVED.values())
    dims = []
    for cat, (rc, rp) in RESOLVED.items():
        denom_cur = sum(b[0] for b in DATA[cat].values())
        denom_prev = sum(b[1] for b in DATA[cat].values())
        dims.append(aa.RatioDimension(
            name=cat,
            ratio_cur=rc / denom_cur,
            ratio_prev=rp / denom_prev,
            denom_cur=denom_cur,
            denom_prev=denom_prev,
            denom_total_cur=denom_total_cur,
            denom_total_prev=denom_total_prev,
        ))
    overall_prev = sum(r[1] for r in RESOLVED.values()) / denom_total_prev
    return dims, overall_prev, resolved_cur_total, denom_total_cur


def main():
    cur_by_cat, prev_by_cat, records, total_cur, total_prev = build_inputs()
    delta = total_cur - total_prev

    print("=" * 64)
    print(f"  {COMMUNITY} · 接诉即办 周度归因卡")
    print(f"  本周 {total_cur} 件 / 上周 {total_prev} 件  →  环比 +{delta} 件")
    print("=" * 64)

    # —— Step 1：加法拆解，定位激增的诉求类别 ——
    add = aa.additive_contribution(cur_by_cat, prev_by_cat)
    print("\n【1】哪类诉求增量最大（加法拆解）")
    ranked = sorted(add["contribution"].items(), key=lambda x: x[1], reverse=True)
    for cat, c in ranked:
        if c > 0:
            print(f"   · {cat:<4} +{int(c)} 件  "
                  f"(占 Δ 的 {c / (total_prev or 1) * 100:.0f}%)")
    top_cat, top_c = ranked[0]
    print(f"   →  headline：{top_cat} 是本周增量主因（+{int(top_c)} 件）")

    # —— Step 2：决策树下钻，定位 诉求×楼栋 根因路径 ——
    paths = aa.attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=0.0)
    print("\n【2】根因路径（决策树下钻 · 诉求 × 楼栋）")
    for abs_v, chain in paths:
        if abs_v < 1e-6:
            continue
        label = " → ".join(f"{d}={v}" for d, v in chain)
        print(f"   · |贡献|={abs_v:.0f}  {label}")
    root = paths[0][1]
    root_label = " → ".join(f"{d}={v}" for d, v in root)
    print(f"   →  派单靶点：{root_label}")

    # —— Step 3：比率拆解，识别解决率的辛普森盲区 ——
    dims, overall_prev, res_cur, denom_cur = resolution_dimensions()
    rc = aa.ratio_contribution(dims, overall_prev)
    overall_cur_rate = res_cur / denom_cur
    trend = "整体向好" if overall_cur_rate >= overall_prev else "整体下滑"
    print("\n【3】解决率辛普森检查（比率拆解）")
    print(f"   社区解决率：上周 {overall_prev*100:.1f}% → 本周 {overall_cur_rate*100:.1f}%"
          f"（{trend}）")
    warn = [cat for cat, v in rc.items() if v["level"] < -0.05]
    for cat in warn:
        v = rc[cat]
        print(f"   ⚠ {cat} 自身解决率恶化（水平效应 {v['level']:.2f}）"
              f" → 被整体向好掩盖！")
    if warn:
        print(f"   →  督办重点：{', '.join(warn)} 类工单处置质量下滑")

    # —— 出卡 ——
    print("\n" + "-" * 64)
    print("  📋 派单建议卡")
    print(f"   主因类别 : {top_cat}（占增量 {top_c/(total_prev or 1)*100:.0f}%）")
    print(f"   处置靶点 : {root_label}")
    print(f"   督办提醒 : {', '.join(warn) if warn else '无'} 解决率恶化")
    print(f"   建议动作 : 社区网格员 + 街道物业科 48h 内现场核查 {root_label}")
    print("=" * 64)


if __name__ == "__main__":
    main()
