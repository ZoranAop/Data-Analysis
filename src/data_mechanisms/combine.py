"""L2 组合层：签名聚合 + 综合征兆检测 + 一网统办协调单生成。

输入：scenarios.py 产生的 ScenarioCard 列表（来自不同领域/片区的 L1 归因结果）
输出：跨域综合征诊断 + 联合派单协调卡

核心逻辑：
  1. 按 zone 聚合 → 找出哪个片区的哪些领域在恶化（签名聚合）
  2. 应用综合征检测规则 → 识别多因子组合揭示的潜在系统性问题
  3. 生成跨部门协调单 → 自动指派责任部门 + 给出联合行动建议

仅依赖标准库。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

try:
    from .scenarios import ScenarioCard
except ImportError:
    import os as _os, sys as _sys
    _SRC = _os.path.realpath(_os.path.join(_os.path.dirname(__file__), ".."))
    if _SRC not in _sys.path:
        _sys.path.insert(0, _SRC)
    from data_mechanisms.scenarios import ScenarioCard
    del _os, _sys, _SRC


# ============================================================================
# 综合征检测规则表
# ============================================================================
@dataclass
class SyndromeRule:
    """一条综合征检测规则。当触发域集合与 worsening 域的交集 >= min_match 时命中。"""

    name: str                  # 综合征名称
    trigger_domains: Set[str]  # 触发条件：必须恶化的领域集合
    min_match: int             # 最少匹配数
    severity: str              # "critical" | "warning" | "info"
    description: str           # 自然语言描述
    joint_orgs: List[str]      # 需要联合行动的部门
    action: str                # 联合行动建议

    def match(self, worsening_domains: Set[str], zone_worsening: int) -> bool:
        matched = len(self.trigger_domains & worsening_domains)
        return matched >= self.min_match and zone_worsening >= self.min_match


# 内置综合征规则库
SYNDROME_RULES = [
    SyndromeRule(
        name="交通系统性拥堵",
        trigger_domains={"交通", "环保"},
        min_match=2, severity="critical",
        description="拥堵推高怠速排放，PM2.5 浓度跟随上升。根因在路网而非单路口。",
        joint_orgs=["交管科", "环保科"],
        action="联合排查拥堵路段路网瓶颈 + 评估交通流量对空气质量的影响",
    ),
    SyndromeRule(
        name="民生成本传导",
        trigger_domains={"物价", "社区治理"},
        min_match=2, severity="warning",
        description="物价上涨引发居民投诉渠道转移，非物价类诉求激增。",
        joint_orgs=["市场监管所", "街道办"],
        action="核实菜价上涨原因 + 关注物价波动对社区诉求的传导效应",
    ),
    SyndromeRule(
        name="片区基础设施老化",
        trigger_domains={"交通", "公交", "社区治理"},
        min_match=3, severity="critical",
        description="交通拥堵、公交晚点、社区工单同时恶化，指向同一片区的基础设施老化问题。",
        joint_orgs=["交管科", "公交运营科", "街道办", "住建局"],
        action="启动片区基础设施综合评估：路网承载力 + 公交线路规划 + 社区配套",
    ),
    SyndromeRule(
        name="季节性复合压力",
        trigger_domains={"环保", "公交", "物价"},
        min_match=3, severity="warning",
        description="PM2.5、公交准点率、菜价同时恶化，可能是供暖/极端天气/物流成本的多重叠加。",
        joint_orgs=["环保科", "公交运营科", "市场监管所"],
        action="协同评估季节性压力影响：污染源 + 公交调度 + 物价管控",
    ),
    SyndromeRule(
        name="交通-公交协同恶化",
        trigger_domains={"交通", "公交"},
        min_match=2, severity="warning",
        description="拥堵和公交晚点在同一片区同步发生，根因可能是路网饱和导致公交无法正点运行。",
        joint_orgs=["交管科", "公交运营科"],
        action="优化交叉口信号配时 + 评估公交专用道是否需要延长",
    ),
    SyndromeRule(
        name="环境-健康隐患",
        trigger_domains={"环保", "社区治理"},
        min_match=2, severity="warning",
        description="空气质量恶化伴随社区诉求上升，可能存在居民健康投诉与环境数据联动。",
        joint_orgs=["环保科", "街道办"],
        action="核查空气污染对居民健康的影响 + 发布健康防护指引",
    ),
]


# ============================================================================
# 协调单
# ============================================================================
@dataclass
class CoordinationCard:
    """一网统办协调单：L2 组合后的跨部门派单。"""

    title: str                     # 协调单标题
    severity: str                  # critical | warning | info
    zones_affected: List[str]      # 涉及片区
    worsening_domains: List[str]   # 恶化领域清单
    syndromes: List[str]           # 匹配到的综合征
    joint_orgs: List[str]          # 需要参与联合行动的部门
    actions: List[str]             # 联合行动建议
    detail_cards: List[str]        # 引用原始 L1 卡片的摘要
    raw_cards: List[ScenarioCard]  # 原始卡片引用


# ============================================================================
# L2 组合器
# ============================================================================
class MultiCardCombiner:
    """接收 L1 场景卡片，输出 L2 综合征诊断 + 协调单。"""

    def __init__(self, rules: List[SyndromeRule] = None):
        self.rules = rules or SYNDROME_RULES

    def aggregate_by_zone(self, cards: List[ScenarioCard]) -> Dict[str, List[ScenarioCard]]:
        """按 zone 聚合——找出每个片区的恶化情况。"""
        zones: Dict[str, List[ScenarioCard]] = {}
        for c in cards:
            zones.setdefault(c.zone, []).append(c)
        return zones

    def aggregate_by_org(self, cards: List[ScenarioCard]) -> Dict[str, List[ScenarioCard]]:
        """按 org 聚合——找出每个部门需要关注的事项。"""
        orgs: Dict[str, List[ScenarioCard]] = {}
        for c in cards:
            orgs.setdefault(c.org, []).append(c)
        return orgs

    def detect_syndromes(self, cards: List[ScenarioCard]) -> List[Tuple[str, SyndromeRule, List[ScenarioCard]]]:
        """检测跨域综合征：按 zone 扫描 worsening 域，匹配规则库。"""
        results = []
        by_zone = self.aggregate_by_zone(cards)
        for zone, zone_cards in by_zone.items():
            worsening = [c for c in zone_cards if c.trend == "worsen"]
            if len(worsening) < 2:
                continue
            worsening_domains = {c.domain for c in worsening}
            for rule in self.rules:
                if rule.match(worsening_domains, len(worsening)):
                    results.append((zone, rule, worsening))
        return results

    def generate_coordination_card(
        self, cards: List[ScenarioCard]
    ) -> List[CoordinationCard]:
        """生成一网统办协调单。"""
        syndromes = self.detect_syndromes(cards)
        if not syndromes:
            return []

        # 按 syndrome name 归并（可能跨 zone 触发同一综合征）
        by_syndrome: Dict[str, Tuple[SyndromeRule, List[str], List[ScenarioCard]]] = {}
        for zone, rule, worsening in syndromes:
            if rule.name not in by_syndrome:
                by_syndrome[rule.name] = (rule, [], [])
            r, zones_list, cards_list = by_syndrome[rule.name]
            if zone not in zones_list:
                zones_list.append(zone)
            for c in worsening:
                if c not in cards_list:
                    cards_list.append(c)

        cards_out = []
        for sname, (rule, zones_list, cards_list) in by_syndrome.items():
            worsening_domains = sorted({c.domain for c in cards_list})
            detail = [f"[{c.domain}] {c.card_name}: {c.headline} → {c.root_cause}"
                      for c in cards_list]
            cards_out.append(CoordinationCard(
                title=f"【{rule.severity.upper()}】{sname}",
                severity=rule.severity,
                zones_affected=zones_list,
                worsening_domains=worsening_domains,
                syndromes=[rule.description],
                joint_orgs=rule.joint_orgs,
                actions=[rule.action],
                detail_cards=detail,
                raw_cards=cards_list,
            ))
        return cards_out

    def summarize(self, cards: List[ScenarioCard]) -> str:
        """生成可读的摘要报告。"""
        coord_cards = self.generate_coordination_card(cards)
        if not coord_cards:
            return "无跨域综合征兆 — 各领域独立恶化，按 L1 单卡处理即可。"

        lines = ["=" * 60, "L2 一网统办 · 城市运行综合征诊断报告", "=" * 60]
        for cc in coord_cards:
            lines.append(f"\n{'█' * 30}")
            lines.append(f"  {cc.title}")
            lines.append(f"  影响片区: {', '.join(cc.zones_affected)}")
            lines.append(f"  恶化领域: {', '.join(cc.worsening_domains)}")
            lines.append(f"  描述: {cc.syndromes[0]}")
            lines.append(f"  联合部门: {', '.join(cc.joint_orgs)}")
            lines.append(f"  行动建议: {cc.actions[0]}")
            lines.append(f"\n  涉及 L1 卡片:")
            for d in cc.detail_cards:
                lines.append(f"    {d}")
        lines.append(f"\n{'=' * 60}")
        return "\n".join(lines)


# ============================================================================
# 内置演示
# ============================================================================
if __name__ == "__main__":
    import io, sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    from scenarios import (
        scenario_community_card, scenario_intersection_card,
        scenario_pm25_card, scenario_bus_card, scenario_market_card,
    )

    com = MultiCardCombiner()

    print("=" * 64)
    print("L2 组合层自检：5 张 L1 微卡 → 聚合 → 检测 → 生成协调单")
    print("=" * 64)

    # 构建 5 张微卡（使用 case4-8 的模拟数据）
    cards = [
        scenario_community_card(
            data={"物业": {"1栋": (15, 5), "2栋": (12, 4), "3栋": (9, 5), "4栋": (6, 4)},
                  "停车": {"1栋": (4, 3), "2栋": (3, 3), "3栋": (4, 3), "4栋": (4, 3)},
                  "噪声": {"1栋": (3, 2), "2栋": (2, 2), "3栋": (2, 2), "4栋": (2, 2)},
                  "供暖": {"1栋": (2, 1), "2栋": (1, 2), "3栋": (2, 1), "4栋": (1, 1)},
                  "环境": {"1栋": (2, 2), "2栋": (2, 2), "3栋": (2, 1), "4栋": (1, 1)},
                  "其他": {"1栋": (3, 3), "2栋": (3, 3), "3栋": (3, 2), "4栋": (2, 2)}},
            resolved={"物业": (30, 16), "停车": (14, 10), "噪声": (9, 7), "供暖": (6, 4), "环境": (7, 5), "其他": (11, 8)},
            zone="幸福里", org="街道办",
        ),
        scenario_intersection_card(
            delay={"直行": {"早高峰": (85, 52), "平峰": (45, 38), "晚高峰": (78, 55)},
                   "左转": {"早高峰": (72, 48), "平峰": (38, 35), "晚高峰": (68, 50)},
                   "右转": {"早高峰": (22, 18), "平峰": (15, 14), "晚高峰": (20, 17)},
                   "掉头": {"早高峰": (95, 62), "平峰": (52, 48), "晚高峰": (88, 60)}},
            throughput={"直行": (5200, 5000, 5800, 5600), "左转": (2800, 2900, 3100, 3100),
                         "右转": (1800, 1750, 1850, 1800), "掉头": (620, 780, 800, 950)},
            zone="城北片区", org="交管科",
        ),
        scenario_pm25_card(
            data={"机动车尾气": {"城北站": (42, 28), "工业园站": (18, 16), "居民区站": (15, 12)},
                  "扬尘":       {"城北站": (22, 18), "工业园站": (12, 10), "居民区站": (8, 7)},
                  "工业排放":    {"城北站": (16, 22), "工业园站": (38, 30), "居民区站": (6, 5)},
                  "区域传输":    {"城北站": (10, 10), "工业园站": (8, 8), "居民区站": (5, 5)}},
            compliance={"机动车尾气": (168, 180, 200, 200), "扬尘": (172, 180, 200, 200),
                         "工业排放": (155, 175, 200, 200), "区域传输": (190, 192, 200, 200)},
            zone="城北片区", org="环保科",
        ),
        scenario_bus_card(
            data={"上行": {"早高峰": (42, 48, 60, 60), "平峰": (55, 52, 60, 60), "晚高峰": (38, 45, 60, 60)},
                  "下行": {"早高峰": (44, 46, 60, 60), "平峰": (50, 50, 60, 60), "晚高峰": (40, 42, 60, 60)}},
            zone="城北片区", org="公交运营科",
        ),
        scenario_market_card(
            data={"蔬菜": {"摊位A": (3.8, 3.2), "摊位B": (3.5, 3.0), "摊位C": (3.6, 3.1)},
                  "猪肉": {"摊位A": (18.5, 16.0), "摊位B": (18.0, 16.5), "摊位C": (19.0, 17.0)},
                  "禽蛋": {"摊位A": (6.5, 6.2), "摊位B": (6.8, 6.5), "摊位C": (6.3, 6.0)},
                  "水产": {"摊位A": (15.0, 14.5), "摊位B": (15.5, 15.0), "摊位C": (14.8, 14.2)},
                  "水果": {"摊位A": (7.2, 6.8), "摊位B": (7.5, 7.0), "摊位C": (7.0, 6.5)}},
            price_cap={"蔬菜": 4.5, "猪肉": 20.0, "禽蛋": 7.5, "水产": 16.0, "水果": 8.0},
            compliance={"蔬菜": (3, 3, 3, 3), "猪肉": (3, 3, 3, 3), "禽蛋": (3, 3, 3, 3),
                         "水产": (2, 3, 3, 3), "水果": (3, 3, 3, 3)},
            weights={"蔬菜": 0.30, "猪肉": 0.25, "禽蛋": 0.15, "水产": 0.15, "水果": 0.15},
            zone="幸福里", org="市场监管所",
        ),
    ]

    # 按 zone 聚合
    by_zone = com.aggregate_by_zone(cards)
    print("\n【签名聚合】各片区恶化情况：")
    for zone, zone_cards in sorted(by_zone.items()):
        worsening = [c for c in zone_cards if c.trend == "worsen"]
        domains = [c.domain for c in worsening]
        print(f"  {zone}: {len(worsening)}/{len(zone_cards)} 卡恶化  领域={domains}")

    # 检测综合征
    detected = com.detect_syndromes(cards)
    print(f"\n【综合征检测】命中 {len(detected)} 条规则：")
    for zone, rule, worsening in detected:
        print(f"  {zone}: [{rule.severity}] {rule.name} → {rule.description[:40]}...")

    # 生成协调单 + 摘要
    print()
    print(com.summarize(cards))
