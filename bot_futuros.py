# BOT CACADOR - BLOFIN - COM TELEGRAM + VARREDURA + MODO ARRANQUE PRA QUALQUER MOEDA
import time
import os
import requests
import pandas as pd
import threading
from flask import Flask

# ============ TELEGRAM ============
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

def enviar_telegram(msg):
    if not TELEGRAM_TOKEN or not CHAT_ID:
        print("Telegram sem TOKEN ou CHAT_ID - pulando envio")
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
        print(f"Telegram enviado: {msg[:50]}")
    except Exception as e:
        print(f"Erro Telegram: {e}")

# ============ FLASK ============
app = Flask(__name__)

@app.route('/')
def home():
    return "BOT BLOFIN RODANDO - 498 MOEDAS + ARRANQUE"

# ============ CONFIG ============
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
    open_candle = df['open'].iloc[-1]
    ma21 = df['close'].rolling(21).mean().iloc[-1]
    rsi_v = calc_rsi(df).iloc[-1]
    adx_v = calc_adx(df).iloc[-1]
    vol_atual = df['vol'].iloc[-1]
    vol_media = df['vol'].tail(20).mean()
    vol_mult = vol_atual / vol_media if vol_media > 0 else 0

    # Cooldown vale pra qualquer modo
    if symbol in ultimo_sinal and time.time() - ultimo_sinal[symbol] < COOLDOWN_MIN * 60:
        return None

    # ============ MODO ARRANQUE - QUALQUER MOEDA ============
    # Vela atual de 15m
    var_candle = (close - open_candle) / open_candle * 100

    # ARRANQUE LONG: subiu +5% na vela + volume 2x + acima da MA21
    if var_candle >= 5 and vol_mult >= 2 and close > ma21:
        ultimo_sinal[symbol] = time.time()
        stop_arranque = df['low'].iloc[-1]
        posicoes_abertas[symbol] = {'lado': 'LONG', 'entrada': close, 'topo': close, 'stop': stop_arranque, 'realizou_50': False}
        return f"ARRANQUE LONG - {symbol} - OPERAR NA BLOFIN | Entrada: {close:.4f} | Vela 15m: +{var_candle:.1f}% | Volume {vol_mult:.1f}x | RSI: {rsi_v:.0f} | Stop: {stop_arranque:.4f}"

    # ARRANQUE SHORT: caiu -5% na vela + volume 2x + abaixo da MA21
    if var_candle <= -5 and vol_mult >= 2 and close < ma21:
        ultimo_sinal[symbol] = time.time()
        stop_arranque = df['high'].iloc[-1]
        posicoes_abertas[symbol] = {'lado': 'SHORT', 'entrada': close, 'fundo': close, 'stop': stop_arranque, 'realizou_50': False}
        return f"ARRANQUE SHORT - {symbol} - OPERAR NA BLOFIN | Entrada: {close:.4f} | Vela 15m: {var_candle:.1f}% | Volume {vol_mult:.1f}x | RSI: {rsi_v:.0f} | Stop: {stop_arranque:.4f}"

    # ============ MODO NORMAL - ROMPIMENTO LENTO ============
    lateral = df.tail(32)
    range_lateral = (lateral['high'].max() - lateral['low'].min()) / lateral['close'].mean() * 100
    if range_lateral > 4:
        return None
    ma20 = df['close'].rolling(20).mean().iloc[-1]
    std = df['close'].rolling(20).std().iloc[-1]
    largura = ((ma20 + 2 * std) - (ma20 - 2 * std)) / ma20 * 100
    if largura > 3.5:
        return None
    if vol_mult < VOLUME_MULT:
        return None
    if len(df) >= 96:
        variacao_24h = (close - df['close'].iloc[-96]) / df['close'].iloc[-96] * 100
        if abs(variacao_24h) > MAX_MOVE_24H:
            return None
    maxima_lateral = lateral['high'].max()
    minima_lateral = lateral['low'].min()
    if close > maxima_lateral and close > ma21 and adx_v > 20 and 55 <= rsi_v <= 68:
        ultimo_sinal[symbol] = time.time()
        posicoes_abertas[symbol] = {'lado': 'LONG', 'entrada': close, 'topo': close, 'stop': minima_lateral, 'realizou_50': False}
        return f"INICIO LONG - {symbol} - OPERAR NA BLOFIN | Entrada: {close:.4f} | Stop: {minima_lateral:.4f} | RSI: {rsi_v:.0f} | ADX: {adx_v:.0f} | Volume {vol_mult:.1f}x"
    if close < minima_lateral and close < ma21 and adx_v > 20 and 32 <= rsi_v <= 45:
        ultimo_sinal[symbol] = time.time()
        posicoes_abertas[symbol] = {'lado': 'SHORT', 'entrada': close, 'fundo': close, 'stop': maxima_lateral, 'realizou_50': False}
        return f"INICIO SHORT - {symbol} - OPERAR NA BLOFIN | Entrada: {close:.4f} | Stop: {maxima_lateral:.4f} | RSI: {rsi_v:.0f} | ADX: {adx_v:.0f} | Volume {vol_mult:.1f}x"
    return None

