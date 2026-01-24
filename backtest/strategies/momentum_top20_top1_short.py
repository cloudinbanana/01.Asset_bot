import pandas as pd
from backtest.strategies.base import Strategy

"""
Strategy: Momentum Rotation Top20 Top1 Short (Top20 选 1 做空)

Description:
    此策略是动量轮动策略的反向版本。
    旨在从 Top20 候选池中捕捉短期动量最弱（跌势最猛）的资产并做空。

Logic:
    1. **Rank (排名)**:
       - 计算 Top20 候选标的的 N日动量。
       - 选取动量**最小**（最弱）的 Top1 标的。

    2. **Entry (开仓 - 做空)**:
       - 如果当前空仓。
       - 且 Top1 弱势标的的价格 < MA_slow (默认20日均线) * 0.999 (跌破确认)。
       - 则全仓做空 (Short)。

    3. **Exit (平仓 - 买回)**:
       - 如果当前持仓 (Short)。
       - 且持有时间 >= min_hold_days。
       - 且满足以下任一条件：
         a. **Rank Loss**: 当前持仓不再是动量最弱的 Top1。
         b. **Trend Reversal**: 当前价格 > MA_fast (默认4日均线) * 1.001 (反弹确认)。
       - 则平仓 (Sell/Cover)。

Parameters:
    - CANDIDATE_POOL = "top20"
    - HOLD_COUNT = 1
"""

class MomentumTop20Top1ShortStrategy(Strategy):
    # Configuration Constants
    CANDIDATE_POOL = "top20"
    HOLD_COUNT = 1
    
    def __init__(self, name="momentum_top20_top1_short", min_hold_days=3, mom_window=13, ma_fast=4, ma_slow=20):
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
        
        # Rank candidates
        ranked = []
        for aid in candidates:
            s = hist[aid]
            v = self._momentum(s, self.mom_window)
            p = day_prices.get(aid, float("nan"))
            if pd.notna(v) and pd.notna(p):
                ranked.append((aid, v))
        
        # Reverse Sort: Smallest (Most Negative) Momentum First
        ranked.sort(key=lambda x: x[1], reverse=False)
        top1 = ranked[0][0] if ranked else None
        
        rank_info = {"ranks": ranked}

        if position_id is None:
            # Try Open Short
            if top1 is not None:
                p = day_prices.get(top1, float("nan"))
                s = hist[top1]
                ma20 = self._rolling_mean(s, self.ma_slow)
                
                # Condition: Price < MA20 * 0.999 (Breakdown)
                if pd.notna(p) and pd.notna(ma20) and p < ma20 * 0.999:
                    return "short", top1, "short_condition_met", rank_info
        else:
            # Try Close (Cover)
            can_exit = (date - entry_date).days >= self.min_hold_days
            
            p = day_prices.get(position_id, float("nan"))
            s = hist[position_id]
            ma4 = self._rolling_mean(s, self.ma_fast)
            
            exit_rank = False
            if top1 is not None and top1 != position_id:
                exit_rank = True
            
            # Condition: Price > MA4 * 1.001 (Bounce/Reversal)
            exit_ma = pd.notna(p) and pd.notna(ma4) and p > ma4 * 1.001
            
            if can_exit and (exit_rank or exit_ma):
                return "sell", position_id, "cover_condition_met", rank_info
        
        return "hold", None, None, rank_info
