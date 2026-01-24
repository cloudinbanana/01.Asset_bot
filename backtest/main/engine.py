import os
import re
import datetime
import pandas as pd
import numpy as np

def project_root():
    # backtest/main/engine.py -> backtest/main -> backtest -> root
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def data_dir():
    return os.path.join(project_root(), "data")

def results_dir():
    return os.path.join(project_root(), "backtest", "results")

def ensure_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass

def parse_date_from_filename(name):
    m = re.match(r"(\d{4}-\d{2}-\d{2})_assets_by_market_cap\.xlsx$", name)
    if not m:
        return None
    try:
        return datetime.date.fromisoformat(m.group(1))
    except Exception:
        return None

def list_daily_files(d_dir):
    files = []
    if not os.path.exists(d_dir):
        return files
    for fn in os.listdir(d_dir):
        if fn.endswith("_assets_by_market_cap.xlsx"):
            d = parse_date_from_filename(fn)
            if d:
                files.append((d, os.path.join(d_dir, fn)))
    files.sort(key=lambda x: x[0])
    return files

def to_float_price(x):
    if pd.isna(x):
        return float("nan")
    s = str(x)
    s = s.replace(",", "")
    m = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", s)
    if not m:
        return float("nan")
    try:
        return float(m.group(0))
    except Exception:
        return float("nan")

def read_daily(path):
    df = pd.read_excel(path)
    cols = [c for c in ["Name","Ticker","Market Cap","Price","Change","Country"] if c in df.columns]
    df = df[cols].copy()
    df["id"] = df.apply(lambda r: (str(r["Ticker"]).strip() if pd.notna(r.get("Ticker")) and str(r.get("Ticker")).strip() else str(r["Name"]).strip()), axis=1)
    df["Price_f"] = df["Price"].apply(to_float_price)
    
    # Extract Top20 and Top100
    top20_ids = df["id"].head(20).tolist()
    top100_ids = df["id"].head(100).tolist()
    
    prices = dict(zip(df["id"].tolist(), df["Price_f"].tolist()))
    return top20_ids, top100_ids, prices

def build_panel(d_dir):
    files = list_daily_files(d_dir)
    dates = [d for d, _ in files]
    all_ids = set()
    per_day_prices = []
    top20_map = {}
    top100_map = {}
    
    for d, p in files:
        top20, top100, prices = read_daily(p)
        top20_map[d] = top20
        top100_map[d] = top100
        per_day_prices.append(prices)
        all_ids.update(prices.keys())
    ids = sorted(all_ids)
    data = []
    for prices in per_day_prices:
        row = [prices.get(i, float("nan")) for i in ids]
        data.append(row)
    panel = pd.DataFrame(data, index=pd.to_datetime(dates), columns=ids)
    return panel, top20_map, top100_map

