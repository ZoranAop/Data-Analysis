"""M7 · 指标体系构建与运营（参考实现）。

提取《异动分析·指标体系》的方法论：
  - 业务事实 → 指标（结果/运营/过程/监控）
  - 指标库 + 关联关系 + 使用指南
  - 四层价值：描述现状 / 分析原因 / 预测未来 / 改善未来
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class IndicatorKind(str, Enum):
    RESULT = "result"      # 结果指标（业务目标）
    OPERATION = "operation"  # 运营指标（运营模式）
    PROCESS = "process"    # 过程指标（可控因素）
    MONITOR = "monitor"    # 监控指标（不可控因素）


class ValueLevel(str, Enum):
    DESCRIBE = "describe"    # 描述现状
    EXPLAIN = "explain"      # 分析原因
    PREDICT = "predict"      # 预测未来
    IMPROVE = "improve"      # 改善未来


# 价值层级顺序（由低到高）
_VALUE_ORDER = tuple(ValueLevel)


@dataclass
class Indicator:
    name: str
    kind: IndicatorKind
    value_levels: List[ValueLevel] = field(default_factory=list)
    guide: str = ""                       # 使用指南
    upstream: List[str] = field(default_factory=list)   # 关联关系（被哪些指标分解而来）
    downstream: List[str] = field(default_factory=list)  # 分解出哪些指标


@dataclass
class IndicatorSystem:
    """指标库 + 关联关系 + 使用指南。"""

    _indicators: Dict[str, Indicator] = field(default_factory=dict)

    def register(self, ind: Indicator):
        self._indicators[ind.name] = ind

    def link(self, parent: str, child: str) -> None:
        """建立 parent → child 的分解关系；校验存在性并防重复。"""
        for name in (parent, child):
            if name not in self._indicators:
                raise KeyError(f"未注册的指标: {name}")
        if child in self._indicators[parent].downstream:
            return  # 已存在，幂等
        self._indicators[parent].downstream.append(child)
        self._indicators[child].upstream.append(parent)

    def max_value_level(self, name: str) -> Optional[ValueLevel]:
        levels = self._indicators[name].value_levels
        return max(levels, key=_VALUE_ORDER.index) if levels else None

    def get_indicator(self, name: str) -> Optional[Indicator]:
        return self._indicators.get(name)

    def describe(self) -> Dict[str, dict]:
        out: Dict[str, dict] = {}
        for n, i in self._indicators.items():
            ml = self.max_value_level(n)
            out[n] = {
                "kind": i.kind.value,
                "value_levels": [v.value for v in i.value_levels],
                "max_level": ml.value if ml else None,
                "downstream": list(i.downstream),
            }
        return out


if __name__ == "__main__":
    system = IndicatorSystem()
    system.register(Indicator("GMV", IndicatorKind.RESULT, [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN], "总成交金额"))
    system.register(Indicator("UV", IndicatorKind.PROCESS, [ValueLevel.DESCRIBE], "访客数"))
    system.register(Indicator("转化率", IndicatorKind.PROCESS, [ValueLevel.EXPLAIN], "UV→下单转化"))
    system.link("GMV", "UV")
    system.link("GMV", "转化率")
    system.link("GMV", "UV")  # 幂等，不重复
    print(system.describe())
