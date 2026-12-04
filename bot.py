import os
import json
import datetime
import requests

dot = chr(46)

# 1. Fetch Live Spot Gold Price First
gold_url = f"https://api{dot}gold-api{dot}com/price/XAU"
live_price = round(float(requests.get(gold_url, timeout=15).json()["price"]), 2)

def get_normalized_candles(interval, range_str, spot_price):
    url = f"https://query1{dot}finance{dot}yahoo{dot}com/v8/finance/chart/GC=F?interval={interval}&range={range_str}"
    headers = {"User-Agent": "Mozilla/5.0"}
    res = requests.get(url, headers=headers, timeout=15).json()
    result = res["chart"]["result"][0]
    timestamps = result["timestamp"]
    quote = result["indicators"]["quote"][0]
    raw_candles = []
    for i in range(len(timestamps)):
        if quote["close"][i] is not None:
            raw_candles.append({
                "o": float(quote["open"][i]),
                "h": float(quote["high"][i]),
                "l": float(quote["low"][i]),
                "c": float(quote["close"][i])
            })
    # Calculate offset between Gold Futures (GC=F) and Spot Gold (XAU/USD)
    offset = spot_price - raw_candles[-1]["c"]
    normalized = []
    for c in raw_candles[-20:]:
        normalized.append({
            "o": round(c["o"] + offset, 2),
            "h": round(c["h"] + offset, 2),
            "l": round(c["l"] + offset, 2),
            "c": round(c["c"] + offset, 2)
        })
    return normalized

# 2. Fetch Normalized Multi-Timeframe Candles (Matched to Exact Spot Gold Price)
candles_4h = get_normalized_candles("1h", "10d", live_price)   # HTF 4H/Daily swing SNR & trend
candles_1h = get_normalized_candles("1h", "3d", live_price)    # Recent 1H structure, BOS, OB & Liquidity
candles_15m = get_normalized_candles("15m", "1d", live_price)  # M15 entry & rejection setup

# 3. Fetch Today's High-Impact USD Forex News (e.g., NFP, CPI, FOMC)
today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
news_list = []
try:
    ff_url = f"https://nfs{dot}faireconomy{dot}media/ff_calendar_thisweek{dot}json"
    events = requests.get(ff_url, timeout=15).json()
    for ev in events:
        if ev.get("country") == "USD" and ev.get("impact") == "High" and today_str in ev.get("date", ""):
            news_list.append(f"{ev.get('title')} ({ev.get('date')})")
except Exception:
    news_list = ["Unable to fetch calendar - check ForexFactory manually"]

news_summary = ", ".join(news_list) if news_list else "No High-Impact USD news today"

# 4. Ask OpenAI to Perform Top-Down 4H -> 1H -> M15 + SNR + Trendline + News Analysis
prompt = f"""You are a professional XAU/USD (Spot Gold) analyst for an XM Standard account ($30 capital, 0.01 lots ONLY, max $1.50 risk).
Live Spot Price: {live_price}
Today's High-Impact USD News (UTC): {news_summary}

Recent HTF Candles (Swing Highs/Lows, Key SNR, Trendline): {json.dumps(candles_4h)}
Recent 1H Candles (Structure, BOS/CHoCH, Liquidity, OB): {json.dumps(candles_1h)}
Recent M15 Candles (Entry Zone, Engulfing/Rejection): {json.dumps(candles_15m)}

Follow this EXACT 4-Step Top-Down Framework (using M15 for entry, NOT M5):
1. 4H HTF Direction & Map: Identify overall Trendline direction, major Support & Resistance (SNR) zones, and exact Spot swing highs/lows.
2. 1H Confirmation: Identify structure (BOS/CHoCH), liquidity pools, and refined Order Block / SNR zone aligned with 4H bias.
3. M15 Entry Setup: Check if price is rejecting an SNR/Trendline/OB zone on M15. If 4H, 1H, and M15 conflict or price is in the middle of nowhere, output NO SETUP.
4. High-Impact News Rule: If High-Impact USD news (like NFP, CPI, FOMC) is scheduled today, warn about extreme volatility/slippage and advise waiting until 15-30 mins after release if near news time.

Respond ONLY in valid JSON with these exact keys:
{{
  "status": "SIGNAL" or "NO SETUP",
  "direction": "BUY" or "SELL" or "NONE",
  "htf_4h": "1 short line on 4H trendline & key SNR",
  "conf_1h": "1 short line on 1H BOS/structure confirmation",
  "setup_m15": "1 short line on M15 SNR/trendline trigger",
  "news_alert": "1 short line on today's USD news impact"
}}"""

