"""企业级数据处理机制参考实现包。

对应 mechanisms/ 中的 7 个机制：
  M1 主数据全生命周期管理      -> master_data
  M2 数据治理闭环(数据工厂)     -> governance
  M3 数据分析流程(CRISP-DM)     -> governance
  M4 异动归因·指标拆解引擎      -> anomaly_attribution
  M5 数据资产管理闭环          -> governance
  M6 数字资源一体化·八横四纵    -> governance
  M7 指标体系构建与运营        -> indicator_system
"""

from . import anomaly_attribution, governance, indicator_system, master_data, diagnostic_layer_adapter, scenarios, combine

__all__ = [
    "anomaly_attribution",
    "governance",
    "indicator_system",
    "master_data",
    "diagnostic_layer_adapter",
    "scenarios",
    "combine",
]
