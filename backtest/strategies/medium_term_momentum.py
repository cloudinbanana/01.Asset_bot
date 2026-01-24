import pandas as pd
from backtest.strategies.base import Strategy

class MediumTermMomentumStrategy(Strategy):
    def __init__(self, name="medium_term_momentum", min_hold_days=1, mom_window=10):
        super().__init__(name)
        self.min_hold_days = min_hold_days
        self.mom_window = mom_window

    def _momentum(self, series, lag):
        if len(series) <= lag:
            return float("nan")
        return series.iloc[-1] / series.iloc[-1-lag] - 1.0

    def next(self, date, panel, top20_candidates, context):
        position_id = context.get("position_id")
        entry_date = context.get("entry_date")
        
        hist = panel.loc[:date]
        # We need at least window + 1 data points to calc momentum
        if len(hist) < self.mom_window + 1:
            return "hold", None, "insufficient history", {}

        day_prices = hist.iloc[-1]
        
        # Rank candidates based on 10-day momentum
        ranked = []
        for aid in top20_candidates:
            s = hist[aid]
            v = self._momentum(s, self.mom_window)
            p = day_prices.get(aid, float("nan"))
            if pd.notna(v) and pd.notna(p):
                ranked.append((aid, v))
        
        ranked.sort(key=lambda x: x[1], reverse=True)
        
        # Top 1 candidate
        top1 = ranked[0][0] if ranked else None
        top1_mom = ranked[0][1] if ranked else float("-inf")
        
        # Prepare rank info for output
        rank_info = {"ranks": ranked}

        if position_id is None:
            # Try Open
            # Condition: Top 1 and Momentum > 0%
            if top1 is not None:
                if top1_mom > 0.0:
                    return "buy", top1, "open_condition_met", rank_info
        else:
            # Try Close
            can_exit = (date - entry_date).days >= self.min_hold_days
            
            # Exit conditions:
            # 1. Not Top 1 anymore
            # 2. Momentum < 0% (Stop loss / Trend reversal)
            
            # Current holding momentum
            s = hist[position_id]
            curr_mom = self._momentum(s, self.mom_window)
            if pd.isna(curr_mom):
                 # Data missing, maybe force close or hold? Let's hold if we can't decide, or sell if no price.
                 # If price exists but history missing (unlikely if we opened), hold.
                 # If price missing, loop in engine handles it usually? 
                 # Let's assume valid price if engine calls us.
                 pass

            exit_rank = False
            if top1 is not None and top1 != position_id:
                exit_rank = True
            
            exit_mom = (curr_mom < 0.0)
            
            if can_exit and (exit_rank or exit_mom):
                return "sell", position_id, "exit_condition_met", rank_info
        
        return "hold", None, None, rank_info
