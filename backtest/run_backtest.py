import os
import sys
import argparse
import pandas as pd


# Configuration
# Options: "momentum_top20_top1", "momentum_top100_top1", "momentum_top20_top3", "medium_term_momentum"
DEFAULT_STRATEGY = "全球动量TOP20市值TOP1"


# Determine root directory
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir) # up one level from backtest/
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Try importing assuming 'backtest' is a package in python path
try:
    from backtest.main.engine import run_backtest_engine, run_backtest_multi_engine, compute_metrics, ensure_dir, results_dir
    from backtest.main.plot import plot_dashboard
    from backtest.main.html_generator import generate_html_report
    from backtest.strategies.base import Strategy
except ImportError:
    # If that fails, maybe we need to be more explicit if backtest is not treated as package correctly
    # Try importing directly from file paths (not recommended but fallback)
    # OR, ensure 'backtest' folder has __init__.py and we run from project_root
    
    # Let's try to add the 'backtest' directory itself to sys.path to allow imports like 'main.engine' 
    # BUT our code uses 'from backtest.main...' so we need the parent.
    
    # Debug print
    print(f"sys.path: {sys.path}")
    print(f"project_root: {project_root}")
    print(f"backtest init exists: {os.path.exists(os.path.join(project_root, 'backtest', '__init__.py'))}")
    raise

import importlib
import pkgutil
import inspect

def load_strategies():
    """
    Dynamically load all strategies from backtest/strategies directory.
    Returns a dict: {strategy_name: StrategyClass}
    """
    strategies = {}
    strategies_package = "backtest.strategies"
    strategies_path = os.path.join(project_root, "backtest", "strategies")
    
    if not os.path.exists(strategies_path):
        print(f"Warning: Strategies path not found: {strategies_path}")
        return strategies

    # Iterate over all modules in the strategies directory
    for _, name, _ in pkgutil.iter_modules([strategies_path]):
        if name == "base": continue # Skip base class module
        
        try:
            full_module_name = f"{strategies_package}.{name}"
            module = importlib.import_module(full_module_name)
            
            # Find classes that inherit from Strategy
            for name, obj in inspect.getmembers(module):
                if inspect.isclass(obj) and issubclass(obj, Strategy) and obj is not Strategy:
                    # Instantiate to get the default name
                    try:
                        instance = obj()
                        strategies[instance.name] = obj
                        # Also register backward compatible names if needed, or rely on instance.name
                        # We can also map class name or file name?
                        # Let's stick to instance.name as the key.
                    except Exception as e:
                        # Some strategies might need args in __init__, skip them or handle them?
                        # Our current strategies have defaults for all args.
                        pass
        except Exception as e:
            print(f"Failed to load strategy module {name}: {e}")
            
    return strategies


def run(strategy_name=None):
    if strategy_name is None:
        strategy_name = DEFAULT_STRATEGY
        
    # Select strategy
    available_strategies = load_strategies()
    
    # Backward compatibility mappings
    alias_map = {
        "momentum_rotation": "momentum_top20_top1",
        "momentum_top3": "momentum_top20_top3",
        "全球动量TOP20市值TOP1": "momentum_top20_top1",
        "全球动量TOP20市值TOP3": "momentum_top20_top3",
        "全球动量TOP100市值TOP1": "momentum_top100_top1",
        "全球动量TOP100市值TOP5": "momentum_top100_top5",
    }
    
    if strategy_name in alias_map:
        real_name = alias_map[strategy_name]
        print(f"Warning: '{strategy_name}' is deprecated. Using '{real_name}'.")
        strategy_name = real_name
        
    if strategy_name in available_strategies:
        strategy_class = available_strategies[strategy_name]
        strategy = strategy_class()
    else:
        print(f"Unknown strategy: {strategy_name}")
        print(f"Available strategies: {list(available_strategies.keys())}")
        return

    print(f"Running backtest for strategy: {strategy.name}")
    
    # Determine which engine to run based on HOLD_COUNT or strategy name
    is_multi_asset = False
    if hasattr(strategy, "HOLD_COUNT") and strategy.HOLD_COUNT > 1:
        is_multi_asset = True
    elif hasattr(strategy, "top_n") and strategy.top_n > 1:
        is_multi_asset = True
    elif strategy_name in ["momentum_top3", "momentum_top20_top3", "momentum_top100_top5"]:
        is_multi_asset = True
    elif strategy_name.startswith("reversal_"):
        # Reversal strategies use rebalance logic even for single asset
        is_multi_asset = True
        
    # Run
    if is_multi_asset:
        eq, trades, top20_map = run_backtest_multi_engine(strategy)
    else:
        eq, trades, top20_map = run_backtest_engine(strategy)
        
    metrics = compute_metrics(eq, trades)
    
    # Save results
    # Create strategy specific directory
    base_results_dir = results_dir()
    out_dir = os.path.join(base_results_dir, strategy.name)
    ensure_dir(out_dir)
    
    # Remove strategy suffix from filenames since they are now in their own folder
    # Or keep it? Keeping it is safer for manual file moving. Let's keep it but simplified.
    # Actually, "backtest_equity.csv" inside "momentum_top3" folder is clear enough.
    # Let's rename to simple names inside the folder.
    
    out_eq = os.path.join(out_dir, "backtest_equity.csv")
    out_tr = os.path.join(out_dir, "backtest_trades.csv")
    out_metrics = os.path.join(out_dir, "backtest_metrics.csv")
    out_dash = os.path.join(out_dir, "backtest_dashboard.png")
    out_html = os.path.join(out_dir, "backtest_report.html")
    out_top20 = os.path.join(out_dir, "daily_top20.csv")
    
    eq.to_csv(out_eq, index=False)
    trades.to_csv(out_tr, index=False)
    
    rows = [{"metric": k, "value": v} for k, v in metrics.items()]
    pd.DataFrame(rows).to_csv(out_metrics, index=False)
    
    # Export Top20
    t20_rows = []
    for d in sorted(top20_map.keys()):
        ids = top20_map[d]
        t20_rows.append({"date": d.isoformat(), "top20": ",".join(ids)})
    pd.DataFrame(t20_rows).to_csv(out_top20, index=False)
    
    # Generate Plots
    try:
        plot_dashboard(eq, metrics, out_dash, title_suffix=f"({strategy.name})")
        print(f"Dashboard: {out_dash}")
    except Exception as e:
        print(f"Plot failed: {e}")
        
    # Generate HTML Report
    try:
        generate_html_report(eq, trades, metrics, strategy.name, out_html)
        print(f"HTML Report: {out_html}")
    except Exception as e:
        print(f"HTML Report failed: {e}")

    print(out_eq)
    print(out_tr)
    print(out_metrics)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--strategy", default=DEFAULT_STRATEGY, help="Strategy name")
    args = parser.parse_args()
    run(args.strategy)

if __name__ == "__main__":
    main()
