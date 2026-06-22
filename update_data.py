#!/usr/bin/env python3
"""
Fetches gold ETF trade data from TSETMC and regenerates index.html
Run daily via GitHub Actions after market close (17:05 Tehran time)
"""
import json, requests, time, os
from datetime import datetime

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
    'Referer': 'https://www.tsetmc.com/',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'fa,en;q=0.9',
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
    {'inscode': '67126881188552864',  'name': 'نفیس (صبا)'},
    {'inscode': '14736408498688591',  'name': 'مثقال'},
]

def gregorian_to_jalali(gy, gm, gd):
    """Convert Gregorian date to Jalali string YYYY/MM/DD"""
    g_d_no = [0,31,29,31,30,31,30,31,31,30,31,30,31]
    if (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0:
        leap = True
    else:
        leap = False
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
    """Convert TSETMC dEven integer (YYYYMMDD) to Jalali string"""
    s = str(int(deven))
    gy, gm, gd = int(s[:4]), int(s[4:6]), int(s[6:8])
    return gregorian_to_jalali(gy, gm, gd)

def fetch_fund_history(inscode, retries=3):
    url = f'https://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceHistory/{inscode}/0'
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            if r.status_code == 200:
                data = r.json()
                return data.get('closingPriceHistory', [])
            elif r.status_code == 403:
                print(f"  403 for {inscode}, retry {attempt+1}")
                time.sleep(2 * (attempt+1))
            else:
                print(f"  HTTP {r.status_code} for {inscode}")
                break
        except Exception as e:
            print(f"  Error fetching {inscode}: {e}")
            time.sleep(2)
    return []

def fetch_all():
    """Fetch all gold funds and sum daily trade values."""
    date_map = {}  # jalali_date -> total_rial_value
    
    for fund in GOLD_FUNDS:
        print(f"Fetching {fund['name']} ({fund['inscode']})...")
        rows = fetch_fund_history(fund['inscode'])
        print(f"  Got {len(rows)} rows")
        
        for row in rows:
            try:
                date_str = deven_to_jalali(row.get('dEven', 0))
                # qTotCap = total trade value in Rials for that day
                rial_val = float(row.get('qTotCap', 0) or 0)
                if date_str not in date_map:
                    date_map[date_str] = 0.0
                date_map[date_str] += rial_val
            except Exception as e:
                pass
        
        time.sleep(0.5)  # polite delay
    
    # Convert Rial to Billion Toman: 1 Billion Toman = 10^13 Rial
    # 1 Toman = 10 Rial, 1 Billion = 10^9, so 1 Billion Toman = 10^10 Rial
    result = []
    for date_str in sorted(date_map.keys()):
        rial = date_map[date_str]
        billion_toman = rial / 1e10  # 10 billion rial = 1 billion toman
        if billion_toman > 0:
            result.append({
                'date': date_str,
                'value': round(billion_toman, 2)
            })
    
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
    """Merge historical with new TSETMC data, keeping all unique dates."""
    date_map = {d['date']: d['value'] for d in historical}
    
    # Check unit consistency: historical data is in milliard toman
    # new_data from TSETMC should also be milliard toman after conversion
    # Let's check: last historical value ~19000-25000, should match
    
    added = 0
    last_hist_date = max(date_map.keys()) if date_map else '0'
    
    for entry in new_data:
        if entry['date'] > last_hist_date:
            if entry['date'] not in date_map:
                date_map[entry['date']] = entry['value']
                added += 1
    
    print(f"Added {added} new dates from TSETMC")
    
    merged = [{'date': d, 'value': v} for d, v in sorted(date_map.items())]
    return merged

def build_html(data):
    """Build the complete dashboard HTML with data embedded."""
    
    values = [d['value'] for d in data]
    ma3  = compute_ma(values, 3)
    ma7  = compute_ma(values, 7)
    ma30 = compute_ma(values, 30)
    
    # Enrich data with MAs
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
    
    html = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ارزش معاملات صندوق‌های طلا | شاگرد تنبل بازار</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Vazirmatn:wght@300;400;500;600;700&display=swap" rel="stylesheet">
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
:root{{
  --gold:#D4AF37;--gold2:#FFD700;--gold-dim:#8B6914;
  --bg:#0B0B0F;--card:#111118;--border:#1C1C2A;
  --fg:#EDE0C4;--muted:#7A6E58;--dim:#3A3530;
  --green:#27AE60;--red:#C0392B;--blue:#2980B9;--purple:#8E44AD;
}}
body{{font-family:'Vazirmatn',sans-serif;background:var(--bg);color:var(--fg);min-height:100vh;overflow-x:hidden}}

/* HEADER */
header{{
  background:linear-gradient(to left,#0B0B0F,#100D00,#0B0B0F);
  border-bottom:1px solid var(--gold-dim);
  padding:14px 28px;display:flex;align-items:center;
  justify-content:space-between;position:sticky;top:0;z-index:99;
}}
.logo{{display:flex;align-items:center;gap:10px}}
.logo-icon{{
  width:40px;height:40px;border-radius:9px;display:flex;
  align-items:center;justify-content:center;font-size:20px;
  background:linear-gradient(135deg,var(--gold-dim),var(--gold2));
  box-shadow:0 0 16px rgba(212,175,55,.35);
}}
.logo-text .name{{font-size:16px;font-weight:700;color:var(--gold2)}}
.logo-text .handle{{font-size:11px;color:var(--muted);direction:ltr}}
.header-right{{font-size:12px;color:var(--muted);text-align:left}}
.update-badge{{
  display:inline-block;padding:3px 10px;border-radius:20px;
  background:rgba(39,174,96,.12);color:var(--green);
  border:1px solid rgba(39,174,96,.25);font-size:11px;margin-top:4px;
}}

/* MAIN */
main{{max-width:1380px;margin:0 auto;padding:24px 20px}}

/* STATS */
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:14px;margin-bottom:24px}}
.stat{{
  background:var(--card);border:1px solid var(--border);
  border-radius:13px;padding:18px 16px;position:relative;overflow:hidden;
  transition:border-color .25s;
}}
.stat:hover{{border-color:var(--gold-dim)}}
.stat::after{{
  content:'';position:absolute;top:0;right:0;
  width:60px;height:60px;border-radius:0 13px 0 60px;
  background:radial-gradient(circle,rgba(212,175,55,.07) 0%,transparent 70%);
}}
.stat-lbl{{font-size:11px;color:var(--muted);margin-bottom:7px;font-weight:500}}
.stat-val{{font-size:21px;font-weight:700;direction:ltr;text-align:right;line-height:1.1}}
.stat-unit{{font-size:10px;color:var(--dim);margin-top:3px}}
.c-gold{{color:var(--gold2)}}
.c-green{{color:var(--green)}}
.c-blue{{color:var(--blue)}}
.c-purple{{color:var(--purple)}}
.badge{{
  position:absolute;top:14px;left:14px;
  font-size:10px;padding:2px 7px;border-radius:20px;font-weight:600;
}}
.badge-up{{background:rgba(39,174,96,.15);color:var(--green)}}
.badge-down{{background:rgba(192,57,43,.15);color:var(--red)}}