def run_backtest_engine(strategy):
    d_dir = data_dir()
    panel, top20_map, top100_map = build_panel(d_dir)
    
    dates = list(panel.index)
    equity = []
    cash = 1.0
    
    context = {
        "position_id": None,
        "position_side": None, # "long" or "short"
        "entry_date": None,
        "last_price": None,
        "cash": 1.0
    }
    
    trades = []
    
    for i, dt in enumerate(dates):
        # Update cash value if holding
        pid = context["position_id"]
        side = context.get("position_side", "long")
        if pid:
            curr_p = panel.loc[dt, pid]
            last_p = context["last_price"]
            if pd.notna(curr_p) and pd.notna(last_p):
                if side == "short":
                    # Short return: (Entry - Current) / Entry ? No, daily return.
                    # Daily return: (Last - Current) / Last
                    # Multiplier: 1 + (Last - Current) / Last = 1 + 1 - Current/Last = 2 - Current/Last
                    r = 2.0 - (curr_p / last_p)
                else:
                    # Long return
                    r = curr_p / last_p
                
                context["cash"] *= r
                context["last_price"] = curr_p
        
        # Ask strategy
        candidates = top20_map.get(dt.date(), [])
        if hasattr(strategy, "candidate_pool") and strategy.candidate_pool == "top100":
            candidates = top100_map.get(dt.date(), [])
        elif "top100" in strategy.name.lower():
            candidates = top100_map.get(dt.date(), [])
            
        res = strategy.next(dt, panel, candidates, context)
        if len(res) == 4:
            action, target, reason, info = res
        else:
            action, target, reason = res
            info = {}
        
        # Capture ranks from info if available
        if "ranks" in info:
            # ranks is list of (id, score)
            # Update top20_map to reflect this sorted order for this date
            # We store as "ID(Score)" or just ID but ordered
            sorted_ids = [f"{r[0]}({r[1]:.4f})" for r in info["ranks"]]
            if sorted_ids:
                # Update the map that was used
                if "top100" in strategy.name.lower() or (hasattr(strategy, "candidate_pool") and strategy.candidate_pool == "top100"):
                    top100_map[dt.date()] = sorted_ids
                    # Also update top20 map for compatibility with plot/report if needed?
                    # Actually plot uses top20_map logic sometimes? No, plot uses pos_str from equity df.
                    # But engine sorting logic for 'position' string uses top20_map.
                    # We should ensure 'position' string sorting uses the correct map.
                    # Let's update top20_map too just in case, with top 20 of sorted
                    top20_map[dt.date()] = sorted_ids[:20]
                else:
                    top20_map[dt.date()] = sorted_ids
        
        if action == "buy" and context["position_id"] is None:
            # Execute Buy (Long)
            p = panel.loc[dt, target]
            context["position_id"] = target
            context["position_side"] = "long"
            context["entry_date"] = dt
            context["last_price"] = p
            
        elif action == "short" and context["position_id"] is None:
            # Execute Short
            p = panel.loc[dt, target]
            context["position_id"] = target
            context["position_side"] = "short"
            context["entry_date"] = dt
            context["last_price"] = p
        
        elif action == "sell" and context["position_id"] == target:
            # Execute Sell (Close Position)
            p = panel.loc[dt, target]
            entry_p = panel.loc[context["entry_date"], target]
            side = context.get("position_side", "long")
            
            if side == "short":
                ret = 1.0 - (p / entry_p)
            else:
                ret = (p / entry_p) - 1.0
            
            trades.append({
                "asset": target,
                "side": side,
                "entry_date": context["entry_date"].date(),
                "entry_price": float(entry_p),
                "exit_date": dt.date(),
                "exit_price": float(p),
                "days": (dt - context["entry_date"]).days,
                "ret": float(ret)
            })
            
            context["position_id"] = None
            context["position_side"] = None
            context["entry_date"] = None
            context["last_price"] = None
            
        equity.append({
            "date": dt.date(), 
            "equity": context["cash"], 
            "position": context["position_id"] if context["position_id"] else ""
        })
        
    # Force close at end
    if context["position_id"] is not None:
        dt = dates[-1]
        target = context["position_id"]
        p = panel.loc[dt, target]
        entry_p = panel.loc[context["entry_date"], target]
        trades.append({
            "asset": target,
            "entry_date": context["entry_date"].date(),
            "entry_price": float(entry_p),
            "exit_date": dt.date(),
            "exit_price": float(p),
            "days": (dt - context["entry_date"]).days,
            "ret": float(p / entry_p - 1.0)
        })

    return pd.DataFrame(equity), pd.DataFrame(trades), top20_map

