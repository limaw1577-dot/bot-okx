import os
import time
import ccxt
import pandas as pd
import pandas_ta as ta

# --- SERVIDOR WEB PRO RENDER NÃO MATAR O BOT ---
from flask import Flask
import threading
app = Flask(__name__)

@app.route('/')
def home():
    return "Bot OKX online!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

threading.Thread(target=run_web, daemon=True).start()
# --- FIM DO SERVIDOR WEB ---

# --- CONFIGURAÇÕES ---
API_KEY = os.environ.get("OKX_API_KEY")
API_SECRET = os.environ.get("OKX_API_SECRET")
API_PASSPHRASE = os.environ.get("OKX_API_PASSPHRASE")

SYMBOL = "BTC/USDT:USDT"
TIMEFRAME = "15m"
VALOR_ORDEM = 10  # valor em USDT por operação
ALAVANCAGEM = 10

exchange = ccxt.okx({
    'apiKey': API_KEY,
    'secret': API_SECRET,
    'password': API_PASSPHRASE,
    'options': {'defaultType': 'swap'},
})

def buscar_sinal():
    try:
        bars = exchange.fetch_ohlcv(SYMBOL, TIMEFRAME, limit=100)
        df = pd.DataFrame(bars, columns=['time','open','high','low','close','volume'])
        df['rsi'] = ta.rsi(df['close'], length=14)
        df['ema9'] = ta.ema(df['close'], length=9)
        df['ema21'] = ta.ema(df['close'], length=21)
        last = df.iloc[-1]
        prev = df.iloc[-2]
        print(f"Preço: {last['close']} | RSI: {last['rsi']:.2f} | EMA9: {last['ema9']:.2f} | EMA21: {last['ema21']:.2f}", flush=True)

        if last['ema9'] > last['ema21'] and prev['ema9'] <= prev['ema21'] and last['rsi'] < 70:
            return 'buy'
        if last['ema9'] < last['ema21'] and prev['ema9'] >= prev['ema21'] and last['rsi'] > 30:
            return 'sell'
        return None
    except Exception as e:
        print(f"Erro buscar sinal: {e}", flush=True)
        return None

def executar_ordem(lado):
    try:
        exchange.set_leverage(ALAVANCAGEM, SYMBOL)
        qtd = VALOR_ORDEM / exchange.fetch_ticker(SYMBOL)['last']
        # Fecha posição contrária antes
        try:
            exchange.create_market_order(SYMBOL, 'buy' if lado == 'buy' else 'sell', qtd)
            print(f"ORDEM {lado.upper()} executada! Qtd: {qtd}", flush=True)
        except Exception as e:
            print(f"Erro ordem: {e}", flush=True)
    except Exception as e:
        print(f"Erro executar: {e}", flush=True)

print("Bot iniciado!", flush=True)
while True:
    sinal = buscar_sinal()
    if sinal:
        print(f"SINAL: {sinal}", flush=True)
        executar_ordem(sinal)
    time.sleep(60)
