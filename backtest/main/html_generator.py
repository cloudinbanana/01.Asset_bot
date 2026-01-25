import json
import pandas as pd
import numpy as np

def calculate_yearly_stats(equity_df, trades_df):
    if equity_df is None or equity_df.empty: return pd.DataFrame()
    
    df = equity_df.copy()
    df['date'] = pd.to_datetime(df['date'])
    df['year'] = df['date'].dt.year
    df['pct_change'] = df['equity'].pct_change()
    
    stats = []
    for year, group in df.groupby('year'):
        year_ret = (1 + group['pct_change'].fillna(0)).prod() - 1
        
        # Trades in this year
        count = 0
        win_rate = 0
        avg_hold = 0
        
        if not trades_df.empty:
            t_df = trades_df.copy()
            # Standard trade log (with exit_date)
            if 'exit_date' in t_df.columns:
                t_df['exit_date'] = pd.to_datetime(t_df['exit_date'])
                year_trades = t_df[t_df['exit_date'].dt.year == year]
                count = len(year_trades)
                win_count = sum(1 for _, t in year_trades.iterrows() if t.get('ret', 0) > 0)
                win_rate = win_count / count if count > 0 else 0
                avg_hold = year_trades['days'].mean() if count > 0 and 'days' in year_trades.columns else 0
            
            # Standard trade log (with entry_date but no exit_date? rare)
            elif 'entry_date' in t_df.columns:
                t_df['entry_date'] = pd.to_datetime(t_df['entry_date'])
                year_trades = t_df[t_df['entry_date'].dt.year == year]
                count = len(year_trades)
                win_count = sum(1 for _, t in year_trades.iterrows() if t.get('ret', 0) > 0)
                win_rate = win_count / count if count > 0 else 0
                avg_hold = year_trades['days'].mean() if count > 0 and 'days' in year_trades.columns else 0
                
            # Transaction log (date, side, etc)
            elif 'date' in t_df.columns and 'side' in t_df.columns:
                t_df['date'] = pd.to_datetime(t_df['date'])
                # Count "sell" or "cover" as exits/completed trades for rough stats
                year_trades = t_df[(t_df['date'].dt.year == year) & (t_df['side'].isin(['sell', 'cover']))]
                count = len(year_trades)
                # Cannot calc win_rate/avg_hold easily from raw log
                win_rate = 0
                avg_hold = 0
        
        stats.append({
            '年度': year,
            '次数': count,
            '胜率': f"{win_rate:.2%}",
            '收益率': f"{year_ret:.2%}",
            '平均持仓': f"{avg_hold:.1f}"
        })
        
    stats_df = pd.DataFrame(stats).sort_values('年度', ascending=False)
    return stats_df

