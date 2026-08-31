# 企业级数据处理机制框架

> 本仓库对 6 份围绕「数据治理 / 主数据 / 数据分析 / 异动归因 / 数据资产 / 数字政府」的实践文档进行**解读**，并跨文档**提炼出可复用的数据处理机制（Data Processing Mechanisms）**。
> 每个机制均包含：定义、适用场景、输入输出、处理步骤（Mermaid 流程图）、与源文档的映射、以及参考实现（Python 标准库，零依赖）。

**首选落地场景：企业数据中台诊断层。** 把 M1（数据质量）+ M7（指标体系）+ M4（异动归因）封装为 `diagnose(event)` 单入口，嵌入现有 BI 工作流，把"人看数找原因"变成"机器自动输出根因路径"。跨域零修改复用——同一套代码已验证电商 GMV 归因、城市 12345 工单归因两个截然不同的业务场景。

---

## 一、核心诊断链路

```
数据是什么? → 数据干净吗? → 指标怎么关联? → 为什么异动?
   (M1/M6)      (M1 五性检查)     (M7 指标体系)      (M4 ★)
                                                      ↓
                                                ┌──────────────┐
                                                │ 诊断层适配器   │
                                                │ diagnose()    │
                                                │ M1闸门→M7先验 │
                                                │ →M4归因       │
                                                └──────────────┘
```

**三层能力**：数据资源化（M1/M2/M6）→ 数据资产化（M5）→ 数据驱动决策（M3/M4 ★），M7 指标体系贯穿全程。

---

## 二、机制清单

| 机制 | 定义 | 参考实现 | 核心价值 |
|------|------|---------|---------|
| **M4 ★ 异动归因引擎** | 加法/乘法(LMDI)/比率拆解 + 决策树方差下钻 + CCP 后剪枝 | `anomaly_attribution.py` | 把"为什么跌了"变成精确可量化的计算过程 |
| M7 指标体系 | 指标库 + 上下游关联 + 四层价值（描述→解释→预测→改善） | `indicator_system.py` | 为 M4 提供维度先验，让下钻有方向 |
| M1 主数据管理 | 生命周期状态机 + 五性质量检查（完整/唯一/准确/一致/有效） | `master_data.py` | M4 的数据可信度闸门：脏数据不进归因 |
| **诊断层适配器** | M1+M7+M4 薄壳封装，`diagnose(event)` 单入口 | `diagnostic_layer_adapter.py` | 输入 AlertEvent，输出 RootCauseCard（可直接推 IM / 渲染 BI） |
| M2 数据工厂 | 六步流水线（标准设计→采集→开发→使用→交付→运维），支持反馈回路 | `governance.py` | 治理流程标准化与编排 |
| M3 分析流程 | CRISP-DM 六步法（商业问题→数据准备→理解→建模→评估→部署） | `governance.py` | 分析方法论骨架 |
| M5 数据资产 | 数据资源化→数据资产化→运营，支持闭环回退 | `governance.py` | 数据价值显性化 |
| M6 数字资源 | 八横四纵协同架构 + 总账本 + 组件超市 | `governance.py` | 城市/政府级数据底座 |

---

## 三、实景案例

### 城市微场景归因卡系列（case4–case8）

同一套 M4 三阶段模板（加法/乘法拆解 → 决策树下钻 → 辛普森比率检查），只需替换 `DATA` 输入表，即可生成不同场景的归因卡。从城市级到社区级再到单路口/单站点/单线路/单菜场，形成完整的 **"微卡→片区→城市"三级归因体系**。

| 用例 | 场景 | 粒度 | 核心发现 |
|------|------|------|---------|
| `case4_community_card.py` | 社区工单激增归因卡 | 单社区 | 物业→1栋：工单 +24 件 + 解决率恶化被整体向好掩盖 |
| `case5_intersection_congestion.py` | 路口拥堵归因卡 | 单路口 | 早高峰直行+33s：掉头/左转通行率被整体掩盖 |
| `case6_pm25_air_quality.py` | PM2.5 空气质量归因卡 | 单监测站 | 机动车尾气→城北站 +14μg/m³：四大来源达标率均下滑 |
| `case7_bus_punctuality.py` | 公交准点率归因卡 | 单线路 | 晚高峰上行 -11.7pp：双方向准点率被整体掩盖 |
| `case8_market_price.py` | 菜场菜价归因卡 | 单菜场 | 猪肉→摊位A +0.62：水产合规率下滑 |

### 企业/城市级案例（case1–case3）