/* CHART CARDS */
.card{{
  background:var(--card);border:1px solid var(--border);
  border-radius:15px;padding:22px;margin-bottom:18px;
}}
.card-head{{display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;flex-wrap:wrap;gap:10px}}
.card-title{{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:600}}
.card-icon{{
  width:26px;height:26px;border-radius:6px;display:flex;
  align-items:center;justify-content:center;font-size:13px;
  background:linear-gradient(135deg,var(--gold-dim),var(--gold2));
}}
.controls{{display:flex;gap:8px;flex-wrap:wrap;align-items:center}}
.tbtn{{
  padding:4px 11px;border-radius:20px;border:1px solid var(--border);
  background:transparent;color:var(--muted);font-size:11px;
  font-family:'Vazirmatn',sans-serif;cursor:pointer;transition:all .2s;
}}
.tbtn.on,.tbtn:hover{{background:var(--gold-dim);border-color:var(--gold-dim);color:#000;font-weight:600}}
.legend{{display:flex;gap:14px;flex-wrap:wrap}}
.leg{{display:flex;align-items:center;gap:5px;font-size:11px;color:var(--muted)}}
.dot{{width:9px;height:9px;border-radius:50%}}
.chart-wrap{{position:relative}}
.chart-wrap.h320{{height:320px}}
.chart-wrap.h200{{height:200px}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-bottom:18px}}
.source-note{{font-size:10px;color:var(--dim);margin-top:10px;text-align:left}}

/* FOOTER */
footer{{
  text-align:center;padding:20px;border-top:1px solid var(--border);
  color:var(--muted);font-size:11px;
}}
footer a{{color:var(--gold2);text-decoration:none}}

@media(max-width:700px){{
  .grid2{{grid-template-columns:1fr}}
  .stats{{grid-template-columns:repeat(2,1fr)}}
  header{{padding:10px 14px}}
  main{{padding:14px}}
}}
</style>
</head>
<body>
<header>
  <div class="logo">
    <div class="logo-icon">📊</div>
    <div class="logo-text">
      <div class="name">شاگرد تنبل بازار</div>
      <div class="handle">t.me/shagerdebazar</div>
    </div>
  </div>
  <div class="header-right">
    <div>آخرین داده: <strong id="hLastDate">{last_date}</strong></div>
    <div class="update-badge">✓ داده به‌روز</div>
  </div>
</header>

<main>
  <div class="stats">
    <div class="stat">
      <div class="stat-lbl">آخرین ارزش معاملات</div>
      <div class="stat-val c-gold" id="sLast">—</div>
      <div class="stat-unit">میلیارد تومان</div>
      <div class="badge" id="sBadge"></div>
    </div>
    <div class="stat">
      <div class="stat-lbl">میانگین ۳ روزه</div>
      <div class="stat-val c-blue" id="sMA3">—</div>
      <div class="stat-unit">میلیارد تومان</div>
    </div>
    <div class="stat">
      <div class="stat-lbl">میانگین ۷ روزه</div>
      <div class="stat-val" id="sMA7">—</div>
      <div class="stat-unit">میلیارد تومان</div>
    </div>
    <div class="stat">
      <div class="stat-lbl">میانگین ماهانه (۳۰ روز)</div>
      <div class="stat-val c-purple" id="sMA30">—</div>
      <div class="stat-unit">میلیارد تومان</div>
    </div>
    <div class="stat">
      <div class="stat-lbl">بیشترین (یک سال اخیر)</div>
      <div class="stat-val c-green" id="sMax">—</div>
      <div class="stat-unit">میلیارد تومان</div>
    </div>
    <div class="stat">
      <div class="stat-lbl">تعداد روزهای معاملاتی</div>
      <div class="stat-val" id="sCount">—</div>
      <div class="stat-unit">روز ثبت‌شده</div>
    </div>
  </div>

  <!-- Main chart -->
  <div class="card">
    <div class="card-head">
      <div class="card-title"><div class="card-icon">📈</div>ارزش معاملات روزانه صندوق‌های طلا</div>
      <div class="controls">
        <div style="display:flex;gap:5px">
          <button class="tbtn" onclick="setRange(this,30)">۱ ماه</button>
          <button class="tbtn" onclick="setRange(this,90)">۳ ماه</button>
          <button class="tbtn" onclick="setRange(this,180)">۶ ماه</button>
          <button class="tbtn on" onclick="setRange(this,365)">۱ سال</button>
          <button class="tbtn" onclick="setRange(this,0)">همه</button>
        </div>
        <div class="legend">
          <div class="leg"><div class="dot" style="background:#FFD700"></div>روزانه</div>
          <div class="leg"><div class="dot" style="background:#2980B9"></div>MA3</div>
          <div class="leg"><div class="dot" style="background:#E67E22"></div>MA7</div>
          <div class="leg"><div class="dot" style="background:#8E44AD"></div>MA30</div>
        </div>
      </div>
    </div>
    <div class="chart-wrap h320"><canvas id="cMain"></canvas></div>
    <div class="source-note">منبع: TSETMC | به‌روزرسانی: {updated_at}</div>
  </div>

  <div class="grid2">
    <div class="card">
      <div class="card-head"><div class="card-title"><div class="card-icon">📊</div>حجم نسبی (۶۰ روز اخیر)</div></div>
      <div class="chart-wrap h200"><canvas id="cBar"></canvas></div>
    </div>
    <div class="card">
      <div class="card-head"><div class="card-title"><div class="card-icon">〰️</div>مقایسه میانگین‌ها</div></div>
      <div class="chart-wrap h200"><canvas id="cMA"></canvas></div>
    </div>
  </div>
</main>

<footer>
  📊 <strong>شاگرد تنبل بازار</strong> &nbsp;|&nbsp;
  <a href="https://t.me/shagerdebazar" target="_blank">t.me/shagerdebazar</a>
  &nbsp;|&nbsp; داده‌ها از <a href="https://tsetmc.com" target="_blank">TSETMC</a>
  &nbsp;|&nbsp; به‌روزرسانی خودکار روزانه
</footer>

<script>
const DATA = {json_str};
let curRange = 365;
let cMain, cBar, cMA;

const f = v => v != null ? Number(v).toLocaleString('fa-IR',{{maximumFractionDigits:0}}) : '—';
const gc = 'rgba(255,255,255,0.04)';
const lc = '#7A6E58';
const baseScale = {{
  x:{{ticks:{{color:lc,font:{{size:10,family:'Vazirmatn'}},maxTicksLimit:8}},grid:{{color:gc}}}},
  y:{{ticks:{{color:lc,font:{{size:10,family:'Vazirmatn'}},callback:v=>Number(v).toLocaleString('fa-IR',{{maximumFractionDigits:0}})}},grid:{{color:gc}}}}
}};

function getSlice(n) {{ return n ? DATA.slice(-n) : DATA; }}

function computeMA(vals,n) {{
  return vals.map((_,i) => {{
    if(i<n-1) return null;
    const w = vals.slice(i-n+1,i+1).filter(v=>v!=null);
    return w.length===n ? parseFloat((w.reduce((a,b)=>a+b,0)/n).toFixed(2)) : null;
  }});
}}

function initStats() {{
  const d = DATA;
  const vals = d.map(x=>x.value);
  const last = d[d.length-1];
  const prev = d.length>1 ? d[d.length-2] : null;
  const ma3  = computeMA(vals,3);
  const ma7  = computeMA(vals,7);
  const ma30 = computeMA(vals,30);
  const yr = vals.slice(-252);

  document.getElementById('sLast').textContent = f(last.value);
  document.getElementById('sMA3').textContent  = f(ma3[ma3.length-1]);
  document.getElementById('sMA7').textContent  = f(ma7[ma7.length-1]);
  document.getElementById('sMA30').textContent = f(ma30[ma30.length-1]);
  document.getElementById('sMax').textContent  = f(Math.max(...yr));
  document.getElementById('sCount').textContent = d.length.toLocaleString('fa-IR');
  document.getElementById('hLastDate').textContent = last.date;

  if(prev && prev.value){{
    const pct = ((last.value-prev.value)/prev.value*100).toFixed(1);
    const el = document.getElementById('sBadge');
    el.textContent = (pct>0?'↑':'↓')+' '+Math.abs(pct)+'%';
    el.className = 'badge '+(pct>0?'badge-up':'badge-down');
  }}
}}

function drawMain(n) {{
  const slice = getSlice(n);
  const labels = slice.map(d=>d.date);
  const vals   = slice.map(d=>d.value);
  const ma3  = slice.map(d=>d.ma3);
  const ma7  = slice.map(d=>d.ma7);
  const ma30 = slice.map(d=>d.ma30);
  const sparse = slice.length > 100;

  const ctx = document.getElementById('cMain').getContext('2d');
  if(cMain) cMain.destroy();
  cMain = new Chart(ctx,{{
    type:'line',
    data:{{
      labels,
      datasets:[
        {{label:'ارزش روزانه',data:vals,borderColor:'#FFD700',backgroundColor:'rgba(255,215,0,0.05)',fill:true,pointRadius:sparse?0:3,pointHoverRadius:5,borderWidth:1.5,tension:0.3}},
        {{label:'میانگین ۳ روزه',data:ma3,borderColor:'#2980B9',borderWidth:2,pointRadius:0,tension:0.4,spanGaps:true}},
        {{label:'میانگین ۷ روزه',data:ma7,borderColor:'#E67E22',borderWidth:2,pointRadius:0,tension:0.4,spanGaps:true}},
        {{label:'میانگین ماهانه',data:ma30,borderColor:'#8E44AD',borderWidth:1.5,pointRadius:0,borderDash:[5,3],tension:0.4,spanGaps:true}},
      ]
    }},
    options:{{
      responsive:true,maintainAspectRatio:false,
      interaction:{{mode:'index',intersect:false}},
      plugins:{{
        legend:{{display:false}},
        tooltip:{{
          backgroundColor:'#111118',borderColor:'#8B6914',borderWidth:1,
          titleColor:'#FFD700',bodyColor:'#EDE0C4',padding:12,
          callbacks:{{label:ctx=>' '+ctx.dataset.label+': '+(ctx.raw!=null?Number(ctx.raw).toLocaleString('fa-IR',{{maximumFractionDigits:0}})+' میلیارد':'—')}}
        }}
      }},
      scales:baseScale
    }}
  }});
}}

function drawBar() {{
  const slice = DATA.slice(-60);
  const vals = slice.map(d=>d.value);
  const mx = Math.max(...vals);
  const ctx = document.getElementById('cBar').getContext('2d');
  if(cBar) cBar.destroy();
  cBar = new Chart(ctx,{{
    type:'bar',
    data:{{
      labels:slice.map(d=>d.date),
      datasets:[{{
        label:'ارزش معاملات',
        data:vals,
        backgroundColor:vals.map(v=>{{
          const r=v/mx;
          return r>0.75?'rgba(39,174,96,0.7)':r>0.4?'rgba(212,175,55,0.6)':'rgba(192,57,43,0.5)';
        }}),
        borderRadius:3,borderSkipped:false
      }}]
    }},
    options:{{
      responsive:true,maintainAspectRatio:false,
      plugins:{{legend:{{display:false}},tooltip:{{backgroundColor:'#111118',borderColor:'#8B6914',borderWidth:1,titleColor:'#FFD700',bodyColor:'#EDE0C4',padding:10,callbacks:{{label:ctx=>' '+Number(ctx.raw).toLocaleString('fa-IR',{{maximumFractionDigits:0}})+' میلیارد'}}}}}},
      scales:{{
        x:{{ticks:{{color:lc,font:{{size:9}},maxTicksLimit:6}},grid:{{color:gc}}}},
        y:{{ticks:{{color:lc,font:{{size:9}},callback:v=>Number(v).toLocaleString('fa-IR',{{maximumFractionDigits:0}})}},grid:{{color:gc}}}}
      }}
    }}
  }});
}}

function drawMA(n) {{
  const slice = getSlice(n);
  const labels = slice.map(d=>d.date);
  const ctx = document.getElementById('cMA').getContext('2d');
  if(cMA) cMA.destroy();
  cMA = new Chart(ctx,{{
    type:'line',
    data:{{
      labels,
      datasets:[
        {{label:'MA3',data:slice.map(d=>d.ma3),borderColor:'#2980B9',borderWidth:2,pointRadius:0,tension:0.4,spanGaps:true}},
        {{label:'MA7',data:slice.map(d=>d.ma7),borderColor:'#E67E22',borderWidth:2,pointRadius:0,tension:0.4,spanGaps:true}},
        {{label:'MA30',data:slice.map(d=>d.ma30),borderColor:'#8E44AD',borderWidth:1.5,pointRadius:0,borderDash:[4,3],tension:0.4,spanGaps:true}},
      ]
    }},
    options:{{
      responsive:true,maintainAspectRatio:false,
      plugins:{{legend:{{display:false}},tooltip:{{backgroundColor:'#111118',borderColor:'#8B6914',borderWidth:1,bodyColor:'#EDE0C4',padding:10,callbacks:{{label:ctx=>' '+ctx.dataset.label+': '+(ctx.raw!=null?Number(ctx.raw).toLocaleString('fa-IR',{{maximumFractionDigits:0}})+' میلیارد':'—')}}}}}},
      scales:{{
        x:{{ticks:{{color:lc,font:{{size:9}},maxTicksLimit:6}},grid:{{color:gc}}}},
        y:{{ticks:{{color:lc,font:{{size:9}},callback:v=>Number(v).toLocaleString('fa-IR',{{maximumFractionDigits:0}})}},grid:{{color:gc}}}}
      }}
    }}
  }});
}}

function setRange(btn,n) {{
  curRange = n;
  document.querySelectorAll('.tbtn').forEach(b=>b.classList.remove('on'));
  btn.classList.add('on');
  drawMain(n); drawMA(n);
}}

window.addEventListener('load',()=>{{
  initStats(); drawMain(curRange); drawBar(); drawMA(curRange);
}});
</script>
</body>
</html>"""
    return html

def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    hist_file  = os.path.join(script_dir, 'historical_data.json')
    html_file  = os.path.join(script_dir, 'index.html')
    
    # Load historical
    print("Loading historical data...")
    with open(hist_file, encoding='utf-8') as f:
        historical = json.load(f)
    print(f"  Historical: {len(historical)} rows, last: {historical[-1]['date']}")
    
    # Fetch from TSETMC
    print("\nFetching from TSETMC...")
    try:
        new_data = fetch_all()
        print(f"  TSETMC: {len(new_data)} rows")
        
        if new_data:
            # Check if units match (historical values are ~1000-30000 milliard toman)
            # Adjust if needed
            merged = merge_data(historical, new_data)
        else:
            print("  No data from TSETMC, using historical only")
            merged = historical
    except Exception as e:
        print(f"  TSETMC fetch failed: {e}")
        merged = historical
    
    # Save updated historical
    with open(hist_file, 'w', encoding='utf-8') as f:
        json.dump(merged, f, ensure_ascii=False)
    print(f"\nSaved {len(merged)} rows to historical_data.json")
    
    # Build HTML
    print("Building index.html...")
    html = build_html(merged)
    with open(html_file, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"Done! index.html = {len(html):,} chars")

if __name__ == '__main__':
    main()
