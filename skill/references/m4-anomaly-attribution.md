# M4 · 异动归因之指标拆解引擎 — 完整参考

## 算法详解

### 1. 加法拆解 (Y = Σ Xᵢ)

**适用场景**：指标为各分项之和（如总收入 = 各渠道收入之和、总成本 = 各项成本之和）

**公式**：
- 贡献量: contrib_i = X_i_cur - X_i_prev
- 贡献率: rate_i = (X_i_cur - X_i_prev) / Y_prev
- 性质: Σ contrib_i = ΔY（MECE 可加性保证）

```python
def additive_contribution(current: dict, previous: dict) -> dict:
    y_prev = sum(previous.values())
    y_cur = sum(current.values())
    contrib = {}
    for k in set(current) | set(previous):
        cur = current.get(k, 0.0)
        prev = previous.get(k, 0.0)
        contrib[k] = cur - prev
    rate = {k: (c / y_prev if y_prev else 0.0) for k, c in contrib.items()}
    return {"contribution": contrib, "rate": rate, "delta_y": y_cur - y_prev}
```

**示例**：
```
current  = {"渠道A": 120, "渠道B": 80}
previous = {"渠道A": 100, "渠道B": 100}
→ ΔY = 0, 渠道A贡献+20, 渠道B贡献-20（对冲）
```

### 2. 乘法拆解 (Y = Π Xᵢ, LMDI 方法)

**适用场景**：指标为各因子之积（如 GMV = UV × 转化率 × 客单价）

**关键公式**：
- 对数均值: L(a,b) = (a-b) / (ln a - ln b), 退化为 a（a==b 或非正时）
- 贡献量: contrib_i = L(Y_cur, Y_prev) × (ln X_i_cur - ln X_i_prev)
- 恒等式: Σ contrib_i = L(Y_cur, Y_prev) × ln(Y_cur/Y_prev) = Y_cur - Y_prev

**重要**：权重取**整体**的对数均值 L(Y_cur, Y_prev) 而非单因子——后者会退化为简单差值，无法正确分解。

```python
def _log_mean(a: float, b: float) -> float:
    if a <= 0 or b <= 0:
        return a if a > 0 else (b if b > 0 else 0.0)
    if abs(a - b) < 1e-12:
        return a
    return (a - b) / (math.log(a) - math.log(b))

def multiplicative_contribution(current: dict, previous: dict) -> dict:
    y_cur = 1.0; y_prev = 1.0
    for k in set(current) | set(previous):
        y_cur *= current.get(k, 0.0)
        y_prev *= previous.get(k, 0.0)
    lm_total = _log_mean(y_cur, y_prev)

    contrib = {}; ratio = {}
    for k in set(current) | set(previous):
        cur = current.get(k, 0.0)
        prev = previous.get(k, 0.0)
        dlog = (math.log(cur) - math.log(prev)) if (cur > 0 and prev > 0) else 0.0
        contrib[k] = lm_total * dlog
        ratio[k] = cur / prev if prev > 0 else (float('inf') if cur > 0 else float('nan'))
    return {"contribution": contrib, "factor_ratio": ratio, "delta_y": y_cur - y_prev}
```

**示例**：
```
current  = {"CPC": 2.0, "CTR": 0.5}   → Y_cur = 1.0
previous = {"CPC": 1.0, "CTR": 1.0}   → Y_prev = 1.0
→ ΔY = 0, CPC贡献为正, CTR贡献为负（对冲）
```

### 3. 比率型拆解 (R = A/B, 规避辛普森悖论)

**适用场景**：指标为比率（如转化率 = 订单数/访客数、利润率 = 利润/收入）

**辛普森悖论**：分组看每个维度都上升，但整体下降——因为分母结构变化。

**解法**：将比率变动拆为水平效应和结构效应：

- 水平效应: level_d = (R_d - R_d_prev) × B_d_prev — 该维度自身比率变化带来的贡献
- 结构效应: mix_d = (s_d - s_d_prev) × (R_d - R_prev) — 分母占比变化带来的贡献
- 其中 s_d = B_d / B 为维度分母占整体分母的比例

```python
@dataclass
class RatioDimension:
    name: str
    ratio_cur: float         # R_d: 当前该维度比率
    ratio_prev: float        # R_d_prev: 基期该维度比率
    denom_cur: float         # B_d: 当前该维度分母
    denom_prev: float        # B_d_prev: 基期该维度分母
    denom_total_cur: float   # B: 当前总体分母
    denom_total_prev: float  # B_prev: 基期总体分母

def ratio_contribution(dims, overall_ratio_prev):
    out = {}
    for d in dims:
        s_cur = d.denom_cur / d.denom_total_cur if d.denom_total_cur else 0.0
        s_prev = d.denom_prev / d.denom_total_prev if d.denom_total_prev else 0.0
        level = (d.ratio_cur - d.ratio_prev) * d.denom_prev
        mix = (s_cur - s_prev) * (d.ratio_cur - overall_ratio_prev)
        out[d.name] = {"level": level, "mix": mix, "contribution": level + mix}
    return out
```

### 4. 决策树下钻（方差/信息增益 + CCP 后剪枝）

**为什么用方差而非熵**：贡献率是连续值，方差作为 CART 回归树的 MSE 不纯度度量更适配。方差下降即信息增益。

**CCP 后剪枝原理**：
- 建全树 → 自底向上考察每个内部节点
- 若 gain ≤ α × (剪枝前叶子数 - 1)，则塌缩为单叶
- α 越大，剪枝越激进，模型越简洁
- α=0 时退化为无剪枝

**α 调参指南**：

| α 范围 | 效果 | 适用场景 |
|--------|------|---------|
| 0 | 无剪枝 | 探索性分析 |
| 1e-4 ~ 1e-3 | 剔除微小分裂 | 日常看板推荐值 |
| 1e-2 ~ 1e-1 | 只保留主导因素 | 管理层摘要 |

## 模型表现

来自源文档的 11 个模拟测试案例：
- F1 = 91.9%
- Precision = 100%（无假阳性）
- Recall = 85%（有漏报，主要因独立变量如服务器故障无法探查）

## 局限与补充

1. **仅识别已知维度/链路内的根因**——需要 M7 指标体系预先建立维度分解关系
2. **独立变量**（如服务器故障、政策变化）需定性分析 + 因果推断补齐
3. **数据质量依赖 M1 五性检查**——垃圾进垃圾出

## 完整参考实现

见 `src/data_mechanisms/anomaly_attribution.py` 和 `examples/anomaly_attribution_demo.py`
