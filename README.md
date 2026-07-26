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

## 四、目录结构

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
│   └── anomaly_attribution_demo.py     # 基础演示
└── tests/                              # pytest 测试套件
```

---

## 五、快速开始

```bash
# 安装为可编辑包（推荐）
pip install -e .

# 运行实景用例
python examples/case1_gmv_attribution.py
python examples/case2_quality_indicator.py
python examples/case3_urban_12345_attribution.py

# 运行诊断层适配器内置演示（M1→M7→M4 全链路贯通）
python src/data_mechanisms/diagnostic_layer_adapter.py

# 运行测试套件
pip install -e ".[dev]"
pytest
```

---

## 六、设计原则（跨文档共识）

1. **MECE 可量化**：指标拆解相互独立、完全穷尽，贡献率之和恒等于总变动
2. **闭环运营**：治理与资产不是一次性项目，所有机制均支持回退/反馈
3. **标准先行**：标准是跨组织、跨部门、跨系统集成的唯一基础
4. **先规划后建设**：快速见效、急用先建、整体规划、标杆对标
5. **组件化复用**：沉淀共性能力，一地创新、多地复用

---

## 七、说明

- 本仓库所有**机制规格**以 `mechanisms/` 为准；**解读**以 `docs/` 为准；**可运行参考实现**以 `src/` 为准。
- 参考实现用于**演示机制逻辑**，生产落地需结合具体数据平台（如 DataWorks、数仓、实时计算引擎）做工程化封装。
- M4 异动归因引擎模型表现（F1=91.9%, Precision=100%, Recall=85%）来自源文档模拟测试，实际效果取决于数据质量与维度覆盖度。
- 所有脚本使用**纯 Python 标准库**，零第三方依赖。

---

## 八、更新日志

| 版本 | 日期 | 变更 |
|------|------|------|
| v1.3 | 2026-07-26 | 诊断层适配器 + 实景用例扩展：① 新增 `diagnostic_layer_adapter.py`；② 新增 8 个实景用例（电商 GMV / 数据质量+指标 / 城市 12345 / 社区工单卡 / 路口拥堵 / PM2.5 空气 / 公交准点 / 菜场物价），形成城市微场景归因卡系列；③ 新增 `skill/` opencode AI 技能；④ README 重写为诊断层视角 |
| v1.2 | 2026-07-24 | 工程化修复：CCP 后剪枝、五性校验补齐、反馈回路、类型标注修正、测试套件 |
| v1.1 | 2026-07-23 | 对照源文档优化：补充集成方式、下钻案例、政策引用等 |
| v1.0 | 2026-07-23 | 初始版本：6 份文档解读 + 7 个机制规格 + Python 参考实现 |
