import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np

def plot_dashboard(eq_df, metrics, out_path, title_suffix=""):
    df = eq_df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["ret"] = df["equity"].pct_change().fillna(0.0)
    if "position" not in df.columns:
        df["position"] = ""
    df["position"] = df["position"].fillna("")
    
    cagr = metrics.get("cagr", 0.0)
    mdd = metrics.get("max_drawdown", 0.0)

    peak = df["equity"].cummax()
    dd = df["equity"] / peak - 1.0
    
    plt.rcParams["axes.spines.top"] = False
    plt.rcParams["axes.spines.right"] = False
    
    # Increase figure height to give more room for positions
    # Limit max height to avoid "Image size too large" error
    # Matplotlib aggressive limit is 2^16 pixels. 
    # With 100dpi, 655 inches is max. 
    # But let's keep it reasonable, max 50 inches.
    
    # Calculate dynamic height based on n_assets
    # Base height 10, plus 0.2 per asset?
    all_assets_count = 0
    # Pre-calculate asset count to determine figure size
    temp_assets = set()
    for p_str in df["position"]:
        if p_str:
            temp_assets.update([x.strip() for x in str(p_str).split(',') if x.strip()])
    all_assets_count = len(temp_assets)
    
    dynamic_height = 10 + all_assets_count * 0.2
    final_height = min(dynamic_height, 50) # Cap at 50 inches
    
    fig = plt.figure(figsize=(10, final_height))
    # Adjust height ratios: give last subplot more space (0.6 -> 1.0)
    # The last subplot gets the dynamic extra space
    # Ratios need to be relative. 
    # Top 3 plots take fixed space approx 5 inches.
    # Bottom plot takes rest.
    # Ratios: [2.5, 1.2, 1.2, rest]
    # Sum of top 3 ratios = 4.9.
    # Rest ratio = (final_height - 5) / 1 approx?
    # Let's just use a large ratio for the last one if height is large
    last_ratio = max(1.0, (final_height - 6) * 0.8)
    
    gs = fig.add_gridspec(4, 1, height_ratios=[2.5, 1.2, 1.2, last_ratio], hspace=0.4)
    
    # Ax1: Equity
    ax1 = fig.add_subplot(gs[0, 0])
    ax1.plot(df["date"], df["equity"], color="#1f77b4", linewidth=2.2)
    
    t = f"Backtest Dashboard {title_suffix}\nCAGR: {cagr:.2%} | Max Drawdown: {mdd:.2%}"
    ax1.set_title(t, fontsize=14, fontweight='bold', pad=15)
    ax1.set_ylabel("Equity")
    ax1.grid(True, alpha=0.25)
    
    # Ax2: Drawdown
    ax2 = fig.add_subplot(gs[1, 0], sharex=ax1)
    ax2.fill_between(df["date"], dd, 0, color="#d62728", alpha=0.3)
    ax2.plot(df["date"], dd, color="#d62728", linewidth=1.5)
    ax2.set_ylabel("Drawdown")
    ax2.grid(True, alpha=0.25)
    
    # Ax3: Daily Returns
    ax3 = fig.add_subplot(gs[2, 0], sharex=ax1)
    ax3.bar(df["date"], df["ret"], color=["#10b981" if r>=0 else "#ef4444" for r in df["ret"]], width=0.8)
    ax3.set_ylabel("Daily Return")
    ax3.grid(True, alpha=0.2)
    
    # Ax4: Standard Gantt Chart (Aligned with HTML Report)
    ax4 = fig.add_subplot(gs[3, 0], sharex=ax1)
    
    # Parse all positions
    all_assets = set()
    pos_data = [] # List of sets
    
    for p_str in df["position"]:
        if not p_str:
            pos_data.append(set())
            continue
        # Split by comma
        assets = [x.strip() for x in str(p_str).split(',') if x.strip()]
        all_assets.update(assets)
        pos_data.append(set(assets))
        
    sorted_assets = sorted(list(all_assets))
    n_assets = len(sorted_assets)
    
    if n_assets > 0:
        # Determine segments for each asset
        dates_arr = df["date"].values
        
        # Y axis: 0 to n_assets
        ax4.set_ylim(-0.5, n_assets - 0.5)
        ax4.set_yticks(range(n_assets))
        
        # Dynamic font size for Y labels
        # More aggressive scaling
        fontsize = 9
        if n_assets > 8: fontsize = 8
        if n_assets > 12: fontsize = 7
        if n_assets > 15: fontsize = 6
        if n_assets > 20: fontsize = 5
        ax4.set_yticklabels(sorted_assets, fontsize=fontsize)
        
        for i, asset in enumerate(sorted_assets):
            # Find segments
            is_held = False
            start_idx = -1
            segments = []
            
            for d_idx, day_set in enumerate(pos_data):
                held_today = asset in day_set
                if held_today and not is_held:
                    is_held = True
                    start_idx = d_idx
                elif not held_today and is_held:
                    is_held = False
                    end_idx = d_idx
                    segments.append((dates_arr[start_idx], dates_arr[end_idx-1]))
            
            if is_held:
                segments.append((dates_arr[start_idx], dates_arr[-1]))
                
            # Plot segments
            for start_d, end_d in segments:
                md_start = mdates.date2num(start_d)
                md_end = mdates.date2num(end_d + np.timedelta64(1, 'D'))
                width = md_end - md_start
                
                # Draw bar
                ax4.barh(i, width, left=md_start, height=0.6, align='center', 
                         color='#fbbf24', edgecolor='#d97706', linewidth=0.5, alpha=0.9)

        ax4.grid(True, axis='x', alpha=0.2)
        ax4.set_ylabel("Holdings", fontsize=9)
    else:
        ax4.text(0.5, 0.5, "No Positions", ha='center', va='center')
        ax4.set_yticks([])

    ax4.spines['left'].set_visible(False)
    ax4.spines['left'].set_visible(False)
    ax4.spines['bottom'].set_visible(False)
    ax4.tick_params(axis='x', which='both', bottom=True, top=False, labelbottom=True)
    
    ax1.xaxis.set_major_formatter(mdates.DateFormatter('%m-%d'))
    fig.autofmt_xdate()
    
    # Ensure x-axis covers the full range including the last position bar width
    # Last data date
    if len(df) > 0:
        last_date = df["date"].iloc[-1]
        first_date = df["date"].iloc[0]
        # Add padding: 2 days
        ax1.set_xlim(first_date - pd.Timedelta(days=1), last_date + pd.Timedelta(days=2))

    fig.tight_layout()
    try:
        fig.savefig(out_path, dpi=150) # Removed bbox_inches="tight" which can cause giant images on outliers
    except Exception as e:
        print(f"Error saving figure: {e}")
        # Try simplified save
        fig.savefig(out_path)
        
    plt.close(fig)
