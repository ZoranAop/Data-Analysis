"""M4 端到端示例：模拟「全站商品详情页浏览量(ipv)同比下跌」异动归因。

对应《异动分析》中 ipv = 流量(uv) × uv-d 转化率 × 人均 pv 的乘法链路，
再对 uv-d 转化率按 端型 / 渠道 做比率型下钻，最后用决策树定位根因。

运行：
    # 方式一：安装后运行（推荐）
    pip install -e .
    python examples/anomaly_attribution_demo.py

    # 方式二：无需安装，直接运行（自动把 src/ 加入 sys.path）
    python examples/anomaly_attribution_demo.py
"""

import os
import sys

# 方式二兼容：未安装包时，自动将 src/ 加入模块搜索路径
_SRC = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from data_mechanisms import anomaly_attribution as aa


def main():
    print("=" * 60)
    print("1) 乘法拆解：ipv = uv × uv_d_rate × 人均pv")
    print("=" * 60)
    cur = {"uv": 900, "uv_d_rate": 0.18, "ppv": 3.0}
    prev = {"uv": 1000, "uv_d_rate": 0.20, "ppv": 3.0}
    mul = aa.multiplicative_contribution(cur, prev)
    print("  ΔY     :", round(mul["delta_y"], 4))
    print("  贡献   :", {k: round(v, 4) for k, v in mul["contribution"].items()})
    print("  因子比 :", {k: round(v, 4) for k, v in mul["factor_ratio"].items()})

    print("\n" + "=" * 60)
    print("2) 比率型拆解：uv_d_rate 按 端型×渠道 下钻")
    print("=" * 60)
    # 整体 ipv 下跌主要由 uv-d 转化率下降引起；模拟 APP 端自然流量转化降幅最大
    dims = [
        aa.RatioDimension("APP-自然", 0.15, 0.22, 300, 350, 900, 1000),
        aa.RatioDimension("APP-付费", 0.19, 0.20, 200, 200, 900, 1000),
        aa.RatioDimension("WAP-付费", 0.16, 0.19, 250, 280, 900, 1000),
        aa.RatioDimension("WAP-自然", 0.20, 0.20, 150, 170, 900, 1000),
    ]
    rc = aa.ratio_contribution(dims, overall_ratio_prev=0.20)
    for name, v in rc.items():
        print(f"  {name:10s} level={v['level']:+.4f}  mix={v['mix']:+.4f}  contrib={v['contribution']:+.4f}")

    print("\n" + "=" * 60)
    print("3) 决策树下钻：定位高贡献 维度-维值 组合")
    print("=" * 60)
    # 模拟各维值组合的贡献率（APP-自然 贡献最大，其余接近 0）
    records = [
        aa.Record({"端型": "APP", "渠道": "自然"}, 0.58),
        aa.Record({"端型": "APP", "渠道": "付费"}, 0.05),
        aa.Record({"端型": "WAP", "渠道": "自然"}, 0.02),
        aa.Record({"端型": "WAP", "渠道": "付费"}, 0.10),
        aa.Record({"端型": "PC", "渠道": "免费"}, 0.01),
    ]
    paths = aa.attribute_anomaly(records, max_depth=2, top_n=3)
    for abs_c, path in paths:
        chain = " -> ".join(f"{d}={v}" for d, v in path) or "(根)"
        print(f"  |贡献|={abs_c:.3f}  路径: {chain}")

    print("\n" + "=" * 60)
    print("4) CCP 后剪枝：用 ccp_alpha 抑制过拟合切分")
    print("=" * 60)
    paths_pruned = aa.attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=1e-3)
    for abs_c, path in paths_pruned:
        chain = " -> ".join(f"{d}={v}" for d, v in path) or "(根)"
        print(f"  |贡献|={abs_c:.3f}  路径: {chain}")


if __name__ == "__main__":
    main()
