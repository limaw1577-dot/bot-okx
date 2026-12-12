# BOT CACADOR - PRA OPERAR NA BLOFIN - COMPLETO FINAL COM PORTA
# LONG + SHORT | Lateral + Squeeze + Volume + Rompimento + ADX + RSI + MA21

import time
import os
import requests
import pandas as pd
import threading
from flask import Flask

# ============ PORTA PRO RENDER NAO RECLAMAR ============
app = Flask(__name__)

@app.route('/')
def home():
    return "BOT BLOFIN RODANDO - 498 MOEDAS"

def rodar_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

threading.Thread(target=rodar_flask, daemon=True).start()

# ============ CONFIG ============
BASE = "https://openapi.blofin.com"
COOLDOWN_MIN = 120
MAX_MOVE_24H = 15
VOLUME_MULT = 3.0

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json"
}

ultimo_sinal = {}
posicoes_abertas = {}

def get_json_com_retry(url, tentativas=3):
    for i in range(tentativas):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            if not r.text or r.text.strip().startswith("<"):
                time.sleep(1)
                continue
            return r.json()
        except Exception as e:
            print(f"Retry {i+1} falhou: {e}")
            time.sleep(1)
    return {"data": []}

def get_symbols_blofin():
    url1 = f"{BASE}/api/v1/market/instruments?instType=SWAP"
    data = get_json_com_retry(url1)
    symbols = []
    for s in data.get('data', []):
        if s['instId'].endswith('USDT'):
            symbols.append(s['instId'])
    if not symbols:
        print("Blofin instruments veio 0, tentando tickers Blofin...")
        url2 = f"{BASE}/api/v1/market/tickers?instType=SWAP"
        data2 = get_json_com_retry(url2)
        for s in data2.get('data', []):
            if s['instId'].endswith('USDT'):
                symbols.append(s['instId'])
    if not symbols:
        print("Blofin bloqueou IP do Render, usando OKX so pra LER o preco...")
        try:
            url3 = "https://www.okx.com/api/v5/public/instruments?instType=SWAP"
            d3 = requests.get(url3, headers=HEADERS, timeout=15).json()
            for s in d3.get('data', []):
                if s['instId'].endswith('USDT-SWAP'):
                    symbols.append(s['instId'].replace('-SWAP', ''))
        except Exception as e:
            print(f"OKX falhou: {e}")
    print(f"Achou {len(symbols)} moedas - SINAIS PRA OPERAR NA BLOFIN")
    if not symbols:
        return ["BTC-USDT", "ETH-USDT", "SOL-USDT", "DOGE-USDT", "XRP-USDT", "AT-USDT"]
    return symbols

def get_klines_blofin(instId, limit=100):
    url = f"{BASE}/api/v1/market/candles?instId={instId}&bar=15m&limit={limit}"
    data = get_json_com_retry(url, tentativas=2)
    rows = data.get('data', [])
    if not rows:
        try:
            okx_id = instId + "-SWAP"
            url_okx = f"https://www.okx.com/api/v5/market/candles?instId={okx_id}&bar=15m&limit={limit}"
            data_okx = requests.get(url_okx, headers=HEADERS, timeout=10).json()
            rows = data_okx.get('data', [])
        except:
            rows = []
    if not rows:
        return None
    rows = sorted(rows, key=lambda x: int(x[0]))
    df = pd.DataFrame(rows, columns=['time', 'open', 'high', 'low', 'close', 'vol', 'a', 'b', 'c'])
    for c in ['open', 'high', 'low', 'close', 'vol']:
        df[c] = df[c].astype(float)
    return df

def calc_rsi(df, period=14):
    delta = df['close'].diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = -delta.where(delta < 0, 0).rolling(period).mean()
    rs = gain / loss.replace(0, 0.00001)
    return 100 - (100 / (1 + rs))

def calc_adx(df, period=14):
    tr = (df['high'] - df['low']).rolling(period).mean()
    dm = abs(df['close'] - df['close'].shift(1)).rolling(period).mean()
    return (dm / tr.replace(0, 0.00001) * 100).fillna(0)

def analisar(symbol):
    df = get_klines_blofin(symbol)
    if df is None or len(df) < 50:
        return None
    close = df['close'].iloc[-1]
    ma21 = df['close'].rolling(21).mean().iloc[-1]
    rsi_v = calc_rsi(df).iloc[-1]
    adx_v = calc_adx(df).iloc[-1]
    lateral = df.tail(32)
    range_lateral = (lateral['high'].max() - lateral['low'].min()) / lateral['close'].mean() * 100
    if range_lateral > 4:
        return None
    ma20 = df['close'].rolling(20).mean().iloc[-1]
    std = df['close'].rolling(20).std().iloc[-1]
    largura = ((ma20 + 2 * std) - (ma20 - 2 * std)) / ma20 * 100
    if largura > 3.5:
        return None
    vol_atual = df['vol'].iloc[-1]
    vol_media = df['vol'].tail(20).mean()
    vol_mult = vol_atual / vol_media if vol_media > 0 else 0
    if vol_mult < VOLUME_MULT:
        return None
    if len(df) >= 96:
        variacao_24h = (close - df['close'].iloc[-96]) / df['close'].iloc[-96] * 100
       