def calculate_asset_stats_from_transactions(trades_df):
    """
    Process transaction log (date, asset, side, price, value) to calculate asset stats
    using FIFO matching logic.
    """
    if trades_df is None or trades_df.empty: return pd.DataFrame()
    
    df = trades_df.copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date')
    
    trades = []
    
    # Process each asset
    for code, group in df.groupby('asset'):
        # Queue for buy transactions: list of dicts {price, date, value, qty}
        # Assuming value = price * qty (approx) or just tracking value directly
        # Since we don't have qty, we assume value is the position size.
        # FIFO matching on 'value' might be tricky if partial fills, but let's assume simple matching
        # or just match buy/sell pairs sequentially.
        
        buys = []
        
        for _, row in group.iterrows():
            side = row['side']
            price = float(row['price'])
            value = float(row['value'])
            date = row['date']
            
            if side in ['buy', 'short']: # Open position
                buys.append({
                    'price': price,
                    'date': date,
                    'value': value
                })
            elif side in ['sell', 'cover']: # Close position
                if buys:
                    # Pop the earliest buy (FIFO)
                    buy_tx = buys.pop(0)
                    
                    buy_price = buy_tx['price']
                    buy_date = buy_tx['date']
                    buy_value = buy_tx['value']
                    
                    # Calculate stats for this trade
                    # Return: (sell_price - buy_price) / buy_price
                    # Direction matters: 
                    # If it was buy -> sell: (sell - buy) / buy
                    # If it was short -> cover: (short - cover) / short (approx)
                    # But assuming 'buy'/'sell' for now as momentum strategy usually does long only or rotates.
                    
                    if buy_price > 0:
                        ret = (price - buy_price) / buy_price
                    else:
                        ret = 0
                        
                    # Contribution to equity: change in value
                    # Note: value in log is usually the position value at that time.
                    # profit = sell_value - buy_value (roughly, if fully closed)
                    # This assumes 'value' tracks the same quantity's worth.
                    profit_contribution = value - buy_value
                    
                    hold_days = (date - buy_date).days
                    
                    trades.append({
                        'code': code,
                        'ret': ret,
                        'profit': profit_contribution,
                        'days': hold_days
                    })
                    
    # Now aggregate stats
    if not trades:
        return pd.DataFrame()
        
    trades_data = pd.DataFrame(trades)
    
    raw_stats = []
    for code, group in trades_data.groupby('code'):
        count = len(group)
        win_count = len(group[group['ret'] > 0])
        win_rate = win_count / count if count > 0 else 0
        
        wins = group[group['ret'] > 0]['ret']
        losses = group[group['ret'] <= 0]['ret']
        avg_win = wins.mean() if len(wins) > 0 else 0
        avg_loss = abs(losses.mean()) if len(losses) > 0 else 0
        pl_ratio = avg_win / avg_loss if avg_loss > 0 else float('inf') if avg_win > 0 else 0
        
        avg_hold = group['days'].mean()
        
        # Total contribution: sum of profit contributions (since these are absolute value changes)
        # Or prod of (1+ret) if we want compound return?
        # Usually "contribution" means how much it added to the portfolio.
        # Simple sum of 'profit' (which is sell_val - buy_val) is decent for "net p&l contribution"
        # relative to initial capital=1.
        total_contribution = group['profit'].sum()
        
        raw_stats.append({
            'code': code,
            'raw_contrib': total_contribution,
            'count': count,
            'win_rate': win_rate,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'pl_ratio': pl_ratio,
            'avg_hold': avg_hold
        })
        
    # Sort
    raw_stats.sort(key=lambda x: x['raw_contrib'], reverse=True)
    
    # Format
    final_stats = []
    for item in raw_stats:
        final_stats.append({
            '品种': item['code'],
            '收益贡献': f"{item['raw_contrib']:.2%}", # Display as % of initial capital
            '次数': item['count'],
            '胜率': f"{item['win_rate']:.2%}",
            '平均盈利': f"{item['avg_win']:.2%}",
            '平均亏损': f"{item['avg_loss']:.2%}",
            '盈亏比': f"{item['pl_ratio']:.2f}",
            '平均持仓': f"{item['avg_hold']:.1f}"
        })
        
    return pd.DataFrame(final_stats)

