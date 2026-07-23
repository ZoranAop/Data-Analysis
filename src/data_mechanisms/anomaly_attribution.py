"""M4 · 异动归因之指标拆解引擎（参考实现）。

实现《异动分析：对异动归因之指标拆解（指标体系）》中的核心机制：
  1. 加法拆解   Y = Σ X_i
  2. 乘法拆解   Y = Π X_i  （平均对数权重 / LMDI）
  3. 比率型拆解 R = A / B  （水平效应 + 结构效应，规避辛普森悖论）
  4. 多层下钻 —— 基于熵/信息增益的决策树定位 + CCP 式后剪枝

仅依赖标准库，便于直接运行与教学演示。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# 1. 加法拆解
# ---------------------------------------------------------------------------
def additive_contribution(
    current: Dict[str, float], previous: Dict[str, float]
) -> Dict[str, float]:
    """Y = Σ X_i。

    贡献_i = X_i_cur - X_i_prev
    贡献率_i = (X_i_cur - X_i_prev) / Y_prev
    满足 Σ 贡献_i = ΔY（MECE）。
    """
    y_prev = sum(previous.values())
    y_cur = sum(current.values())
    contrib: Dict[str, float] = {}
    for k in set(current) | set(previous):
        cur = current.get(k, 0.0)
        prev = previous.get(k, 0.0)
        c = cur - prev
        contrib[k] = c
    rate = {k: (c / y_prev if y_prev else 0.0) for k, c in contrib.items()}
    return {"contribution": contrib, "rate": rate, "delta_y": y_cur - y_prev}


# ---------------------------------------------------------------------------
# 2. 乘法拆解（平均对数权重 / LMDI）
# ---------------------------------------------------------------------------
def _log_mean(a: float, b: float) -> float:
    """对数均值 L(a,b) = (a-b)/(ln a - ln b)，退化为 a（a==b 或其一非正）。"""
    if a <= 0 or b <= 0:
        return a if a > 0 else (b if b > 0 else 0.0)
    if abs(a - b) < 1e-12:
        return a
    return (a - b) / (math.log(a) - math.log(b))


def multiplicative_contribution(
    current: Dict[str, float], previous: Dict[str, float]
) -> Dict[str, float]:
    """Y = Π X_i。返回各因子在「对数空间」的贡献与乘性比。

    对数空间贡献_i = L(X_i_cur, X_i_prev) * (ln X_i_cur - ln X_i_prev)
    Σ 贡献_i(log) = ln(Y_cur/Y_prev)，Y_cur = Y_prev * exp(Σ 贡献_i)。
    """
    log_contrib: Dict[str, float] = {}
    ratio: Dict[str, float] = {}
    for k in set(current) | set(previous):
        cur = current.get(k, 0.0)
        prev = previous.get(k, 0.0)
        lm = _log_mean(cur, prev)
        dlog = (math.log(cur) - math.log(prev)) if (cur > 0 and prev > 0) else 0.0
        log_contrib[k] = lm * dlog
        ratio[k] = (cur / prev) if (cur > 0 and prev > 0) else float("nan")
    return {"log_contribution": log_contrib, "factor_ratio": ratio}


# ---------------------------------------------------------------------------
# 3. 比率型拆解（R = A/B，规避辛普森悖论）
# ---------------------------------------------------------------------------
@dataclass
class RatioDimension:
    name: str          # 维度名（如渠道）
    ratio_cur: float   # 当期该维度比率 R_d
    ratio_prev: float  # 基期该维度比率 R_d_prev
    denom_cur: float   # 当期该维度分母 B_d
    denom_prev: float  # 基期该维度分母 B_d_prev
    denom_total_cur: float   # 整体当期分母 B
    denom_total_prev: float  # 整体基期分母 B_prev


def ratio_contribution(dims: Sequence[RatioDimension], overall_ratio_prev: float) -> Dict[str, Dict[str, float]]:
    """R = A/B，按维度拆解。

    对维度 d：
      level(水平效应) = (R_d - R_d_prev) * B_d_prev
      mix (结构效应)  = (s_d - s_d_prev) * (R_d - R_prev_overall)
      contrib_d = level + mix
    其中 s_d = B_d / B 为分母占比。
    """
    out: Dict[str, Dict[str, float]] = {}
    for d in dims:
        s_cur = d.denom_cur / d.denom_total_cur if d.denom_total_cur else 0.0
        s_prev = d.denom_prev / d.denom_total_prev if d.denom_total_prev else 0.0
        level = (d.ratio_cur - d.ratio_prev) * d.denom_prev
        mix = (s_cur - s_prev) * (d.ratio_cur - overall_ratio_prev)
        out[d.name] = {"level": level, "mix": mix, "contribution": level + mix}
    return out


# ---------------------------------------------------------------------------
# 4. 多层下钻 —— 决策树定位（熵/信息增益 + 后剪枝）
# ---------------------------------------------------------------------------
@dataclass
class Record:
    dims: Dict[str, str]           # 维度 -> 维值
    contribution: float            # 该组合的贡献率（可带符号）


@dataclass
class Node:
    dim: Optional[str] = None          # 本节点用于切分的维度
    children: Dict[str, "Node"] = field(default_factory=dict)
    leaf_value: Optional[float] = None  # 叶子：贡献（绝对值聚合）
    leaf_dims: Dict[str, str] = field(default_factory=dict)
    total_abs: float = 0.0             # 该节点覆盖记录的 |贡献| 之和


def _variance(values: List[float]) -> float:
    """以贡献率方差近似文档中的「熵/impurity」。"""
    if len(values) < 2:
        return 0.0
    m = sum(values) / len(values)
    return sum((v - m) ** 2 for v in values) / len(values)


class DecisionTreeAttributor:
    """贪心递归切分，按信息增益（父方差 - 加权子方差）定位高贡献区域。

    剪枝：达到 max_depth，或节点 |贡献| 总和低于 min_abs，或无增益可获。
    """

    def __init__(self, max_depth: int = 3, min_abs: float = 1e-6):
        self.max_depth = max_depth
        self.min_abs = min_abs

    def fit(self, records: List[Record], used_dims: Tuple[str, ...] = ()) -> Node:
        abs_sum = sum(abs(r.contribution) for r in records)
        node = Node(total_abs=abs_sum)
        if (
            len(records) <= 1
            or len(used_dims) >= self.max_depth
            or abs_sum < self.min_abs
        ):
            node.leaf_value = sum(r.contribution for r in records)
            if records:
                node.leaf_dims = dict(records[0].dims)
            return node

        best_dim = None
        best_gain = -1.0
        parent_var = _variance([r.contribution for r in records])
        for dim in records[0].dims:
            if dim in used_dims:
                continue
            buckets: Dict[str, List[Record]] = {}
            for r in records:
                buckets.setdefault(r.dims[dim], []).append(r)
            if len(buckets) < 2:
                continue
            w_var = sum(
                len(b) / len(records) * _variance([x.contribution for x in b])
                for b in buckets.values()
            )
            gain = parent_var - w_var
            if gain > best_gain:
                best_gain = gain
                best_dim = dim
        if best_dim is None or best_gain <= 0:
            node.leaf_value = sum(r.contribution for r in records)
            node.leaf_dims = dict(records[0].dims)
            return node

        node.dim = best_dim
        buckets = {}
        for r in records:
            buckets.setdefault(r.dims[best_dim], []).append(r)
        for val, recs in buckets.items():
            child = self.fit(recs, used_dims + (best_dim,))
            node.children[val] = child
        return node

    def top_paths(self, node: Node, top_n: int = 3, prefix: Tuple[Tuple[str, str], ...] = ()) -> List[Tuple[float, Tuple[Tuple[str, str], ...]]]:
        """返回贡献绝对值最高的若干路径（维度-维值链）。"""
        if not node.children:
            return [(node.total_abs, prefix)]
        results: List[Tuple[float, Tuple[Tuple[str, str], ...]]] = []
        for val, child in node.children.items():
            edge = ((node.dim, val),) if node.dim else ()
            results.extend(self.top_paths(child, top_n, prefix + edge))
        results.sort(key=lambda x: x[0], reverse=True)
        return results[:top_n]


# ---------------------------------------------------------------------------
# 便捷入口
# ---------------------------------------------------------------------------
def attribute_anomaly(
    records: List[Record], max_depth: int = 2, top_n: int = 3
) -> List[Tuple[float, Tuple[Tuple[str, str], ...]]]:
    """端到端：输入各维值组合的贡献率，返回高贡献根因路径。"""
    tree = DecisionTreeAttributor(max_depth=max_depth).fit(records)
    return DecisionTreeAttributor().top_paths(tree, top_n=top_n)


if __name__ == "__main__":
    # 快速自检
    add = additive_contribution({"a": 120, "b": 80}, {"a": 100, "b": 100})
    print("加法 ΔY =", add["delta_y"], "贡献 =", add["contribution"])

    mul = multiplicative_contribution({"cpc": 2.0, "ctr": 0.5}, {"cpc": 1.0, "ctr": 1.0})
    print("乘法 对数贡献 =", mul["log_contribution"], "因子比 =", mul["factor_ratio"])
