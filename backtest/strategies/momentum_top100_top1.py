import pandas as pd
from backtest.strategies.base import Strategy

"""
Strategy: Momentum Rotation Top100 Top1 (Top100 选 1)

Description:
    此策略旨在从 Top100 候选池中捕捉短期动量最强的资产。
    它继承自 MomentumTop20Top1Strategy，但搜索范围扩大到市值排名前100的标的。

Logic:
    1. **Rank (排名)**:
       - 计算 Top100 候选标的的 N日动量 (默认13日)。
       - 选取动量最大的 Top1 标的。

    2. **Entry (开仓)**:
       - 如果当前空仓。
       - 且 Top1 标的的价格 > MA_slow (默认20日均线) * 1.001 (突破确认)。
       - 则全仓买入 Top1。

    3. **Exit (平仓/换仓)**:
       - 如果当前持仓。
       - 且持有时间 >= min_hold_days (默认3天)。
       - 且满足以下任一条件：
         a. **Rank Loss**: 当前持仓不再是 Top1 (发现了更强的标的)。
         b. **Trend Loss**: 当前价格 < MA_fast (默认4日均线) * 0.999 (短期趋势破坏)。
       - 则卖出当前持仓。

Parameters:
    - CANDIDATE_POOL = "top100"
    - HOLD_COUNT = 1
"""

class MomentumTop100Top1Strategy(Strategy):
    # Configuration Constants
    CANDIDATE_POOL = "top100"
    HOLD_COUNT = 1

    def __init__(self, name="momentum_top100_top1", min_hold_days=3, mom_window=13, ma_fast=4, ma_slow=20):
        super().__init__(name)
        self.min_hold_days = min_hold_days
        self.mom_window = mom_window
        self.ma_fast = ma_fast
        self.ma_slow = ma_slow
        self.candidate_pool = self.CANDIDATE_POOL

    def _rolling_mean(self, series, window):
        if len(series) < window:
            return float("nan")
        return series.rolling(window=window).mean().iloc[-1]

    def _momentum(self, series, lag):
        if len(series) <= lag:
            return float("nan")
        return series.iloc[-1] / series.iloc[-1-lag] - 1.0

    def next(self, date, panel, candidates, context):
        position_id = context.get("position_id")
        entry_date = context.get("entry_date")
        
        hist = panel.loc[:date]
        if len(hist) < max(self.mom_window, self.ma_slow) + 1:
            return "hold", None, "insufficient history", {}

        day_prices = hist.iloc[-1]
        
        # Rank candidates (candidates is Top100)
        ranked = []
        for aid in candidates:
            if aid not in hist.columns:
                continue
            s = hist[aid]
            v = self._momentum(s, self.mom_window)
            p = day_prices.get(aid, float("nan"))
            if pd.notna(v) and pd.notna(p):
                ranked.append((aid, v))
        
        ranked.sort(key=lambda x: x[1], reverse=True)
        top1 = ranked[0][0] if ranked else None
        
        rank_info = {"ranks": ranked}

        if position_id is None:
            # Try Open
            if top1 is not None:
                p = day_prices.get(top1, float("nan"))
                s = hist[top1]
                ma20 = self._rolling_mean(s, self.ma_slow)
                
                if pd.notna(p) and pd.notna(ma20) and p > ma20 * 1.001:
                    return "buy", top1, "open_condition_met", rank_info
        else:
            # Try Close
            can_exit = (date - entry_date).days >= self.min_hold_days
            
            p = day_prices.get(position_id, float("nan"))
            s = hist[position_id]
            ma4 = self._rolling_mean(s, self.ma_fast)
            
            exit_rank = False
            if top1 is not None and top1 != position_id:
                exit_rank = True
            
            exit_ma = pd.notna(p) and pd.notna(ma4) and p < ma4 * 0.999
            
            if can_exit and (exit_rank or exit_ma):
                return "sell", position_id, "exit_condition_met", rank_info
        
        return "hold", None, None, rank_info
