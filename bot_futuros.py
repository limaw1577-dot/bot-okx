# BOT CAÇADOR - PRA OPERAR NA BLOFIN - COMPLETO FINAL
# Ele CALCULA o sinal e você OPERA na Blofin no celular
# LONG + SHORT | Lateral + Squeeze + Volume + Rompimento + ADX + RSI + MA21

import time
import requests
import pandas as pd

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

# ============ LEITURA - BLOFIN PRIMEIRO, OKX SÓ SE BLOQUEAR ============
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
    # 1. Tenta Blofin - instruments
    url1 = f"{BASE}/api/v1/market/instruments?instType=SWAP"
    data = get_json_com_retry(url1)
    symbols = [s['instId'] for s in data.get('data', []) if s['instId'].endswith('USDT')]

    # 2. Tenta Blofin - tickers
    if not symbols:
        print("Blofin instruments veio 0, tentando tickers Blofin...")
        url2 = f"{BASE}/api/v1/market/tickers?instType=SWAP"
        data2 = get_json_com_retry(url2)
        symbols = [s['instId'] for s in data2.get('data', []) if s['instId'].endswith('USDT')]

    # 3. Plano B: Blofin bloqueou IP do Render, lê preço na OKX só pra calcular
    # O SINAL CONTINUA SENDO PRA OPERAR NA BLOFIN
    if not symbols:
        print("Blofin bloqueou IP do Render, usando OKX só pra LER o preço...")
        try:
            url3 = "https://www.okx.com/api/v5/public/instruments?instType=SWAP"
            d3 = requests.get(url3, headers=HEADERS, timeout=15).json()
            symbols = [s['instId'].replace('-SWAP','') for s in d3.get('data', []) if s['instId'].endswith('USDT-SWAP')]
        except Exception as e:
            print(f"OKX falhou: {e}")

    print(f"Achou {len(symbols)} moedas - SINAIS PRA OPERAR NA BLOFIN")
    if not symbols:
        return ["BTC-USDT", "ETH-USDT", "SOL-USDT", "DOGE-USDT", "XRP-USDT", "AT-USDT"]
    return symbols

def get_klines_blofin(instId, limit=100):
    # 1. Tenta Blofin
    url = f"{BASE}/api/v1/market/candles?instId={instId}&bar=15m&limit={limit}"
    data = get_json_com_retry(url, tentativas=2)
    rows = data.get('data', [])
    # 2. Se Blofin bloqueou, lê na OKX só pra calcular - preço é igual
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
    df = pd.DataFrame(rows, columns=['time','open','high','low','close','vol','a','b','c'])
    for c in ['open','high','low','close','vol']:
        df[c] = df[c].astype(float)
    return df

# ============ INDICADORES ============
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

# ============ ENTRADA ============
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
    largura = ((ma20 + 2*std) - (ma20 - 2*std)) / ma20 * 100
    if largura > 3.5:
        return None

    vol_atual = df['vol'].iloc[-1]
    vol_media = df['vol'].tail(20).mean()
    vol_mult = vol_atual / vol_media if vol_media > 0 else 0
    if vol_mult < VOLUME_MULT:
        return None

    if len(df) >= 96:
        variacao_24h = (close - df['close'].iloc[-96]) / df['close'].iloc[-96] * 100
        if abs(variacao_24h) > MAX_MOVE_24H:
            return None

    if symbol in ultimo_sinal and time.time() - ultimo_sinal[symbol] < COOLDOWN_MIN * 60:
        return None

    maxima_lateral = lateral['high'].max()
    minima_lateral = lateral['low'].min()

    if close > maxima_lateral and close > ma21 and adx_v > 20 and 55 <= rsi_v <= 68:
        ultimo_sinal[symbol] = time.time()
        posicoes_abertas[symbol] = {'lado': 'LONG', 'entrada': close, 'topo': close, 'stop': minima_lateral, 'realizou_50': False}
        return f"🚀 INÍCIO LONG - {symbol} - OPERAR NA BLOFIN\n6h de lado | Squeeze | Volume {vol_mult:.1f}x | Rompeu {maxima_lateral:.4f}\nEntrada: {close:.4f} | Stop: {minima_lateral:.4f} | RSI: {rsi_v:.0f} | ADX: {adx_v:.0f}\nAlvo: SURFAR - sai só se perder MA21"

    if close < minima_lateral and close < ma21 and adx_v > 20 and 32 <= rsi_v <= 45:
        ultimo_sinal[symbol] = time.time()
        posicoes_abertas[symbol] = {'lado': 'SHORT', 'entrada': close, 'fundo': close, 'stop': maxima_lateral, 'realizou_50': False}
        return f"🔻 INÍCIO SHORT - {symbol} - OPERAR NA BLOFIN\n6h de lado | Squeeze | Volume {vol_mult:.1f}x | Perdeu {minima_lateral:.4f}\nEntrada: {close:.4f} | Stop: {maxima_lateral:.4f} | RSI: {rsi_v:.0f} | ADX: {adx_v:.0f}\nAlvo: SURFAR - sai só se voltar pra MA21"
    return None

# ============ SAÍDA ============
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

    if pos['lado'] == 'LONG':
        lucro = (close - pos['entrada']) / pos['entrada'] * 100
        if close > pos['topo']:
            pos['topo'] = close
        if lucro >= 25 and not pos['realizou_50']:
            pos['realizou_50'] = True
            return f"💰 REALIZA 50% - {symbol} - BLOFIN\nEntrou: {pos['entrada']:.4f} | Agora: {close:.4f} | Lucro: +{lucro:.1f}%"
        queda = (pos['topo'] - close) / pos['topo'] * 100
        if close < ma21 or queda >= 10 or vol_atual < vol_media * 0.5:
            del posicoes_abertas[symbol]
            return f"🚨 SAI DE TUDO LONG - {symbol} - BLOFIN\nEntrou: {pos['entrada']:.4f} | Saiu: {close:.4f} | Lucro: +{lucro:.1f}%"

    if pos
