import os
import sys
import time
import datetime
from zoneinfo import ZoneInfo
import subprocess

RUN_TZ = os.environ.get("RUN_TZ", "Asia/Shanghai")
RUN_TIMES = os.environ.get("RUN_TIMES", "00:30,04:30,08:30,12:30,16:30,20:30")
DEBUG_MODE = True  # Set to True/False to always run in debug mode

STRATEGIES = [
    "momentum_top20_top1",
    "momentum_top20_top3",
    "momentum_top100_top1",
    "momentum_top100_top5",
    'reversal_top100_top10',
    'reversal_top20_top1'
]

def _project_root():
    return os.path.dirname(os.path.abspath(__file__))

def _today_excel_path(root):
    d = datetime.date.today().strftime("%Y-%m-%d")
    return os.path.join(root, "data", f"{d}_assets_by_market_cap.xlsx")

def _run_fetch(root):
    p = [sys.executable, os.path.join(root, "fetch_assets_by_market_cap.py")]
    r = subprocess.run(p, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr

def _run_notify(root, status, excel_path=None):
    cmd = [sys.executable, os.path.join(root, "wechat_notify.py"), "--status", status, "--rows", "20"]
    if excel_path:
        cmd.extend(["--excel", excel_path])
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr

def _run_backtest(root, strategy_name):
    cmd = [sys.executable, os.path.join(root, "backtest", "run_backtest.py"), "--strategy", strategy_name]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr

def _run_send_report(root, strategy_name):
    cmd = [sys.executable, os.path.join(root, "backtest", "send_report.py"), "--strategy", strategy_name]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr

def _wait_until(hour, minute, tz="Asia/Shanghai"):
    now = datetime.datetime.now(ZoneInfo(tz))
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += datetime.timedelta(days=1)
    delta = target - now
    time.sleep(max(0, int(delta.total_seconds())))

def _parse_times(s):
    items = []
    for part in s.split(','):
        part = part.strip()
        if not part:
            continue
        hm = part.split(':')
        if len(hm) != 2:
            continue
        try:
            h = int(hm[0])
            m = int(hm[1])
            items.append((h, m))
        except Exception:
            pass
    items.sort()
    return items or [(15, 30)]

def _next_wait_seconds(times, tz):
    now = datetime.datetime.now(ZoneInfo(tz))
    for h, m in times:
        target = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if target > now:
            return int((target - now).total_seconds())
    h, m = times[0]
    target = (now + datetime.timedelta(days=1)).replace(hour=h, minute=m, second=0, microsecond=0)
    return int((target - now).total_seconds())

def _run_once(root):
    excel_path = _today_excel_path(root)
    code, out, err = _run_fetch(root)
    success = (code == 0 and os.path.isfile(excel_path))
    status = "成功" if success else "失败"
    
    print(out or "")
    print(err or "")

    ncode, nout, nerr = 0, "", ""
    if os.environ.get("WECHAT_WEBHOOK_KEY") or os.environ.get("WECHAT_WEBHOOK"):
        ncode, nout, nerr = _run_notify(root, status, excel_path if success else None)
        print(nout or "")
        print(nerr or "")
    
    if success:
        for strategy in STRATEGIES:
            print(f"Running backtest for {strategy}...")
            bcode, bout, berr = _run_backtest(root, strategy)
            print(bout or "")
            print(berr or "")
            
            if os.environ.get("WECHAT_WEBHOOK_KEY") or os.environ.get("WECHAT_WEBHOOK"):
                print(f"Sending report for {strategy}...")
                scode, sout, serr = _run_send_report(root, strategy)
                print(sout or "")
                print(serr or "")

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--debug", action="store_true", help="Run once immediately for debugging")
    args = parser.parse_args()

    root = _project_root()
    
    # Check debug mode from args, env var, or constant
    is_debug = args.debug or os.environ.get("RUN_DEBUG", "").lower() == "true" or DEBUG_MODE
    
    if is_debug:
        print("Running in DEBUG mode (once)...")
        _run_once(root)
        return

    tz = RUN_TZ
    cfg = RUN_TIMES
    times = _parse_times(cfg)
    print(f"Runner started. Schedule: {times}, TZ: {tz}")
    while True:
        sec = _next_wait_seconds(times, tz)
        print(f"Waiting {sec} seconds for next run...")
        time.sleep(max(0, sec))
        _run_once(root)

if __name__ == "__main__":
    main()
