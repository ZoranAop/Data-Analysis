"""M2/M3/M5/M6 治理 / 分析 / 资产 / 数字资源测试。"""

import pytest

from data_mechanisms.governance import (
    AnalysisStage,
    AnalysisWorkflow,
    AssetStage,
    ComponentMarket,
    DataAssetLifecycle,
    DataFactoryPipeline,
    DigitalResourceRegistry,
    FactoryStage,
    FeedbackSignal,
)


# ---------------------------------------------------------------------------
# M2 数据工厂
# ---------------------------------------------------------------------------
def test_pipeline_passes_data_through():
    pipe = DataFactoryPipeline()
    pipe.register(FactoryStage.STANDARD, lambda d: {**d, "s": 1})
    pipe.register(FactoryStage.COLLECT, lambda d: {**d, "c": 2})
    out = pipe.run({})
    assert out == {"s": 1, "c": 2}


def test_pipeline_none_handler_keeps_data():
    """handler 返回 None 不修改数据。"""
    pipe = DataFactoryPipeline()
    pipe.register(FactoryStage.STANDARD, lambda d: None)
    out = pipe.run({"x": 1})
    assert out == {"x": 1}


def test_pipeline_empty_dict_not_swallowed():
    """handler 返回空 dict（合法 falsy）不应被回退为旧数据。"""
    pipe = DataFactoryPipeline()
    pipe.register(FactoryStage.STANDARD, lambda d: {})
    out = pipe.run({"x": 1})
    assert out == {}  # 空字典是合法结果


def test_pipeline_feedback_loop():
    """反馈回到标准设计应重新执行后续阶段。"""
    pipe = DataFactoryPipeline()
    log = []

    def standard(d):
        log.append("std")
        return {**d, "std": True}

    def develop(d):
        log.append("dev")
        if not d.get("fixed"):
            pipe.feedback_to(FactoryStage.STANDARD)
            return {**d, "fixed": True}
        return d

    pipe.register(FactoryStage.STANDARD, standard)
    pipe.register(FactoryStage.DEVELOP, develop)
    out = pipe.run({})
    assert out.get("fixed") is True
    assert log.count("std") == 2  # 标准设计执行两次


def test_pipeline_feedback_max_iterations():
    """死循环反馈应被 max_iterations 拦截。"""
    pipe = DataFactoryPipeline()
    pipe.register(FactoryStage.STANDARD, lambda d: pipe.feedback_to(FactoryStage.STANDARD) or d)
    with pytest.raises(RuntimeError, match="反馈次数超限"):
        pipe.run({}, max_iterations=3)


def test_pipeline_feedback_signal_exception():
    """抛出 FeedbackSignal 也可触发反馈。"""
    pipe = DataFactoryPipeline()

    def develop(d):
        if not d.get("ok"):
            raise FeedbackSignal(FactoryStage.STANDARD)
        return d

    def standard(d):
        return {**d, "ok": True}

    pipe.register(FactoryStage.STANDARD, standard)
    pipe.register(FactoryStage.DEVELOP, develop)
    out = pipe.run({})
    assert out.get("ok") is True


# ---------------------------------------------------------------------------
# M3 数据分析
# ---------------------------------------------------------------------------
def test_analysis_workflow_runs_all_stages():
    wf = AnalysisWorkflow()
    log = []

    def make(stage):
        return lambda d: log.append(stage) or {**d, stage.value: True}

    pipeline = {s: make(s) for s in AnalysisStage}
    out = wf.run(pipeline, {})
    assert log == [s for s in AnalysisStage]
    assert out.get("deploy") is True


def test_analysis_workflow_none_keeps_data():
    wf = AnalysisWorkflow()
    out = wf.run({AnalysisStage.QUESTION: lambda d: None}, {"x": 1})
    assert out == {"x": 1}


# ---------------------------------------------------------------------------
# M5 数据资产
# ---------------------------------------------------------------------------
def test_asset_legal_transitions():
    alc = DataAssetLifecycle()
    alc.advance(AssetStage.ASSET)
    alc.advance(AssetStage.OPERATE)
    assert alc.stage == AssetStage.OPERATE


def test_asset_illegal_transition():
    alc = DataAssetLifecycle()
    with pytest.raises(ValueError):
        alc.advance(AssetStage.OPERATE)  # resource 不能直接到 operate


def test_asset_closed_loop():
    alc = DataAssetLifecycle()
    alc.advance(AssetStage.ASSET)
    alc.advance(AssetStage.OPERATE)
    alc.advance(AssetStage.RESOURCE)  # 闭环回退
    assert alc.stage == AssetStage.RESOURCE


def test_asset_register_records_stage():
    alc = DataAssetLifecycle()
    alc.advance(AssetStage.ASSET)
    alc.register_asset("a1", {"name": "表A"})
    assert alc.ledger["a1"]["stage"] == "asset"


# ---------------------------------------------------------------------------
# M6 数字资源
# ---------------------------------------------------------------------------
def test_registry_query_by_kind():
    reg = DigitalResourceRegistry()
    reg.register("r1", "component", {"desc": "UV"})
    reg.register("r2", "model", {"desc": "RFM"})
    assert len(reg.query()) == 2
    assert len(reg.query("component")) == 1
    assert reg.query("component")[0]["desc"] == "UV"


def test_component_market_reuse_count():
    market = ComponentMarket()
    market.publish("cmp")
    assert market.reuse("cmp") == 1
    assert market.reuse("cmp") == 2


def test_component_market_reuse_unknown():
    market = ComponentMarket()
    with pytest.raises(KeyError):
        market.reuse("missing")