| 用例 | 场景 | 机制 | 演示 |
|------|------|------|------|
| `case1_gmv_attribution.py` | 电商 GMV 环比 -17.9% | M4 全链路：LMDI 乘法→比率下钻→三维度决策树→根因路径 | `端型=APP→渠道=自然→客群=新客` |
| `case2_quality_indicator.py` | CRM/ERP 合并主数据 | M1 五性质量（6 类问题检出）+ 生命周期拦截 + M7 两层指标体系 | 质量分 29%，非法流转自动拦截 |
| `case3_urban_12345_attribution.py` | 城市 12345 工单归因 | M4 跨域复用：加法拆解→决策树（街道×诉求）→**辛普森悖论规避** | 全市解决率升但新城街道恶化被结构效应掩盖 |
| `anomaly_attribution_demo.py` | IPV 下跌基础演示 | M4：乘法拆解 + 比率下钻 + 决策树 + CCP 剪枝对比 | 剪枝前后路径对比 |

**跨域验证**：同一套 M4 代码，电商 / 城市治理 / 交通 / 环保 / 公交 / 物价 六大领域 **零修改复用**，只需替换输入数据。

---

## 四、多因子协同与跨域诊断

单张微卡只能发现"是什么出了问题"，多因子组合才能揭示"为什么会这样"——这是从孤立的单点诊断跃迁到**城市运行状态的整体感知**。

### 4.1 因子组合的涌现效应

| 因子组合 | 单卡各自归因（盲区） | 组合后涌现诊断 | 协同部门 |
|---------|-------------------|--------------|---------|
| 路口拥堵↑ + PM2.5↑ | "信号配时问题" / "尾气排放超标" | **交通系统性拥堵**：怠速排放推高污染，根因在路网而非单路口 | 交管科 + 环保科 |
| 菜价↑ + 工单↑ | "猪肉涨价周期" / "物业管理问题" | **民生成本传导**：物价上涨 → 居民投诉渠道转移 → 非物价类诉求激增 | 市场监管 + 街道办 |
| 工单↑ + 公交准点↓ + 路口拥堵↑ | 各自孤立归因 | **片区基础设施老化**：三症状指向同一地理区域，根因是路网陈旧 | 住建局 + 交通局 |
| PM2.5↑ + 公交准点↓ + 菜价↑ | 各自孤立归因 | **季节性复合压力**：供暖燃煤 + 出行困难 + 物流成本三重叠加 | 多部门联合响应 |

**原理**：单因子 `additive_contribution()` 告诉你在各自维度内的占比，但不知道跨维度的因果关系。M7 `IndicatorSystem.link()` 建立跨域血缘后，当多个下游因子同时异动，系统可以沿 `upstream` 链路反向追溯，定位共同上游根因。

### 4.2 三级归因与综合调度

```
微卡层（case4–8）          因子组合层（M7 关联）           城市大脑层（M6 八横四纵）
─────────────────        ──────────────────           ─────────────────────
 单路口拥堵归因卡 ─┐
 单片区 PM2.5 卡 ─┤
 单线路准点率卡 ──┼──→  M7 link 跨域关联  ──→  M6 统一门户调度
 单菜场菜价卡   ─┤        │                      │
 单社区工单卡   ─┘        │                      │
                          ▼                      ▼
                    "片区基础设施老化"      ┌──────────────┐
                    "民生成本传导"           │ 交管科 ↕ 环保科 │
                    "交通系统性拥堵"         │ 住建局 ↕ 公交科 │
                    "季节性复合压力"         │ 市监局 ↕ 街道办 │
                                            └──────────────┘
                                                   ↓
                                         跨部门联合派单 / 综合调度
```

### 4.3 实现路径

**Step 1 — 微卡因子注册（M7）**：

```python
from indicator_system import IndicatorSystem, Indicator, IndicatorKind, ValueLevel

city = IndicatorSystem()
# 五个微场景指标全部注册为 MONITOR（不可控外部因素）
city.register(Indicator("中山路-拥堵指数",   IndicatorKind.MONITOR, [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN]))
city.register(Indicator("城北站-PM2.5",      IndicatorKind.MONITOR, [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN]))
city.register(Indicator("602路-准点率",      IndicatorKind.PROCESS, [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN, ValueLevel.IMPROVE]))
city.register(Indicator("幸福里-菜价指数",    IndicatorKind.MONITOR, [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN]))
city.register(Indicator("幸福里-工单量",      IndicatorKind.MONITOR, [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN]))
```

**Step 2 — 构建片区级复合指标（M7 link）**：

