"""M4 异动归因引擎测试。"""

import math

from data_mechanisms import anomaly_attribution as aa


# ---------------------------------------------------------------------------
# 加法拆解
# ---------------------------------------------------------------------------
def test_additive_mece():
    """Σ 贡献_i = ΔY（MECE 性质）。"""
    cur = {"a": 120, "b": 80}
    prev = {"a": 100, "b": 100}
    res = aa.additive_contribution(cur, prev)
    assert math.isclose(sum(res["contribution"].values()), res["delta_y"])
    assert res["delta_y"] == 0  # 200 -> 200


def test_additive_missing_key():
    """当期新增分项应计入贡献。"""
    res = aa.additive_contribution({"a": 50, "b": 50}, {"a": 100})
    assert res["contribution"]["a"] == -50
    assert res["contribution"]["b"] == 50
    assert res["delta_y"] == 0


def test_additive_zero_base():
    """基期为 0 时贡献率不报错。"""
    res = aa.additive_contribution({"a": 5}, {"a": 0})
    assert res["rate"]["a"] == 0.0  # y_prev=0 时退化为 0


# ---------------------------------------------------------------------------
# 乘法拆解
# ---------------------------------------------------------------------------
def test_multiplicative_lmdi_identity():
    """Σ 贡献_i = Y_cur - Y_prev（LMDI 加法分解）。"""
    cur = {"cpc": 2.0, "ctr": 0.5}
    prev = {"cpc": 1.0, "ctr": 1.0}
    res = aa.multiplicative_contribution(cur, prev)
    total = sum(res["contribution"].values())
    y_cur = 2.0 * 0.5  # = 1.0
    y_prev = 1.0 * 1.0  # = 1.0
    assert math.isclose(total, y_cur - y_prev, rel_tol=1e-9)
    assert math.isclose(res["delta_y"], y_cur - y_prev, rel_tol=1e-9)


def test_multiplicative_lmdi_nonzero_delta():
    """非退化情形：Y_cur ≠ Y_prev 时 LMDI 仍满足 Σ 贡献 = ΔY。"""
    cur = {"a": 3.0, "b": 4.0}
    prev = {"a": 2.0, "b": 2.0}
    res = aa.multiplicative_contribution(cur, prev)
    total = sum(res["contribution"].values())
    assert math.isclose(total, 12.0 - 4.0, rel_tol=1e-9)


def test_multiplicative_ratio_zero_cur():
    """cur=0, prev>0 时比率应为 0 而非 nan。"""
    res = aa.multiplicative_contribution({"x": 0.0}, {"x": 2.0})
    assert res["factor_ratio"]["x"] == 0.0


def test_multiplicative_ratio_zero_prev():
    """prev=0, cur>0 时比率为 inf。"""
    res = aa.multiplicative_contribution({"x": 2.0}, {"x": 0.0})
    assert math.isinf(res["factor_ratio"]["x"])


# ---------------------------------------------------------------------------
# 比率型拆解
# ---------------------------------------------------------------------------
def test_ratio_contribution_level_dominant():
    """水平效应主导：当期比率下降，结构不变。"""
    dims = [
        aa.RatioDimension("A", 0.10, 0.20, 500, 500, 1000, 1000),
        aa.RatioDimension("B", 0.10, 0.20, 500, 500, 1000, 1000),
    ]
    res = aa.ratio_contribution(dims, overall_ratio_prev=0.20)
    # 结构占比不变 → mix=0
    assert math.isclose(res["A"]["mix"], 0.0, abs_tol=1e-12)
    assert math.isclose(res["B"]["mix"], 0.0, abs_tol=1e-12)
    # 水平效应 = (0.10-0.20)*500 = -50
    assert math.isclose(res["A"]["level"], -50.0)


# ---------------------------------------------------------------------------
# 决策树 + CCP 后剪枝
# ---------------------------------------------------------------------------
def _sample_records():
    return [
        aa.Record({"端型": "APP", "渠道": "自然"}, 0.58),
        aa.Record({"端型": "APP", "渠道": "付费"}, 0.05),
        aa.Record({"端型": "WAP", "渠道": "自然"}, 0.02),
        aa.Record({"端型": "WAP", "渠道": "付费"}, 0.10),
        aa.Record({"端型": "PC", "渠道": "免费"}, 0.01),
    ]


def test_attribute_anomaly_top_path():
    """最高贡献路径应定位到 APP-自然。"""
    paths = aa.attribute_anomaly(_sample_records(), max_depth=2, top_n=1)
    assert len(paths) == 1
    abs_c, chain = paths[0]
    assert abs_c > 0.5
    dims_in_path = dict(chain)
    assert dims_in_path.get("端型") == "APP"


def test_ccp_pruning_collapses_tree():
    """ccp_alpha 足够大时应将内部节点塌缩为叶子。"""
    records = _sample_records()
    # 不剪枝
    tree_full = aa.DecisionTreeAttributor(max_depth=2, ccp_alpha=0.0).fit(records)
    # 强剪枝
    tree_pruned = aa.DecisionTreeAttributor(max_depth=2, ccp_alpha=1.0).fit(records)
    leaves_full = _count_leaves(tree_full)
    leaves_pruned = _count_leaves(tree_pruned)
    assert leaves_pruned <= leaves_full
    assert leaves_pruned == 1  # 全部塌缩为根叶子


def test_ccp_alpha_zero_equals_no_prune():
    """ccp_alpha=0 等价于不后剪枝。"""
    records = _sample_records()
    t1 = aa.DecisionTreeAttributor(max_depth=2, ccp_alpha=0.0).fit(records)
    t2 = aa.DecisionTreeAttributor(max_depth=2).fit(records)
    assert _count_leaves(t1) == _count_leaves(t2)


def _count_leaves(node: aa.Node) -> int:
    if not node.children:
        return 1
    return sum(_count_leaves(c) for c in node.children.values())