def run_backtest_multi_engine(strategy):
    """
    Engine for multi-position strategies.
    Strategy.next() must return:
        action: "rebalance"
        target: list of asset_ids to hold (e.g. ["A", "B", "C"])
        reason: str
        info: dict (optional, containing 'ranks')
    """
    d_dir = data_dir()
    panel, top20_map, top100_map = build_panel(d_dir)
    
    dates = list(panel.index)
    equity = []
    
    cash = 1.0
    # holdings: { id: {'shares': float, 'entry_price': float} }
    holdings = {} 
    
    trades_log = []
    
    # Check strategy side
    strategy_side = getattr(strategy, "side", "long")
    
    for i, dt in enumerate(dates):
        # 1. Mark to Market
        # Update current total equity
        port_value = 0.0
        for aid, info in holdings.items():
            shares = info['shares']
            entry_p = info['entry_price']
            curr_p = panel.loc[dt, aid]
            
            if pd.notna(curr_p):
                if strategy_side == "short":
                    # Short Value = Initial Capital + PnL
                    # Initial = shares * entry_p
                    # PnL = shares * (entry_p - curr_p)
                    # Current Value = shares * entry_p + shares * (entry_p - curr_p)
                    #               = shares * (2 * entry_p - curr_p)
                    val = shares * (2 * entry_p - curr_p)
                    # Protect against negative value (bankruptcy on single asset)
                    val = max(0.0, val)
                else:
                    val = shares * curr_p
                port_value += val
            else:
                # If price missing, use last known value (entry cost) as fallback
                # Or assume 0. Let's use entry cost to be safe.
                if strategy_side == "short":
                    port_value += shares * entry_p
                else:
                    port_value += shares * entry_p
                    
        total_equity = cash + port_value
        
        # 2. Ask Strategy
        candidates = top20_map.get(dt.date(), [])
        if hasattr(strategy, "candidate_pool") and strategy.candidate_pool == "top100":
            candidates = top100_map.get(dt.date(), [])
        elif "top100" in strategy.name.lower():
            candidates = top100_map.get(dt.date(), [])
        
        # Prepare context for strategy (read-only view)
        # We can pass current holdings list
        context = {
            "positions": list(holdings.keys()),
            "equity": total_equity,
            "cash": cash
        }
        
        res = strategy.next(dt, panel, candidates, context)
        if len(res) == 4:
            action, target_list, reason, info = res
        else:
            action, target_list, reason = res
            info = {}
            
        # Capture ranks
        if "ranks" in info:
            sorted_ids = [f"{r[0]}({r[1]:.4f})" for r in info["ranks"]]
            if sorted_ids:
                top20_map[dt.date()] = sorted_ids
        
        # 3. Execute Rebalance if needed
        if action == "rebalance":
            # target_list is the desired set of assets.
            # Logic:
            # - Sell assets NOT in target_list.
            # - Identify new assets to Buy (in target_list but not held).
            # - Re-weighting? 
            #   Simple approach: Equal weight for all targets.
            #   If we hold A,B and target is A,C (Top3 but maybe only 2 valid).
            #   Sell B. Buy C. Rebalance A?
            #   Let's implement: Sell all non-targets. Then re-distribute cash + kept_assets_value to equal weights.
            
            # A. Sell removals
            current_held = list(holdings.keys())
            for aid in current_held:
                if aid not in target_list:
                    # Sell
                    p = panel.loc[dt, aid]
                    if pd.notna(p):
                        info = holdings.pop(aid)
                        shares = info['shares']
                        entry_p = info['entry_price']
                        
                        if strategy_side == "short":
                            # Exit Short
                            # Cash returned = Initial + PnL
                            # = shares * (2*entry_p - p)
                            proceeds = shares * (2 * entry_p - p)
                        else:
                            # Exit Long
                            proceeds = shares * p
                            
                        cash += proceeds
                        
                        # Record trade (Exit)
                        trades_log.append({
                            "date": dt.date(),
                            "asset": aid,
                            "side": "cover" if strategy_side == "short" else "sell",
                            "price": float(p),
                            "value": float(proceeds)
                        })
            
            # B. Buy New Targets (Simplified: No Rebalancing of existing)
            # Allocate available cash equally among new targets
            new_targets = [aid for aid in target_list if aid not in holdings]
            n_new = len(new_targets)
            
            if n_new > 0 and cash > 0:
                amount_per_asset = cash / n_new
                for aid in new_targets:
                    p = panel.loc[dt, aid]
                    if pd.notna(p) and p > 0:
                        shares = amount_per_asset / p
                        holdings[aid] = {'shares': shares, 'entry_price': p}
                        
                        trades_log.append({
                            "date": dt.date(),
                            "asset": aid,
                            "side": "short" if strategy_side == "short" else "buy",
                            "price": float(p),
                            "value": float(amount_per_asset)
                        })
                
                # Cash is used up (approximately)
                cash = 0.0
            
            else:
                # Target is empty, sell all done in step A. Cash is 100%.
                pass

        # Update equity record
        # Calc final value after trades
        end_port_val = 0.0
        for aid, info in holdings.items():
            shares = info['shares']
            entry_p = info['entry_price']
            p = panel.loc[dt, aid]
            if pd.notna(p):
                if strategy_side == "short":
                    val = shares * (2 * entry_p - p)
                else:
                    val = shares * p
                end_port_val += max(0.0, val)
        final_equity = cash + end_port_val
        
        # Sort holdings by rank for display
        # We can look up rank in top20_map[dt.date()] which might have been updated by strategy
        # top20_map values are like "ID(Score)" or "ID"
        current_held_ids = list(holdings.keys())
        
        # Try to find ranks
        day_ranks = []
        
        # Determine which map to use for sorting
        use_map = top20_map
        if "top100" in strategy.name.lower() or (hasattr(strategy, "candidate_pool") and strategy.candidate_pool == "top100"):
            use_map = top100_map
            
        if dt.date() in use_map:
            # Parse top20 list to get order
            # format: ["A(0.9)", "B(0.8)", ...]
            t_list = use_map[dt.date()]
            # Create a dict mapping ID -> Rank Index (lower is better)
            rank_map = {}
            for idx, item in enumerate(t_list):
                # Extract ID
                clean_id = item.split('(')[0]
                rank_map[clean_id] = idx
            
            # Sort current held ids
            # If id not in rank_map (maybe fell out of top20), put at end
            current_held_ids.sort(key=lambda x: rank_map.get(x, 9999))
        else:
            # Fallback: simple sort
            current_held_ids.sort()

        pos_str = ",".join(current_held_ids)
        equity.append({
            "date": dt.date(),
            "equity": final_equity,
            "position": pos_str
        })

    # Close all at end
    dt = dates[-1]
    for aid, info in holdings.items():
        shares = info['shares']
        entry_p = info['entry_price']
        p = panel.loc[dt, aid]
        if pd.notna(p):
            if strategy_side == "short":
                val = shares * (2 * entry_p - p)
            else:
                val = shares * p
            
            trades_log.append({
                "date": dt.date(), 
                "asset": aid, 
                "side": "cover" if strategy_side == "short" else "sell", 
                "price": float(p), 
                "value": float(val)
            })
            
    # Process trades_log into DataFrame?
    # The existing compute_metrics expects 'ret' per trade.
    # With rebalancing, calculating per-trade return is complex (multiple buys/sells).
    # We will generate a simplified trades df, or just empty if metrics rely on it too much.
    # For now, let's just output executed trades.
    
    return pd.DataFrame(equity), pd.DataFrame(trades_log), top20_map


