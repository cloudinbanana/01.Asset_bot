import pandas as pd
from backtest.strategies.base import Strategy

"""
Strategy: Reversal Top100 Top10 RSI (Top100 选最弱10 RSI超卖 做多)

Description:
    此策略是反转策略的增强版。
    在 `reversal_top100_top10` 的基础上，增加了 RSI 超卖确认。
    
    逻辑：
    1. 选出动量最弱的标的。
    2. 确保处于长期下跌趋势 (Price < MA20)。
    3. 确保处于超卖状态 (RSI < 30)。
    4. 做多，博取反弹。

Logic:
    1. **Rank (排名)**:
       - 计算 Top100 候选标的的 N日动量。
       - 选取动量**最小**（最弱）的 Top10 标的。

    2. **Filter (过滤)**:
       - 动量必须 < 0 (确认为下跌)。
       - 价格必须 < 20日均线 (长期趋势向下，确认为超跌)。
       - **RSI(14) 必须 < 30** (确认为技术性超卖)。

    3. **Selection (选择)**:
       - 从通过过滤的候选者中，选取前 10 名。

    4. **Rebalance (调仓)**:
       - 严格持有选中的 Top10 (做多)。
       - 如果当前持仓不在新的弱势 Top10 中，则卖出。
       - 如果有空位且有新候选者，则买入。

Parameters:
    - CANDIDATE_POOL = "top100"
    - HOLD_COUNT = 10
"""

class ReversalTop100Top10RSIStrategy(Strategy):
    # Configuration Constants
    CANDIDATE_POOL = "top100"
    HOLD_COUNT = 10
    
    def __init__(self, name="reversal_top100_top10_rsi", min_hold_days=1, mom_window=10, top_n=10):
        super().__init__(name)
        self.min_hold_days = min_hold_days
        self.mom_window = mom_window
        self.top_n = top_n
        self.candidate_pool = self.CANDIDATE_POOL
        # side defaults to "long"

    def _momentum(self, series, lag):
        if len(series) <= lag:
            return float("nan")
        return series.iloc[-1] / series.iloc[-1-lag] - 1.0
    
    def _rolling_mean(self, series, window):
        if len(series) < window:
            return float("nan")
        return series.rolling(window=window).mean().iloc[-1]

    def _rsi(self, series, window=14):
        if len(series) < window + 1:
            return float("nan")
        delta = series.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
        
        # Avoid division by zero
        if loss.iloc[-1] == 0:
            return 100.0
            
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi.iloc[-1]

    def next(self, date, panel, candidates, context):
        current_positions = context.get("positions", [])
        
        hist = panel.loc[:date]
        # RSI needs at least window+1 (15 days) + safety
        if len(hist) < 20: 
            return "hold", None, "insufficient history", {}

        day_prices = hist.iloc[-1]
        
        # Rank candidates based on momentum
        ranked = []
        for aid in candidates:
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
                rsi_val = self._rsi(s, 14)
                
                # Price < MA20 (Downtrend) AND RSI < 30 (Oversold)
                if pd.notna(p) and pd.notna(ma20) and pd.notna(rsi_val):
                    if p < ma20 and rsi_val < 30:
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
