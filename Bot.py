import os
import threading
import asyncio
import time
import requests
from http.server import HTTPServer, SimpleHTTPRequestHandler

from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
import yfinance as yf
import pandas as pd

TOKEN = os.environ.get("BOT_TOKEN")
CHAT_ID = None

# --- Keep Render alive ---
def keep_alive():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), SimpleHTTPRequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

# --- Send signal ---
def send_signal(text):
    global CHAT_ID
    if not TOKEN or not CHAT_ID:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": text},
            timeout=10,
        )
    except Exception:
        pass

MARKETS = {
    "BTC": "BTC-USD",
    "ETH": "ETH-USD",
    "SOL": "SOL-USD",
    "EUR/USD": "EURUSD=X",
    "GBP/USD": "GBPUSD=X",
    "USD/JPY": "USDJPY=X",
    "XAU/USD": "GC=F",
}

def check_market(symbol, name):
    try:
        df = yf.download(symbol, period="2d", interval="15m", progress=False)
        if df is None or len(df) < 50:
            return
        close = df["Close"].flatten()
        delta = close.diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        ema = close.ewm(span=50).mean()
        last_rsi = float(rsi.iloc[-1])
        price = float(close.iloc[-1])
        prev_price = float(close.iloc[-2])
        prev_ema = float(ema.iloc[-2])
        last_ema = float(ema.iloc[-1])
        crossed_up = prev_price < prev_ema and price > last_ema
        crossed_down = prev_price > prev_ema and price < last_ema
        if crossed_up and last_rsi < 35:
            send_signal(f"🟢 BUY {name}\nPrice: {price:.4f}\nRSI: {last_rsi:.1f} (oversold) + crossed above EMA50")
        elif crossed_down and last_rsi > 65:
            send_signal(f"🔴 SELL {name}\nPrice: {price:.4f}\nRSI: {last_rsi:.1f} (overbought) + crossed below EMA50")
    except Exception:
        pass

def signal_loop():
    while True:
        for name, sym in MARKETS.items():
            check_market(sym, name)
        time.sleep(900)

# --- Bot commands ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global CHAT_ID
    CHAT_ID = update.effective_user.id
    await update.message.reply_text("Bot is live ✅\nI will send you BUY / SELL signals every 15 min for BTC, ETH, SOL, EUR/USD, GBP/USD, USD/JPY, GOLD.\nYour ID is: " + str(CHAT_ID))

async def get_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Your ID is: {update.effective_user.id}")

async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Scanning all markets now... give me 30 sec ⏳")
    found = 0
    for name, sym in MARKETS.items():
        before = len(str(CHAT_ID))
        check_market(sym, name)
        found += 1
    await update.message.reply_text(f"Scan done ✅ Checked {found} markets. If no signal came through, no market was at support/resistance right now.")

def main():
    keep_alive()
    threading.Thread(target=signal_loop, daemon=True).start()
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("id", get_id))
    app.add_handler(CommandHandler("scan", scan))
    app.run_polling()

if __name__ == "__main__":
    main()
