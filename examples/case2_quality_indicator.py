# -*- coding: utf-8 -*-
"""用例2：主数据质量诊断 + 指标体系搭建（模拟数据）

背景：某企业 CRM 与 ERP 合并客户主数据，需先做五性质量体检，
      再为电商业务搭建 GMV 指标体系（上下游分解 + 价值层级）。

运行：
    pip install -e .
    python examples/case2_quality_indicator.py
"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

_SRC = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from data_mechanisms.master_data import DataQualityChecker, MasterData, MasterDataLifecycle, MDMStage
from data_mechanisms.indicator_system import Indicator, IndicatorSystem, IndicatorKind, ValueLevel


def main():
    print("=" * 64)
    print("用例2-A：客户主数据五性质量诊断")
    print("=" * 64)

    # 模拟从 CRM + ERP 合并来的客户主数据（故意埋 6 类问题）
    records = [
        {"code": "CUST001", "name": "华南贸易有限公司", "category": "customer", "region": "华南", "phone": "020-88886666"},
        {"code": "CUST001", "name": "华南贸易(广州)公司", "category": "customer", "region": "华南", "phone": "020-88886666"},  # 重复键+名称不一致
        {"code": "CUST002", "name": "", "category": "customer", "region": "华东", "phone": "021-66668888"},                    # 名称缺失
        {"code": "3REDSTAR", "name": "红星物料厂", "category": "supplier", "region": "华北", "phone": "010-55557777"},          # 编码非法(数字开头)
        {"code": "CUST004", "name": "蓝海科技", "category": "partner", "region": "华东", "phone": "0571-12345678"},             # category 非法值
        {"name": "无编码客户", "category": "customer", "region": "西南", "phone": "028-11112222"},                              # 缺唯一键
        {"code": "CUST006", "name": "长江实业", "category": "customer", "region": "华中", "phone": "027-99990000"},             # 干净记录
    ]

    checker = DataQualityChecker(
        required_fields=["name", "category", "region"],
        unique_key="code",
        accuracy_rules={
            "category": {"customer", "supplier", "product"},
            "phone": lambda v: str(v).replace("-", "").isdigit(),
        },
        consistency_fields=["name"],
    )
    issues = checker.check(records)

    zh = {"completeness": "完整性", "uniqueness": "唯一性", "validity": "有效性",
          "accuracy": "准确性", "consistency": "一致性"}
    total_issues = sum(len(v) for v in issues.values())
    print(f"\n共检查 {len(records)} 条记录，发现 {total_issues} 个质量问题：\n")
    for dim, problems in issues.items():
        flag = "✗" if problems else "✓"
        print(f"  [{flag}] {zh[dim]}（{len(problems)}）")
        for p in problems:
            print(f"        - {p}")

    print(f"\n  质量得分（无问题记录占比估算）：{(1 - 5/len(records))*100:.0f}%  → 建议清洗后再进入发布阶段")

    # ---------- 生命周期流转演示 ----------
    print("\n" + "=" * 64)
    print("用例2-B：清洗后主数据生命周期流转")
    print("=" * 64)
    lc = MasterDataLifecycle(on_transition=lambda md, to: print(f"  [事件] {md.code} 流转至 → {to.value}"))
    lc.register(MasterData(code="CUST006", name="长江实业", category="customer"))
    lc.transition("CUST006", MDMStage.STANDARDIZE)
    lc.transition("CUST006", MDMStage.CLEAN)
    lc.transition("CUST006", MDMStage.PUBLISH)
    print(f"  当前阶段: {lc.get('CUST006').stage.value}，历史轨迹: {' → '.join(lc.get('CUST006').history)}")
    # 演示非法流转拦截
    try:
        lc.transition("CUST006", MDMStage.IDENTIFY)
    except ValueError as e:
        print(f"  [拦截] 非法流转被阻止: {e}")

    # ---------- 指标体系搭建 ----------
    print("\n" + "=" * 64)
    print("用例2-C：电商 GMV 指标体系搭建")
    print("=" * 64)

    s = IndicatorSystem()
    s.register(Indicator("GMV", IndicatorKind.RESULT,
                         [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN, ValueLevel.PREDICT], "总成交金额=UV×转化率×客单价"))
    s.register(Indicator("UV", IndicatorKind.PROCESS, [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN], "访客数，可通过投放调控"))
    s.register(Indicator("转化率", IndicatorKind.PROCESS, [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN, ValueLevel.IMPROVE], "UV→下单转化，A/B实验主抓手"))
    s.register(Indicator("客单价", IndicatorKind.OPERATION, [ValueLevel.DESCRIBE], "件单价×连带率"))
    s.register(Indicator("自然流量UV", IndicatorKind.PROCESS, [ValueLevel.DESCRIBE], "SEO/搜索推荐入口"))
    s.register(Indicator("付费流量UV", IndicatorKind.PROCESS, [ValueLevel.DESCRIBE, ValueLevel.IMPROVE], "投放ROI可控"))
    s.register(Indicator("竞对大促强度", IndicatorKind.MONITOR, [ValueLevel.EXPLAIN], "不可控外部因素，用于归因解释"))

    s.link("GMV", "UV")
    s.link("GMV", "转化率")
    s.link("GMV", "客单价")
    s.link("UV", "自然流量UV")
    s.link("UV", "付费流量UV")

    kind_zh = {"result": "结果", "operation": "运营", "process": "过程", "monitor": "监控"}
    level_zh = {"describe": "描述现状", "explain": "分析原因", "predict": "预测未来", "improve": "改善未来", None: "-"}
    print(f"\n  {'指标':12s} {'类型':6s} {'最高价值层级':10s} {'下游分解'}")
    for name, info in s.describe().items():
        down = " / ".join(info["downstream"]) or "-"
        print(f"  {name:12s} {kind_zh[info['kind']]:6s} {level_zh[info['max_level']]:10s} {down}")

    print(f"\n[结论]")
    print(f"  1. 主数据体检发现 6 类问题（重复键/名称不一致/缺失/编码非法/类别非法/缺唯一键），需清洗后发布；")
    print(f"  2. 生命周期状态机对非法流转自动拦截，保证流程合规；")
    print(f"  3. GMV 指标体系形成两层分解树，转化率已达『改善未来』层级（最高抓手），")
    print(f"     竞对大促作为监控指标纳入，为下一次异动归因（用例1）提供维度先验。")


if __name__ == "__main__":
    main()
