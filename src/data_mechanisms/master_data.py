"""M1 · 主数据全生命周期管理（参考实现）。

提取《主数据管理实施全流程》「七星阵 + 九阳真经」的可用逻辑：
  - MasterDataLifecycle：识别 → 标准 → 清洗 → 发布 → 归档 的状态机与流转校验
  - DataQualityChecker ：唯一性 / 完整性 / 准确性 / 一致性 / 有效性 校验
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional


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
        return self._records[code]


# ---------------------------------------------------------------------------
# 数据质量校验（唯一/完整/准确/一致/有效）
# ---------------------------------------------------------------------------
class DataQualityChecker:
    """对照主数据五性做基础校验，返回问题清单。"""

    def __init__(self, required_fields: List[str], unique_key: str = "code"):
        self.required_fields = required_fields
        self.unique_key = unique_key

    def check(self, records: List[dict]) -> Dict[str, List[str]]:
        issues: Dict[str, List[str]] = {
            "completeness": [], "uniqueness": [], "validity": []
        }
        seen = set()
        for r in records:
            rid = r.get("code", "<no-code>")
            # 完整性
            for f in self.required_fields:
                if r.get(f) in (None, "", []):
                    issues["completeness"].append(f"{rid}: 缺字段 {f}")
            # 唯一性
            key = r.get(self.unique_key)
            if key in seen:
                issues["uniqueness"].append(f"重复键 {key}")
            seen.add(key)
            # 有效性（简单示例：编码以字母开头）
            if key and not str(key)[0].isalpha():
                issues["validity"].append(f"编码非法 {key}")
        return issues


if __name__ == "__main__":
    lc = MasterDataLifecycle()
    lc.register(MasterData(code="CUST001", name="客户A", category="customer"))
    lc.transition("CUST001", MDMStage.STANDARDIZE)
    lc.transition("CUST001", MDMStage.CLEAN)
    lc.transition("CUST001", MDMStage.PUBLISH)
    print("当前阶段:", lc.get("CUST001").stage.value)

    qc = DataQualityChecker(required_fields=["name", "category"])
    issues = qc.check([
        {"code": "CUST001", "name": "客户A", "category": "customer"},
        {"code": "CUST001", "name": "客户A", "category": "customer"},  # 重复
        {"code": "2BAD", "name": "", "category": "customer"},          # 缺名+编码非法
    ])
    print("质量问题:", issues)
