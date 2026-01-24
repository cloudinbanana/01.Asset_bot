import os
import sys
import json
import datetime
import base64
import hashlib
import io

WECHAT_WEBHOOK = os.environ.get("WECHAT_WEBHOOK")
WECHAT_WEBHOOK_KEY = os.environ.get("WECHAT_WEBHOOK_KEY")

# 覆盖配置（可选）：如不使用环境变量，可在此直接填写
WECHAT_WEBHOOK_OVERRIDE = 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=5880bd7e-1795-4a84-b547-0b76590c1431'  # 例如 "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxxxx"
WECHAT_WEBHOOK_KEY_OVERRIDE = None  # 例如 "xxxxx"

DEFAULT_WEBHOOK = (
    WECHAT_WEBHOOK_OVERRIDE
    or (f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={WECHAT_WEBHOOK_KEY_OVERRIDE}" if WECHAT_WEBHOOK_KEY_OVERRIDE else None)
    or WECHAT_WEBHOOK
    or (f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={WECHAT_WEBHOOK_KEY}" if WECHAT_WEBHOOK_KEY else None)
)

def _resolve_webhook(cli_webhook=None, cli_key=None):
    if cli_webhook:
        return cli_webhook
    if cli_key:
        return f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={cli_key}"
    return DEFAULT_WEBHOOK

def _build_preview_from_excel(path, n=10):
    try:
        import pandas as pd
    except ImportError:
        return None, "缺少依赖: pandas"
    try:
        df = pd.read_excel(path)
        cols = [c for c in ["Name","Ticker","Market Cap","Price","Change","Country"] if c in df.columns]
        lines = []
        for i, row in df.head(n).iterrows():
            name = str(row.get("Name", ""))
            ticker = str(row.get("Ticker", ""))
            country = str(row.get("Country", ""))
            mc = str(row.get("Market Cap", ""))
            price = str(row.get("Price", ""))
            change = str(row.get("Change", ""))
            lines.append(f"{len(lines)+1}. {name} ({ticker}) | {mc} | {price} | {change} | {country}")
        return "\n".join(lines), None
    except Exception as e:
        return None, f"读取Excel失败: {e}"

def _build_table_image_from_excel(path, n=20):
    try:
        import pandas as pd
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as e:
        return None, f"缺少依赖: {e}"
    try:
        df = pd.read_excel(path)
        cols = [c for c in ["Name","Ticker","Market Cap","Price","Change","Country"] if c in df.columns]
        df20 = df[cols].head(n)
        out_path = os.path.splitext(path)[0] + "_top20.png"
        fig, ax = plt.subplots(figsize=(9, 6))
        ax.axis('off')
        tbl = ax.table(cellText=df20.values.tolist(), colLabels=df20.columns.tolist(), loc='center', cellLoc='left')
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(7)
        tbl.scale(1, 1.1)
        fig.tight_layout()
        fig.savefig(out_path, dpi=150, bbox_inches='tight', pad_inches=0.1)
        plt.close(fig)
        return out_path, None
    except Exception as e:
        return None, f"生成图片失败: {e}"

def _prepare_image(image_path, max_size_bytes=2*1024*1024):
    try:
        from PIL import Image
    except Exception:
        Image = None
    try:
        with open(image_path, 'rb') as f:
            data = f.read()
        if Image is not None:
            img = Image.open(io.BytesIO(data)).convert('RGB')
            q = 85
            for _ in range(6):
                buf = io.BytesIO()
                img.save(buf, format='JPEG', quality=q, optimize=True)
                data = buf.getvalue()
                if len(data) <= max_size_bytes:
                    break
                q = max(35, q - 10)
        b64 = base64.b64encode(data).decode('utf-8')
        md5 = hashlib.md5(data).hexdigest()
        return b64, md5, len(data), None
    except Exception as e:
        return None, None, None, str(e)

def _send_image(image_path, webhook, debug=False):
    try:
        import requests
    except ImportError:
        return False, "缺少依赖: requests"
    b64, md5, size_bytes, prep_err = _prepare_image(image_path)
    if prep_err:
        return False, prep_err
    payload = {"msgtype": "image", "image": {"base64": b64, "md5": md5}}
    try:
        r = requests.post(webhook, data=json.dumps(payload), headers={"Content-Type": "application/json"}, timeout=20)
        if r.status_code == 200:
            try:
                j = r.json()
                if j.get('errcode') == 0:
                    return True, None
                return False, f"errcode={j.get('errcode')}, errmsg={j.get('errmsg')}"
            except Exception:
                return True, None
        return False, f"HTTP {r.status_code}: {r.text}"
    except Exception as e:
        return False, str(e)

def _send_markdown(content, webhook):
    try:
        import requests
    except ImportError:
        return False, "缺少依赖: requests"
    try:
        payload = {"msgtype": "markdown", "markdown": {"content": content}}
        r = requests.post(webhook, data=json.dumps(payload), headers={"Content-Type": "application/json"}, timeout=15)
        if r.status_code == 200:
            return True, None
        return False, f"HTTP {r.status_code}"
    except Exception as e:
        return False, str(e)

def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--excel")
    p.add_argument("--status", default="成功")
    p.add_argument("--message", default="")
    p.add_argument("--webhook")
    p.add_argument("--key")
    p.add_argument("--dry", action="store_true")
    p.add_argument("--rows", type=int, default=20)
    args = p.parse_args()

    webhook = _resolve_webhook(args.webhook, args.key)
    excel_path = args.excel or os.path.join(os.path.abspath(os.getcwd()), "data", f"{datetime.date.today().strftime('%Y-%m-%d')}_assets_by_market_cap.xlsx")
    preview = None
    if os.path.isfile(excel_path):
        preview, err = _build_preview_from_excel(excel_path, min(10, args.rows))
        if err:
            preview = None

    parts = []
    parts.append(f"日期: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n抓取{args.status}")
    if preview:
        parts.append("")
        parts.append(preview)
    content = "\n".join(parts)

    if args.dry:
        print(content)
        if os.path.isfile(excel_path):
            img, img_err = _build_table_image_from_excel(excel_path, args.rows)
            if img_err:
                print(img_err)
            else:
                print(img)
        sys.exit(0)

    if not webhook:
        print("未配置企业微信Webhook")
        sys.exit(1)

    ok, err = _send_markdown(content, webhook)
    if not ok:
        print(err)
        sys.exit(3)
    if os.path.isfile(excel_path):
        img, img_err = _build_table_image_from_excel(excel_path, args.rows)
        if img_err:
            print(img_err)
            sys.exit(4)
        ok2, err2 = _send_image(img, webhook)
        if not ok2:
            print(err2)
            sys.exit(5)
    print("ok")

if __name__ == "__main__":
    main()