```python
# 交通子系统
city.register(Indicator("片区交通健康度", IndicatorKind.PROCESS, [ValueLevel.EXPLAIN, ValueLevel.IMPROVE]))
city.link("片区交通健康度", "中山路-拥堵指数")
city.link("片区交通健康度", "602路-准点率")
# 当拥堵↑ + 准点↓ 同时告警 → 自动关联到"交通系统性拥堵" → 交管科+公交科联合响应

# 环境子系统
city.register(Indicator("片区环境健康度", IndicatorKind.PROCESS, [ValueLevel.EXPLAIN, ValueLevel.IMPROVE]))
city.link("片区环境健康度", "城北站-PM2.5")
# PM2.5↑ 且上游"交通健康度"也告警 → 排除独立排放事件，确认交通源

# 民生子系统
city.register(Indicator("片区民生压力指数", IndicatorKind.PROCESS, [ValueLevel.EXPLAIN, ValueLevel.IMPROVE]))
city.link("片区民生压力指数", "幸福里-菜价指数")
city.link("片区民生压力指数", "幸福里-工单量")
# 菜价↑ + 工单↑ → "民生成本传导" → 市场监管+街道办联合

# 城市顶层（RESULT）
city.register(Indicator("城市宜居指数", IndicatorKind.RESULT, [ValueLevel.DESCRIBE, ValueLevel.EXPLAIN, ValueLevel.PREDICT]))
city.link("城市宜居指数", "片区交通健康度")
city.link("城市宜居指数", "片区环境健康度")
city.link("城市宜居指数", "片区民生压力指数")
```

**Step 3 — 跨部门调度（M6）**：

```python
from governance import DigitalResourceRegistry, ComponentMarket

reg = DigitalResourceRegistry()
market = ComponentMarket()

# 部门能力注册到总账本（谁有能力处理什么问题）
reg.register("交管科-信号配时",   "service", {"触发条件": "拥堵指数↑", "协同": "公交科"})
reg.register("环保科-排放核查",   "service", {"触发条件": "PM2.5↑",    "协同": "交管科"})
reg.register("市监局-价格巡检",   "service", {"触发条件": "菜价指数↑",  "协同": "街道办"})
reg.register("住建局-路网评估",   "service", {"触发条件": "交通+空气+工单 三因子联动↑"})

# 归因卡模板注册到组件超市（一地创新，多地复用）
market.publish("城市微场景归因卡模板")  # case4-8 的模板可被任意点位复制
market.reuse("城市微场景归因卡模板")    # 全市 200 个路口 / 50 个菜场 / 100 条线路 直接复用
```

### 4.4 L2 组合层实现（可运行）

以上四个小节的逻辑已封装为两个可运行的 Python 模块：

| 模块 | 角色 | 核心功能 |
|------|------|---------|
| `scenarios.py` | L1→L2 适配层 | 5 个 `scenario_*_card()` 函数，每个接受原始 DATA + 共享坐标(zone/org/domain)，返回统一 `ScenarioCard` |
| `combine.py` | L2 组合引擎 | `MultiCardCombiner` 聚合+检测+协调单；6 条可扩展综合征规则；单入口 `summarize(cards)` |

```bash
# L1 场景适配器自检（5 张微卡 → 统一 ScenarioCard）
python src/data_mechanisms/scenarios.py

# L2 组合层自检（5 张卡 → 签名聚合 → 3 条综合征命中 → 3 张协调单）
python src/data_mechanisms/combine.py
```

**验证结果**：
- 签名聚合：城北片区 3/3 卡恶化(交通+环保+公交)、幸福里 2/2(社区治理+物价)
- 综合征命中：`[CRITICAL] 交通系统性拥堵`、`[WARNING] 交通-公交协同恶化`、`[WARNING] 民生成本传导`
- 协调单自动指派：交管科+环保科 / 交管科+公交运营科 / 市场监管所+街道办

### 4.5 从归因到闭环

```
监测（微卡因子）→ 检测（阈值告警）→ 诊断（M4 单卡归因）
    → 关联（M7 跨域组合）→ 调度（M6 部门指派）→ 处置（派单建议卡）
    → 反馈（处置结果回写微卡因子值）→ 下一周期监测
```

**三个机制的协同分工**：M4 解决"怎么看"（单指标异动的根因在哪），M7 解决"怎么关联"（多因子组合反映了什么系统性问题），M6 解决"谁去干"（跨部门如何协同调度）。三条机制闭环运转，构成 "一网联办 + 综合协调 + 综合调度" 的完整技术底座。

---

## 五、目录结构

