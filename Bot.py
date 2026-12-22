import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import requests
import time
from datetime import datetime

# =================================
# ROBOT SETTINGS
# =================================

SYMBOLS = ["EURUSD", "GBPUSD", "XAUUSD"]

TIMEFRAME = mt5.TIMEFRAME_M5
CANDLE_COUNT = 300

UPDATE_SECONDS = 300

MAX_SPREAD_POINTS = 35

# Telegram settings
TELEGRAM_TOKEN = "YOUR_BOT_TOKEN"
TELEGRAM_CHAT_ID = "YOUR_CHAT_ID"

# =================================
# TELEGRAM NOTIFICATIONS
# =================================

def send_message(message):

    if "YOUR_BOT_TOKEN" in TELEGRAM_TOKEN:
        print(message)
        return

    url = (
        f"https://api.telegram.org/bot"
        f"{TELEGRAM_TOKEN}/sendMessage"
    )

    data = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message
    }

    try:
        requests.post(url, data=data, timeout=15)
    except Exception as error:
        print("Telegram error:", error)


# =================================
# CONNECT TO MT5
# =================================

def connect_mt5():

    while True:

        if mt5.initialize():

            print("Connected to MT5!")
            return True

        print("MT5 connection failed:", mt5.last_error())

        time.sleep(30)


# =================================
# MARKET ANALYSIS
# =================================

def analyse_market(symbol):

    if not mt5.symbol_select(symbol, True):
        return f"{symbol}: NO TRADE - Symbol unavailable"

    rates = mt5.copy_rates_from_pos(
        symbol,
        TIMEFRAME,
        0,
        CANDLE_COUNT
    )

    if rates is None or len(rates) < 220:
        return f"{symbol}: NO TRADE - Insufficient data"

    df = pd.DataFrame(rates)

    # Exclude the currently forming candle
    df = df.iloc[:-1].copy()

    # EMA indicators
    df["EMA50"] = df["close"].ewm(
        span=50, adjust=False
    ).mean()

    df["EMA200"] = df["close"].ewm(
        span=200, adjust=False
    ).mean()

    # RSI
    delta = df["close"].diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1/14, adjust=False
    ).mean()

    avg_loss = loss.ewm(
        alpha=1/14, adjust=False
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)

    df["RSI"] = 100 - (100 / (1 + rs))

    # MACD
    ema12 = df["close"].ewm(
        span=12, adjust=False
    ).mean()

    ema26 = df["close"].ewm(
        span=26, adjust=False
    ).mean()

    df["MACD"] = ema12 - ema26

    df["SIGNAL"] = df["MACD"].ewm(
        span=9, adjust=False
    ).mean()

    # ATR
    previous_close = df["close"].shift(1)

    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - previous_close).abs(),
        (df["low"] - previous_close).abs()
    ], axis=1).max(axis=1)

    df["ATR"] = tr.rolling(14).mean()

    last = df.iloc[-1]

    # Market information
    tick = mt5.symbol_info_tick(symbol)
    info = mt5.symbol_info(symbol)

    if tick is None or info is None:
        return f"{symbol}: NO TRADE - Missing price data"

    if time.time() - tick.time > 120:
        return f"{symbol}: NO TRADE - Stale market data"

    spread = (tick.ask - tick.bid) / info.point

    if spread > MAX_SPREAD_POINTS:
        return f"{symbol}: NO TRADE - Spread too high"

    # Indicator validation
    if pd.isna(last["RSI"]) or pd.isna(last["ATR"]):
        return f"{symbol}: NO TRADE - Invalid indicators"

    if last["ATR"] <= 0:
        return f"{symbol}: NO TRADE - Invalid volatility"

    # Trend analysis
    bullish = (
        last["EMA50"] > last["EMA200"]
        and last["close"] > last["EMA50"]
    )

    bearish = (
        last["EMA50"] < last["EMA200"]
        and last["close"] < last["EMA50"]
    )

    macd_bullish = last["MACD"] > last["SIGNAL"]
    macd_bearish = last["MACD"] < last["SIGNAL"]

    rsi = last["RSI"]

    # Signal generation
    signal = "NO TRADE"
    confidence = 0
    reason = "Indicators do not agree"

    if bullish and macd_bullish and 50 < rsi < 70:

        signal = "BUY"
        confidence = 75
        reason = "Bullish trend and momentum confirmed"

    elif bearish and macd_bearish and 30 < rsi < 50:

        signal = "SELL"
        confidence = 75
        reason = "Bearish trend and momentum confirmed"

    # Avoid overextended conditions
    if rsi >= 70 or rsi <= 30:

        signal = "NO TRADE"
        confidence = 0
        reason = "Market potentially overextended"

    # Calculate indicative risk levels
    entry = (tick.ask + tick.bid) / 2

    if signal == "BUY":

        stop_loss = entry - (2 * last["ATR"])
        take_profit = entry + (3 * last["ATR"])

    elif signal == "SELL":

        stop_loss = entry + (2 * last["ATR"])
        take_profit = entry - (3 * last["ATR"])

    else:

        stop_loss = 0
        take_profit = 0

    # Report
    report = f"""
🤖 MT5 MARKET ANALYST

Symbol: {symbol}
Time: {datetime.now().strftime('%H:%M:%S')}

Market Price: {entry}
Trend: {"BULLISH" if bullish else "BEARISH" if bearish else "SIDEWAYS"}

RSI: {rsi:.2f}
MACD: {last['MACD']:.6f}
ATR: {last['ATR']:.6f}

Spread: {spread:.1f} points

━━━━━━━━━━━━━━━━

SIGNAL: {signal}

Confidence: {confidence}%

Reason: {reason}

"""

    if signal != "NO TRADE":

        report += f"""
Entry Reference: {entry}
Stop Loss Reference: {stop_loss}
Take Profit Reference: {take_profit}
"""

    else:

        report += "WAIT FOR BETTER MARKET CONDITIONS."

    return report


# =================================
# MAIN ROBOT
# =================================

def main():

    connect_mt5()

    send_message("🤖 MT5 MARKET ROBOT STARTED")

    while True:

        try:

            print("\nStarting market analysis...")

            for symbol in SYMBOLS:

                try:

                    report = analyse_market(symbol)

                    print(report)

                    send_message(report)

                except Exception as error:

                    print(symbol, "Analysis error:", error)

                    send_message(
                        f"⚠️ {symbol}: Analysis error. "
                        "No trading signal issued."
                    )

            print("Next update in 5 minutes.")

        except Exception as error:

            print("Robot error:", error)

            send_message(
                f"⚠️ Robot error: {error}"
            )

        time.sleep(UPDATE_SECONDS)


# =================================
# START
# =================================

if __name__ == "__main__":

    try:
        main()

    except KeyboardInterrupt:

        print("Robot stopped.")

    finally:

        mt5.shutdown()
