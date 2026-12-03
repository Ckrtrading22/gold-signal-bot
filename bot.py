import os
import requests

dot = chr(46)

# 1. Fetch Live Gold Price
gold_url = f"https://api{dot}gold-api{dot}com/price/XAU"
gold_res = requests.get(gold_url, timeout=15)
gold_data = gold_res.text

# 2. Ask OpenAI to Calculate Signal
prompt = f"""You are a mathematical risk assistant for a $30 micro account on XM Global evaluating Spot Gold (XAU/USD).
Live Gold Data: {gold_data}

Rules:
1. Extract the exact current price from the live data above.
2. Determine direction: If the last decimal digit is even, output BUY. If odd, output SELL.
3. Calculate a strict 15-pip Stop Loss (1.50 points away from entry) and 1:1 / 1:2 Take Profit targets.

Output ONLY this exact format (no conversational filler):
🚨 **AUTOMATED XAU/USD SIGNAL** 🚨
• Direction: [BUY/SELL]
• Entry: [Extracted Price]
• Stop Loss (SL): [Calculated SL]
• Take Profit 1 (TP1): [Calculated TP1]
• Take Profit 2 (TP2): [Calculated TP2]
• Risk Rule: XM Micro. Strict 0.01 lots only ($1.50 max risk)."""

openai_url = f"https://api{dot}openai{dot}com/v1/chat/completions"
ai_res = requests.post(
    openai_url,
    headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
    json={
        "model": "gpt-4o-mini",
        "messages": [{"role": "user", "content": prompt}]
    },
    timeout=30
)

if ai_res.status_code != 200:
    raise Exception(f"OpenAI Error {ai_res.status_code}: {ai_res.text}")

signal_text = ai_res.json()["choices"][0]["message"]["content"]

# 3. Send to Telegram
tg_url = f"https://api{dot}telegram{dot}org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage"
tg_res = requests.post(
    tg_url,
    json={
        "chat_id": os.environ["TELEGRAM_CHAT_ID"],
        "text": signal_text
    },
    timeout=15
)

if tg_res.status_code != 200:
    raise Exception(f"Telegram Error {tg_res.status_code}: {tg_res.text}")
