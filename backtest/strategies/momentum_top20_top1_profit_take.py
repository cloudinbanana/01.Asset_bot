import pandas as pd
import numpy as np
from backtest.strategies.base import Strategy

"""
Strategy: Momentum Rotation Top20 Top1 Profit Take (Top20 选 1 + 止盈)

Description:
    在原有 Top20 Top1 动量策略的基础上，增加了激进的止盈机制。
    旨在保护利润，避免在短期过度上涨后回撤。

Logic:
    1. **Rank & Entry**: (同原策略)
       - Top20 动量排名第一。
       - Price > MA20 * 1.001。

    2. **Exit (原策略)**:
       - 排名下降 (Rank Loss)。
       - 趋势破坏 (Price < MA4 * 0.999)。

    3. **Profit Take (新增止盈)**:
       即使未满足上述退出条件，如果出现以下情况，也强制卖出：
       a. **超买 (Overbought)**: RSI(14) > 85。
       b. **波动率异常 (High Volatility)**: 
          当前5日波动率 > 过去20日平均波动率 * 2.0。
          (意味着近期价格波动极其剧烈，风险加剧)。

Parameters:
    - CANDIDATE_POOL = "top20"
    - HOLD_COUNT = 1
"""

class MomentumTop20Top1ProfitTakeStrategy(Strategy):
    # Configuration Constants
    CANDIDATE_POOL = "top20"
    HOLD_COUNT = 1
    
    def __init__(self, name="momentum_top20_top1_profit_take", min_hold_days=3, mom_window=13, ma_fast=4, ma_slow=20):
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

    def _rsi(self, series, window=14):
        if len(series) < window + 1:
            return float("nan")
        delta = series.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
        
        if loss.iloc[-1] == 0:
            return 100.0
            
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi.iloc[-1]

    def _volatility_ratio(self, series, short_window=5, long_window=20):
        if len(series) < long_window + 1:
            return float("nan")
        
        # Calculate daily returns
        ret = series.pct_change()
        
        # Short term vol (std dev)
        short_vol = ret.rolling(window=short_window).std().iloc[-1]
        
        # Long term avg vol
        long_vol = ret.rolling(window=long_window).std().iloc[-1]
        
        if long_vol == 0:
            return 0.0
            
        return short_vol / long_vol

    def next(self, date, panel, candidates, context):
        position_id = context.get("position_id")
        entry_date = context.get("entry_date")
        
        hist = panel.loc[:date]
        if len(hist) < max(self.mom_window, self.ma_slow, 20) + 1:
            return "hold", None, "insufficient history", {}

        day_prices = hist.iloc[-1]
        
        # Rank candidates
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
            
            # 1. Standard Exit Conditions
            exit_rank = False
            if top1 is not None and top1 != position_id:
                exit_rank = True
            
            exit_ma = pd.notna(p) and pd.notna(ma4) and p < ma4 * 0.999
            
            # 2. Profit Take Conditions (New)
            rsi_val = self._rsi(s, 14)
            vol_ratio = self._volatility_ratio(s, 5, 20)
            
            is_overbought = pd.notna(rsi_val) and rsi_val > 85
            is_high_vol = pd.notna(vol_ratio) and vol_ratio > 2.0
            
            profit_take = is_overbought or is_high_vol
            
            if can_exit and (exit_rank or exit_ma or profit_take):
                reason = "exit_condition_met"
                if profit_take:
                    reason = "profit_take_vol_rsi"
                elif exit_rank:
                    reason = "rank_loss"
                elif exit_ma:
                    reason = "trend_loss"
                    
                return "sell", position_id, reason, rank_info
        
        return "hold", None, None, rank_info
