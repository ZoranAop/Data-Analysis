"""M1 主数据生命周期与质量校验测试。"""

import pytest

from data_mechanisms.master_data import (
    DataQualityChecker,
    MDMStage,
    MasterData,
    MasterDataLifecycle,
)


# ---------------------------------------------------------------------------
# 状态机
# ---------------------------------------------------------------------------
def test_legal_transitions():
    lc = MasterDataLifecycle()
    lc.register(MasterData(code="C001", name="A", category="c"))
    lc.transition("C001", MDMStage.STANDARDIZE)
    lc.transition("C001", MDMStage.CLEAN)
    lc.transition("C001", MDMStage.PUBLISH)
    lc.transition("C001", MDMStage.ARCHIVE)
    assert lc.get("C001").stage == MDMStage.ARCHIVE
    assert lc.get("C001").history == [
        "standardize", "clean", "publish", "archive"
    ]


def test_illegal_transition_raises():
    lc = MasterDataLifecycle()
    lc.register(MasterData(code="C001", name="A", category="c"))
    with pytest.raises(ValueError):
        lc.transition("C001", MDMStage.PUBLISH)  # identify 不能直接到 publish


def test_unregistered_code_raises():
    lc = MasterDataLifecycle()
    with pytest.raises(KeyError):
        lc.transition("MISSING", MDMStage.STANDARDIZE)
    with pytest.raises(KeyError):
        lc.get("MISSING")


def test_clean_can_fallback_to_standardize():
    lc = MasterDataLifecycle()
    lc.register(MasterData(code="C001", name="A", category="c"))
    lc.transition("C001", MDMStage.STANDARDIZE)
    lc.transition("C001", MDMStage.CLEAN)
    lc.transition("C001", MDMStage.STANDARDIZE)  # 回退
    assert lc.get("C001").stage == MDMStage.STANDARDIZE


# ---------------------------------------------------------------------------
# 数据质量校验
# ---------------------------------------------------------------------------
def test_completeness_and_uniqueness():
    qc = DataQualityChecker(required_fields=["name", "category"])
    issues = qc.check([
        {"code": "C001", "name": "A", "category": "c"},
        {"code": "C001", "name": "A", "category": "c"},  # 重复
        {"code": "C002", "name": "", "category": "c"},   # 缺 name
    ])
    assert len(issues["uniqueness"]) == 1
    assert any("name" in m for m in issues["completeness"])


def test_missing_key_does_not_pollute_uniqueness():
    """缺键记录不应被误报为重复键 None。"""
    qc = DataQualityChecker(required_fields=["name"])
    issues = qc.check([
        {"name": "A"},  # 无 code
        {"name": "B"},  # 无 code
    ])
    # 缺键归完整性，唯一性不应报 "重复键 None"
    assert len(issues["uniqueness"]) == 0
    assert len(issues["completeness"]) == 2  # 两条都缺 code


def test_validity_check():
    qc = DataQualityChecker(required_fields=[])
    issues = qc.check([{"code": "1BAD"}])
    assert len(issues["validity"]) == 1


def test_accuracy_rule_set():
    qc = DataQualityChecker(
        required_fields=[],
        accuracy_rules={"category": {"customer", "supplier"}},
    )
    issues = qc.check([
        {"code": "C001", "category": "customer"},
        {"code": "C002", "category": "vendor"},  # 非法
    ])
    assert len(issues["accuracy"]) == 1
    assert "C002" in issues["accuracy"][0]


def test_accuracy_rule_callable():
    qc = DataQualityChecker(
        required_fields=[],
        accuracy_rules={"amount": lambda v: v >= 0},
    )
    issues = qc.check([
        {"code": "C001", "amount": 100},
        {"code": "C002", "amount": -5},  # 非法
    ])
    assert len(issues["accuracy"]) == 1


def test_consistency_conflict():
    qc = DataQualityChecker(
        required_fields=["name"],
        consistency_fields=["name"],
    )
    issues = qc.check([
        {"code": "C001", "name": "A"},
        {"code": "C001", "name": "B"},  # 同键不一致
    ])
    assert len(issues["consistency"]) == 1
    assert "name" in issues["consistency"][0]
