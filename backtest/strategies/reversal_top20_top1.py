import pandas as pd
from backtest.strategies.base import Strategy

"""
Strategy: Reversal Top20 Top1 (Top20 选最弱1 做多)

Description:
    反转策略。从 Top20 候选池中捕捉短期动量最弱（跌势最猛）的 1 个资产并做多，
    博取其超跌后的反弹收益。

Logic:
    1. **Rank (排名)**:
       - 计算 Top20 候选标的的 N日动量。
       - 选取动量**最小**（最弱）的 Top1 标的。

    2. **Filter (过滤)**:
       - 动量必须 < 0 (确认为下跌)。
       - 价格必须 < 20日均线 (长期趋势向下，确认为超跌)。

    3. **Selection (选择)**:
       - 从通过过滤的候选者中，选取前 1 名。

    4. **Rebalance (调仓)**:
       - 严格持有选中的 Top1 (做多)。
       - 如果当前持仓不在新的弱势 Top1 中，则卖出。
       - 如果有空位且有新候选者，则买入。

Parameters:
    - CANDIDATE_POOL = "top20"
    - HOLD_COUNT = 1
"""

class ReversalTop20Top1Strategy(Strategy):
    # Configuration Constants
    CANDIDATE_POOL = "top20"
    HOLD_COUNT = 1
    
    def __init__(self, name="reversal_top20_top1", min_hold_days=1, mom_window=10, top_n=1):
        super().__init__(name)
        self.min_hold_days = min_hold_days
        self.mom_window = mom_window
        self.top_n = top_n
        self.candidate_pool = self.CANDIDATE_POOL

    def _momentum(self, series, lag):
        if len(series) <= lag:
            return float("nan")
        return series.iloc[-1] / series.iloc[-1-lag] - 1.0
    
    def _rolling_mean(self, series, window):
        if len(series) < window:
            return float("nan")
        return series.rolling(window=window).mean().iloc[-1]

    def next(self, date, panel, candidates, context):
        current_positions = context.get("positions", [])
        
        hist = panel.loc[:date]
        if len(hist) < self.mom_window + 1:
            return "hold", None, "insufficient history", {}

        day_prices = hist.iloc[-1]
        
        # Rank candidates based on momentum
        ranked = []
        for aid in candidates:
            # candidates comes from Top20 map usually
            if aid not in hist.columns:
                continue
            s = hist[aid]
            v = self._momentum(s, self.mom_window)
            p = day_prices.get(aid, float("nan"))
            if pd.notna(v) and pd.notna(p):
                ranked.append((aid, v))
        
        # Reverse Sort: Smallest (Most Negative) Momentum First
        ranked.sort(key=lambda x: x[1], reverse=False)
        
        # Identify valid candidates (Top N + Filtering)
        valid_candidates = []
        for aid, mom in ranked:
            if mom < 0: # Negative Momentum
                s = hist[aid]
                ma20 = self._rolling_mean(s, 20)
                p = day_prices.get(aid, float("nan"))
                # Price < MA20 (Downtrend/Oversold context)
                if pd.notna(p) and pd.notna(ma20) and p < ma20:
                    valid_candidates.append(aid)
        
        # Select Top N from valid
        target_set = valid_candidates[:self.top_n]
        
        rank_info = {"ranks": ranked}
        
        current_set = set(current_positions)
        new_set = set(target_set)
        
        if current_set == new_set:
            return "hold", None, None, rank_info
        else:
            return "rebalance", target_set, "rank_change", rank_info
