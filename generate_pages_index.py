import os
import glob

def generate_index():
    root = os.path.dirname(os.path.abspath(__file__))
    results_dir = os.path.join(root, "backtest", "results")
    
    if not os.path.exists(results_dir):
        print("No results directory found.")
        return

    html_files = glob.glob(os.path.join(results_dir, "**", "backtest_report.html"), recursive=True)
    
    # Sort by strategy name (folder name)
    html_files.sort()
    
    links = []
    for f in html_files:
        # Get relative path from results_dir
        rel_path = os.path.relpath(f, results_dir)
        strategy_name = os.path.dirname(rel_path)
        links.append(f'<li><a href="{rel_path}">{strategy_name}</a></li>')
        
    html_content = f"""
<!DOCTYPE html>
<html>
<head>
    <title>Backtest Reports</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; max-width: 800px; margin: 40px auto; padding: 0 20px; line-height: 1.6; }}
        h1 {{ color: #333; border-bottom: 2px solid #eee; padding-bottom: 10px; }}
        ul {{ list-style-type: none; padding: 0; }}
        li {{ margin: 10px 0; padding: 10px; background: #f8f9fa; border-radius: 6px; transition: background 0.2s; }}
        li:hover {{ background: #e9ecef; }}
        a {{ text-decoration: none; color: #0066cc; font-weight: 500; font-size: 18px; display: block; }}
        .footer {{ margin-top: 40px; color: #666; font-size: 14px; text-align: center; }}
    </style>
</head>
<body>
    <h1>Strategy Backtest Reports</h1>
    <ul>
        {"".join(links)}
    </ul>
    <div class="footer">
        Generated on {os.environ.get('GITHUB_RUN_ID', 'Local')}
    </div>
</body>
</html>
    """
    
    with open(os.path.join(results_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_content)
    print("Generated index.html")

if __name__ == "__main__":
    generate_index()
