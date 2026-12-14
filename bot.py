import os
import json
import datetime
import requests

dot = chr(46)

def get_live_price(symbol_api, yahoo_ticker):
    # Try fast spot API first, fallback to Yahoo Finance live price
    try:
        url = f"https://api{dot}gold-api{dot}com/price/{symbol_api}"
        res = requests.get(url, timeout=10)
        if res.status_code == 200 and "price" in res.json():
            return round(float(res.json()["price"]), 2)
    except Exception:
        pass
    url = f"https://query1{dot}finance{dot}yahoo{dot}com/v8/finance/chart/{yahoo_ticker}?interval=15m&range=1d"
    res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15).json()
    closes = [x for x in res["chart"]["result"][0]["indicators"]["quote"][0]["close"] if x is not None]
    return round(float(closes[-1]), 2)

def get_normalized_candles(yahoo_ticker, interval, range_str, spot_price, group_size=1):
    try:
        url = f"https://query1{dot}finance{dot}yahoo{dot}com/v8/finance/chart/{yahoo_ticker}?interval={interval}&range={range_str}"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        res = requests.get(url, headers=headers, timeout=15).json()
        result = res["chart"]["result"][0]
        timestamps = result.get("timestamp") or []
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
        if not raw_candles:
            return [{"o": spot_price, "h": spot_price, "l": spot_price, "c": spot_price}]
        offset = spot_price - raw_candles[-1]["c"]
        norm = [
            {
                "o": round(c["o"] + offset, 2),
                "h": round(c["h"] + offset, 2),
                "l": round(c["l"] + offset, 2),
                "c": round(c["c"] + offset, 2)
            }
            for c in raw_candles
        ]
        if group_size > 1:
            grouped = []
            for i in range(0, len(norm), group_size):
                chunk = norm[i:i + group_size]
                grouped.append({
                    "o": chunk[0]["o"],
                    "h": max(x["h"] for x in chunk),
                    "l": min(x["l"] for x in chunk),
                    "c": chunk[-1]["c"]
                })
            return grouped[-20:]
        return norm[-20:]
    except Exception as e:
        print(f"Candle fetch fallback ({yahoo_ticker} {interval}): {e}")
        return [{"o": spot_price, "h": spot_price, "l": spot_price, "c": spot_price}]

# 1. Fetch Live Prices & Multi-Timeframe Candles for BOTH XAU/USD and BTC/USD
gold_price = get_live_price("XAU", "GC=F")
btc_price = get_live_price("BTC", "BTC-USD")

gold_4h = get_normalized_candles("GC=F", "1h", "15d", gold_price, group_size=4)
gold_1h = get_normalized_candles("GC=F", "1h", "4d", gold_price, group_size=1)
gold_15m = get_normalized_candles("GC=F", "15m", "2d", gold_price, group_size=1)

btc_4h = get_normalized_candles("BTC-USD", "1h", "15d", btc_price, group_size=4)
btc_1h = get_normalized_candles("BTC-USD", "1h", "4d", btc_price, group_size=1)
btc_15m = get_normalized_candles("BTC-USD", "15m", "2d", btc_price, group_size=1)

# 2. Fetch Today's High-Impact USD Forex News
today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
news_list = []
try:
    ff_url = f"https://nfs{dot}faireconomy{dot}media/ff_calendar_thisweek{dot}json"
    events = requests.get(ff_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15).json()
    for ev in events:
        if ev.get("country") == "USD" and ev.get("impact") == "High" and today_str in ev.get("date", ""):
            news_list.append(f"{ev.get('title')} ({ev.get('date')})")
except Exception:
    news_list = ["Calendar unavailable - check ForexFactory manually"]

news_summary = ", ".join(news_list) if news_list else "No High-Impact USD news today"

