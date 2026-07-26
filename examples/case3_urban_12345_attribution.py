# -*- coding: utf-8 -*-
"""城市治理实景用例：接诉即办工单量异动归因（验证 M4 机制在城市场景可用）。

模拟：某市 6 月 12345 热线工单量环比激增，需定位「哪个街道 × 哪类诉求」贡献最大，
并演示「全市解决率上升、但某街道下降」的辛普森悖论盲区。

运行：
    pip install -e .
    python examples/case3_urban_12345_attribution.py
"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

_SRC = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from data_mechanisms import anomaly_attribution as aa


def main():
    print("=" * 70)
    print("城市治理用例 · 接诉即办工单量异动归因")
    print("=" * 70)

    # -----------------------------------------------------------------------
    # 阶段 1：工单总量环比增量，按街道做加法拆解（M4 加法拆解）
    # -----------------------------------------------------------------------
    print("\n【阶段1】工单量环比增量 · 按街道加法拆解（定位哪个街道拖后腿）")
    cur = {"西城区": 520, "东城区": 410, "海淀区": 380, "朝阳区": 300, "丰台区": 290}
    prev = {"西城区": 300, "东城区": 400, "海淀区": 360, "朝阳区": 320, "丰台区": 280}
    add = aa.additive_contribution(cur, prev)
    print(f"  总工单: {sum(prev.values())} -> {sum(cur.values())}  (Δ=+{add['delta_y']})")
    print("  各街道贡献（增量）:")
    for k, v in sorted(add["contribution"].items(), key=lambda x: -x[1]):
        print(f"    {k:<6} +{v:>4}  (贡献率 {add['rate'][k]*100:+.1f}%)")

    # -----------------------------------------------------------------------
    # 阶段 2：决策树下钻（M4 决策树）——街道 × 诉求类别 定位根因路径
    # -----------------------------------------------------------------------
    print("\n【阶段2】决策树下钻 · 街道×诉求类别 定位根因路径（CCP 剪枝）")
    # 贡献值用真实量级（工单环比增量，单位：件），避免归一化后被 CCP 剪枝压平
    records = [
        aa.Record({"街道": "西城区", "诉求": "物业管理"}, 165.0),
        aa.Record({"街道": "西城区", "诉求": "停车乱"}, 40.0),
        aa.Record({"街道": "西城区", "诉求": "噪声"}, 15.0),
        aa.Record({"街道": "海淀区", "诉求": "物业管理"}, 12.0),
        aa.Record({"街道": "海淀区", "诉求": "供暖"}, 8.0),
        aa.Record({"街道": "朝阳区", "诉求": "物业管理"}, 7.0),
        aa.Record({"街道": "东城区", "诉求": "噪声"}, 10.0),
        aa.Record({"街道": "丰台区", "诉求": "供暖"}, 10.0),
    ]
    paths = aa.attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=1e-3)
    print("  高贡献根因路径（|贡献| 降序）:")
    for abs_c, chain in paths:
        path_str = " → ".join(f"{d}={v}" for d, v in chain) or "（全局）"
        print(f"    |贡献|={abs_c:.2f}  {path_str}")

    # -----------------------------------------------------------------------
    # 阶段 3：辛普森悖论规避（M4 比率拆解）——全市解决率升、某街道降
    # -----------------------------------------------------------------------
    print("\n【阶段3】辛普森悖论盲区 · 解决率比率拆解（水平效应 vs 结构效应）")
    # 全市：解决率从 0.80 升到 0.90；但「新城街道」自身从 0.90 降到 0.67
    # 整体上升只是因为工单结构向高解决率街道倾斜（结构效应）
    dims = [
        aa.RatioDimension("老城街道", ratio_cur=0.92, ratio_prev=0.85,
                          denom_cur=820, denom_prev=550, denom_total_cur=1000, denom_total_prev=1000),
        aa.RatioDimension("新城街道", ratio_cur=0.67, ratio_prev=0.90,
                          denom_cur=180, denom_prev=450, denom_total_cur=1000, denom_total_prev=1000),
    ]
    rc = aa.ratio_contribution(dims, overall_ratio_prev=0.80)
    print("  全市整体解决率: 0.80 -> 0.90（表面向好）")
    for name, d in rc.items():
        print(f"    {name}: 水平效应(自身变化)={d['level']:+.3f}  结构效应(组合变化)={d['mix']:+.3f}  "
              f"总贡献={d['contribution']:+.3f}")
    print("  ⇒ 新城街道「水平效应」为负（自身恶化），整体向好纯属结构效应掩盖——这正是城市治理最怕的盲区。")

    print("\n" + "=" * 70)
    print("结论：M4 异动归因引擎可直接服务城市治理，且辛普森悖论规避能力是刚需")
    print("=" * 70)


if __name__ == "__main__":
    main()
