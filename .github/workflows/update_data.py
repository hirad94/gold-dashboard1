#!/usr/bin/env python3
"""
Fetches gold ETF trade data from TSETMC using rotating Iranian proxies
Run daily via GitHub Actions after market close (17:05 Tehran time)
"""
import json, requests, time, os, sys
from datetime import datetime

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
    'Referer': 'https://www.tsetmc.com/',
    'Accept': 'application/json, text/plain, */*',
}

# Gold ETF inscodes on TSETMC
GOLD_FUNDS = [
    {'inscode': '46700660505281786',  'name': 'طلا (لوتوس)'},
    {'inscode': '67126881188552864',  'name': 'عیار (مفید)'},
    {'inscode': '7745894403636165',   'name': 'گوهر (کیان)'},
    {'inscode': '57460109014973780',  'name': 'مثقال (آگاه)'},
    {'inscode': '48401827498790423',  'name': 'کهربا'},
    {'inscode': '5482618825614662',   'name': 'زر'},
    {'inscode': '68635710163497089',  'name': 'گنج (کاردان)'},
    {'inscode': '53378218449042687',  'name': 'آلتون'},
]

PROXY_SOURCES = [
    # ProxyScrape free Iranian proxies (updated every 5 min)
    'https://api.proxyscrape.com/v3/free-proxy-list/get?request=displayproxies&country=ir&protocol=http&proxy_format=ipport&format=text&timeout=10000',
    'https://api.proxyscrape.com/v3/free-proxy-list/get?request=displayproxies&country=ir&protocol=https&proxy_format=ipport&format=text&timeout=10000',
    # GitHub mirror of various free proxy lists
    'https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/countries/IR/data.txt',
    'https://raw.githubusercontent.com/proxyscrape/free-proxy-list/main/proxies/countries/IR.txt',
    'https://raw.githubusercontent.com/MuRongPIG/Proxy-Master/main/http.txt',
    'https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt',
]

def get_iranian_proxies():
    """Fetch list of Iranian HTTP proxies from multiple sources."""
    proxies = set()
    for src in PROXY_SOURCES:
        try:
            print(f"Fetching proxy list from {src[:60]}...")
            r = requests.get(src, timeout=15)
            if r.status_code == 200:
                for line in r.text.split('\n'):
                    line = line.strip()
                    # Match ip:port format
                    if ':' in line and not line.startswith('#'):
                        # Remove protocol prefix if present
                        line = line.replace('http://', '').replace('https://', '')
                        if line.count(':') == 1:
                            parts = line.split(':')
                            if len(parts) == 2:
                                try:
                                    # Sanity check: IP and port
                                    ip_parts = parts[0].split('.')
                                    if len(ip_parts) == 4 and all(0 <= int(p) <= 255 for p in ip_parts):
                                        port = int(parts[1])
                                        if 1 <= port <= 65535:
                                            proxies.add(f"{parts[0]}:{port}")
                                except ValueError:
                                    pass
        except Exception as e:
            print(f"  Failed: {e}")
    
    proxies = list(proxies)
    print(f"Total unique proxies collected: {len(proxies)}")
    return proxies

def test_proxy(proxy_str, test_inscode='46700660505281786', timeout=15):
    """Test if a proxy works with TSETMC. Returns True if successful."""
    proxy_dict = {
        'http':  f'http://{proxy_str}',
        'https': f'http://{proxy_str}',
    }
    try:
        url = f'https://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceHistory/{test_inscode}/0'
        r = requests.get(url, headers=HEADERS, proxies=proxy_dict, timeout=timeout, verify=False)
        if r.status_code == 200:
            data = r.json()
            if 'closingPriceHistory' in data and len(data['closingPriceHistory']) > 0:
                return True
    except Exception:
        pass
    return False

