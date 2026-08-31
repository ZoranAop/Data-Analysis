"""诊断层适配器测试。"""

import pytest

from data_mechanisms.diagnostic_layer_adapter import AlertEvent, RootCauseCard, diagnose
from data_mechanisms.indicator_system import Indicator, IndicatorSystem, IndicatorKind, ValueLevel


def test_diagnose_additive():
    """加法拆解诊断流程正常返回。"""
    event = AlertEvent(
        metric="收入",
        decomposition="additive",
        current={"渠道A": 120.0, "渠道B": 80.0},
        previous={"渠道A": 100.0, "渠道B": 100.0},
    )
    card = diagnose(event)
    assert card.metric == "收入"
    assert card.delta == 0.0
    assert card.data_reliable is True
    assert isinstance(card, RootCauseCard)


def test_diagnose_multiplicative():
    """乘法拆解诊断流程正常返回。"""
    event = AlertEvent(
        metric="GMV",
        decomposition="multiplicative",
        current={"UV": 900.0, "转化率": 0.18, "客单价": 3.0},
        previous={"UV": 1000.0, "转化率": 0.20, "客单价": 3.0},
    )
    card = diagnose(event)
    assert card.metric == "GMV"
    assert card.delta < 0  # GMV 下跌
    assert len(card.factor_contrib) == 3


def test_diagnose_with_quality_gate():
    """脏数据触发质量闸门时 data_reliable 应为 False。"""
    event = AlertEvent(
        metric="GMV",
        decomposition="additive",
        current={"a": 100.0},
        previous={"a": 80.0},
        raw_records=[
            {"code": "C001", "name": "A", "category": "x"},
            {"code": "C001", "name": "A", "category": "x"},  # 重复键
            {"code": "", "name": "", "category": "x"},       # 缺唯一键
        ],
        quality_config={
            "required_fields": ["name"],
            "unique_key": "code",
        },
        quality_gate=True,
    )
    card = diagnose(event)
    assert card.data_reliable is False
    assert card.quality_score < 1.0
    assert len(card.quality_issues["uniqueness"]) >= 1


def test_diagnose_quality_gate_disabled():
    """quality_gate=False 时即使有质量问题 data_reliable 仍为 True。"""
    event = AlertEvent(
        metric="GMV",
        decomposition="additive",
        current={"a": 100.0},
        previous={"a": 80.0},
        raw_records=[{"code": "C001", "name": "A"}],
        quality_config={"required_fields": ["name"], "unique_key": "code"},
        quality_gate=False,
    )
    card = diagnose(event)
    assert card.data_reliable is True


def test_diagnose_with_indicator_system():
    """M7 指标体系提供维度先验。"""
    sys_gmv = IndicatorSystem()
    sys_gmv.register(Indicator("GMV", IndicatorKind.RESULT,
                               [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN, ValueLevel.IMPROVE]))
    sys_gmv.register(Indicator("UV", IndicatorKind.PROCESS, [ValueLevel.DESCRIBE]))
    sys_gmv.register(Indicator("转化率", IndicatorKind.PROCESS, [ValueLevel.EXPLAIN, ValueLevel.IMPROVE]))
    sys_gmv.link("GMV", "UV")
    sys_gmv.link("GMV", "转化率")

    event = AlertEvent(
        metric="GMV",
        decomposition="multiplicative",
        current={"UV": 900.0, "转化率": 0.18},
        previous={"UV": 1000.0, "转化率": 0.20},
        indicator_system=sys_gmv,
    )
    card = diagnose(event)
    assert card.drill_hint == ["UV", "转化率"]
    assert card.value_lever == "improve"


def test_diagnose_decision_tree():
    """决策树下钻返回根因路径。"""
    event = AlertEvent(
        metric="GMV",
        decomposition="additive",
        current={"a": 100.0, "b": 50.0},
        previous={"a": 80.0, "b": 60.0},
        dim_records=[
            {"dims": {"端型": "APP", "渠道": "自然"}, "contribution": 0.58},
            {"dims": {"端型": "APP", "渠道": "付费"}, "contribution": 0.05},
            {"dims": {"端型": "WAP", "渠道": "自然"}, "contribution": 0.02},
            {"dims": {"端型": "WAP", "渠道": "付费"}, "contribution": 0.10},
        ],
    )
    card = diagnose(event)
    assert len(card.root_paths) > 0
    assert card.root_paths[0][1][0] == ("端型", "APP")  # 最高贡献路径首维为 APP


def test_diagnose_summary_format():
    """summary 包含关键信息。"""
    event = AlertEvent(
        metric="GMV",
        decomposition="additive",
        current={"a": 100.0},
        previous={"a": 80.0},
    )
    card = diagnose(event)
    assert "GMV" in card.summary
    assert "Δ=" in card.summary or "delta" in card.summary.lower() or "+16" in card.summary
