import datetime
import os
import sys

def _ensure_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass

def _today_str():
    return datetime.date.today().strftime("%Y-%m-%d")

def _fetch_html(url):
    try:
        import requests
    except ImportError:
        return None, "缺少依赖: requests。请安装: pip install requests"
    try:
        headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
        r = requests.get(url, headers=headers, timeout=30)
        r.raise_for_status()
        return r.text, None
    except Exception as e:
        return None, f"获取页面失败: {e}"

def _parse_rows(html):
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return None, "缺少依赖: beautifulsoup4。请安装: pip install beautifulsoup4"
    try:
        soup = BeautifulSoup(html, "html.parser")
        table = soup.select_one("table.marketcap-table")
        if not table:
            return None, "未找到数据表"
        tbody = table.find("tbody") or table
        rows = []
        for tr in tbody.find_all("tr"):
            tds = tr.find_all("td")
            if not tds:
                continue
            rank = tds[0].get_text(strip=True) if len(tds) > 0 else ""
            name = ""
            ticker = ""
            if len(tds) > 1:
                name_el = tds[1].select_one('.company-name')
                code_el = tds[1].select_one('.company-code')
                name = name_el.get_text(strip=True) if name_el else tds[1].get_text(strip=True)
                if code_el:
                    ticker = code_el.get_text(strip=True)
            market_cap = tds[2].get_text(strip=True) if len(tds) > 2 else ""
            price = tds[3].get_text(strip=True) if len(tds) > 3 else ""
            change = tds[4].get_text(strip=True) if len(tds) > 4 else ""
            country = ""
            if len(tds) >= 1:
                country_el = tds[-1]
                country = country_el.get_text(" ", strip=True)
                if not country:
                    img = country_el.find("img")
                    if img:
                        country = (img.get("alt") or img.get("title") or "").strip()
            
            # Normalization: map Taiwan to China
            if country and "taiwan" in country.lower():
                country = "China"

            rows.append({
                "Rank": rank,
                "Name": name,
                "Ticker": ticker,
                "Market Cap": market_cap,
                "Price": price,
                "Change": change,
                "Country": country,
            })
        if not rows:
            return None, "未解析到任何数据行"
        return rows, None
    except Exception as e:
        return None, f"解析失败: {e}"

def _save_excel(rows, out_path):
    try:
        import pandas as pd
    except ImportError:
        return False, "缺少依赖: pandas。请安装: pip install pandas openpyxl"
    try:
        df = pd.DataFrame(rows)
        try:
            df.to_excel(out_path, index=False)
            return True, None
        except Exception as e:
            try:
                csv_path = os.path.splitext(out_path)[0] + ".csv"
                df.to_csv(csv_path, index=False)
                return True, f"Excel写入失败，已改为CSV: {csv_path}，错误: {e}"
            except Exception as e2:
                return False, f"写入文件失败: {e2}"
    except Exception as e:
        return False, f"数据转换失败: {e}"

def main():
    url = "https://companiesmarketcap.com/assets-by-market-cap/"
    base_dir = os.path.abspath(os.getcwd())
    data_dir = os.path.join(base_dir, "data")
    _ensure_dir(data_dir)
    date_str = _today_str()
    out_name = f"{date_str}_assets_by_market_cap.xlsx"
    out_path = os.path.join(data_dir, out_name)
    html, err = _fetch_html(url)
    if err:
        print(err)
        sys.exit(1)
    rows, err = _parse_rows(html)
    if err:
        print(err)
        sys.exit(2)
    ok, err = _save_excel(rows, out_path)
    if not ok:
        print(err)
        sys.exit(3)
    if err:
        print(err)
    print(out_path)

if __name__ == "__main__":
    main()
