"""M7 指标体系测试。"""

import pytest

from data_mechanisms.indicator_system import (
    Indicator,
    IndicatorKind,
    IndicatorSystem,
    ValueLevel,
)


def test_link_builds_relation():
    sys = IndicatorSystem()
    sys.register(Indicator("GMV", IndicatorKind.RESULT))
    sys.register(Indicator("UV", IndicatorKind.PROCESS))
    sys.link("GMV", "UV")
    assert "UV" in sys._indicators["GMV"].downstream
    assert "GMV" in sys._indicators["UV"].upstream


def test_link_unknown_indicator_raises():
    sys = IndicatorSystem()
    sys.register(Indicator("GMV", IndicatorKind.RESULT))
    with pytest.raises(KeyError):
        sys.link("GMV", "MISSING")
    with pytest.raises(KeyError):
        sys.link("MISSING", "GMV")


def test_link_idempotent():
    sys = IndicatorSystem()
    sys.register(Indicator("GMV", IndicatorKind.RESULT))
    sys.register(Indicator("UV", IndicatorKind.PROCESS))
    sys.link("GMV", "UV")
    sys.link("GMV", "UV")  # 重复不应叠加
    assert sys._indicators["GMV"].downstream.count("UV") == 1


def test_max_value_level():
    sys = IndicatorSystem()
    sys.register(Indicator("GMV", IndicatorKind.RESULT,
                           [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN, ValueLevel.PREDICT]))
    assert sys.max_value_level("GMV") == ValueLevel.PREDICT


def test_max_value_level_empty():
    sys = IndicatorSystem()
    sys.register(Indicator("UV", IndicatorKind.PROCESS, []))
    assert sys.max_value_level("UV") is None


def test_describe_structure():
    sys = IndicatorSystem()
    sys.register(Indicator("GMV", IndicatorKind.RESULT,
                           [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN], "总成交"))
    sys.register(Indicator("UV", IndicatorKind.PROCESS, [ValueLevel.DESCRIBE]))
    sys.link("GMV", "UV")
    desc = sys.describe()
    assert set(desc.keys()) == {"GMV", "UV"}
    assert desc["GMV"]["max_level"] == "explain"
    assert "UV" in desc["GMV"]["downstream"]
