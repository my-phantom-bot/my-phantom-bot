import yfinance as yf
import pandas as pd
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
import asyncio
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

def keep_alive():
    port = int(os.environ.get("PORT", 10000))
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
        def log_message(self, *args):
            pass
    server = HTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

TOKEN = os.getenv("BOT_TOKEN")

last_alert_state = "none"
chat_id_saved = None

def get_scan():
    data = yf.download("GC=F", period="1d", interval="5m", progress=False)
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.get_level_values(0)
    data = data.tail(20).copy()
    current = float(data['Close'].iloc[-1])
    support = float(data['Low'].min())
    resistance = float(data['High'].max())
    return current, support, resistance

async def scan_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    current, support, resistance = get_scan()
    dist_res = resistance - current
    dist_sup = current - support
    if current > resistance:
        signal = f"🟢 BUY BREAKOUT above {resistance:.2f}"
    elif current < support:
        signal = f"🔴 SELL BREAKDOWN below {support:.2f}"
    elif dist_res < 1.5:
        signal = f"🟡 AT RESISTANCE {resistance:.2f}"
    elif dist_sup < 1.5:
        signal = f"🟡 AT SUPPORT {support:.2f}"
    else:
        signal = f"⚪ NO TRADE - In middle"
    await update.message.reply_text(f"📊 GOLD SCAN\nPrice: {current:.2f}\nSupport: {support:.2f}\nResistance: {resistance:.2f}\n\n{signal}")

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global chat_id_saved
    chat_id_saved = update.effective_chat.id
    await update.message.reply_text("👋 Auto-Alert Bot is ON 24/7!\nI will ping you when Gold hits support/resistance or breaks out.\nYou can still use /scan anytime.")

async def auto_loop(app):
    global last_alert_state, chat_id_saved
    await asyncio.sleep(10)
    while True:
        try:
            if chat_id_saved is not None:
                current, support, resistance = get_scan()
                dist_res = resistance - current
                dist_sup = current - support
                new_state = "none"
                msg = None
                if current > resistance:
                    new_state = "breakout_buy"
                    msg = f"🚨 BREAKOUT!\nGold {current:.2f} BROKE above {resistance:.2f}\n🟢 BUY Setup\nSL: {current-3:.2f} | TP: {current+5:.2f}"
                elif current < support:
                    new_state = "breakdown_sell"
                    msg = f"🚨 BREAKDOWN!\nGold {current:.2f} BROKE below {support:.2f}\n🔴 SELL Setup\nSL: {current+3:.2f} | TP: {current-5:.2f}"
                elif dist_res < 1.5:
                    new_state = "at_res"
                    msg = f"⚠️ Gold at Resistance {resistance:.2f}\nPrice: {current:.2f}\nWatch for breakout"
                elif dist_sup < 1.5:
                    new_state = "at_sup"
                    msg = f"⚠️ Gold at Support {support:.2f}\nPrice: {current:.2f}\nWatch for bounce/break"
                if msg:
                    await app.bot.send_message(chat_id=chat_id_saved, text=msg)
                    last_alert_state = new_state
        except Exception as e:
            print(f"Auto check error: {e}")
        await asyncio.sleep(300)

async def post_init(app):
    pass

def main():
        keep_alive()
    app = ApplicationBuilder().token(TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("scan", scan_cmd))
    print("Bot is running on Render 24/7...")
    app.run_polling()

if __name__ == "__main__":
     main()
#auto deploy 
