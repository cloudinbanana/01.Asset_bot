import os
import sys
import datetime
import pandas as pd

def _resolve_webhook(cli_webhook=None, cli_key=None):
    try:
        import wechat_notify as wn
        return wn._resolve_webhook(cli_webhook, cli_key)
    except Exception:
        WECHAT_WEBHOOK = os.environ.get("WECHAT_WEBHOOK")
        WECHAT_WEBHOOK_KEY = os.environ.get("WECHAT_WEBHOOK_KEY")
        if cli_webhook:
            return cli_webhook
        if cli_key:
            return f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={cli_key}"
        if WECHAT_WEBHOOK:
            return WECHAT_WEBHOOK
        if WECHAT_WEBHOOK_KEY:
            return f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={WECHAT_WEBHOOK_KEY}"
        return None

def _send_markdown(content, webhook):
    try:
        import wechat_notify as wn
        ok, err = wn._send_markdown(content, webhook)
        return ok, err
    except Exception:
        import json
        import requests
        r = requests.post(webhook, data=json.dumps({"msgtype":"markdown","markdown":{"content":content}}), headers={"Content-Type":"application/json"}, timeout=15)
        return r.status_code == 200, None

def _send_image(path, webhook):
    try:
        import wechat_notify as wn
        ok, err = wn._send_image(path, webhook)
        return ok, err
    except Exception:
        import base64, hashlib, json, requests
        with open(path, "rb") as f:
            data = f.read()
        b64 = base64.b64encode(data).decode("utf-8")
        md5 = hashlib.md5(data).hexdigest()
        payload = {"msgtype": "image", "image": {"base64": b64, "md5": md5}}
        r = requests.post(webhook, data=json.dumps(payload), headers={"Content-Type":"application/json"}, timeout=20)
        if r.status_code == 200:
            try:
                j = r.json()
                if j.get("errcode") == 0:
                    return True, None
            except Exception:
                pass
        return False, f"http {r.status_code}"

def _generate_top20_image(csv_path):
    try:
        import pandas as pd
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        
        # Parse top20 CSV (date, top20_string)
        df_raw = pd.read_csv(csv_path)
        if df_raw.empty:
            return None, "Top20 data is empty"
            
        # Get last row
        last_row = df_raw.iloc[-1]
        date_str = last_row['date']
        top20_str = last_row['top20']
        
        # Parse items like "ASSET(0.123)" or just "ASSET"
        items = [x.strip() for x in top20_str.split(',')]
        parsed_data = []
        for i, item in enumerate(items):
            rank = i + 1
            if '(' in item and item.endswith(')'):
                name = item.split('(')[0]
                score = item.split('(')[1][:-1]
            else:
                name = item
                score = ""
            parsed_data.append([rank, name, score])
            
        df_table = pd.DataFrame(parsed_data, columns=["Rank", "Asset", "Score"])
        
        # Generate Image
        out_path = os.path.splitext(csv_path)[0] + "_table.png"
        fig, ax = plt.subplots(figsize=(5, len(items)*0.3 + 1))
        ax.axis('off')
        ax.set_title(f"Top 20 ({date_str})", fontweight='bold')
        
        tbl = ax.table(cellText=df_table.values.tolist(), colLabels=df_table.columns.tolist(), loc='center', cellLoc='left')
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(9)
        tbl.scale(1, 1.2)
        
        # Adjust column widths manually if needed, or let auto
        
        fig.tight_layout()
        fig.savefig(out_path, dpi=150, bbox_inches='tight', pad_inches=0.1)
        plt.close(fig)
        return out_path, None
    except Exception as e:
        return None, f"Failed to generate top20 image: {e}"

def _build_report_text(equity_path, strategy_name):
    try:
        # Read latest position
        df_eq = pd.read_csv(equity_path)
        if df_eq.empty:
             return f"日期: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n策略: {strategy_name}\n无持仓数据"
        
        last_row = df_eq.iloc[-1]
        # Use report generation time instead of backtest data date for the header
        report_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        date_str = last_row['date'] # Keep data date for reference if needed, but user asked for report time
        pos = last_row['position'] if pd.notna(last_row.get('position')) and str(last_row.get('position')).strip() else "空仓"
        
        lines = []
        lines.append(f"日期: {report_time}")
        lines.append(f"数据日期: {date_str}")
        lines.append(f"策略: {strategy_name}")
        lines.append(f"当前持仓: **{pos}**")
        
        return "\n".join(lines)
    except Exception as e:
        return f"生成报告失败: {e}"

def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--webhook")
    p.add_argument("--key")
    p.add_argument("--dry", action="store_true")
    p.add_argument("--strategy", default="momentum_rotation", help="Strategy name")
    args = p.parse_args()
    
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # Add root to path to import wechat_notify if needed
    sys.path.append(root)
    
    # Updated path structure: backtest/results/{strategy}/backtest_xxx.csv
    results_dir = os.path.join(root, "backtest", "results", args.strategy)
    
    dash_png = os.path.join(results_dir, "backtest_dashboard.png")
    eq_csv = os.path.join(results_dir, "backtest_equity.csv")
    top20_csv = os.path.join(results_dir, "daily_top20.csv")
    
    # Fallback for backward compatibility (if folder structure not yet fully migrated for all strategies or old runs)
    if not os.path.exists(results_dir):
         # Try old structure
         old_results_dir = os.path.join(root, "backtest", "results")
         suffix = f"_{args.strategy}"
         dash_png = os.path.join(old_results_dir, f"backtest_dashboard{suffix}.png")
         eq_csv = os.path.join(old_results_dir, f"backtest_equity{suffix}.csv")
         top20_csv = os.path.join(old_results_dir, f"daily_top20{suffix}.csv")
    
    webhook = _resolve_webhook(args.webhook, args.key)
    content = _build_report_text(eq_csv, args.strategy)
    if content.startswith("生成报告失败"):
        # Fallback if csv read fails
        content = f"日期: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n回测结果 ({args.strategy})"
    
    # Generate Top20 Image
    top20_img, err = _generate_top20_image(top20_csv)
    if err and args.dry:
        print(f"Top20 Image Error: {err}")

    if args.dry:
        print(content)
        for pth in [dash_png, top20_img]:
            if pth and os.path.isfile(pth):
                print(pth)
        sys.exit(0)
    
    if not webhook:
        print("未配置企业微信Webhook")
        sys.exit(1)
        
    ok, err = _send_markdown(content, webhook)
    if not ok:
        print(err or "")
        sys.exit(2)
        
    # Send Dashboard
    if os.path.isfile(dash_png):
        _send_image(dash_png, webhook)
        
    # Send Top20 Table
    if top20_img and os.path.isfile(top20_img):
        _send_image(top20_img, webhook)

    print("ok")

if __name__ == "__main__":
    main()
