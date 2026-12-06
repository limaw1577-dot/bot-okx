
import os, time, ccxt, pandas as pd, numpy as np
import pandas_ta as ta
from datetime import datetime
import requests

from flask import Flask
import threading
app = Flask(__name__)
@app.route('/')
def home():
    return "Bot online! 250 moedas Foguete - So sinais"
def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
threading.Thread(target=run_web, daemon=True).start()

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

def enviar_telegram(msg):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Sem TOKEN ou CHAT_ID", flush=True)
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg}, timeout=10)
        print(f"Enviado Telegram: {msg}", flush=True)
    except Exception as e:
        print(f"Erro Telegram: {e}", flush=True)

exchange = ccxt.okx({'options': {'defaultType': 'swap'}, 'enableRateLimit': True})

def analisar(symbol):
    try:
        bars = exchange.fetch_ohlcv(symbol, '1h', limit=100)
        df = pd.DataFrame(bars, columns=['time','open','high','low','close','volume'])
        if len(df) < 30: return None
        preco = df['close'].iloc[-1]
        alta_1h = (preco - df['close'].iloc[-2]) / df['close'].iloc[-2] * 100
        media_vol = df['volume'].iloc[-25:-1].mean()
        if not media_vol or media_vol == 0:
            return None
        vol_x = df['volume'].iloc[-1] / media_vol
        if abs(alta_1h) >= 8 and vol_x >= 5:
            return f"🚀 FOGUETE {symbol} {'LONG' if alta_1h>0 else 'SHORT'} | {alta_1h:+.1f}% em 1h | Vol {vol_x:.1f}x | Preço {preco}"
        df['ema9'] = ta.ema(df['close'], length=9)
        df['ema21'] = ta.ema(df['close'], length=21)
        if df['ema9'].iloc[-1] > df['ema21'].iloc[-1] and df['ema9'].iloc[-2] <= df['ema21'].iloc[-2] and vol_x >= 3:
            return f"📈 TENDENCIA {symbol} LONG | Vol {vol_x:.1f}x | Preço {preco}"
        if df['ema9'].iloc[-1] < df['ema21'].iloc[-1] and df['ema9'].iloc[-2] >= df['ema21'].iloc[-2] and vol_x >= 3:
            return f"📉 TENDENCIA {symbol} SHORT | Vol {vol_x:.1f}x | Preço {preco}"
        return None
    except:
        return None

print("Bot LIGADO - 250 moedas - So sinais!", flush=True)
enviar_telegram("✅ Bot LIGADO - 250 moedas - Só sinais!")

while True:
    try:
        tickers = exchange.fetch_tickers()
        simbolos = [s for s in tickers if '/USDT:USDT' in s]
        # CORREÇÃO AQUI: (x or 0) evita o erro None < None
        simbolos = sorted(simbolos, key=lambda s: (tickers[s].get('quoteVolume') or 0), reverse=True)[:250]
        print(f"\n--- {datetime.now().strftime('%H:%M:%S')} | Analisando {len(simbolos)} moedas ---", flush=True)
        for symbol in simbolos:
            sinal = analisar(symbol)
            if sinal:
                print(sinal, flush=True)
                enviar_telegram(sinal)
    except Exception as e:
        print(f"Erro: {e}", flush=True)
    print("Dormindo 15 min...", flush=True)
    time.sleep(900)
