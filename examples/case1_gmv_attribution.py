# -*- coding: utf-8 -*-
"""用例1：电商 GMV 同比下跌异动归因（模拟数据）

背景：某电商平台 7 月 GMV 环比下跌约 18%。
链路：GMV = UV × 转化率 × 客单价（乘法拆解）
     → 转化率按 端型×渠道 比率下钻（水平/结构效应）
     → 决策树定位高贡献 维度-维值 根因路径

运行：
    pip install -e .
    python examples/case1_gmv_attribution.py
"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

_SRC = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from data_mechanisms import anomaly_attribution as aa


def main():
    print("=" * 64)
    print("用例1：电商 GMV 环比下跌归因分析")
    print("=" * 64)

    # ---------- Step 1: 异动检测 ----------
    uv_prev, cvr_prev, aov_prev = 500_000, 0.032, 210.0   # 6月
    uv_cur,  cvr_cur,  aov_cur  = 460_000, 0.027, 222.0   # 7月
    gmv_prev = uv_prev * cvr_prev * aov_prev
    gmv_cur  = uv_cur * cvr_cur * aov_cur
    print(f"\n[Step1 异动检测]")
    print(f"  6月 GMV = {gmv_prev:,.0f} 元")
    print(f"  7月 GMV = {gmv_cur:,.0f} 元")
    print(f"  变动    = {gmv_cur - gmv_prev:+,.0f} 元 ({(gmv_cur/gmv_prev-1)*100:+.1f}%)  → 触发归因")

    # ---------- Step 2: 乘法拆解 GMV = UV × CVR × AOV ----------
    mul = aa.multiplicative_contribution(
        current={"UV": uv_cur, "转化率": cvr_cur, "客单价": aov_cur},
        previous={"UV": uv_prev, "转化率": cvr_prev, "客单价": aov_prev},
    )
    print(f"\n[Step2 乘法拆解 LMDI]  GMV = UV × 转化率 × 客单价")
    print(f"  ΔGMV = {mul['delta_y']:+,.0f} 元（LMDI 恒等：Σ因子贡献 = ΔGMV）")
    total = mul["delta_y"]
    for k, v in sorted(mul["contribution"].items(), key=lambda x: x[1]):
        ratio = mul["factor_ratio"][k]
        print(f"  {k:6s} 贡献 = {v:+12,.0f} 元  占ΔGMV {v/total*100:6.1f}%   因子比 {ratio:.4f}")
    check = sum(mul["contribution"].values())
    print(f"  [校验] Σ贡献 = {check:+,.0f} ≈ ΔGMV = {total:+,.0f}  ✓")

    # ---------- Step 3: 转化率按 端型-渠道 比率下钻 ----------
    print(f"\n[Step3 比率下钻]  转化率按 端型-渠道 拆解（水平效应 vs 结构效应）")
    dims = [
        aa.RatioDimension("APP-自然", 0.024, 0.038, 180_000, 200_000, 460_000, 500_000),
        aa.RatioDimension("APP-付费", 0.033, 0.034, 120_000, 115_000, 460_000, 500_000),
        aa.RatioDimension("小程序",   0.030, 0.031, 100_000,  95_000, 460_000, 500_000),
        aa.RatioDimension("H5-投放",  0.022, 0.023,  60_000,  90_000, 460_000, 500_000),
    ]
    rc = aa.ratio_contribution(dims, overall_ratio_prev=cvr_prev)
    print(f"  {'维度':10s} {'水平效应':>12s} {'结构效应':>12s} {'总贡献':>12s}")
    for name, v in sorted(rc.items(), key=lambda x: x[1]["contribution"]):
        print(f"  {name:10s} {v['level']:>+12.1f} {v['mix']:>+12.4f} {v['contribution']:>+12.1f}")
    worst = min(rc.items(), key=lambda x: x[1]["contribution"])
    print(f"  → 拖累最大：{worst[0]}（以水平效应为主 = 该渠道自身转化率大幅下滑）")

    # ---------- Step 4: 决策树定位根因路径 ----------
    print(f"\n[Step4 决策树下钻]  按 端型×渠道×新老客 定位高贡献组合")
    records = [
        aa.Record({"端型": "APP", "渠道": "自然", "客群": "新客"}, -0.42),
        aa.Record({"端型": "APP", "渠道": "自然", "客群": "老客"}, -0.21),
        aa.Record({"端型": "APP", "渠道": "付费", "客群": "新客"}, -0.03),
        aa.Record({"端型": "APP", "渠道": "付费", "客群": "老客"}, +0.02),
        aa.Record({"端型": "小程序", "渠道": "自然", "客群": "新客"}, -0.02),
        aa.Record({"端型": "小程序", "渠道": "付费", "客群": "老客"}, +0.01),
        aa.Record({"端型": "H5", "渠道": "投放", "客群": "新客"}, -0.06),
        aa.Record({"端型": "H5", "渠道": "投放", "客群": "老客"}, -0.01),
    ]
    paths = aa.attribute_anomaly(records, max_depth=3, top_n=3, ccp_alpha=1e-3)
    for i, (abs_c, path) in enumerate(paths, 1):
        chain = " → ".join(f"{d}={v}" for d, v in path) or "(根)"
        print(f"  Top{i}  |贡献|={abs_c:.3f}   路径: {chain}")

    print(f"\n[结论]")
    print(f"  1. GMV 下跌 {abs(total):,.0f} 元，转化率下滑是第一大负贡献因子，UV 减少次之，客单价上升部分对冲；")
    print(f"  2. 转化率下滑集中在「APP-自然」渠道，且为水平效应（渠道自身转化恶化，非流量结构变化）；")
    print(f"  3. 决策树进一步定位到「APP → 自然流量 → 新客」组合贡献最大，")
    print(f"     建议排查：7月 APP 自然流量新客的落地页改版 / 搜索排序策略 / 新人优惠券下线等变更。")


if __name__ == "__main__":
    main()