def analisar_saida(symbol):
    if symbol not in posicoes_abertas:
        return None
    pos = posicoes_abertas[symbol]
    df = get_klines_blofin(symbol)
    if df is None or len(df) < 22:
        return None
    close = df['close'].iloc[-1]
    ma21 = df['close'].rolling(21).mean().iloc[-1]
    vol_atual = df['vol'].iloc[-1]
    vol_media = df['vol'].tail(20).mean()
    lado = pos['lado']
    entrada = pos['entrada']
    if lado == 'LONG':
        lucro = (close - entrada) / entrada * 100
        if close > pos['topo']:
            pos['topo'] = close
        if lucro >= 25 and not pos['realizou_50']:
            pos['realizou_50'] = True
            return f"REALIZA 50% - {symbol} - BLOFIN | Entrou: {entrada:.4f} | Agora: {close:.4f} | Lucro: +{lucro:.1f}%"
        queda = (pos['topo'] - close) / pos['topo'] * 100
        if close < ma21 or queda >= 10 or vol_atual < vol_media * 0.5:
            del posicoes_abertas[symbol]
            return f"SAI DE TUDO LONG - {symbol} - BLOFIN | Entrou: {entrada:.4f} | Saiu: {close:.4f} | Lucro: +{lucro:.1f}%"
    if lado == 'SHORT':
        lucro = (entrada - close) / entrada * 100
        if close < pos['fundo']:
            pos['fundo'] = close
        if lucro >= 25 and not pos['realizou_50']:
            pos['realizou_50'] = True
            return f"REALIZA 50% - {symbol} - BLOFIN | Entrou: {entrada:.4f} | Agora: {close:.4f} | Lucro: +{lucro:.1f}%"
        subida = (close - pos['fundo']) / pos['fundo'] * 100
        if close > ma21 or subida >= 10 or vol_atual < vol_media * 0.5:
            del posicoes_abertas[symbol]
            return f"SAI DE TUDO SHORT - {symbol} - BLOFIN | Entrou: {entrada:.4f} | Saiu: {close:.4f} | Lucro: +{lucro:.1f}%"
    return None

def rodar():
    symbols = get_symbols_blofin()
    print(f"Varrendo {len(symbols)} moedas - sinais pra Blofin...")
    sinais_hoje = 0
    for sym in symbols:
        try:
            saida = analisar_saida(sym)
            if saida:
                print(saida)
                enviar_telegram(saida)
                sinais_hoje += 1
                time.sleep(0.3)
                continue
            sinal = analisar(sym)
            if sinal:
                print(sinal)
                enviar_telegram(sinal)
                sinais_hoje += 1
        except Exception as e:
            print(f"Erro {sym}: {e}")
            continue
        time.sleep(0.3)
    print(f"✅ Varredura concluida - {len(symbols)} ativos analisados - {sinais_hoje} sinais - {len(posicoes_abertas)} posicoes abertas")

def loop_bot():
    print("BOT CACADOR BLOFIN INICIADO - LONG + SHORT + ARRANQUE")
    enviar_telegram("BOT LIGADO ✅ - Varrendo 498 moedas - LONG + SHORT + ARRANQUE - BLOFIN")
    while True:
        try:
            rodar()
        except Exception as e:
            print(f"Erro geral: {e}")
        print("Aguardando 15min...")
        time.sleep(900)

threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    print(f"Flask rodando na porta {port}")
    app.run(host="0.0.0.0", port=port)