# 3. Ask OpenAI to Analyze BOTH XAU/USD and BTC/USD Top-Down (4H -> 1H -> M15)
prompt = f"""You are an active intraday XAU/USD (Spot Gold) & BTC/USD (Bitcoin) analyst for an XM Standard account ($30 capital, 0.01 lots ONLY, max $1.50 risk).
Today's High-Impact USD News (UTC): {news_summary}

=== ASSET 1: XAU/USD (Spot Gold) | Live Price: {gold_price} ===
True 4H Candles: {json.dumps(gold_4h)}
True 1H Candles: {json.dumps(gold_1h)}
True M15 Candles: {json.dumps(gold_15m)}

=== ASSET 2: BTC/USD (Bitcoin) | Live Price: {btc_price} ===
True 4H Candles: {json.dumps(btc_4h)}
True 1H Candles: {json.dumps(btc_1h)}
True M15 Candles: {json.dumps(btc_15m)}

Analyze BOTH assets Top-Down (4H -> 1H -> M15, NEVER M5):
1. 4H Direction & Map: Overall Trendline slope & major Support/Resistance (SNR) swing levels.
2. 1H Confirmation: Momentum, Break of Structure (BOS), or pullback into SNR/Order Block.
3. M15 Entry Trigger: M15 reaction at SNR, Trendline touch/breakout, or momentum continuation.
4. Trigger Rule: Whenever price is near a key SNR/Trendline level OR showing clear 1H/M15 momentum/pullback continuation (at least 2 of 3 timeframes aligned), output "SIGNAL" with "BUY" or "SELL". Only output "NO SETUP" if flat/sideways with zero momentum.

Respond ONLY in valid JSON with this exact structure:
{{
  "news_alert": "1 short line on today's USD news impact",
  "gold": {{
    "status": "SIGNAL" or "NO SETUP",
    "direction": "BUY" or "SELL" or "NONE",
    "htf_4h": "1 short line on 4H trendline & SNR",
    "conf_1h": "1 short line on 1H BOS/structure",
    "setup_m15": "1 short line on M15 SNR/trendline setup"
  }},
  "btc": {{
    "status": "SIGNAL" or "NO SETUP",
    "direction": "BUY" or "SELL" or "NONE",
    "htf_4h": "1 short line on 4H trendline & SNR",
    "conf_1h": "1 short line on 1H BOS/structure",
    "setup_m15": "1 short line on M15 SNR/trendline setup"
  }}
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
    timeout=35
)

if ai_res.status_code != 200:
    raise Exception(f"OpenAI Error {ai_res.status_code}: {ai_res.text}")

data = json.loads(ai_res.json()["choices"][0]["message"]["content"])

def format_asset(name, price, info, sl_dist, sl_label):
    if info["status"] == "SIGNAL" and info["direction"] in ["BUY", "SELL"]:
        d = info["direction"]
        if d == "BUY":
            sl = round(price - sl_dist, 2)
            tp1 = round(price + sl_dist, 2)
            tp2 = round(price + (sl_dist * 2), 2)
        else:
            sl = round(price + sl_dist, 2)
            tp1 = round(price - sl_dist, 2)
            tp2 = round(price - (sl_dist * 2), 2)
        return (
            f"🚨 *{name} M15 SIGNAL: {d}* 🚨\n"
            f"• *Entry:* {price:.2f}\n"
            f"• *SL:* {sl:.2f} ({sl_label} / -$1.50)\n"
            f"• *TP1 (1:1):* {tp1:.2f} | *TP2 (1:2):* {tp2:.2f}\n"
            f"• *4H:* {info['htf_4h']}\n"
            f"• *1H:* {info['conf_1h']}\n"
            f"• *M15:* {info['setup_m15']}"
        )
    return (
        f"⏳ *{name} SCAN: NO SETUP* ({price:.2f})\n"
        f"• *4H:* {info['htf_4h']}\n"
        f"• *1H:* {info['conf_1h']}\n"
        f"• *M15:* {info['setup_m15']}"
    )

# 4. Build Combined Telegram Message (XAU/USD: 1.50 pts SL | BTC/USD: 150.00 pts SL = $1.50 risk at 0.01 lots)
gold_block = format_asset("XAU/USD", gold_price, data["gold"], 1.50, "15 pips")
btc_block = format_asset("BTC/USD", btc_price, data["btc"], 150.00, "$150 move")

signal_text = (
    f"{gold_block}\n\n"
    f"━━━━━━━━━━━━━━━━━━\n\n"
    f"{btc_block}\n\n"
    f"📰 *News Watch:* {data['news_alert']}\n"
    f"⚠️ *STRICT RULE:* WAIT FOR ONGOING M15 CANDLE TO CLOSE BEFORE ENTERING! (XM Standard: 0.01 lots ONLY)"
)

# 5. Send to Telegram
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