def calculate_asset_stats(trades_df):
    if trades_df is None or trades_df.empty: return pd.DataFrame()
    
    # Check if we have necessary columns for asset stats
    if 'ret' not in trades_df.columns:
        # Check if it's a transaction log format
        if 'date' in trades_df.columns and 'side' in trades_df.columns:
            # Process transaction log to infer trades
            return calculate_asset_stats_from_transactions(trades_df)
        return pd.DataFrame()
    
    stats = []
    for code, group in trades_df.groupby('asset'):
        count = len(group)
        win_count = len(group[group['ret'] > 0])
        win_rate = win_count / count if count > 0 else 0
        
        wins = group[group['ret'] > 0]['ret']
        losses = group[group['ret'] <= 0]['ret']
        avg_win = wins.mean() if len(wins) > 0 else 0
        avg_loss = abs(losses.mean()) if len(losses) > 0 else 0
        pl_ratio = avg_win / avg_loss if avg_loss > 0 else float('inf') if avg_win > 0 else 0
        
        avg_hold = group['days'].mean() if 'days' in group.columns else 0
        total_contribution = (1 + group['ret']).prod() - 1
        
        # Format percentages
        win_rate_str = f"{win_rate:.2%}"
        total_contribution_str = f"{total_contribution:.2%}"
        avg_win_str = f"{avg_win:.2%}"
        avg_loss_str = f"{avg_loss:.2%}"
        
        stats.append({
            '品种': code,
            '收益贡献': total_contribution_str,
            '次数': count,
            '胜率': win_rate_str,
            '平均盈利': avg_win_str,
            '平均亏损': avg_loss_str,
            '盈亏比': f"{pl_ratio:.2f}",
            '平均持仓': f"{avg_hold:.1f}"
        })
        
    # Sort by raw total contribution (need to recalc or store raw value for sorting)
    # To keep it simple, we sort by '次数' or just return as is, or we store raw values for sorting first
    
    # Let's re-do the list to include raw values for sorting
    raw_stats = []
    for code, group in trades_df.groupby('asset'):
        count = len(group)
        win_count = len(group[group['ret'] > 0])
        win_rate = win_count / count if count > 0 else 0
        
        wins = group[group['ret'] > 0]['ret']
        losses = group[group['ret'] <= 0]['ret']
        avg_win = wins.mean() if len(wins) > 0 else 0
        avg_loss = abs(losses.mean()) if len(losses) > 0 else 0
        pl_ratio = avg_win / avg_loss if avg_loss > 0 else float('inf') if avg_win > 0 else 0
        
        avg_hold = group['days'].mean() if 'days' in group.columns else 0
        total_contribution = (1 + group['ret']).prod() - 1
        
        raw_stats.append({
            'code': code,
            'raw_contrib': total_contribution,
            'count': count,
            'win_rate': win_rate,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'pl_ratio': pl_ratio,
            'avg_hold': avg_hold
        })
        
    # Sort
    raw_stats.sort(key=lambda x: x['raw_contrib'], reverse=True)
    
    # Format
    final_stats = []
    for item in raw_stats:
        final_stats.append({
            '品种': item['code'],
            '收益贡献': f"{item['raw_contrib']:.2%}",
            '次数': item['count'],
            '胜率': f"{item['win_rate']:.2%}",
            '平均盈利': f"{item['avg_win']:.2%}",
            '平均亏损': f"{item['avg_loss']:.2%}",
            '盈亏比': f"{item['pl_ratio']:.2f}",
            '平均持仓': f"{item['avg_hold']:.1f}"
        })
        
    return pd.DataFrame(final_stats)

def calculate_drawdown_stats(equity_df):
    if equity_df is None or equity_df.empty: return pd.DataFrame()
    
    df = equity_df.copy()
    df['date'] = pd.to_datetime(df['date'])
    equity = df['equity']
    dates = df['date']
    
    peak_date = dates.iloc[0]
    peak_val = equity.iloc[0]
    
    current_dd_start = None
    current_min_dd = 0
    current_min_date = None
    
    periods = []
    
    for i in range(len(equity)):
        val = equity.iloc[i]
        date = dates.iloc[i]
        
        if val >= peak_val:
            if current_dd_start is not None:
                periods.append({
                    '前高时间': peak_date,
                    '收复时间': date,
                    '回撤底部': current_min_date,
                    '回撤率': current_min_dd,
                    '下降天数': (current_min_date - peak_date).days,
                    '回升天数': (date - current_min_date).days,
                    '总天数': (date - peak_date).days
                })
                current_dd_start = None
                current_min_dd = 0
            
            peak_val = val
            peak_date = date
        else:
            dd = val / peak_val - 1
            if current_dd_start is None:
                current_dd_start = date
            
            if dd < current_min_dd:
                current_min_dd = dd
                current_min_date = date
    
    if current_dd_start is not None:
         periods.append({
            '前高时间': peak_date,
            '收复时间': '未收复',
            '回撤底部': current_min_date,
            '回撤率': f"{current_min_dd:.2%}",
            '下降天数': (current_min_date - peak_date).days if current_min_date else 0,
            '回升天数': (dates.iloc[-1] - current_min_date).days if current_min_date else 0,
            '总天数': (dates.iloc[-1] - peak_date).days
        })
        
    stats_df = pd.DataFrame(periods)
    # Convert string percentage back to float for sorting if needed, or just sort before formatting
    # But since we format on the fly, let's just assume periods is small and we can sort manually or 
    # better: keep raw value for sorting.
    
    # Re-do with raw value for sorting
    periods_raw = []
    
    # ... Wait, the previous logic was accumulating into `periods` list directly.
    # To fix sorting properly, let's separate calculation and formatting.
    
    # Let's revert the in-loop formatting and do it at the end.
    pass 