```
Data-Analysis/
├── README.md
├── pyproject.toml
├── LICENSE (MIT)
├── requirements.txt
├── skill/                              # opencode AI skill
│   ├── SKILL.md                        # 技能入口：场景路由 + 代码示例 + 反模式清单
│   └── references/                     # 补充参考（机制详解）
├── docs/                               # 6 份源文档解读
├── mechanisms/                         # 7 个机制规格（含 Mermaid 流程图）
├── src/data_mechanisms/                # Python 参考实现（纯标准库）
│   ├── anomaly_attribution.py          # M4 ★ 异动归因引擎
│   ├── diagnostic_layer_adapter.py     # 诊断层适配器（M1+M7+M4 薄壳）
│   ├── scenarios.py                    # L1 场景适配器（5 微卡 + 共享坐标）
│   ├── combine.py                      # L2 组合引擎（签名聚合 + 综合征检测 + 协调单）
│   ├── indicator_system.py             # M7 指标体系
│   ├── master_data.py                  # M1 主数据 + 质量检查
│   ├── governance.py                   # M2/M3/M5/M6 治理/分析/资产/资源
│   └── __init__.py
├── examples/                           # 实景用例（均可直接运行）
│   ├── case1_gmv_attribution.py        # 电商 GMV 归因
│   ├── case2_quality_indicator.py      # 数据质量 + 指标体系
│   ├── case3_urban_12345_attribution.py # 城市级 12345 工单归因
│   ├── case4_community_card.py         # 社区级工单归因卡
│   ├── case5_intersection_congestion.py # 路口拥堵归因卡
│   ├── case6_pm25_air_quality.py       # PM2.5 空气质量归因卡
│   ├── case7_bus_punctuality.py        # 公交准点率归因卡
│   ├── case8_market_price.py           # 菜场菜价归因卡
│   └── anomaly_attribution_demo.py     # 基础演示
└── tests/                              # pytest 测试套件
```

---

## 六、快速开始

```bash
# 安装为可编辑包（推荐）
pip install -e .

# 运行实景用例
python examples/case1_gmv_attribution.py
python examples/case2_quality_indicator.py
python examples/case3_urban_12345_attribution.py

# 运行诊断层适配器内置演示（M1→M7→M4 全链路贯通）
python src/data_mechanisms/diagnostic_layer_adapter.py

# 运行 L1 场景适配器（5 微卡 → 统一 ScenarioCard）
python src/data_mechanisms/scenarios.py

# 运行 L2 组合引擎（签名聚合 + 综合征检测 + 一网统办协调单）
python src/data_mechanisms/combine.py

# 运行测试套件
pip install -e ".[dev]"
pytest
```

---

## 七、设计原则（跨文档共识）

1. **MECE 可量化**：指标拆解相互独立、完全穷尽，贡献率之和恒等于总变动
2. **闭环运营**：治理与资产不是一次性项目，所有机制均支持回退/反馈
3. **标准先行**：标准是跨组织、跨部门、跨系统集成的唯一基础
4. **先规划后建设**：快速见效、急用先建、整体规划、标杆对标
5. **组件化复用**：沉淀共性能力，一地创新、多地复用
6. **签名聚合→综合征检测**：单卡回答"谁在恶化"，多卡组合回答"为什么系统性地恶化"——按 zone/org/domain 共享坐标聚合后匹配规则库

---

## 八、说明

- 本仓库所有**机制规格**以 `mechanisms/` 为准；**解读**以 `docs/` 为准；**可运行参考实现**以 `src/` 为准。
- 参考实现用于**演示机制逻辑**，生产落地需结合具体数据平台（如 DataWorks、数仓、实时计算引擎）做工程化封装。
- M4 异动归因引擎模型表现（F1=91.9%, Precision=100%, Recall=85%）来自源文档模拟测试，实际效果取决于数据质量与维度覆盖度。
- 所有脚本使用**纯 Python 标准库**，零第三方依赖。

---

## 九、更新日志

| 版本 | 日期 | 变更 |
|------|------|------|
| v1.3 | 2026-08-31 | 工程化完善与渲染升级：① 修复 SKILL.md 中 `scripts/` 路径引用为 `src/data_mechanisms/`；② `IndicatorSystem` 新增 `get_indicator()` 公开方法，消除外部对 `_indicators` 私有属性的直接访问；③ 新增 `tests/test_diagnostic_layer.py`（7 项）覆盖诊断层适配器 M1→M7→M4 全链路；④ 新增 `tests/test_combine.py`（12 项）覆盖聚合/综合征检测/协调单/自定义规则；⑤ 新增 `.github/workflows/ci.yml`，支持 Python 3.9~3.12 自动化测试；⑥ 测试套件从 42 项增至 59 项；⑦ README 渲染优化：补充目录结构、快速开始命令、机制清单表格、实景案例表格、多因子协同架构图、L2 实现路径代码示例 |
| v1.2 | 2026-07-24 | 工程化修复：CCP 后剪枝、五性校验补齐、反馈回路、类型标注修正、测试套件 |
| v1.1 | 2026-07-23 | 对照源文档优化：补充集成方式、下钻案例、政策引用等 |
| v1.0 | 2026-07-23 | 初始版本：6 份文档解读 + 7 个机制规格 + Python 参考实现 |
