"""L2 组合层测试。"""

import pytest

from data_mechanisms.combine import (
    CoordinationCard,
    MultiCardCombiner,
    SyndromeRule,
)
from data_mechanisms.scenarios import ScenarioCard


def _make_card(zone: str, org: str, domain: str, trend: str = "worsen") -> ScenarioCard:
    return ScenarioCard(
        zone=zone,
        org=org,
        domain=domain,
        card_name=f"{domain}归因卡",
        headline="测试头条",
        root_cause="根因路径",
        root_contrib=1.0,
        simpson_warns=[],
        delta=10.0,
        trend=trend,
    )


def test_aggregate_by_zone():
    """按 zone 聚合正确。"""
    com = MultiCardCombiner()
    cards = [
        _make_card("城北", "交管科", "交通", "worsen"),
        _make_card("城北", "环保科", "环保", "worsen"),
        _make_card("幸福里", "街道办", "社区治理", "worsen"),
    ]
    by_zone = com.aggregate_by_zone(cards)
    assert len(by_zone["城北"]) == 2
    assert len(by_zone["幸福里"]) == 1


def test_aggregate_by_org():
    """按 org 聚合正确。"""
    com = MultiCardCombiner()
    cards = [
        _make_card("城北", "交管科", "交通", "worsen"),
        _make_card("城北", "交管科", "公交", "worsen"),
    ]
    by_org = com.aggregate_by_org(cards)
    assert len(by_org["交管科"]) == 2


def test_detect_syndromes_empty():
    """无恶化卡时不命中任何综合征。"""
    com = MultiCardCombiner()
    cards = [
        _make_card("城北", "交管科", "交通", "stable"),
        _make_card("城北", "环保科", "环保", "stable"),
    ]
    detected = com.detect_syndromes(cards)
    assert len(detected) == 0


def test_detect_syndromes_critical():
    """交通+环保同时恶化命中 critical 规则。"""
    com = MultiCardCombiner()
    cards = [
        _make_card("城北", "交管科", "交通", "worsen"),
        _make_card("城北", "环保科", "环保", "worsen"),
    ]
    detected = com.detect_syndromes(cards)
    names = [rule.name for _, rule, _ in detected]
    assert "交通系统性拥堵" in names


def test_detect_syndromes_warning():
    """交通+公交同时恶化命中 warning 规则。"""
    com = MultiCardCombiner()
    cards = [
        _make_card("城北", "交管科", "交通", "worsen"),
        _make_card("城北", "公交运营科", "公交", "worsen"),
    ]
    detected = com.detect_syndromes(cards)
    names = [rule.name for _, rule, _ in detected]
    assert "交通-公交协同恶化" in names


def test_generate_coordination_card():
    """生成协调单结构完整。"""
    com = MultiCardCombiner()
    cards = [
        _make_card("城北", "交管科", "交通", "worsen"),
        _make_card("城北", "环保科", "环保", "worsen"),
    ]
    coord_cards = com.generate_coordination_card(cards)
    assert len(coord_cards) >= 1
    cc = coord_cards[0]
    assert isinstance(cc, CoordinationCard)
    assert len(cc.zones_affected) > 0
    assert len(cc.joint_orgs) > 0
    assert len(cc.actions) > 0


def test_summarize_no_syndromes():
    """无综合征时返回提示消息。"""
    com = MultiCardCombiner()
    cards = [
        _make_card("城北", "交管科", "交通", "stable"),
    ]
    summary = com.summarize(cards)
    assert "无跨域综合征兆" in summary


def test_summarize_with_syndromes():
    """有综合征时摘要包含关键信息。"""
    com = MultiCardCombiner()
    cards = [
        _make_card("城北", "交管科", "交通", "worsen"),
        _make_card("城北", "环保科", "环保", "worsen"),
    ]
    summary = com.summarize(cards)
    assert "交通系统性拥堵" in summary
    assert "城北" in summary


def test_custom_rules():
    """自定义综合征规则可用。"""
    custom_rule = SyndromeRule(
        name="自定义规则",
        trigger_domains={"交通"},
        min_match=1,
        severity="info",
        description="测试规则",
        joint_orgs=["测试科"],
        action="执行测试",
    )
    com = MultiCardCombiner(rules=[custom_rule])
    # 需要至少 2 张恶化卡才能触发检测（底层要求 len(worsening) >= 2）
    cards = [
        _make_card("城北", "交管科", "交通", "worsen"),
        _make_card("城北", "街道办", "社区治理", "worsen"),
    ]
    detected = com.detect_syndromes(cards)
    assert len(detected) == 1
    assert detected[0][1].name == "自定义规则"
    assert detected[0][1].name == "自定义规则"


def test_syndrome_rule_match_logic():
    """规则匹配逻辑正确。"""
    rule = SyndromeRule(
        name="测试",
        trigger_domains={"A", "B"},
        min_match=2,
        severity="warning",
        description="desc",
        joint_orgs=["X"],
        action="act",
    )
    # 两个域都匹配
    assert rule.match({"A", "B"}, 2) is True
    # 只有一个匹配，不够 min_match
    assert rule.match({"A"}, 1) is False
    # 匹配数够但恶化卡片数不足
    assert rule.match({"A", "B"}, 1) is False