def compute_metrics(eq, trades):
    eq["date"] = pd.to_datetime(eq["date"])
    eq["ret"] = eq["equity"].pct_change().fillna(0.0)
    n = len(eq)
    if n <= 1:
        return {}
        
    total_ret = float(eq["equity"].iloc[-1] - 1.0)
    ann_factor = 252.0
    r_mean = float(eq["ret"].mean())
    r_std = float(eq["ret"].std())
    vol = r_std * ann_factor**0.5 if r_std > 0 else 0.0
    sharpe = (r_mean / r_std * ann_factor**0.5) if r_std > 0 else 0.0
    days = (eq["date"].iloc[-1] - eq["date"].iloc[0]).days
    years = max(1e-9, days / 365.0)
    cagr = float((eq["equity"].iloc[-1])**(1.0 / years) - 1.0)
    peak = eq["equity"].cummax()
    dd = eq["equity"] / peak - 1.0
    mdd = float(dd.min())
    exposure = float((eq["ret"] != 0).sum() / n)
    
    win_rate = 0.0
    avg_trade = 0.0
    trade_count = 0
    if not trades.empty and "ret" in trades.columns:
        win_rate = float((trades["ret"] > 0).mean())
        avg_trade = float(trades["ret"].mean())
        trade_count = int(len(trades))
    elif not trades.empty:
        # trades df from multi engine might not have 'ret' yet if we skipped complex calc
        # Let's try to calc ret if possible, or default to 0
        if "value" in trades.columns and "side" in trades.columns:
             # This is a log of executions, not round-trip trades.
             # Estimating win rate from executions is hard.
             trade_count = int(len(trades))
             win_rate = 0.0 # Placeholder
             avg_trade = 0.0 # Placeholder
        else:
             trade_count = int(len(trades))
        
    return {
        "total_return": total_ret,
        "cagr": cagr,
        "volatility": vol,
        "sharpe": sharpe,
        "max_drawdown": mdd,
        "exposure": exposure,
        "win_rate": win_rate,
        "avg_trade_ret": avg_trade,
        "trade_count": trade_count
    }
