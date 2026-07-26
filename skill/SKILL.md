---
name: data-diagnosis
description: >
  Enterprise data diagnosis and anomaly attribution skill. Triggers when user needs to:
  diagnose why a KPI changed (e.g. "GMV dropped 15%"), build indicator systems,
  audit data quality, design master data governance, or orchestrate CRISP-DM analysis
  workflows. Covers 7 data processing mechanisms (M1-M7) forming a full diagnostic
  pipeline from "what is the data" through "is it clean" to "why did it move".
  TRIGGER: 异动归因, 指标拆解, 数据诊断, 主数据管理, 数据治理, 指标体系,
  anomaly attribution, KPI diagnosis, data quality audit, data governance.
license: MIT
metadata:
  version: "1.0.0"
  category: data-engineering
  sources:
    - ZoranAop/Data-Analysis (https://github.com/ZoranAop/Data-Analysis)
    - CRISP-DM Methodology
    - CART Decision Trees (Breiman et al.)
    - LMDI Decomposition (Ang 2004)
    - Simpson's Paradox Resolution
    - CCP Post-Pruning (Breiman's CART)
---

# Enterprise Data Diagnosis & Anomaly Attribution

A unified framework for data diagnosis covering 7 mechanisms (M1–M7) across **3 layers**:

```
Data Resourceization → Data Assetization → Data-Driven Decisions
       │                     │                    │
   M1/M2/M6                M5               M3/M4 (★ core)
       └────────── M7 Indicator System (贯穿) ──────────┘
```

## MANDATORY WORKFLOW — Follow These Steps In Order

### Step 0: Determine the Pipeline Stage

Ask or infer which stage the user is at:

```
数据是什么? → 数据干净吗? → 指标怎么关联? → 为什么异动?
   (M1/M6)      (M1 Quality)     (M7)             (M4 ★)
```

| User says | Pipeline stage | Use mechanism |
|-----------|---------------|---------------|
| "GMV为什么跌了15%" | 为什么异动 | M4 Anomaly Attribution (start here directly) |
| "帮我设计指标体系" | 指标怎么关联 | M7 Indicator System |
| "数据质量太差/主数据混乱" | 数据干净吗 | M1 Quality Check |
| "想做数据治理" | 数据是什么 | M1 Lifecycle → M2 Data Factory |
| "数据分析怎么做" | 端到端 | M3 CRISP-DM Workflow |

### Step 1: Anomaly Attribution (M4 ★ Core)

When user asks "why did metric X change", execute this exact sequence:

**1a. Determine decomposition type from the metric formula:**

| Formula type | Example | Use |
|-------------|---------|-----|
| Y = Σ Xᵢ (additive) | Revenue = channel A + B + C | `additive_contribution` |
| Y = Π Xᵢ (multiplicative) | GMV = UV × CVR × ASP | `multiplicative_contribution` |
| R = A / B (ratio) | Conversion rate = orders / visitors | `ratio_contribution` |

**1b. Execute decomposition:**

```python
# Additive: Y = Σ Xᵢ
# contrib_i = Xᵢ_cur - Xᵢ_prev,  rate_i = contrib_i / Y_prev
# Property: Σ contrib_i = ΔY (MECE-compliant)

def additive_contribution(current: dict, previous: dict) -> dict:
    y_prev = sum(previous.values())
    contrib = {k: current.get(k, 0) - previous.get(k, 0)
               for k in set(current) | set(previous)}
    rate = {k: c / y_prev if y_prev else 0.0 for k, c in contrib.items()}
    return {"contribution": contrib, "rate": rate,
            "delta_y": sum(current.values()) - y_prev}

# Multiplicative: Y = Π Xᵢ (LMDI method, Ang 2004)
# Weight = L(Y_cur, Y_prev) — the OVERALL log mean, not per-factor
# contrib_i = L(Y_cur, Y_prev) × (ln Xᵢ_cur - ln Xᵢ_prev)

import math

def _log_mean(a, b):
    if a <= 0 or b <= 0:
        return a if a > 0 else (b if b > 0 else 0.0)
    if abs(a - b) < 1e-12:
        return a
    return (a - b) / (math.log(a) - math.log(b))

def multiplicative_contribution(current: dict, previous: dict) -> dict:
    y_cur = 1.0; y_prev = 1.0
    for k in set(current) | set(previous):
        y_cur *= current.get(k, 0); y_prev *= previous.get(k, 0)
    lm = _log_mean(y_cur, y_prev)
    contrib = {}
    ratio = {}
    for k in set(current) | set(previous):
        cur = current.get(k, 0); prev = previous.get(k, 0)
        dlog = (math.log(cur) - math.log(prev)) if (cur > 0 and prev > 0) else 0.0
        contrib[k] = lm * dlog
        ratio[k] = cur / prev if prev > 0 else (float('inf') if cur > 0 else float('nan'))
    return {"contribution": contrib, "factor_ratio": ratio, "delta_y": y_cur - y_prev}

# Ratio: R = A/B (avoids Simpson's paradox)
# level_d = (R_d - R_d_prev) × B_d_prev     — horizontal effect
# mix_d = (s_d - s_d_prev) × (R_d - R_prev) — structural effect
# where s_d = B_d / B (denominator share)

def ratio_contribution(dims, overall_ratio_prev):
    out = {}
    for d in dims:
        s_cur = d.denom_cur / d.denom_total_cur if d.denom_total_cur else 0
        s_prev = d.denom_prev / d.denom_total_prev if d.denom_total_prev else 0
        level = (d.ratio_cur - d.ratio_prev) * d.denom_prev
        mix = (s_cur - s_prev) * (d.ratio_cur - overall_ratio_prev)
        out[d.name] = {"level": level, "mix": mix, "contribution": level + mix}
    return out
```

**1c. Multi-level drill-down with decision tree + CCP pruning:**

```python
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional

@dataclass
class Record:
    dims: Dict[str, str]   # {"端型": "APP", "渠道": "自然"}
    contribution: float     # This combination's contribution (signed)

class DecisionTreeAttributor:
    """Greedy recursive split by variance reduction (CART regression tree).
    Locates high-contribution dimension-value paths.
    """
    def __init__(self, max_depth=3, min_abs=1e-6, ccp_alpha=0.0):
        self.max_depth = max_depth
        self.min_abs = min_abs
        self.ccp_alpha = ccp_alpha

    def _variance(self, values):
        if len(values) < 2: return 0.0
        m = sum(values) / len(values)
        return sum((v - m) ** 2 for v in values) / len(values)

    def fit(self, records: List[Record]):
        node = self._build(records, ())
        if self.ccp_alpha > 0:
            self._post_prune(node)
        return node

    def _build(self, records, used_dims):
        abs_sum = sum(abs(r.contribution) for r in records)
        values = [r.contribution for r in records]
        sample_dims = dict(records[0].dims) if records else {}

        # Pre-prune: stop if too deep, too small, or single record
        if (len(records) <= 1 or len(used_dims) >= self.max_depth
            or abs_sum < self.min_abs):
            node = Node(leaf_value=sum(values), leaf_dims=sample_dims,
                        total_abs=abs_sum, _values=values)
            return node

        # Find best split dimension by max variance reduction (info gain)
        parent_var = self._variance(values)
        best_gain = -1.0; best_dim = None
        for dim in records[0].dims:
            if dim in used_dims: continue
            buckets = {}
            for r in records:
                buckets.setdefault(r.dims[dim], []).append(r)
            if len(buckets) < 2: continue
            w_var = sum(len(b)/len(records) * self._variance(
                [x.contribution for x in b]) for b in buckets.values())
            gain = parent_var - w_var
            if gain > best_gain:
                best_gain = gain; best_dim = dim

        if best_dim is None or best_gain <= 0:
            return Node(leaf_value=sum(values), leaf_dims=sample_dims,
                        total_abs=abs_sum, _values=values)

        # Recursively split
        node = Node(dim=best_dim, total_abs=abs_sum, _values=values)
        buckets = {}
        for r in records:
            buckets.setdefault(r.dims[best_dim], []).append(r)
        for val, recs in buckets.items():
            node.children[val] = self._build(recs, used_dims + (best_dim,))
        return node

    def _post_prune(self, node):
        """CCP: bottom-up — collapse subtree if gain ≤ α × added complexity."""
        if not node.children: return
        for child in node.children.values():
            self._post_prune(child)

        values = node._values
        if len(values) < 2: return
        parent_var = self._variance(values)
        n = len(values)
        child_var = sum(len(c._values)/n * self._variance(c._values)
                        for c in node.children.values() if c._values)
        gain = parent_var - child_var
        leaves_before = sum(self._count_leaves(c) for c in node.children.values())
        if gain <= self.ccp_alpha * (leaves_before - 1):
            node.children = {}; node.dim = None
            node.leaf_value = sum(values)
            node.leaf_dims = dict(node._sample_dims)

    def _count_leaves(self, node):
        if not node.children: return 1
        return sum(self._count_leaves(c) for c in node.children.values())

    def top_paths(self, node, top_n=3, prefix=()):
        if not node.children:
            return [(node.total_abs, prefix)]
        results = []
        for val, child in node.children.items():
            edge = ((node.dim, val),) if node.dim else ()
            results.extend(self.top_paths(child, top_n, prefix + edge))
        results.sort(key=lambda x: x[0], reverse=True)
        return results[:top_n]

@dataclass
class Node:
    dim: Optional[str] = None
    children: Dict[str, "Node"] = field(default_factory=dict)
    leaf_value: Optional[float] = None
    leaf_dims: dict = field(default_factory=dict)
    total_abs: float = 0.0
    _values: list = field(default_factory=list)
    _sample_dims: dict = field(default_factory=dict)

# Convenience entry point
def attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=0.0):
    attributor = DecisionTreeAttributor(max_depth=max_depth, ccp_alpha=ccp_alpha)
    tree = attributor.fit(records)
    return attributor.top_paths(tree, top_n=top_n)
```

**1d. End-to-end example — "Why did IPV drop?"**

```python
# Step A: Multiplicative decomposition — IPV = UV × UV→D rate × Avg PV
cur  = {"uv": 900, "uv_d_rate": 0.18, "ppv": 3.0}
prev = {"uv": 1000, "uv_d_rate": 0.20, "ppv": 3.0}
mul = multiplicative_contribution(cur, prev)
# → UV→D rate is the primary driver (ΔY = -54, concentrated there)

# Step B: Ratio decomposition for UV→D rate by endpoint×channel
dims = [
    RatioDimension("APP-Organic", 0.15, 0.22, 300, 350, 900, 1000),
    RatioDimension("APP-Paid",    0.19, 0.20, 200, 200, 900, 1000),
    RatioDimension("WAP-Paid",    0.16, 0.19, 250, 280, 900, 1000),
    RatioDimension("WAP-Organic", 0.20, 0.20, 150, 170, 900, 1000),
]
rc = ratio_contribution(dims, overall_ratio_prev=0.20)
# → APP-Organic level effect dominates (rate dropped from 0.22→0.15)

# Step C: Decision tree drill-down
records = [
    Record({"端型": "APP", "渠道": "自然"}, 0.58),
    Record({"端型": "APP", "渠道": "付费"}, 0.05),
    Record({"端型": "WAP", "渠道": "自然"}, 0.02),
    Record({"端型": "WAP", "渠道": "付费"}, 0.10),
]
paths = attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=1e-3)
# → Root cause: 端型=APP → 渠道=自然 (|contrib|=0.58)
```

**1e. CCP Alpha tuning guide:**

| α value | Effect | When to use |
|---------|--------|-------------|
| 0.0 | No pruning, full tree (overfit risk) | Exploratory analysis |
| 1e-4 to 1e-3 | Light pruning, merge low-gain splits | Default for dashboards |
| 1e-2 to 1e-1 | Heavy pruning, only major drivers | Executive summary |

### Step 2: Indicator System Design (M7)

When user needs to design or audit an indicator system:

**2a. Map business facts to indicator types:**

| Business input | Indicator type | Example |
|---------------|----------------|---------|
| Business goal | Result indicator (结果) | GMV, Revenue |
| Operational model | Operation indicator (运营) | DAU, Retention |
| Controllable factors | Process indicator (过程) | CTR, Conversion rate |
| Uncontrollable factors | Monitor indicator (监控) | Market temperature, Competitor price |

**2b. Define indicator library with relationships:**

```python
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

class IndicatorKind(str, Enum):
    RESULT = "result"; OPERATION = "operation"
    PROCESS = "process"; MONITOR = "monitor"

class ValueLevel(str, Enum):
    DESCRIBE = "describe"  # describe current state
    EXPLAIN = "explain"    # analyze causes
    PREDICT = "predict"    # predict future
    IMPROVE = "improve"    # drive improvement

@dataclass
class Indicator:
    name: str
    kind: IndicatorKind
    value_levels: List[ValueLevel] = field(default_factory=list)
    guide: str = ""
    upstream: List[str] = field(default_factory=list)
    downstream: List[str] = field(default_factory=list)

class IndicatorSystem:
    def __init__(self):
        self._indicators: Dict[str, Indicator] = {}

    def register(self, ind: Indicator):
        self._indicators[ind.name] = ind

    def link(self, parent: str, child: str):
        """Parent decomposes into child (idempotent, existence-checked)."""
        for name in (parent, child):
            if name not in self._indicators:
                raise KeyError(f"Unregistered indicator: {name}")
        if child in self._indicators[parent].downstream:
            return
        self._indicators[parent].downstream.append(child)
        self._indicators[child].upstream.append(parent)
```

**2c. Build an indicator tree:**

```
GMV (Result, Describe+Explain)
├── UV (Process, Describe)        — controllable, drives volume
├── Conversion Rate (Process, Explain) — controllable, drives quality
└── ASP (Process, Describe)       — susceptible to mix shift
```

### Step 3: Data Quality Audit (M1)

When user reports data quality issues, run the 5-dimensional quality check:

| Dimension | Checks | Method |
|-----------|--------|--------|
| Completeness (完整性) | Required fields non-empty | `field in (None, "", [])` |
| Uniqueness (唯一性) | Unique key dedup | `seen.add(key)`, flag dupes |
| Validity (有效性) | Format rules (e.g., code starts with alpha) | Regex / type checks |
| Accuracy (准确性) | Values in allowed set or pass validator | `val in valid_set` or `fn(val)` |
| Consistency (一致性) | Same-key fields match across records | Baseline-first, compare subsequent |

```python
class DataQualityChecker:
    def __init__(self, required_fields, unique_key="code",
                 accuracy_rules=None, consistency_fields=None):
        self.required_fields = required_fields
        self.unique_key = unique_key
        self.accuracy_rules = accuracy_rules or {}
        self.consistency_fields = consistency_fields or []

    def check(self, records: List[dict]) -> Dict[str, List[str]]:
        issues = {"completeness": [], "uniqueness": [],
                  "validity": [], "accuracy": [], "consistency": []}
        seen = set()
        consistency_baseline = {}
        for r in records:
            rid = r.get("code", "<no-code>")

            # Completeness
            for f in self.required_fields:
                if r.get(f) in (None, "", []):
                    issues["completeness"].append(f"{rid}: missing {f}")

            # Uniqueness (missing key → completeness, not uniqueness)
            key = r.get(self.unique_key)
            if key is None:
                issues["completeness"].append(f"{rid}: missing unique key {self.unique_key}")
            else:
                if key in seen:
                    issues["uniqueness"].append(f"duplicate key {key}")
                seen.add(key)

            # Validity
            if key and not str(key)[0].isalpha():
                issues["validity"].append(f"invalid code {key}")

            # Accuracy
            for field, rule in self.accuracy_rules.items():
                val = r.get(field)
                if val in (None, "", []): continue
                if callable(rule):
                    if not rule(val):
                        issues["accuracy"].append(f"{rid}: {field}={val!r} failed validation")
                elif hasattr(rule, '__contains__'):
                    if val not in rule:
                        issues["accuracy"].append(f"{rid}: {field}={val!r} not in allowed set")

            # Consistency
            if key is not None and self.consistency_fields:
                baseline = consistency_baseline.setdefault(key, {})
                for f in self.consistency_fields:
                    if f not in baseline:
                        baseline[f] = r.get(f)
                    elif baseline[f] != r.get(f):
                        issues["consistency"].append(
                            f"{rid}: {f}={r.get(f)!r} conflicts with baseline {baseline[f]!r}")
        return issues
```

### Step 4: Master Data Lifecycle (M1 State Machine)

When user needs master data governance, implement the lifecycle state machine:

```python
class MDMStage(str, Enum):
    IDENTIFY = "identify"        # ① Identify master data entities
    STANDARDIZE = "standardize"  # ② Define standards (classify/describe/code/manage)
    CLEAN = "clean"              # ③ Dedup, merge, encode
    PUBLISH = "publish"          # ④ Platform release (create/approve/publish/modify)
    ARCHIVE = "archive"          # ⑤ Archive & maintain

# Valid transitions (directed graph with rollback paths)
_TRANSITIONS = {
    MDMStage.IDENTIFY: {MDMStage.STANDARDIZE},
    MDMStage.STANDARDIZE: {MDMStage.CLEAN},
    MDMStage.CLEAN: {MDMStage.PUBLISH, MDMStage.STANDARDIZE},  # rollback allowed
    MDMStage.PUBLISH: {MDMStage.ARCHIVE, MDMStage.CLEAN},
    MDMStage.ARCHIVE: {MDMStage.CLEAN},
}
```

### Step 5: Data Factory Pipeline (M2)

For systematic data governance, use the 6-stage data factory pipeline with feedback loops:

```python
class FactoryStage(str, Enum):
    STANDARD = "standard"   # Standard design
    COLLECT = "collect"     # Data collection
    DEVELOP = "develop"     # Data development
    USE = "use"             # Data usage
    DELIVER = "deliver"     # Data delivery
    OPERATE = "operate"     # Operations & maintenance

class DataFactoryPipeline:
    """6-stage pipeline. Handlers can call feedback_to(stage) to loop back."""
    def __init__(self):
        self.steps = tuple(FactoryStage)
        self._handlers = {}
        self._pending_feedback = None

    def register(self, stage, fn):
        self._handlers[stage] = fn

    def feedback_to(self, stage):
        self._pending_feedback = stage

    def run(self, payload, max_iterations=10):
        data = payload; idx = 0; iterations = 0
        while idx < len(self.steps):
            fn = self._handlers.get(self.steps[idx])
            if fn:
                result = fn(data)
                if result is not None:
                    data = result
            idx += 1
            if self._pending_feedback:
                target = self._pending_feedback
                self._pending_feedback = None
                iterations += 1
                if iterations > max_iterations:
                    raise RuntimeError("Feedback loop exceeded max iterations")
                idx = self.steps.index(target)
        return data
```

---

## Complete Diagnostic Pipeline (All Mechanisms)

```
                    ┌──────────────────────────────┐
                    │   M7 指标体系 (贯穿始终)        │
                    │   Indicator registration +     │
                    │   relationships + usage guides  │
                    └──────────────┬───────────────┘
                                   │
  ┌────────────────────────────────┼────────────────────────────────┐
  │  Layer 1: 数据资源化            │                                │
  │                                ▼                                │
  │  M1 主数据生命周期               M2 数据工厂流水线                  │
  │  IDENTIFY → STANDARDIZE         STANDARD → COLLECT → DEVELOP     │
  │  → CLEAN → PUBLISH → ARCHIVE   → USE → DELIVER → OPERATE         │
  │                                (with feedback loops)             │
  │  M1 数据质量五性检查                                              │
  │  完整性/唯一性/有效性/准确性/一致性                                  │
  └─────────────────────────────────────────────────────────────────┘
                                   │
                                   ▼
  ┌─────────────────────────────────────────────────────────────────┐
  │  Layer 2: 数据资产化                                              │
  │  M5 数据资产管理闭环                                              │
  │  RESOURCE → ASSET → OPERATE (with rollback)                     │
  └─────────────────────────────────────────────────────────────────┘
                                   │
                                   ▼
  ┌─────────────────────────────────────────────────────────────────┐
  │  Layer 3: 数据驱动决策 ★                                          │
  │                                                                  │
  │  M3 CRISP-DM 分析流程                                            │
  │  QUESTION → PREPARE → UNDERSTAND → MODEL → EVALUATE → DEPLOY    │
  │                                                                  │
  │  M4 ★ 异动归因引擎 (核心)                                         │
  │  ┌─────────────────────────────────────────────────────────┐    │
  │  │ 1. Detect anomaly (ΔY significant?)                     │    │
  │  │ 2. Choose decomposition: additive / multiplicative /    │    │
  │  │    ratio (based on metric formula)                      │    │
  │  │ 3. Compute contribution rates (MECE-compliant)          │    │
  │  │ 4. Multi-level drill-down with decision tree            │    │
  │  │    (variance-based info gain for continuous contribs)   │    │
  │  │ 5. CCP post-pruning (remove spurious splits)            │    │
  │  │ 6. Output root cause paths + contribution rankings      │    │
  │  └─────────────────────────────────────────────────────────┘    │
  └─────────────────────────────────────────────────────────────────┘
```

---

## Quick Diagnosis Checklist

### M4 Anomaly Attribution
- [ ] Determine metric formula type (additive / multiplicative / ratio)
- [ ] Run decomposition, check which factor dominates ΔY
- [ ] Build `Record` list with dimension combinations and contributions
- [ ] Run decision tree with `max_depth` appropriate for business dimensions
- [ ] Apply CCP pruning if tree is complex (`ccp_alpha=1e-3` as default)
- [ ] Report top-N root cause paths with contribution ranking

### M7 Indicator System
- [ ] Map business goals → result indicators
- [ ] Map operational model → operation indicators
- [ ] Map controllable factors → process indicators
- [ ] Map uncontrollable factors → monitor indicators
- [ ] Register indicators with value levels (Describe/Explain/Predict/Improve)
- [ ] Link parent→child decomposition relationships (idempotent)

### M1 Data Quality
- [ ] Define required fields and unique key
- [ ] Define accuracy validation rules (sets or callables)
- [ ] Define consistency fields (same-key fields must match)
- [ ] Run `check()` and categorize issues by 5 dimensions
- [ ] Prioritize: completeness > uniqueness > accuracy > consistency > validity

---

## Core Principles

1. **MECE (Mutually Exclusive, Collectively Exhaustive)**: All decompositions must be complete. Σ contrib_i = ΔY always holds.
2. **Simpson's Paradox Guard**: Ratio decomposition separates level effect from mix effect to avoid reversed conclusions.
3. **CCP Pruning Prevents Overfitting**: Without pruning, the decision tree will split on noise. Start with `ccp_alpha=1e-3`.
4. **Standard Before Platform**: Define master data standards (M1) before building governance pipelines (M2).
5. **Closed-Loop Operations**: Governance (M2) and asset management (M5) are ongoing processes, not one-time projects. All mechanisms support rollback/feedback.

## Model Performance (Reference)

From the source documentation (11 simulated cases):
- **F1 Score**: 91.9%
- **Precision**: 100%
- **Recall**: 85%

Limitations:
- Only identifies root causes within known dimensions and decomposition chains
- Independent variables (e.g., server outages) require qualitative analysis + causal inference
- Actual performance depends on data quality and dimension coverage

---

## Common Patterns & Anti-Patterns

| ✅ Do | ❌ Don't |
|-------|---------|
| Use overall log mean for multiplicative weight (LMDI) | Use per-factor log mean (degenerates to simple difference) |
| Separate level/mix effects in ratio decomposition | Compare raw ratios across dimension values directly |
| Apply CCP pruning with α > 0 for production | Run unpruned trees in automated dashboards |
| Check unique key existence before dedup counting | Count missing keys as uniqueness violations |
| Use variance (not entropy) for continuous contribution values | Apply discrete entropy to continuous contribution rates |

## References

- [M4 Anomaly Attribution — Full Reference](references/m4-anomaly-attribution.md) — Complete algorithm specification
- [M1 Data Quality — Full Reference](references/m1-data-quality.md) — 5-dimension quality framework details
- [M7 Indicator System — Full Reference](references/m7-indicator-system.md) — Indicator taxonomy and design methodology
- [Complete Pipeline — Full Reference](references/complete-pipeline.md) — M1-M7 integration architecture
