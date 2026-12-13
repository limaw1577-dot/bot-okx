# BOT CACADOR - BLOFIN - COMPLETO - COM ARRANQUE PRA QUALQUER MOEDA
import time
import os
import requests
import pandas as pd
import threading
from flask import Flask
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
def enviar_telegram(msg):
    if not TELEGRAM_TOKEN or not CHAT_ID:
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
        print(f"Telegram enviado: {msg[:50]}")
    except Exception as e:
        print(f"Erro Telegram: {e}")
app = Flask(__name__)
@app.route('/')
def home():
    return "BOT BLOFIN RODANDO - 498 MOEDAS + ARRANQUE"
BASE = "https://openapi.blofin.com"
COOLDOWN_MIN = 120
MAX_MOVE_24H = 70
VOLUME_MULT = 3.0
HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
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
        url2 = f"{BASE}/api/v1/market/tickers?instType=SWAP"
        data2 = get_json_com_retry(url2)
        for s in data2.get('data', []):
            if s['instId'].endswith('USDT'):
                symbols.append(s['instId'])
    if not symbols:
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
        return ["BTC-USDT", "ETH-USDT", "SOL-USDT", "DOGE-USDT", "XRP-USDT"]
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

# --- NOVO: NOTÍCIAS + TRENDING ---
noticias_cache = {"tempo": 0, "moedas": set()}
def get_moedas_com_noticia():
    if time.time() - noticias_cache["tempo"] < 600 and noticias_cache["moedas"]:
        return noticias_cache["moedas"]
    moedas = set()
    try:
        r = requests.get("https://cryptopanic.com/api/v1/posts/?auth_token=&public=true&kind=news", headers=HEADERS, timeout=10).json()
        for post in r.get("results", [])[:30]:
            for c in post.get("currencies", []):
                if c.get("code"):
                    moedas.add(c["code"] + "-USDT")
    except Exception as e:
        print(f"Erro notícias: {e}")
    try:
        r2 = requests.get("https://api.coingecko.com/api/v3/search/trending", headers=HEADERS, timeout=10).json()
        for item in r2.get("coins", [])[:15]:
            sym = item["item"]["symbol"].upper()
            moedas.add(sym + "-USDT")
    except Exception as e:
        print(f"Erro trending: {e}")
    noticias_cache["tempo"] = time.time()
    noticias_cache["moedas"] = moedas
    print(f"Notícias + Trending: {len(moedas)} moedas quentes")
    return moedas

def analisar(symbol):
    df = get_klines_blofin(symbol)
    if df is None or len(df) < 50:
        return None
    close = df['close'].iloc[-1]
    open_candle = df['open'].iloc[-1]
    ma21 = df['close'].rolling(21).mean().iloc[-1]
    rsi_series = calc_rsi(df)
    rsi_v = rsi_series.iloc[-1]
    adx_v = calc_adx(df).iloc[-1]
    vol_atual = df['vol'].iloc[-1]
    vol_media = df['vol'].tail(20).mean()
    vol_mult = vol_atual / vol_media if vol_media > 0 else 0
    if symbol in ultimo_sinal and time.time() - ultimo_sinal[symbol] < COOLDOWN_MIN * 60:
        return None

    # --- NOVO: NOTÍCIA + ALAVANCAGEM ---
    moedas_quentes = get_moedas_com_noticia()
    tem_noticia = symbol in moedas_quentes
    if tem_noticia and adx_v > 30 and vol_mult >= 2.5:
        alav = "5x"
    else:
        alav = "3x"
    tag_noticia = "🔥 COM NOTÍCIA" if tem_noticia else "⚡ SEM NOTÍCIA - ARRANQUE FORTE"

    var_candle = (close - open_candle) / open_candle * 100
    # --- NOVO: ARRANQUE PEGA EMBAIXO - COM NOTÍCIA ENTRA MAIS CEDO ---
    arranque_long_noticia = tem_noticia and var_candle >= 3 and vol_mult >= 1.5 and close > ma21
    arranque_long_forte = (not tem_noticia) and var_candle >= 5 and vol_mult >= 2 and close > ma21
    if arranque_long_noticia or arranque_long_forte:
        ultimo_sinal[symbol] = time.time()
        stop_arranque = df['low'].iloc[-1]
        posicoes_abertas[symbol] = {'lado': 'LONG', 'entrada': close, 'topo': close, 'stop': stop_arranque, 'realizou_50': False, 'alav': alav, 'ultimo_stop_aviso': stop_arranque}
        return f"🟢 ARRANQUE LONG - {symbol} - OPERAR NA BLOFIN | Entrada: {close:.4f} | Alav: {alav} | {tag_noticia} | Vela 15m: +{var_candle:.1f}% | Volume {vol_mult:.1f}x | RSI: {rsi_v:.0f} | Stop: {stop_arranque:.4f}"
    arranque_short_noticia = tem_noticia and var_candle <= -3 and vol_mult >= 1.5 and close < ma21
    arranque_short_forte = (not tem_noticia) and var_candle <= -5 and vol_mult >= 2 and close < ma21
    if arranque_short_noticia or arranque_short_forte:
        ultimo_sinal[symbol] = time.time()
        stop_arranque = df['high'].iloc[-1]
        posicoes_abertas[symbol] = {'lado': 'SHORT', 'entrada': close, 'fundo': close, 'stop': stop_arranque, 'realizou_50': False, 'alav': alav, 'ultimo_stop_aviso': stop_arranque}
        return f"🔴 ARRANQUE SHORT - {symbol} - OPERAR NA BLOFIN | Entrada: {close:.4f} | Alav: {alav} | {tag
