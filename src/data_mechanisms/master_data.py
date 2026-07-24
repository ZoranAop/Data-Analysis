"""M1 · 主数据全生命周期管理（参考实现）。

提取《主数据管理实施全流程》「七星阵 + 九阳真经」的可用逻辑：
  - MasterDataLifecycle：识别 → 标准 → 清洗 → 发布 → 归档 的状态机与流转校验
  - DataQualityChecker ：唯一性 / 完整性 / 准确性 / 一致性 / 有效性 校验
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional


class MDMStage(str, Enum):
    IDENTIFY = "identify"      # 主数据识别
    STANDARDIZE = "standardize"  # 定标准（分类/描述/编码/管理）
    CLEAN = "clean"            # 清洗/排重/合并/编码
    PUBLISH = "publish"        # 平台发布（创建/审批/发布/修改/归档）
    ARCHIVE = "archive"        # 归档 & 运维


# 允许的状态流转（有向、闭环可回退到清洗）
_TRANSITIONS = {
    MDMStage.IDENTIFY: {MDMStage.STANDARDIZE},
    MDMStage.STANDARDIZE: {MDMStage.CLEAN},
    MDMStage.CLEAN: {MDMStage.PUBLISH, MDMStage.STANDARDIZE},
    MDMStage.PUBLISH: {MDMStage.ARCHIVE, MDMStage.CLEAN},
    MDMStage.ARCHIVE: {MDMStage.CLEAN},
}


@dataclass
class MasterData:
    code: str
    name: str
    category: str
    stage: MDMStage = MDMStage.IDENTIFY
    history: List[str] = field(default_factory=list)


class MasterDataLifecycle:
    """主数据生命周期状态机（九阳真经：理需求→画蓝图→定职责→定标准→洗数据→搭平台→接服务→建体系→促应用）。"""

    def __init__(self, on_transition: Optional[Callable[[MasterData, MDMStage], None]] = None):
        self._on_transition = on_transition
        self._records: Dict[str, MasterData] = {}

    def register(self, md: MasterData) -> None:
        self._records[md.code] = md

    def transition(self, code: str, to: MDMStage) -> MasterData:
        if code not in self._records:
            raise KeyError(f"未注册的主数据编码: {code}")
        md = self._records[code]
        allowed = _TRANSITIONS.get(md.stage, set())
        if to not in allowed:
            raise ValueError(f"非法流转: {md.stage.value} -> {to.value}")
        md.stage = to
        md.history.append(to.value)
        if self._on_transition:
            self._on_transition(md, to)
        return md

    def get(self, code: str) -> MasterData:
        if code not in self._records:
            raise KeyError(f"未注册的主数据编码: {code}")
        return self._records[code]


# ---------------------------------------------------------------------------
# 数据质量校验（唯一/完整/准确/一致/有效）
# ---------------------------------------------------------------------------
class DataQualityChecker:
    """对照主数据五性做基础校验，返回问题清单。

    - completeness 完整性：必填字段非空
    - uniqueness   唯一性：唯一键不重复（缺键报为完整性问题，不污染唯一性）
    - validity     有效性：编码格式等基础规则
    - accuracy     准确性：字段值落在合法集合或通过校验函数（accuracy_rules）
    - consistency  一致性：同一键的指定字段跨记录取值一致（consistency_fields）
    """

    def __init__(
        self,
        required_fields: List[str],
        unique_key: str = "code",
        accuracy_rules: Optional[Dict[str, Any]] = None,
        consistency_fields: Optional[List[str]] = None,
    ):
        self.required_fields = required_fields
        self.unique_key = unique_key
        self.accuracy_rules = accuracy_rules or {}
        self.consistency_fields = consistency_fields or []

    def check(self, records: List[dict]) -> Dict[str, List[str]]:
        issues: Dict[str, List[str]] = {
            "completeness": [],
            "uniqueness": [],
            "validity": [],
            "accuracy": [],
            "consistency": [],
        }
        seen = set()
        consistency_ref: Dict[Any, Dict[str, Any]] = {}
        for r in records:
            rid = r.get("code", "<no-code>")
            # 完整性
            for f in self.required_fields:
                if r.get(f) in (None, "", []):
                    issues["completeness"].append(f"{rid}: 缺字段 {f}")
            # 唯一性（缺键归完整性，不污染唯一性计数）
            key = r.get(self.unique_key)
            if key is None:
                issues["completeness"].append(f"{rid}: 缺唯一键 {self.unique_key}")
            else:
                if key in seen:
                    issues["uniqueness"].append(f"重复键 {key}")
                seen.add(key)
            # 有效性（示例：编码以字母开头）
            if key and not str(key)[0].isalpha():
                issues["validity"].append(f"编码非法 {key}")
            # 准确性：字段值落在合法集合或通过校验函数
            for field_name, rule in self.accuracy_rules.items():
                val = r.get(field_name)
                if val in (None, "", []):
                    continue
                if callable(rule):
                    if not rule(val):
                        issues["accuracy"].append(f"{rid}: 字段 {field_name} 值 {val!r} 未通过校验")
                elif isinstance(rule, (set, frozenset, list, tuple)):
                    if val not in rule:
                        issues["accuracy"].append(f"{rid}: 字段 {field_name} 值 {val!r} 不在合法集合")
            # 一致性：同一键的指定字段跨记录应一致
            if key is not None and self.consistency_fields:
                ref = consistency_ref.setdefault(key, {})
                for f in self.consistency_fields:
                    if f not in ref:
                        ref[f] = r.get(f)
                    elif ref[f] != r.get(f):
                        issues["consistency"].append(
                            f"{rid}: 字段 {f} 值 {r.get(f)!r} 与既有 {ref[f]!r} 不一致"
                        )
        return issues


if __name__ == "__main__":
    lc = MasterDataLifecycle()
    lc.register(MasterData(code="CUST001", name="客户A", category="customer"))
    lc.transition("CUST001", MDMStage.STANDARDIZE)
    lc.transition("CUST001", MDMStage.CLEAN)
    lc.transition("CUST001", MDMStage.PUBLISH)
    print("当前阶段:", lc.get("CUST001").stage.value)

    qc = DataQualityChecker(
        required_fields=["name", "category"],
        accuracy_rules={"category": {"customer", "supplier", "product"}},
        consistency_fields=["name", "category"],
    )
    issues = qc.check([
        {"code": "CUST001", "name": "客户A", "category": "customer"},
        {"code": "CUST001", "name": "客户A改", "category": "customer"},  # 一致性冲突 + 重复
        {"code": "2BAD", "name": "", "category": "customer"},          # 缺名+编码非法
        {"code": "CUST002", "name": "供应商B", "category": "vendor"},  # 准确性：category 非法
    ])
    print("质量问题:", issues)
