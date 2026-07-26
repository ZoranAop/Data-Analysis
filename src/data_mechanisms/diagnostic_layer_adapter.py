"""数据中台诊断层 · 薄壳适配器（参考实现）。

把 enterprise-data-mechanisms 的 M1 + M7 + M4 三条机制封装为一个可嵌入 BI 工作流
的诊断入口 `diagnose(event)`。

定位：本文件是"逻辑参考实现"的薄封装。调度（cron / 流式）、告警（钉钉 / 企微 /
邮件）、数仓连接（JDBC / ODBC / SQL 取数）等工程化外壳由外部提供；本文件只负责
"收到预警事件 → 校验数据可信度 → 读取指标血缘做维度先验 → 输出根因路径卡"。

协同关系（M1 闸门 → M7 先验 → M4 归因）：
  M1  DataQualityChecker  → 数据可信度闸门（脏数据不进归因）
  M7  IndicatorSystem     → 维度先验 / 价值抓手（让 M4 下钻有方向）
  M4  attribute_anomaly   → 异动归因引擎（产出根因路径）

仅依赖标准库，便于直接运行与教学演示。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

try:
    from .master_data import DataQualityChecker
    from .indicator_system import IndicatorSystem, Indicator, IndicatorKind, ValueLevel
    from .anomaly_attribution import (
        Record, attribute_anomaly, additive_contribution,
        multiplicative_contribution, ratio_contribution, RatioDimension,
    )
except ImportError:
    import os as _os, sys as _sys
    _SRC = _os.path.realpath(_os.path.join(_os.path.dirname(__file__), ".."))
    if _SRC not in _sys.path:
        _sys.path.insert(0, _SRC)
    from data_mechanisms.master_data import DataQualityChecker
    from data_mechanisms.indicator_system import IndicatorSystem, Indicator, IndicatorKind, ValueLevel
    from data_mechanisms.anomaly_attribution import (
        Record, attribute_anomaly, additive_contribution,
        multiplicative_contribution, ratio_contribution, RatioDimension,
    )
    del _os, _sys, _SRC


# ---------------------------------------------------------------------------
# 1. 输入契约：BI / 数仓推送的预警事件（最小可嵌入结构）
# ---------------------------------------------------------------------------
@dataclass
class AlertEvent:
    """一个指标异动预警事件。所有字段均可由外壳从数仓 / BI 直接映射得到。"""

    metric: str
    decomposition: str                            # additive | multiplicative | ratio
    current: Dict[str, float] = field(default_factory=dict)
    previous: Dict[str, float] = field(default_factory=dict)
    dim_records: List[Dict[str, Any]] = field(default_factory=list)
    raw_records: List[dict] = field(default_factory=list)
    quality_config: Dict[str, Any] = field(default_factory=dict)
    indicator_system: Optional[IndicatorSystem] = None
    max_depth: int = 2
    top_n: int = 3
    ccp_alpha: float = 1e-3
    quality_gate: bool = True


# ---------------------------------------------------------------------------
# 2. 输出契约：根因路径卡（可直接渲染进 BI 看板 / 推送到 IM）
# ---------------------------------------------------------------------------
@dataclass
class RootCauseCard:
    metric: str
    delta: float
    decomposition: str
    factor_contrib: Dict[str, float] = field(default_factory=dict)
    root_paths: List[Any] = field(default_factory=list)
    drill_hint: List[str] = field(default_factory=list)
    value_lever: Optional[str] = None
    quality_issues: Dict[str, List[str]] = field(default_factory=dict)
    quality_score: float = 1.0
    data_reliable: bool = True
    summary: str = ""


# ---------------------------------------------------------------------------
# 3. 诊断主入口
# ---------------------------------------------------------------------------
def diagnose(event: AlertEvent) -> RootCauseCard:
    """端到端诊断：M1 闸门 → M7 先验 → M4 归因，返回根因路径卡。"""

    # --- M1：数据可信度闸门 -------------------------------------------------
    quality_issues: Dict[str, List[str]] = {}
    quality_score = 1.0
    if event.raw_records and event.quality_config:
        checker = DataQualityChecker(**event.quality_config)
        quality_issues = checker.check(event.raw_records)
        total = sum(len(v) for v in quality_issues.values())
        quality_score = max(0.0, 1.0 - total / max(1, len(event.raw_records)))
    critical = quality_issues.get("completeness", []) + quality_issues.get("uniqueness", [])
    data_reliable = (not event.quality_gate) or (len(critical) == 0)

    # --- M7：维度先验 / 价值抓手 -------------------------------------------
    drill_hint: List[str] = []
    value_lever: Optional[str] = None
    if event.indicator_system is not None:
        sys_obj = event.indicator_system
        if event.metric in sys_obj._indicators:
            ind = sys_obj._indicators[event.metric]
            drill_hint = list(ind.downstream)
            ml = sys_obj.max_value_level(event.metric)
            value_lever = ml.value if ml else None

    # --- M4：因子拆解 + 决策树下钻 -----------------------------------------
    factor_contrib: Dict[str, float] = {}
    delta = 0.0
    if event.decomposition == "additive":
        r = additive_contribution(event.current, event.previous)
        factor_contrib, delta = r["contribution"], r["delta_y"]
    elif event.decomposition == "multiplicative":
        r = multiplicative_contribution(event.current, event.previous)
        factor_contrib, delta = r["contribution"], r["delta_y"]
    elif event.decomposition == "ratio" and event.dim_records:
        dims = [RatioDimension(**d["ratio_dim"]) for d in event.dim_records]
        overall = event.quality_config.get("overall_ratio_prev", 0.0)
        rc = ratio_contribution(dims, overall_ratio_prev=overall)
        factor_contrib = {k: v["contribution"] for k, v in rc.items()}
        delta = sum(v["contribution"] for v in rc.values())

    root_paths: List[Any] = []
    if event.dim_records:
        records = [
            Record(dims=d["dims"], contribution=float(d["contribution"]))
            for d in event.dim_records
            if "dims" in d and "contribution" in d
        ]
        if records:
            root_paths = attribute_anomaly(
                records, max_depth=event.max_depth, top_n=event.top_n, ccp_alpha=event.ccp_alpha
            )

    # --- 组装卡片 + 自然语言摘要 -------------------------------------------
    summary = _summarize(event, delta, factor_contrib, root_paths, data_reliable, value_lever)
    return RootCauseCard(
        metric=event.metric,
        delta=delta,
        decomposition=event.decomposition,
        factor_contrib=factor_contrib,
        root_paths=root_paths,
        drill_hint=drill_hint,
        value_lever=value_lever,
        quality_issues=quality_issues,
        quality_score=round(quality_score, 3),
        data_reliable=data_reliable,
        summary=summary,
    )


def _summarize(event, delta, factor_contrib, root_paths, reliable, value_lever) -> str:
    parts = [f"【{event.metric} 异动诊断】总变动 Δ={delta:+.2f}（{event.decomposition} 拆解）"]
    if factor_contrib:
        top = sorted(factor_contrib.items(), key=lambda x: abs(x[1]), reverse=True)[:3]
        parts.append("因子贡献 Top3: " + "、".join(f"{k}={v:+.2f}" for k, v in top))
    if root_paths:
        paths = " → ".join(f"{d}={v}" for d, v in root_paths[0][1]) if root_paths[0][1] else "（无显著维度）"
        parts.append(f"根因路径: {paths}（|贡献|={root_paths[0][0]:.3f}）")
    if value_lever:
        parts.append(f"价值抓手: {value_lever}（优先改善层级）")
    parts.append("数据可信度: " + ("通过" if reliable else "存疑，结论仅供参考"))
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 4. 自包含演示：GMV 环比下跌预警（验证 M1→M7→M4 链路贯通）
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    sys_gmv = IndicatorSystem()
    sys_gmv.register(Indicator("GMV", IndicatorKind.RESULT,
                               [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN, ValueLevel.IMPROVE], "总成交金额"))
    sys_gmv.register(Indicator("UV", IndicatorKind.PROCESS, [ValueLevel.DESCRIBE], "访客数"))
    sys_gmv.register(Indicator("转化率", IndicatorKind.PROCESS, [ValueLevel.EXPLAIN, ValueLevel.IMPROVE], "UV→下单转化"))
    sys_gmv.register(Indicator("客单价", IndicatorKind.PROCESS, [ValueLevel.DESCRIBE], "人均成交"))
    sys_gmv.link("GMV", "UV")
    sys_gmv.link("GMV", "转化率")
    sys_gmv.link("GMV", "客单价")

    event = AlertEvent(
        metric="GMV",
        decomposition="multiplicative",
        current={"UV": 900, "转化率": 0.18, "客单价": 3.0},
        previous={"UV": 1000, "转化率": 0.20, "客单价": 3.0},
        dim_records=[
            {"dims": {"端型": "APP", "渠道": "自然"}, "contribution": 0.58},
            {"dims": {"端型": "APP", "渠道": "付费"}, "contribution": 0.05},
            {"dims": {"端型": "WAP", "渠道": "自然"}, "contribution": 0.02},
            {"dims": {"端型": "WAP", "渠道": "付费"}, "contribution": 0.10},
        ],
        raw_records=[
            {"code": "C001", "name": "自然-APP", "category": "channel"},
            {"code": "C002", "name": "付费-APP", "category": "channel"},
            {"code": "C002", "name": "付费-APP", "category": "channel"},
            {"code": "C003", "name": "", "category": "channel"},
        ],
        quality_config={
            "required_fields": ["name", "category"],
            "unique_key": "code",
            "consistency_fields": ["name", "category"],
        },
        indicator_system=sys_gmv,
        max_depth=2,
        top_n=3,
        ccp_alpha=1e-3,
    )

    card = diagnose(event)
    print("=" * 60)
    print(card.summary)
    print("-" * 60)
    print(f"质量分: {card.quality_score}  数据可信: {card.data_reliable}")
    print(f"建议下钻维度(M7先验): {card.drill_hint}")
    print(f"根因路径条数: {len(card.root_paths)}")
    if card.quality_issues:
        print(f"质量告警: {sum(len(v) for v in card.quality_issues.values())} 项")
    print("=" * 60)
