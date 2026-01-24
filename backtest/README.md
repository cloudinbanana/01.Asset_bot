# 量化回测模块使用手册

本模块提供了一套基于每日资产市值数据的轻量级回测框架，支持策略扩展、自动绘图与报告推送。

## 目录结构

```
backtest/
├── main/               # 核心引擎
│   ├── engine.py       # 数据加载与回测执行逻辑
│   └── plot.py         # 仪表盘绘图逻辑
├── strategies/         # 策略库
│   ├── base.py         # 策略基类
│   └── momentum.py     # 动量轮动策略实现
├── results/            # 回测产出 (自动生成)
│   ├── backtest_dashboard_*.png
│   ├── backtest_metrics_*.csv
│   └── ...
├── run_backtest.py     # 回测入口脚本
└── send_report.py      # 报告发送脚本
```

## 快速开始

### 1. 运行回测

在项目根目录下执行：

```bash
# 运行默认策略 (momentum_rotation)
python backtest/run_backtest.py

# 运行指定策略 (需在 run_backtest.py 中注册)
python backtest/run_backtest.py --strategy momentum_rotation
```

运行成功后，结果将保存在 `backtest/results/` 目录下，文件名带有策略后缀。

### 2. 发送报告

将回测结果通过企业微信机器人发送：

```bash
# 发送默认策略报告
python backtest/send_report.py

# 发送指定策略报告
python backtest/send_report.py --strategy momentum_rotation
```

### 3. 自动化调度

本项目根目录下的 `runner.py` 已集成回测流程。在配置好 `RUN_TIMES` 后，它会在每个调度时点依次执行：
1. 抓取最新数据
2. 发送抓取状态通知
3. 运行回测 (`momentum_rotation`)
4. 发送回测仪表盘报告

## 如何添加新策略

1. **新建策略文件**：在 `backtest/strategies/` 下新建 Python 文件（例如 `my_strategy.py`）。
2. **继承基类**：
   ```python
   from .base import Strategy

   class MyStrategy(Strategy):
       def __init__(self):
           super().__init__("my_strategy_name")

       def next(self, date, panel, top20_candidates, context):
           # 实现你的交易逻辑
           # 返回: action('buy'/'sell'/'hold'), target_id, reason
           pass
   ```
3. **注册入口**：在 `backtest/run_backtest.py` 的 `run` 函数中添加该策略的实例化逻辑。
   ```python
   from backtest.strategies.my_strategy import MyStrategy
   
   def run(strategy_name):
       if strategy_name == "my_strategy_name":
           strategy = MyStrategy()
       # ...
   ```

## 输出文件说明

| 文件名 | 说明 |
|Data | |
| `backtest_dashboard_*.png` | 回测仪表盘（权益、回撤、日收益、持仓） |
| `backtest_metrics_*.csv` | 核心指标（年化、夏普、最大回撤等） |
| `backtest_equity_*.csv` | 每日权益与持仓记录 |
| `backtest_trades_*.csv` | 交易明细记录 |
| `daily_top20_*.csv` | 每日Top20标的快照 |

## 依赖

- pandas
- matplotlib
- numpy
- openpyxl (用于读取 Excel 数据源)
