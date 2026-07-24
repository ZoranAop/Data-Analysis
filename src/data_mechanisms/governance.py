"""M2/M3/M5/M6 · 数据治理 / 数据分析 / 数据资产 / 数字资源（参考实现）。

将多份文档中的流程性机制沉淀为可编排的轻量骨架：
  - DataFactoryPipeline  : M2 数据工厂六步流水线（标准设计→采集→开发→使用→交付→运维）
  - AnalysisWorkflow     : M3 CRISP-DM 六步法
  - DataAssetLifecycle   : M5 数据资产闭环（资源化→资产化→运营）
  - DigitalResourceRegistry / ComponentMarket : M6 数字资源总账本 + 应用/组件超市
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional, Tuple


# ----------------------------- M2 数据工厂 -----------------------------
class FactoryStage(str, Enum):
    STANDARD = "standard"     # 标准设计
    COLLECT = "collect"       # 采集
    DEVELOP = "develop"       # 开发
    USE = "use"               # 使用
    DELIVER = "deliver"       # 交付
    OPERATE = "operate"       # 运维


class FeedbackSignal(Exception):
    """handler 抛出以将流水线跳回指定阶段（支持反馈回到标准设计）。"""

    def __init__(self, to_stage: FactoryStage):
        self.to_stage = to_stage


@dataclass
class DataFactoryPipeline:
    """六步流水线；每步可注册处理函数，支持反馈回到标准设计。

    - handler 返回 None 表示不修改数据；返回新对象则替换。
    - handler 可调用 self.feedback_to(stage) 或抛出 FeedbackSignal 跳回指定阶段。
    """

    steps: Tuple[FactoryStage, ...] = tuple(FactoryStage)
    _handlers: Dict[FactoryStage, Optional[Callable]] = field(default_factory=dict)
    _pending_feedback: Optional[FactoryStage] = None

    def register(self, stage: FactoryStage, fn: Callable):
        self._handlers[stage] = fn

    def feedback_to(self, stage: FactoryStage) -> None:
        """在 handler 中调用，将流水线跳回指定阶段（支持反馈回到标准设计）。"""
        self._pending_feedback = stage

    def run(self, payload: dict, max_iterations: int = 10) -> dict:
        data = payload
        idx = 0
        iterations = 0
        while idx < len(self.steps):
            stage = self.steps[idx]
            fn = self._handlers.get(stage)
            if fn:
                result = fn(data)
                if result is not None:
                    data = result
            idx += 1
            if self._pending_feedback is not None:
                target = self._pending_feedback
                self._pending_feedback = None
                iterations += 1
                if iterations > max_iterations:
                    raise RuntimeError("反馈次数超限，可能存在死循环")
                if target not in self.steps:
                    raise ValueError(f"反馈目标阶段 {target} 不在流水线中")
                idx = self.steps.index(target)
        return data


# ----------------------------- M3 数据分析 -----------------------------
class AnalysisStage(str, Enum):
    QUESTION = "question"    # 提出商业问题
    PREPARE = "prepare"      # 数据准备
    UNDERSTAND = "understand"  # 数据理解
    MODEL = "model"          # 模型建立
    EVALUATE = "evaluate"    # 模型评估
    DEPLOY = "deploy"        # 模型应用（部署）


@dataclass
class AnalysisWorkflow:
    """CRISP-DM 式编排骨架。handler 返回 None 表示不修改数据。"""

    def run(self, pipeline: Dict[AnalysisStage, Callable], payload: dict) -> dict:
        data = payload
        for stage in AnalysisStage:
            fn = pipeline.get(stage)
            if fn:
                result = fn(data)
                if result is not None:
                    data = result
        return data


# ----------------------------- M5 数据资产 -----------------------------
class AssetStage(str, Enum):
    RESOURCE = "resource"   # 数据资源化
    ASSET = "asset"         # 数据资产化
    OPERATE = "operate"     # 运营


# 资产阶段流转：资源化→资产化→运营，运营可回退到资产化/资源化形成闭环
_ASSET_TRANSITIONS = {
    AssetStage.RESOURCE: {AssetStage.ASSET},
    AssetStage.ASSET: {AssetStage.OPERATE, AssetStage.RESOURCE},
    AssetStage.OPERATE: {AssetStage.ASSET, AssetStage.RESOURCE},
}


@dataclass
class DataAssetLifecycle:
    stage: AssetStage = AssetStage.RESOURCE
    ledger: Dict[str, dict] = field(default_factory=dict)

    def advance(self, to: AssetStage) -> None:
        allowed = _ASSET_TRANSITIONS.get(self.stage, set())
        if to not in allowed:
            raise ValueError(f"非法资产阶段流转: {self.stage.value} -> {to.value}")
        self.stage = to

    def register_asset(self, asset_id: str, meta: dict):
        self.ledger[asset_id] = {**meta, "stage": self.stage.value}


# ----------------------------- M6 数字资源 -----------------------------
@dataclass
class DigitalResourceRegistry:
    """数字资源「总账本」：登记云网/算力/项目/数据/组件/指标/模型/应用。"""

    _book: Dict[str, dict] = field(default_factory=dict)

    def register(self, rid: str, kind: str, meta: dict):
        self._book[rid] = {"kind": kind, **meta}

    def query(self, kind: Optional[str] = None) -> List[dict]:
        if kind is None:
            return list(self._book.values())
        return [v for v in self._book.values() if v["kind"] == kind]


@dataclass
class ComponentMarket:
    """应用/组件超市：注册可复用组件并统计复用次数。"""

    _components: Dict[str, int] = field(default_factory=dict)

    def publish(self, name: str):
        self._components.setdefault(name, 0)

    def reuse(self, name: str) -> int:
        if name not in self._components:
            raise KeyError(name)
        self._components[name] += 1
        return self._components[name]


if __name__ == "__main__":
    # 数据工厂 + 反馈演示
    pipe = DataFactoryPipeline()
    log = []

    def standard(d):
        log.append("standard")
        return {**d, "standardized": True}

    def collect(d):
        log.append("collect")
        return {**d, "collected": True}

    def develop(d):
        log.append("develop")
        # 模拟开发阶段发现标准缺失，反馈回标准设计
        if not d.get("feedback_done"):
            pipe.feedback_to(FactoryStage.STANDARD)
            return {**d, "feedback_done": True}
        return d

    pipe.register(FactoryStage.STANDARD, standard)
    pipe.register(FactoryStage.COLLECT, collect)
    pipe.register(FactoryStage.DEVELOP, develop)
    out = pipe.run({"raw": 1})
    print("流水线输出:", out)
    print("执行轨迹:", log)

    # 资产生命周期流转校验
    alc = DataAssetLifecycle()
    alc.advance(AssetStage.ASSET)
    alc.advance(AssetStage.OPERATE)
    alc.advance(AssetStage.RESOURCE)  # 闭环回退
    print("资产当前阶段:", alc.stage.value)

    reg = DigitalResourceRegistry()
    reg.register("cmp-uv", "component", {"desc": "UV 看板组件"})
    market = ComponentMarket()
    market.publish("cmp-uv")
    market.reuse("cmp-uv")
    market.reuse("cmp-uv")
    print("组件复用次数:", market._components)