def find_working_proxy(proxies, max_attempts=50):
    """Try proxies until one works."""
    import random
    random.shuffle(proxies)
    print(f"Testing up to {min(max_attempts, len(proxies))} proxies...")
    for i, p in enumerate(proxies[:max_attempts]):
        if test_proxy(p):
            print(f"  ✅ Working proxy found: {p}")
            return p
        if (i+1) % 5 == 0:
            print(f"  Tested {i+1}/{min(max_attempts, len(proxies))}...")
    return None

def gregorian_to_jalali(gy, gm, gd):
    """Convert Gregorian date to Jalali string YYYY/MM/DD"""
    g_d_no = [0,31,29,31,30,31,30,31,31,30,31,30,31]
    if not ((gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0):
        g_d_no[2] = 28
    gy -= 1600; gm -= 1; gd -= 1
    g_day_no = 365*gy + (gy+3)//4 - (gy+99)//100 + (gy+399)//400
    for i in range(gm): g_day_no += g_d_no[i+1]
    g_day_no += gd
    j_day_no = g_day_no - 79
    j_np = j_day_no // 12053; j_day_no %= 12053
    jy = 979 + 33*j_np + 4*(j_day_no//1461)
    j_day_no %= 1461
    if j_day_no >= 366:
        jy += (j_day_no-1)//365
        j_day_no = (j_day_no-1)%365
    j_months = [31,31,31,31,31,31,30,30,30,30,30,29]
    jm = 0
    for i, days in enumerate(j_months):
        if j_day_no >= days:
            j_day_no -= days
            jm = i+1
        else:
            jm = i
            break
    jd = j_day_no + 1
    return f"{jy}/{str(jm+1).zfill(2)}/{str(jd).zfill(2)}"

def deven_to_jalali(deven):
    s = str(int(deven))
    gy, gm, gd = int(s[:4]), int(s[4:6]), int(s[6:8])
    return gregorian_to_jalali(gy, gm, gd)

def fetch_fund_history(inscode, proxy_str, retries=3):
    url = f'https://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceHistory/{inscode}/0'
    proxy_dict = {'http': f'http://{proxy_str}', 'https': f'http://{proxy_str}'}
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, proxies=proxy_dict, timeout=30, verify=False)
            if r.status_code == 200:
                return r.json().get('closingPriceHistory', [])
        except Exception as e:
            print(f"  Retry {attempt+1}: {e}")
            time.sleep(2)
    return []

def fetch_all(proxy_str):
    """Fetch all gold funds via proxy and sum daily trade values."""
    date_map = {}
    
    for fund in GOLD_FUNDS:
        print(f"Fetching {fund['name']} ({fund['inscode']})...")
        rows = fetch_fund_history(fund['inscode'], proxy_str)
        print(f"  Got {len(rows)} rows")
        
        for row in rows:
            try:
                date_str = deven_to_jalali(row.get('dEven', 0))
                rial_val = float(row.get('qTotCap', 0) or 0)
                if date_str not in date_map:
                    date_map[date_str] = 0.0
                date_map[date_str] += rial_val
            except Exception:
                pass
        
        time.sleep(0.5)
    
    result = []
    for date_str in sorted(date_map.keys()):
        rial = date_map[date_str]
        # Rial -> Milliard Toman: divide by 1e10
        billion_toman = rial / 1e10
        if billion_toman > 0:
            result.append({'date': date_str, 'value': round(billion_toman, 2)})
    
    return result

def compute_ma(values, n):
    result = []
    for i in range(len(values)):
        if i < n - 1:
            result.append(None)
        else:
            window = [v for v in values[i-n+1:i+1] if v is not None]
            if len(window) == n:
                result.append(round(sum(window) / n, 2))
            else:
                result.append(None)
    return result

def merge_data(historical, new_data):
    """Add only NEW dates from TSETMC, keep historical untouched."""
    date_map = {d['date']: d['value'] for d in historical}
    last_hist_date = max(date_map.keys()) if date_map else '0'
    
    added = 0
    for entry in new_data:
        if entry['date'] > last_hist_date and entry['date'] not in date_map:
            date_map[entry['date']] = entry['value']
            added += 1
    
    print(f"Added {added} new dates from TSETMC")
    return [{'date': d, 'value': v} for d, v in sorted(date_map.items())]

def build_html(data):
    values = [d['value'] for d in data]
    ma3  = compute_ma(values, 3)
    ma7  = compute_ma(values, 7)
    ma30 = compute_ma(values, 30)
    
    rich = []
    for i, d in enumerate(data):
        rich.append({
            'date': d['date'],
            'value': d['value'],
            'ma3':  ma3[i],
            'ma7':  ma7[i],
            'ma30': ma30[i],
        })
    
    json_str = json.dumps(rich, ensure_ascii=False)
    last_date = data[-1]['date'] if data else '—'
    updated_at = datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')
    
    # Read template HTML from existing index.html if available, else use embedded template
    script_dir = os.path.dirname(os.path.abspath(__file__))
    template_path = os.path.join(script_dir, 'template.html')
    
    if os.path.exists(template_path):
        with open(template_path, encoding='utf-8') as f:
            template = f.read()
        # Replace placeholders
        html = template.replace('__DATA_PLACEHOLDER__', json_str)
        html = html.replace('__LAST_DATE__', last_date)
        html = html.replace('__UPDATED_AT__', updated_at)
        return html
    
    # Fallback: embedded template (same as before)
    return _build_html_inline(json_str, last_date, updated_at)

def _build_html_inline(json_str, last_date, updated_at):
    """Inline HTML template — kept short here, see template.html for full version."""
    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<title>Gold Funds | Shagerd Tanbal Bazar</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
</head>
<body>
<h1>Last update: {updated_at}, last date: {last_date}</h1>
<canvas id="c"></canvas>
<script>
const DATA = {json_str};
const ctx = document.getElementById('c').getContext('2d');
new Chart(ctx, {{
  type: 'line',
  data: {{
    labels: DATA.map(d=>d.date),
    datasets: [{{label:'Value', data:DATA.map(d=>d.value), borderColor:'gold'}}]
  }}
}});
</script>
</body></html>"""

def main():
    # Disable SSL warnings (we're using proxies)
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
    hist_file  = os.path.join(script_dir, 'historical_data.json')
    html_file  = os.path.join(script_dir, 'index.html')
    
    print("=" * 60)
    print("Loading historical data...")
    with open(hist_file, encoding='utf-8') as f:
        historical = json.load(f)
    print(f"  Historical: {len(historical)} rows, last: {historical[-1]['date']}")
    
    print("\n" + "=" * 60)
    print("Finding Iranian proxy...")
    proxies = get_iranian_proxies()
    
    if not proxies:
        print("ERROR: No proxies found. Skipping update.")
        sys.exit(0)  # Exit gracefully so CI doesn't fail
    
    working_proxy = find_working_proxy(proxies, max_attempts=80)
    
    if not working_proxy:
        print("ERROR: No working proxy found. Skipping update.")
        # Still rebuild HTML from existing historical data
        print("\nRebuilding index.html from existing data...")
        html = build_html(historical)
        with open(html_file, 'w', encoding='utf-8') as f:
            f.write(html)
        print(f"Done! index.html = {len(html):,} chars")
        sys.exit(0)
    
    print("\n" + "=" * 60)
    print(f"Fetching from TSETMC via {working_proxy}...")
    try:
        new_data = fetch_all(working_proxy)
        print(f"  TSETMC: {len(new_data)} rows")
        merged = merge_data(historical, new_data) if new_data else historical
    except Exception as e:
        print(f"  Error: {e}")
        merged = historical
    
    print("\n" + "=" * 60)
    print("Saving files...")
    with open(hist_file, 'w', encoding='utf-8') as f:
        json.dump(merged, f, ensure_ascii=False)
    print(f"  historical_data.json: {len(merged)} rows")
    
    html = build_html(merged)
    with open(html_file, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"  index.html: {len(html):,} chars")
    print("\nDone!")

if __name__ == '__main__':
    main()
