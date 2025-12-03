# 项目说明

本项目提供自动抓取资产市值数据并通过企业微信机器人发送通知的完整流程，支持常驻运行和多时点调度。

## 文件结构

- `fetch_assets_by_market_cap.py`
  - 作用：抓取页面数据，保存至 `./data/YYYY-MM-DD_assets_by_market_cap.xlsx`。
  - 输出列：`Rank, Name, Ticker, Market Cap, Price, Change, Country`。
- `wechat_notify.py`
  - 作用：向企业微信机器人发送消息：
    - 文本：日期 + 抓取状态 + Excel 前 10 行文本预览（不含文件路径）。
    - 图片：Excel 前 20 行表格图片（列顺序为 `Name, Ticker, Market Cap, Price, Change, Country`，`Country` 最后一列）。
  - 配置方式（按优先级覆盖）：
    - 命令行参数：`--webhook <完整URL>` 或 `--key <企业微信机器人 key>`。
    - 环境变量：`WECHAT_WEBHOOK` 或 `WECHAT_WEBHOOK_KEY`。
    - 文件内覆盖常量：`WECHAT_WEBHOOK_OVERRIDE` / `WECHAT_WEBHOOK_KEY_OVERRIDE`。
  - 常用参数：`--excel`、`--status`、`--rows`、`--dry`。
- `runner.py`
  - 作用：常驻运行的调度器，默认北京时间 `09:00,12:30,15:30` 自动执行抓取与通知；支持环境变量配置多时点和时区。
  - 环境变量：
    - `RUN_TIMES`（逗号分隔的 `HH:MM` 列表，默认 `09:00,12:30,15:30`）
    - `RUN_TZ`（时区，默认 `Asia/Shanghai`）

## 运行环境与依赖

- Python 环境：`xbxpy12`
- 依赖包（抓取与发送）：
  - `requests`
  - `beautifulsoup4`
  - `pandas`
  - `openpyxl`
  - `matplotlib`
  - `pillow`

安装依赖（在 `xbxpy12` 环境中）：

```bash
conda run -n xbxpy12 pip install requests beautifulsoup4 pandas openpyxl matplotlib pillow
```

## 本地运行

- 生成当日 Excel：

```bash
conda run -n xbxpy12 python fetch_assets_by_market_cap.py
```

- 发送企业微信（使用当日默认 Excel，发送文本与图片）：

```bash
conda run -n xbxpy12 python wechat_notify.py --status 成功 --rows 20 --key <你的企业微信key>
```

- Dry-run（不发送，仅输出消息与图片路径）：

```bash
conda run -n xbxpy12 python wechat_notify.py --excel ./data/$(date +%F)_assets_by_market_cap.xlsx --status 成功 --rows 20 --dry
```

## 服务器部署（Linux，后台运行使用 pm2）

- 安装 pm2（需已安装 Node.js）：

```bash
npm install -g pm2
```

- 使用 pm2 常驻运行：

```bash
pm2 start bash --name assets_runner -- -lc 'conda run -n xbxpy12 python runner.py'
```

- 查看日志：

```bash
pm2 logs assets_runner
```

- 重启/停止：

```bash
pm2 restart assets_runner
pm2 stop assets_runner
```

- 开机自启（保存当前进程列表并配置系统）：

```bash
pm2 save
pm2 startup
# 按提示执行输出的命令以完成 systemd/launchd 注册
```

## 注意事项

- 抓取脚本生成的文件路径：`./data/YYYY-MM-DD_assets_by_market_cap.xlsx`。
- 通知脚本默认读取当天文件，文本追加前 10 行预览（不含路径），图片为前 20 行表格图。
- 若 Excel 不存在，通知仅发送文本（状态为“失败”），不会生成图片。
- 若需通过完整 URL 配置企业微信机器人，请使用 `--webhook <URL>` 或环境变量 `WECHAT_WEBHOOK`。