openai_url = f"https://api{dot}openai{dot}com/v1/chat/completions"
ai_res = requests.post(
    openai_url,
    headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
    json={
        "model": "gpt-4o-mini",
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}]
    },
    timeout=30
)

if ai_res.status_code != 200:
    raise Exception(f"OpenAI Error {ai_res.status_code}: {ai_res.text}")

analysis = json.loads(ai_res.json()["choices"][0]["message"]["content"])

# 5. Format Message (Sends every 15 mins all day long, whether SIGNAL or NO SETUP)
if analysis["status"] == "SIGNAL" and analysis["direction"] in ["BUY", "SELL"]:
    direction = analysis["direction"]
    if direction == "BUY":
        sl = round(live_price - 1.50, 2)
        tp1 = round(live_price + 1.50, 2)
        tp2 = round(live_price + 3.00, 2)
    else:
        sl = round(live_price + 1.50, 2)
        tp1 = round(live_price - 1.50, 2)
        tp2 = round(live_price - 3.00, 2)

    signal_text = (
        f"🚨 *XAU/USD M15 TOP-DOWN SIGNAL* 🚨\n"
        f"• *Direction:* {direction}\n"
        f"• *Current Price:* {live_price:.2f}\n"
        f"• *Stop Loss (SL):* {sl:.2f} (15 pips / -$1.50)\n"
        f"• *Take Profit 1 (TP1):* {tp1:.2f} (1:1)\n"
        f"• *Take Profit 2 (TP2):* {tp2:.2f} (1:2)\n\n"
        f"📊 *Top-Down Map (SNR + Trendline):*\n"
        f"• *4H Bias:* {analysis['htf_4h']}\n"
        f"• *1H Confirm:* {analysis['conf_1h']}\n"
        f"• *M15 Setup:* {analysis['setup_m15']}\n"
        f"• *News Watch:* {analysis['news_alert']}\n\n"
        f"⚠️ *STRICT ENTRY RULE:* WAIT FOR ONGOING M15 CANDLE TO CLOSE BEFORE ENTERING! (XM Standard: 0.01 lots ONLY)"
    )
else:
    signal_text = (
        f"⏳ *XAU/USD 15-MIN SCAN: NO SETUP*\n"
        f"• *Current Price:* {live_price:.2f}\n"
        f"• *4H Bias:* {analysis['htf_4h']}\n"
        f"• *1H Confirm:* {analysis['conf_1h']}\n"
        f"• *M15 Status:* {analysis['setup_m15']}\n"
        f"• *News Watch:* {analysis['news_alert']}\n"
        f"⚠️ *Rule:* No aligned 4H->1H->M15 setup. Wait for ongoing M15 candle close at key SNR/Trendline."
    )

# 6. Send to Telegram
tg_url = f"https://api{dot}telegram{dot}org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage"
tg_res = requests.post(
    tg_url,
    json={
        "chat_id": os.environ["TELEGRAM_CHAT_ID"],
        "text": signal_text,
        "parse_mode": "Markdown"
    },
    timeout=15
)

if tg_res.status_code != 200:
    raise Exception(f"Telegram Error {tg_res.status_code}: {tg_res.text}")