# Redefine calculate_drawdown_stats to be cleaner
def calculate_drawdown_stats(equity_df):
    if equity_df is None or equity_df.empty: return pd.DataFrame()
    
    df = equity_df.copy()
    df['date'] = pd.to_datetime(df['date'])
    equity = df['equity']
    dates = df['date']
    
    peak_date = dates.iloc[0]
    peak_val = equity.iloc[0]
    
    current_dd_start = None
    current_min_dd = 0
    current_min_date = None
    
    periods = []
    
    for i in range(len(equity)):
        val = equity.iloc[i]
        date = dates.iloc[i]
        
        if val >= peak_val:
            if current_dd_start is not None:
                periods.append({
                    'peak_date': peak_date,
                    'recover_date': date,
                    'bottom_date': current_min_date,
                    'dd': current_min_dd,
                    'drop_days': (current_min_date - peak_date).days,
                    'recover_days': (date - current_min_date).days,
                    'total_days': (date - peak_date).days
                })
                current_dd_start = None
                current_min_dd = 0
            
            peak_val = val
            peak_date = date
        else:
            dd = val / peak_val - 1
            if current_dd_start is None:
                current_dd_start = date
            
            if dd < current_min_dd:
                current_min_dd = dd
                current_min_date = date
    
    if current_dd_start is not None:
         periods.append({
            'peak_date': peak_date,
            'recover_date': '未收复',
            'bottom_date': current_min_date,
            'dd': current_min_dd,
            'drop_days': (current_min_date - peak_date).days if current_min_date else 0,
            'recover_days': (dates.iloc[-1] - current_min_date).days if current_min_date else 0,
            'total_days': (dates.iloc[-1] - peak_date).days
        })
        
    # Sort by drawdown (ascending because negative)
    periods.sort(key=lambda x: x['dd'])
    top5 = periods[:5]
    
    final_stats = []
    for p in top5:
        final_stats.append({
            '前高时间': p['peak_date'],
            '收复时间': p['recover_date'],
            '回撤底部': p['bottom_date'],
            '回撤率': f"{p['dd']:.2%}",
            '下降天数': p['drop_days'],
            '回升天数': p['recover_days'],
            '总天数': p['total_days']
        })
        
    return pd.DataFrame(final_stats)

def get_recent_trades(trades_df, n=10):
    if trades_df is None or trades_df.empty: return pd.DataFrame()
    recent = trades_df.tail(n).copy()
    data = []
    
    # Check if standard format
    if 'entry_date' in recent.columns:
        for _, t in recent.iterrows():
            ret = t.get('ret', 0)
            color = "#d93025" if ret > 0 else "#1e8e3e" if ret < 0 else "black"
            ret_str = f"<span style='color:{color}; font-weight:bold'>{ret:.2%}</span>"
            
            data.append({
                '买入时间': t.get('entry_date'),
                '卖出时间': t.get('exit_date'),
                '品种': t.get('asset'),
                '持仓天数': t.get('days'),
                '买入价格': f"{t.get('entry_price', 0):.2f}",
                '卖出价格': f"{t.get('exit_price', 0):.2f}",
                '收益率': ret_str
            })
        df = pd.DataFrame(data).sort_values('卖出时间', ascending=False)
        return df
    
    # Transaction Log format
    elif 'date' in recent.columns and 'side' in recent.columns:
        for _, t in recent.iterrows():
            # For transaction log, just show date, asset, side, price, value
            side = t.get('side', '')
            color = "#d93025" if side in ['sell', 'cover'] else "#1e8e3e" if side in ['buy', 'short'] else "black"
            
            data.append({
                '时间': t.get('date'),
                '品种': t.get('asset'),
                '方向': side,
                '价格': f"{t.get('price', 0):.2f}",
                '金额': f"{t.get('value', 0):.2f}"
            })
        df = pd.DataFrame(data).sort_values('时间', ascending=False)
        return df
        
    return pd.DataFrame()

