import threading
from flask import Flask

web = Flask(__name__)
@web.route("/")
def home():
    return "Bot is running"

def run_web():
    import os
    web.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))

threading.Thread(target=run_web, daemon=True).start()
import yfinance as yf
import pandas as pd
import numpy as np
import os
import asyncio
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

TOKEN = os.getenv("BOT_TOKEN")

# Same symbols as your MT5 program, in Yahoo format
MARKETS = {
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "XAUUSD": "GC=F",  # Gold
}

LAST_SIGNAL = {s: "NO TRADE" for s in MARKETS}
CHAT_ID = None

def analyse_market(symbol, yahoo_symbol):
    df = yf.download(yahoo_symbol, period="2d", interval="5m", progress=False)
    if df is None or len(df) < 220:
        return "NO TRADE", f"{symbol}: NO TRADE - Not enough data"
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.iloc[:-1].copy()  # exclude forming candle

    df["EMA50"] = df["Close"].ewm(span=50, adjust=False).mean()
    df["EMA200"] = df["Close"].ewm(span=200, adjust=False).mean()

    delta = df["Close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["RSI"] = 100 - (100 / (1 + rs))

    ema12 = df["Close"].ewm(span=12, adjust=False).mean()
    ema26 = df["Close"].ewm(span=26, adjust=False).mean()
    df["MACD"] = ema12 - ema26
    df["SIGNAL_LINE"] = df["MACD"].ewm(span=9, adjust=False).mean()

    prev_close = df["Close"].shift(1)
    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - prev_close).abs(),
        (df["Low"] - prev_close).abs()
    ], axis=1).max(axis=1)
    df["ATR"] = tr.rolling(14).mean()

    last = df.iloc[-1]
    rsi = float(last["RSI"])
    atr = float(last["ATR"])
    entry = float(last["Close"])

    bullish = last["EMA50"] > last["EMA200"] and last["Close"] > last["EMA50"]
    bearish = last["EMA50"] < last["EMA200"] and last["Close"] < last["EMA50"]
    macd_bullish = last["MACD"] > last["SIGNAL_LINE"]
    macd_bearish = last["MACD"] < last["SIGNAL_LINE"]

    signal = "NO TRADE"
    reason = "Indicators do not agree"
    if bullish and macd_bullish and 50 < rsi < 70:
        signal = "BUY"
        reason = "Bullish trend and momentum confirmed"
    elif bearish and macd_bearish and 30 < rsi < 50:
        signal = "SELL"
        reason = "Bearish trend and momentum confirmed"
    if rsi >= 70 or rsi <= 30:
        signal = "NO TRADE"
        reason = "Market potentially overextended"

    if signal == "BUY":
        sl = entry - (2 * atr)
        tp = entry + (3 * atr)
    elif signal == "SELL":
        sl = entry + (2 * atr)
        tp = entry - (3 * atr)
    else:
        sl = tp = 0

    report = f"""🤖 MT5 MARKET ANALYST (Mobile Version)
Symbol: {symbol}
Trend: {"BULLISH" if bullish else "BEARISH" if bearish else "SIDEWAYS"}
RSI: {rsi:.2f}
MACD: {float(last['MACD']):.6f}
ATR: {atr:.6f}
━━━━━━━━━━━━━━━━
SIGNAL: {signal}
Confidence: {75 if signal != 'NO TRADE' else 0}%
Reason: {reason}
"""
    if signal != "NO TRADE":
        report += f"\nEntry: {entry:.5f}\nStop Loss: {sl:.5f}\nTake Profit: {tp:.5f}"

    return signal, report

async def check_all(context: ContextTypes.DEFAULT_TYPE):
    global CHAT_ID
    if not CHAT_ID:
        return
    for symbol, yahoo_symbol in MARKETS.items():
        try:
            signal, report = analyse_market(symbol, yahoo_symbol)
            if signal != "NO TRADE" and signal != LAST_SIGNAL[symbol]:
                await context.bot.send_message(chat_id=CHAT_ID, text=report)
                LAST_SIGNAL[symbol] = signal
            elif signal == "NO TRADE":
                LAST_SIGNAL[symbol] = "NO TRADE"
        except Exception as e:
            print(symbol, e)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global CHAT_ID
    CHAT_ID = update.effective_chat.id
    await update.message.reply_text("🤖 Robot started! I will send you BUY/SELL only. Send /scan to check now.")

async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Scanning all markets now... give me 30 sec ⏳")
    for symbol, yahoo_symbol in MARKETS.items():
        try:
            signal, report = analyse_market(symbol, yahoo_symbol)
            await update.message.reply_text(report)
        except Exception as e:
            await update.message.reply_text(f"{symbol}: Error {e}")
    await update.message.reply_text("Scan done ✅")

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("scan", scan))
    app.job_queue.run_repeating(check_all, interval=300, first=10)
    print("Bot running...")
    app.run_polling()
