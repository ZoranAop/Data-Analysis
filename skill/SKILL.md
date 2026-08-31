---
name: enterprise-data-mechanisms
description: 企业级数据处理机制框架，提供异动归因分析、数据质量校验、指标体系构建、数据治理流水线等能力。This skill should be used when the user needs anomaly attribution analysis, metric decomposition, contribution rate calculation, decision tree root cause localization, data quality checking, indicator system construction, master data lifecycle management, or data governance pipeline orchestration. Keywords: 异动归因, 归因分析, 指标拆解, 贡献率, 根因定位, LMDI, 辛普森悖论, 数据质量, 指标体系, 主数据, 数据治理, CRISP-DM, 诊断层, 指标预警, 根因路径, 自动诊断, BI归因. Pure Python standard library, zero dependencies.
agent_created: true
license: MIT
metadata:
  version: "1.0.0"
  category: data-engineering
  sources:
    - ZoranAop/Data-Analysis (https://github.com/ZoranAop/Data-Analysis)
    - CRISP-DM Methodology
    - CART Decision Trees (Breiman et al.)
    - LMDI Decomposition (Ang 2004)
---

# 企业级数据处理机制框架（Enterprise Data Mechanisms）

从 6 份企业数据治理实战文档中提炼出的 7 个可复用数据处理机制（M1–M7），形成一条完整的诊断链路：

**首选落地场景：企业数据中台诊断层。** 在已建数仓、有指标体系的组织里，把本框架作为 BI 工作流的「诊断引擎」嵌入，自动对指标预警做根因诊断（把"人看数找原因"变成"机器自动输出根因路径"）。详见 [场景 G](#场景-g数据中台诊断层首选落地场景)。

```
数据是什么? → 数据干净吗? → 指标怎么关联? → 为什么异动?
   (M1/M6)      (M1 Quality)     (M7)             (M4 ★)
```

每个机制均提供纯 Python 标准库参考实现（`src/data_mechanisms/`），零依赖、可直接 import 执行。

## MANDATORY WORKFLOW — Follow These Steps In Order

### Step 0: Determine the Pipeline Stage

| 用户说的 | 所处阶段 | 使用的机制 |
|---------|---------|-----------|
| "GMV 为什么跌了 15%" | 为什么异动 | M4 异动归因 → [场景 A](#场景-a异动归因分析最常用) |
| "帮我设计指标体系" | 指标怎么关联 | M7 指标体系 → [场景 C](#场景-c指标体系搭建) |
| "数据质量太差 / 主数据混乱" | 数据干净吗 | M1 质量检查 → [场景 B](#场景-b数据质量检查) |
| "想做数据治理 / 流水线" | 数据是什么 | M1 生命周期 → M2 数据工厂 → [场景 D/E](#场景-d主数据生命周期管理) |
| "端到端做个完整分析" | 全链路 | M1 质量 → M7 指标 → M4 归因 → [场景 F](#场景-f多模块协同使用) |
| "嵌入 BI 做自动诊断 / 指标预警自动归因" | 诊断层 | M1+M7+M4 适配器 → [场景 G](#场景-g数据中台诊断层首选落地场景) |

---

## 场景 A：异动归因分析（最常用）★

当用户问"XX 指标为什么跌了/涨了？""帮我对这个指标做归因分析"时：

### A1. 判断拆解方式

根据指标公式选择：

| 公式类型 | 示例 | 使用函数 |
|---------|------|---------|
| Y = Σ Xᵢ（加法） | 总收入 = 各渠道收入之和 | `additive_contribution()` |
| Y = Π Xᵢ（乘法） | GMV = UV × 转化率 × 客单价 | `multiplicative_contribution()` |
| R = A/B（比率） | 转化率 = 下单数/访客数 | `ratio_contribution()` |

> **辛普森悖论提醒**：当整体比率变化与各分组趋势矛盾时，必须使用比率拆解分离水平效应和结构效应。

### A2. 执行脚本

所有脚本位于 `src/data_mechanisms/` 目录，使用前加入路径：

```python
import sys; sys.path.insert(0, '<project_root>/src')
```

**加法拆解**（满足 Σ 贡献ᵢ = ΔY，MECE）：

```python
from anomaly_attribution import additive_contribution

result = additive_contribution(
    current={"渠道A": 120, "渠道B": 80},
    previous={"渠道A": 100, "渠道B": 100}
)
# result["contribution"] → {"渠道A": 20.0, "渠道B": -20.0}
# result["rate"]         → 各因子贡献率
# result["delta_y"]      → 总变动量
```

**乘法拆解**（LMDI 加法分解, Ang 2004）：

```python
from anomaly_attribution import multiplicative_contribution

result = multiplicative_contribution(
    current={"uv": 900, "uv_d_rate": 0.18, "ppv": 3.0},
    previous={"uv": 1000, "uv_d_rate": 0.20, "ppv": 3.0}
)
# result["contribution"]  → LMDI 精确分解，Σ contrib = ΔY
# result["factor_ratio"]  → 各因子乘性比 (cur/prev)
# result["delta_y"]       → 总变动量
```

> **关键**：权重取**整体**的 L(Y_cur, Y_prev) 而非单因子——后者会退化，无法正确分解乘法模型。

**比率拆解**（分离水平效应 & 结构效应，规避辛普森悖论）：

```python
from anomaly_attribution import RatioDimension, ratio_contribution

dims = [
    RatioDimension("APP-自然", 0.15, 0.22, 300, 350, 900, 1000),
    RatioDimension("APP-付费", 0.19, 0.20, 200, 200, 900, 1000),
]
rc = ratio_contribution(dims, overall_ratio_prev=0.20)
# 每个维度输出: level(水平效应), mix(结构效应), contribution(总贡献)
```

### A3. 决策树下钻定位根因

```python
from anomaly_attribution import Record, attribute_anomaly

records = [
    Record({"端型": "APP", "渠道": "自然"}, 0.58),
    Record({"端型": "APP", "渠道": "付费"}, 0.05),
    Record({"端型": "WAP", "渠道": "自然"}, 0.02),
    Record({"端型": "WAP", "渠道": "付费"}, 0.10),
]
paths = attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=1e-3)
# → [端型=APP → 渠道=自然] (|contrib|=0.58)
```

**不纯度度量**：贡献率为连续值，采用方差（等价 CART 回归树 MSE）而非离散熵。

**CCP α 调参指南**：

| α 值 | 效果 | 适用场景 |
|------|------|---------|
| 0.0 | 无剪枝，全树（可能过拟合） | 探索性分析 |
| 1e-4 ~ 1e-3 | 轻度剪枝，剔除微小分裂 | 日常看板推荐值 |
| 1e-2 ~ 1e-1 | 重度剪枝，仅保留主导因素 | 管理层摘要 |

### A4. 解读与呈现

将计算结果转化为自然语言结论：
- 按贡献率排序，指出贡献最大的因子/维度
- 比率拆解时区分"水平效应"（自身变化）和"结构效应"（组合变化）
- 决策树结果呈现为 "端型=APP → 渠道=自然" 根因路径
- 适当时用表格呈现各因子贡献率

**完整端到端示例**：`assets/examples/anomaly_attribution_demo.py`

### A5. 模型表现与局限

- 11 个模拟案例：F1=91.9%, Precision=100%, Recall=85%
- 局限：仅识别已知维度/链路内根因；独立变量（服务器故障等）需定性分析 + 因果推断
- 效果取决于 M7 指标体系覆盖度和 M1 数据质量

---

## 场景 B：数据质量检查

当用户问"检查这份数据质量""这批数据有什么问题"时：

```python
from master_data import DataQualityChecker

checker = DataQualityChecker(
    required_fields=["name", "category"],                          # 必填字段
    unique_key="code",                                              # 唯一键
    accuracy_rules={"category": {"customer", "supplier", "product"}}, # 合法值集合
    consistency_fields=["name", "category"],                       # 跨记录一致性检查
)
issues = checker.check(records)
# 返回: {"completeness": [...], "uniqueness": [...], "validity": [...],
#        "accuracy": [...], "consistency": [...]}
```

**五性优先级（修数顺序）**：

| 优先级 | 维度 | 检查内容 |
|--------|------|---------|
| 1 | completeness 完整性 | 必填字段非空 |
| 2 | uniqueness 唯一性 | 唯一键不重复（缺键归完整性，不污染唯一性计数） |
| 3 | accuracy 准确性 | 值在合法集合或通过校验函数 |
| 4 | consistency 一致性 | 同一键指定字段跨记录取值一致 |
| 5 | validity 有效性 | 编码格式等基础规则 |

---

## 场景 C：指标体系搭建

当用户问"帮我建立/梳理指标体系"时：

```python
from indicator_system import Indicator, IndicatorSystem, IndicatorKind, ValueLevel

system = IndicatorSystem()

# 注册指标: 名称, 类型, 价值层级, 使用指南
system.register(Indicator("GMV", IndicatorKind.RESULT,
    [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN], "总成交金额"))
system.register(Indicator("UV", IndicatorKind.PROCESS,
    [ValueLevel.DESCRIBE], "访客数"))
system.register(Indicator("转化率", IndicatorKind.PROCESS,
    [ValueLevel.EXPLAIN], "UV→下单转化"))

# 建立上下游分解关系（幂等，可多次调用）
system.link("GMV", "UV")
system.link("GMV", "转化率")

desc = system.describe()
# 每个指标输出: kind, value_levels, max_level, downstream
```

**业务 → 指标映射规则**：

| 业务输入 | 指标类型 | 示例 |
|---------|---------|------|
| 业务目标 | `RESULT` 结果指标 | GMV, 收入 |
| 运营模式 | `OPERATION` 运营指标 | DAU, 留存率 |
| 可控因素 | `PROCESS` 过程指标 | CTR, 转化率 |
| 不可控因素 | `MONITOR` 监控指标 | 市场温度, 竞品价格 |

**四层价值（由低到高）**：DESCRIBE（描述现状）→ EXPLAIN（分析原因）→ PREDICT（预测未来）→ IMPROVE（改善未来）

---

## 场景 D：主数据生命周期管理

当用户问"管理主数据状态流转""追踪数据生命周期"时：

```python
from master_data import MasterData, MasterDataLifecycle, MDMStage

lifecycle = MasterDataLifecycle()
lifecycle.register(MasterData(code="CUST001", name="客户A", category="customer"))
lifecycle.transition("CUST001", MDMStage.STANDARDIZE)  # 识别 → 标准
lifecycle.transition("CUST001", MDMStage.CLEAN)         # 标准 → 清洗
lifecycle.transition("CUST001", MDMStage.PUBLISH)       # 清洗 → 发布
# 非法流转抛出 ValueError
```

**状态流转**：IDENTIFY → STANDARDIZE → CLEAN → PUBLISH → ARCHIVE，清洗和发布均允许回退，体现闭环运营。

---

## 场景 E：数据治理流水线

当用户问"编排数据处理流水线""标准化数据治理流程"时：

`src/data_mechanisms/governance.py` 包含四套机制：

| 类 | 机制 | 用途 |
|----|------|------|
| `DataFactoryPipeline` | M2 数据工厂 | 六步流水线（标准设计→采集→开发→使用→交付→运维），支持 `feedback_to()` 反馈回路 |
| `AnalysisWorkflow` | M3 CRISP-DM | 六步法（商业问题→数据准备→数据理解→建模→评估→部署） |
| `DataAssetLifecycle` | M5 数据资产 | 资源化→资产化→运营，支持闭环回退 |
| `DigitalResourceRegistry` + `ComponentMarket` | M6 数字资源 | 总账本 + 组件超市 |

---

## 场景 F：多模块协同（完整诊断链路）

```python
import sys; sys.path.insert(0, '<project_root>/src')

# ① 数据质量检查 (M1)
from master_data import DataQualityChecker
checker = DataQualityChecker(required_fields=[...], unique_key="id")
issues = checker.check(raw_records)

# ② 指标体系建立 (M7)
from indicator_system import IndicatorSystem, Indicator
system = IndicatorSystem()
system.register(Indicator("GMV", ...))
system.link("GMV", "UV")

# ③ 异动归因 (M4)
from anomaly_attribution import multiplicative_contribution, Record, attribute_anomaly
result = multiplicative_contribution(current, previous)
# → 定位主要贡献因子，再下钻
paths = attribute_anomaly(records, max_depth=2, top_n=3, ccp_alpha=1e-3)

# ④ 治理流水线 (M2)
from governance import DataFactoryPipeline, FactoryStage
pipe = DataFactoryPipeline()
pipe.register(FactoryStage.STANDARD, standard_handler)
pipe.run(payload)
```

**落地顺序建议**：M7（指标体系）→ M1/M2（治理底座）→ M3/M4（分析归因）→ M5/M6（资产与规模化）

---

## 场景 G：数据中台诊断层（首选落地场景）★

把 M1 + M7 + M4 封装为可嵌入 BI 工作流的薄壳 `src/data_mechanisms/diagnostic_layer_adapter.py`，对外只暴露一个 `diagnose(event)` 入口。

**核心协同（M1 闸门 → M7 先验 → M4 归因）：**
- M1 `DataQualityChecker` 作为**数据可信度闸门**：脏数据不进归因
- M7 `IndicatorSystem` 提供**维度先验与价值抓手**：让 M4 下钻有方向
- M4 `attribute_anomaly` 是**异动归因引擎**：产出根因路径

**输入契约（AlertEvent）— 单入口调用：**

```python
import sys; sys.path.insert(0, '<project_root>/src')
from diagnostic_layer_adapter import AlertEvent, diagnose

event = AlertEvent(
    metric="GMV",
    decomposition="multiplicative",                 # additive | multiplicative | ratio
    current={"UV": 900, "转化率": 0.18, "客单价": 3.0},
    previous={"UV": 1000, "转化率": 0.20, "客单价": 3.0},
    dim_records=[{"dims": {"端型": "APP", "渠道": "自然"}, "contribution": 0.58}, ...],
    raw_records=[...],                               # 原始数据，供 M1 校验
    quality_config={"required_fields": ["name"], "unique_key": "code"},
    indicator_system=sys_gmv,                       # 预建指标血缘（M7），生产中由既有指标体系载入
)
card = diagnose(event)
print(card.summary)        # 自然语言根因结论，可直接推送 IM / 渲染进 BI 看板
print(card.root_paths)     # 维度级根因路径
```

**输出契约（RootCauseCard）**：

| 字段 | 含义 |
|------|------|
| `factor_contrib` | 因子级贡献（加法/乘法） |
| `root_paths` | 维度级根因路径 |
| `quality_score` | 数据质量分 |
| `data_reliable` | 可信闸门（False 时结论仅供参考） |
| `value_lever` | M7 最高价值层级抓手（如 improve） |
| `summary` | 自然语言摘要（可直接推送 IM） |

**工程化外壳（外部提供，非本框架范围）**：调度（cron / 流式）、告警（钉钉 / 企微 / 邮件）、数仓取数（SQL / JDBC）。本框架定位为「逻辑参考实现」，外壳只需把取数结果映射为 `AlertEvent` 即可接入。

> **运行演示**：`python src/data_mechanisms/diagnostic_layer_adapter.py` 内置 GMV 环比下跌预警示例，验证 M1→M7→M4 全链路贯通（自动检出数据质量问题并标记存疑，同时定位根因）。

---

## 场景 H：L2 多因子组合与综合征诊断（城市治理核心）★

单张微卡（L1）只回答"这一个场景里谁在恶化"；要发现"城市级潜在问题"，需要把多张卡的根因按统一坐标聚合。`scenarios.py` 为每个微场景补上共享坐标（zone / org / domain），`combine.py` 做签名聚合 + 综合征检测 + 一网统办协调单生成。

### H1. 两层架构

```
L1 微卡层（scenarios.py）                    L2 组合层（combine.py）
────────────────────────                    ──────────────────────
 scenario_community_card()  ─┐
 scenario_intersection_card() ├──→ ScenarioCard list ──→ MultiCardCombiner
 scenario_pm25_card()        │         (zone/org/domain)       │
 scenario_bus_card()         │                                ├── aggregate_by_zone()
 scenario_market_card()     ─┘                                ├── detect_syndromes()
                                                               └── generate_coordination_card()
```

### H2. 共享坐标

每个 L1 适配器输出的 `ScenarioCard` 包含三个坐标字段，使跨域聚合成为可能：

| 坐标 | 含义 | 示例值 | 用途 |
|------|------|--------|------|
| `zone` | 地理空间坐标 | "城北片区" / "幸福里" | 按片区聚合，定位问题高发区域 |
| `org` | 责任部门坐标 | "交管科" / "街道办" | 按部门聚合，生成跨部门协调单 |
| `domain` | 领域标签 | "交通" / "环保" / "公交" / "物价" / "社区治理" | 匹配综合征检测规则 |

### H3. L1 适配器调用

```python
import sys; sys.path.insert(0, '<project_root>/src')
from scenarios import (
    scenario_community_card, scenario_intersection_card,
    scenario_pm25_card, scenario_bus_card, scenario_market_card,
)

# 每个适配器接受原始 DATA + 共享坐标，返回统一的 ScenarioCard
card1 = scenario_intersection_card(
    delay={...}, throughput={...},
    zone="城北片区", org="交管科",
)
card2 = scenario_pm25_card(
    data={...}, compliance={...},
    zone="城北片区", org="环保科",
)
# ... 继续生成其他卡片
```

### H4. L2 组合诊断

```python
from combine import MultiCardCombiner

com = MultiCardCombiner()
cards = [card1, card2, ...]

# 签名聚合：按 zone 查看各片区恶化情况
by_zone = com.aggregate_by_zone(cards)
# → 城北片区: 交通+环保+公交 全面恶化
# → 幸福里: 物价+社区治理 联动恶化

# 综合征检测：匹配内置规则库
syndromes = com.detect_syndromes(cards)
# → 城北片区: [critical] 交通系统性拥堵
# → 城北片区: [warning] 交通-公交协同恶化
# → 幸福里: [warning] 民生成本传导

# 生成协调单
coord_cards = com.generate_coordination_card(cards)
# 每个 CoordinationCard 包含：影响片区、恶化领域、联合部门、行动建议

# 或直接生成可读摘要
print(com.summarize(cards))
```

### H5. 内置综合征规则表（可扩展）

| 规则 | 触发域 | 含义 | 联合部门 |
|------|--------|------|---------|
| 交通系统性拥堵 | 交通 + 环保 | 拥堵推高怠速排放，根因在路网 | 交管科 + 环保科 |
| 民生成本传导 | 物价 + 社区治理 | 涨价引发投诉渠道转移 | 市场监管所 + 街道办 |
| 片区基础设施老化 | 交通 + 公交 + 社区治理 | 三症状指向同一区域路网陈旧 | 交管+公交+街道+住建 |
| 季节性复合压力 | 环保 + 公交 + 物价 | 供暖/天气/物流三重叠加 | 环保科+公交+市监 |
| 交通-公交协同恶化 | 交通 + 公交 | 路网饱和致公交无法正点 | 交管科 + 公交科 |

> **运行演示**：`python src/data_mechanisms/combine.py` 内置 5 张微卡聚合、6 条规则匹配、3 张协调单生成的完整自检，验证 L1→L2 全链路。

---

## Anti-Patterns（常见错误）

| ❌ Don't | ✅ Do Instead |
|----------|---------------|
| 乘法拆解用单因子对数均值加权 | 用**整体**对数均值 L(Y_cur, Y_prev) 加权 |
| 比率分析直接比较各维度原始比率 | 分离 level（水平效应）和 mix（结构效应） |
| 生产环境决策树不剪枝 | 使用 `ccp_alpha=1e-3` 剔除噪声分裂 |
| 缺唯一键计入唯一性问题 | 归入完整性问题（缺键 ≠ 重复，不污染计数） |
| 贡献率连续值用离散熵做不纯度 | 用方差（MSE）更适配连续贡献率场景 |
| 一次性项目思维做数据治理 | 所有机制均支持回退/反馈的闭环运营 |

## Quick Checklist

### M4 异动归因
- [ ] 确定指标公式类型（加法/乘法/比率）
- [ ] 运行拆解，定位主导贡献因子
- [ ] 构建 `Record` 列表（维度组合 + 贡献率）
- [ ] 决策树下钻，`max_depth` = 业务维度数
- [ ] 应用 CCP 剪枝（默认 `ccp_alpha=1e-3`）
- [ ] 输出 Top-N 根因路径 + 贡献率排序

### M1 数据质量
- [ ] 定义 required_fields 和 unique_key
- [ ] 定义 accuracy_rules（集合或校验函数）
- [ ] 定义 consistency_fields（跨记录一致性字段）
- [ ] 运行 check()，按五维分类问题
- [ ] 按优先级修复：完整性 > 唯一性 > 准确性 > 一致性 > 有效性

### M7 指标体系
- [ ] 业务目标 → RESULT 结果指标
- [ ] 运营模式 → OPERATION 运营指标
- [ ] 可控因素 → PROCESS 过程指标
- [ ] 不可控因素 → MONITOR 监控指标
- [ ] 注册指标并标注价值层级（Describe/Explain/Predict/Improve）
- [ ] link() 建立上下游分解关系（幂等调用）

---

## 注意事项

1. **所有脚本使用纯 Python 标准库**，无需 pip install 任何依赖
2. **使用前需将 `src/` 目录加入 sys.path**：`sys.path.insert(0, '<project_root>/src')`
3. **M4 异动归因引擎的模型效果**（F1=91.9%, Precision=100%, Recall=85%）来自源文档模拟测试，实际效果取决于数据质量和维度覆盖度
4. **本框架为逻辑参考实现**，生产落地需结合具体数据平台做工程化封装
5. **指标拆解遵循 MECE 原则**（相互独立、完全穷尽），贡献率之和恒等于总变动
6. **比率型拆解特别适用于规避辛普森悖论**，当整体比率变化趋势与各分组趋势矛盾时优先使用

## 参考文档

各机制详细方法论说明（含 Mermaid 流程图、输入输出规格、与源文档映射）位于 `references/` 目录：

| 文档 | 对应机制 | 内容 |
|------|----------|------|
| `00-数据处理机制总览.md` | 全部 | 机制全景、衔接关系、设计原则、落地建议 |
| `01-主数据全生命周期管理机制.md` | M1 | 七星阵+九阳真经、四架构、清洗三阶段 |
| `02-数据治理闭环-数据工厂机制.md` | M2 | 六步流水线、反馈回路设计 |
| `03-数据分析流程机制.md` | M3 | CRISP-DM 六步法、统一用户标签体系 |
| `04-异动归因之指标拆解引擎机制.md` | M4 ★ | LMDI 公式推导、CCP 剪枝原理、模型表现 |
| `05-数据资产管理闭环机制.md` | M5 | 资源化到资产化双过程、资产闭环运营 |
| `06-数字资源一体化管理与八横四纵机制.md` | M6 | 八横四纵协同架构、三融五跨 |
| `07-指标体系构建与运营机制.md` | M7 | 四层价值、四种类型、关联关系管理 |