def generate_html_report(equity_df, trades_df, metrics, strategy_name, out_path):
    # Filter equity_df to start from first position
    first_pos_idx = 0
    for i, p_str in enumerate(equity_df["position"]):
        if isinstance(p_str, str) and p_str.strip():
            first_pos_idx = i
            break
            
    if first_pos_idx > 0:
        # Keep a small buffer (e.g. 1 day)
        start_idx = max(0, first_pos_idx - 1)
        equity_df = equity_df.iloc[start_idx:].reset_index(drop=True)

    # 1. Prepare Data
    dates = equity_df["date"].astype(str).tolist()
    equity = equity_df["equity"].tolist()
    
    # Calculate Drawdown
    eq_series = equity_df["equity"]
    peak = eq_series.cummax()
    dd = (eq_series / peak - 1.0).tolist()
    
    # Process Positions for Gantt Chart
    # We need to transform the 'position' column (comma separated) into segments
    # Format: {name: 'Asset', itemStyle: {color: '...'}, segments: [[start_idx, end_idx], ...]}
    
    # Step 1: Parse all assets and their daily presence
    # pos_map: {asset: [bool_array_of_held_status]}
    all_assets = set()
    raw_pos_data = []
    
    for p_str in equity_df["position"]:
        if not isinstance(p_str, str) or not p_str:
            raw_pos_data.append(set())
            continue
        assets = [x.strip() for x in p_str.split(',') if x.strip()]
        all_assets.update(assets)
        raw_pos_data.append(set(assets))
        
    sorted_assets = sorted(list(all_assets))
    
    # Step 2: Build segments
    # ECharts Custom Series needs data items. 
    # Let's use a simplified approach: One series per asset? No, too many series.
    # Use Custom Series (Gantt).
    # Data item: [asset_index, start_date_index, end_date_index, asset_name]
    
    gantt_data = []
    
    for asset_idx, asset in enumerate(sorted_assets):
        is_held = False
        start_idx = -1
        
        for day_idx, day_set in enumerate(raw_pos_data):
            held_today = asset in day_set
            
            if held_today and not is_held:
                # Start of a segment
                is_held = True
                start_idx = day_idx
            elif not held_today and is_held:
                # End of a segment
                is_held = False
                end_idx = day_idx # Exclusive in visual logic usually, or inclusive? 
                # Let's say it ends at the start of this day (not held today).
                gantt_data.append([int(asset_idx), int(start_idx), int(end_idx), str(asset)])
        
        # If still held at end
        if is_held:
            gantt_data.append([int(asset_idx), int(start_idx), int(len(dates)), str(asset)])

    # Determine start index for zoom
    # Since we sliced the data, we start from 0
    zoom_start_idx = 0

    
    # Metrics to HTML cards
    metrics_html = ""
    for k, v in metrics.items():
        val = str(v)
        try:
            if isinstance(v, (float, np.floating)):
                 val = f"{v:.4f}"
            
            # Additional check for numpy types
            if hasattr(v, 'item'):
                v = v.item()
                
            if "return" in k or "cagr" in k or "drawdown" in k or "win" in k or "exposure" in k:
                 float_val = float(v)
                 val = f"{float_val:.2%}"
        except:
             pass
        
        # Format key for display
        display_key = k.replace('_', ' ').title()
        
        metrics_html += f"""
        <div class="metric-card">
            <div class="metric-label">{display_key}</div>
            <div class="metric-value">{val}</div>
        </div>
        """

    # Calculate detailed stats
    yearly_df = calculate_yearly_stats(equity_df, trades_df)
    asset_df = calculate_asset_stats(trades_df)
    dd_df = calculate_drawdown_stats(equity_df)
    trades_df_display = get_recent_trades(trades_df)
    
    def df_to_html_table(df):
        if df is None or df.empty:
            return "<p style='color:#666; font-style:italic'>暂无数据</p>"
        return df.to_html(classes='stats-table', index=False, escape=False, border=0)

    yearly_html = df_to_html_table(yearly_df)
    asset_html = df_to_html_table(asset_df)
    dd_html = df_to_html_table(dd_df)
    trades_html = df_to_html_table(trades_df_display)

    # JSONify data for JS
    # Convert numpy types to native types for JSON serialization
    try:
        dates = [str(d) for d in dates]
        equity = [float(x) if pd.notna(x) else 0.0 for x in equity]
        dd = [float(x) if pd.notna(x) else 0.0 for x in dd]
        
        # Ensure assets are strings
        sorted_assets = [str(x) for x in sorted_assets]
        
        # Clean Gantt data
        cleaned_gantt = []
        for item in gantt_data:
            # [asset_idx, start_idx, end_idx, asset_name]
            cleaned_gantt.append([int(item[0]), int(item[1]), int(item[2]), str(item[3])])
        
        dates_json = json.dumps(dates)
        equity_json = json.dumps(equity)
        dd_json = json.dumps(dd)
        gantt_data_json = json.dumps(cleaned_gantt)
        assets_json = json.dumps(sorted_assets)
        zoom_start = int(zoom_start_idx)
        zoom_percent_start = 0.0
        if len(dates) > 0:
            zoom_percent_start = float((zoom_start_idx / len(dates)) * 100)
    except Exception as e:
        print(f"JSON serialization error: {e}")
        raise
    
    html_content = f"""
<!DOCTYPE html>
<html style="height: 100%">
<head>
    <meta charset="utf-8">
    <title>Backtest Report - {strategy_name}</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    <style>
        body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; background-color: #f3f4f6; color: #333; }}
        .container {{ max_width: 1200px; margin: 0 auto; padding: 20px; }}
        .header {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); margin-bottom: 20px; display: flex; justify-content: center; align-items: center; }}
        .chart-container {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); height: 800px; margin-bottom: 20px; }}
        
        .section-title {{ font-size: 18px; font-weight: 600; margin: 30px 0 15px 0; color: #111; display: flex; align-items: center; }}
        .section-title::before {{ content: ''; display: block; width: 4px; height: 18px; background: #2563eb; margin-right: 10px; border-radius: 2px; }}
        
        .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(500px, 1fr)); gap: 20px; margin-bottom: 20px; }}
        .card {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); overflow-x: auto; }}
        
        .metrics-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 15px; margin-bottom: 20px; }}
        .metric-card {{ background: white; padding: 15px 20px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); display: flex; flex-direction: column; justify-content: center; }}
        .metric-label {{ font-size: 12px; color: #64748b; margin-bottom: 4px; text-transform: uppercase; letter-spacing: 0.5px; font-weight: 600; }}
        .metric-value {{ font-size: 20px; font-weight: 700; color: #0f172a; }}

        .stats-table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
        .stats-table th {{ text-align: left; padding: 12px 8px; background-color: #f8fafc; border-bottom: 2px solid #e2e8f0; color: #64748b; font-weight: 600; }}
        .stats-table td {{ padding: 10px 8px; border-bottom: 1px solid #f1f5f9; }}
        .stats-table tr:hover td {{ background-color: #f8fafc; }}
        
        h1 {{ margin: 0; font-size: 24px; color: #111; }}
        .tag {{ background: #e0f2fe; color: #0284c7; padding: 4px 12px; border-radius: 16px; font-size: 14px; font-weight: 500; }}
    </style>
</head>
<body style="height: 100%">
    <div class="container">
        <div class="header">
            <h1>{strategy_name} Strategy Report</h1>
        </div>
        
        <div id="main_chart" class="chart-container"></div>

        <div class="metrics-grid">
            {metrics_html}
        </div>
        
        <div class="stats-grid">
            <div class="card">
                <div class="section-title">年度表现</div>
                {yearly_html}
            </div>
            <div class="card">
                <div class="section-title">回撤分析 (Top 5)</div>
                {dd_html}
            </div>
        </div>
        
        <div class="stats-grid">
            <div class="card">
                <div class="section-title">品种表现</div>
                {asset_html}
            </div>
        </div>
        
        <div class="card">
            <div class="section-title">近期交易记录</div>
            {trades_html}
        </div>
        
        <div style="height: 40px;"></div>
    </div>

    <script type="text/javascript">
        var dom = document.getElementById("main_chart");
        var myChart = echarts.init(dom);
        
        var dates = {dates_json};
        var equity = {equity_json};
        var drawdown = {dd_json};
        var ganttData = {gantt_data_json};
        var assets = {assets_json};
        var zoomStartPct = {zoom_percent_start};
        
        // Helper to render Gantt items
        function renderGanttItem(params, api) {{
            var categoryIndex = api.value(0);
            var startIdx = api.value(1);
            var endIdx = api.value(2);
            
            var start = api.coord([startIdx, categoryIndex]);
            
            // Calculate width based on unit width to handle out-of-bounds end index safely
            var unitWidth = api.size([1, 0])[0];
            var width = (endIdx - startIdx) * unitWidth;
            
            var height = api.size([0, 1])[1] * 0.6;
            
            var rectShape = echarts.graphic.clipRectByRect({{
                x: start[0] - unitWidth / 2,
                y: start[1] - height / 2,
                width: width,
                height: height
            }}, {{
                x: params.coordSys.x,
                y: params.coordSys.y,
                width: params.coordSys.width,
                height: params.coordSys.height
            }});
            
            return rectShape && {{
                type: 'rect',
                transition: ['shape'],
                shape: rectShape,
                style: api.style({{
                    fill: '#fbbf24',
                    stroke: '#d97706',
                    lineWidth: 1
                }})
            }};
        }}

        var option = {{
            backgroundColor: '#fff',
            tooltip: {{
                trigger: 'axis',
                axisPointer: {{ type: 'cross', label: {{ backgroundColor: '#6a7985' }} }},
                backgroundColor: 'rgba(255, 255, 255, 0.95)',
                borderColor: '#e2e8f0',
                borderWidth: 1,
                textStyle: {{ color: '#333' }},
                formatter: function (params) {{
                    var date = params[0].axisValue;
                    var html = '<div style="font-weight:600; margin-bottom:5px; border-bottom:1px solid #eee; padding-bottom:5px;">' + date + '</div>';
                    
                    for(var i=0; i<params.length; i++) {{
                        var val = params[i].value;
                        if(params[i].seriesName === 'Equity') {{
                            html += '<div style="display:flex; justify-content:space-between; width:150px;"><span><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background-color:' + params[i].color + ';margin-right:5px;"></span>Equity</span><span style="font-weight:600">' + val.toFixed(4) + '</span></div>';
                        }}
                        if(params[i].seriesName === 'Drawdown') {{
                             html += '<div style="display:flex; justify-content:space-between; width:150px;"><span><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background-color:' + params[i].color + ';margin-right:5px;"></span>Drawdown</span><span style="font-weight:600; color:#dc2626">' + (val * 100).toFixed(2) + '%</span></div>';
                        }}
                    }}
                    return html;
                }}
            }},
            axisPointer: {{
                link: [{{ xAxisIndex: 'all' }}]
            }},
            toolbox: {{
                feature: {{
                    dataZoom: {{ yAxisIndex: 'none' }},
                    restore: {{}},
                    saveAsImage: {{ title: 'Save Image' }}
                }},
                top: 5,
                right: 20
            }},
            grid: [
                {{ left: '60', right: '40', height: '40%', top: '5%' }},     // Equity
                {{ left: '60', right: '40', height: '15%', top: '50%' }},    // Drawdown
                {{ left: '60', right: '40', height: '20%', top: '70%' }}     // Positions
            ],
            xAxis: [
                {{ 
                    type: 'category', 
                    data: dates, 
                    gridIndex: 0,
                    axisLabel: {{ show: false }},
                    axisTick: {{ show: false }},
                    axisLine: {{ lineStyle: {{ color: '#e2e8f0' }} }}
                }},
                {{ 
                    type: 'category', 
                    data: dates, 
                    gridIndex: 1,
                    axisLabel: {{ show: false }},
                    axisTick: {{ show: false }},
                    axisLine: {{ show: false }}
                }},
                {{ 
                    type: 'category', 
                    data: dates, 
                    gridIndex: 2,
                    axisLabel: {{ color: '#64748b' }},
                    axisLine: {{ lineStyle: {{ color: '#e2e8f0' }} }}
                }}
            ],
            yAxis: [
                {{ 
                    scale: true, 
                    gridIndex: 0, 
                    name: 'Equity', 
                    nameTextStyle: {{ color: '#64748b', padding: [0, 0, 0, 20] }},
                    splitLine: {{ show: true, lineStyle: {{ color: '#f1f5f9' }} }},
                    axisLabel: {{ color: '#64748b' }}
                }},
                {{ 
                    scale: true, 
                    gridIndex: 1, 
                    name: 'Drawdown',
                    nameTextStyle: {{ color: '#64748b', padding: [0, 0, 0, 20] }},
                    splitLine: {{ show: true, lineStyle: {{ color: '#f1f5f9' }} }},
                    axisLabel: {{ 
                        color: '#64748b',
                        formatter: function(value) {{ return (value * 100).toFixed(0) + '%'; }}
                    }}
                }},
                {{ 
                    type: 'category', 
                    data: assets, 
                    gridIndex: 2,
                    splitLine: {{ show: true, lineStyle: {{ color: '#f1f5f9' }} }},
                    axisTick: {{ show: false }},
                    axisLine: {{ show: false }},
                    axisLabel: {{ color: '#334155', width: 100, overflow: 'truncate' }}
                }}
            ],
            dataZoom: [
                {{
                    type: 'inside',
                    xAxisIndex: [0, 1, 2],
                    start: zoomStartPct,
                    end: 100
                }},
                {{
                    type: 'slider',
                    xAxisIndex: [0, 1, 2],
                    top: '96%',
                    height: '20px',
                    borderColor: 'transparent',
                    handleIcon: 'path://M10.7,11.9v-1.3H9.3v1.3c-4.9,0.3-8.8,4.4-8.8,9.4c0,5,3.9,9.1,8.8,9.4v1.3h1.3v-1.3c4.9-0.3,8.8-4.4,8.8-9.4C19.5,16.3,15.6,12.2,10.7,11.9z M13.3,24.4H6.7V23h6.6V24.4z M13.3,19.6H6.7v-1.4h6.6V19.6z',
                    handleSize: '80%',
                    handleStyle: {{
                        color: '#fff',
                        shadowBlur: 3,
                        shadowColor: 'rgba(0, 0, 0, 0.6)',
                        shadowOffsetX: 2,
                        shadowOffsetY: 2
                    }}
                }}
            ],
            series: [
                {{
                    name: 'Equity',
                    type: 'line',
                    data: equity,
                    xAxisIndex: 0,
                    yAxisIndex: 0,
                    itemStyle: {{ color: '#3b82f6' }},
                    showSymbol: false,
                    smooth: true,
                    lineStyle: {{ width: 2 }},
                    areaStyle: {{
                        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{{
                            offset: 0,
                            color: 'rgba(59, 130, 246, 0.3)'
                        }}, {{
                            offset: 1,
                            color: 'rgba(59, 130, 246, 0.01)'
                        }}])
                    }},
                    markPoint: {{
                        data: [
                            {{ type: 'max', name: 'Max' }},
                            {{ type: 'min', name: 'Min' }}
                        ],
                        label: {{ color: '#fff' }},
                        itemStyle: {{ color: '#2563eb' }}
                    }}
                }},
                {{
                    name: 'Drawdown',
                    type: 'line',
                    data: drawdown,
                    xAxisIndex: 1,
                    yAxisIndex: 1,
                    itemStyle: {{ color: '#ef4444' }},
                    showSymbol: false,
                    lineStyle: {{ width: 1 }},
                    areaStyle: {{ opacity: 0.2, color: '#ef4444' }}
                }},
                {{
                    name: 'Positions',
                    type: 'custom',
                    renderItem: renderGanttItem,
                    itemStyle: {{
                        opacity: 0.8
                    }},
                    encode: {{
                        x: [1],
                        y: 0
                    }},
                    xAxisIndex: 2,
                    yAxisIndex: 2,
                    data: ganttData
                }}
            ]
        }};

        myChart.setOption(option);
        window.addEventListener('resize', myChart.resize);
    </script>
</body>
</html>
    """
    
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    return out_path
