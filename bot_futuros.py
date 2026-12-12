# BOT CAÇADOR DE INÍCIO DE TENDÊNCIA - BLOFIN - COMPLETO CORRIGIDO
# LONG + SHORT | Lateral + Squeeze + Volume + Rompimento + ADX + RSI + MA21
# Anti-falso + Cooldown 2h + Bloqueia se já andou +15% + Trailing + Realiza 50%

import time
import requests
import pandas as pd

BASE = "https://openapi.blofin.com"
TIMEFRAME = "15m"
COOLDOWN_MIN = 120
MAX_MOVE_24H = 15
VOLUME_MULT = 3.0

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json"
}

ultimo_sinal = {}
posicoes_abertas = {}

# ============ BLOFIN API COM RETRY ============
def get_json_com_retry(url, tentativas=3):
    for i in range(tentativas):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            # Se vier vazio ou HTML, tenta de novo
            if not r.text or r.text.strip().startswith("<"):
                print(f"Tentando de novo, resposta vazia: {url}")
                time.sleep(1)
                continue
            return r.json()
        except Exception as e:
            print(f"Retry {i+1} falhou: {url} - {e}")
            time.sleep(1)
    return {"data": []}

def get_symbols_blofin():
    url = f"{BASE}/api/v1/market/instruments?instType=SWAP"
    data = get_json_com_retry(url)
    symbols = []
    for s in data.get('data', []):
        if s['instId'].endswith('USDT'):
            symbols.append(s['instId'])
    print(f"Achou {len(symbols)} moedas na Blofin")
    if not symbols:
        return ["BTC-USDT", "ETH-USDT", "SOL-USDT", "DOGE-USDT", "XRP-USDT", "AT-USDT"]
    return symbols

def get_klines_blofin(instId, limit=100):
    url = f"{BASE}/api/v1/market/candles?instId={instId}&bar=15m&limit={limit}"
    data = get_json_com_retry(url)
    rows = sorted(data.get('data', []), key=lambda x: int(x[0]))
    if not rows:
        return None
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
    adx = (dm / tr.replace(0, 0.00001) * 100).fillna(0)
    return adx

# ============ ANALISAR ENTRADA ============
def analisar(symbol):
    df = get_klines_blofin(symbol)
    if df is None or len(df) < 50:
        return None

    close = df['close'].iloc[-1]
    ma21 = df['close'].rolling(21).mean().iloc[-1]
    rsi_v = calc_rsi(df).iloc[-1]
    adx_v = calc_adx(df).iloc[-1]

    # 1. Lateralização 6-12h - últimos 32 candles de 15m = 8h
    lateral = df.tail(32)
    range_lateral = (lateral['high'].max() - lateral['low'].min()) / lateral['close'].mean() * 100
    if range_lateral > 4:
        return None

    # 2. Bollinger Squeeze
    ma20 = df['close'].rolling(20).mean().iloc[-1]
    std = df['close'].rolling(20).std().iloc[-1]
    upper = ma20 + 2 * std
    lower = ma20 - 2 * std
    largura = (upper - lower) / ma20 * 100
    if largura > 3.5:
        return None

    # 3. Volume explodindo 3x
    vol_atual = df['vol'].iloc[-1]
    vol_media = df['vol'].tail(20).mean()
    vol_mult = vol_atual / vol_media if vol_media > 0 else 0
    if vol_mult < VOLUME_MULT:
        return None

    # 4. Anti-falso: se já andou mais de 15% em 24h, bloqueia
    if len(df) >= 96:
        variacao_24h = (close - df['close'].iloc[-96]) / df['close'].iloc[-96] * 100
        if abs(variacao_24h) > MAX_MOVE_24H:
            return None

    # 5. Cooldown 2h por moeda
    if symbol in ultimo_sinal and time.time() - ultimo_sinal[symbol] < COOLDOWN_MIN * 60:
        return None

    maxima_lateral = lateral['high'].max()
    minima_lateral = lateral['low'].min()

    # ===== LONG =====
    if close > maxima_lateral and close > ma21 and adx_v > 20 and 55 <= rsi_v <= 68:
        ultimo_sinal[symbol] = time.time()
        posicoes_abertas[symbol] = {
            'lado': 'LONG', 'entrada': close, 'topo': close,
            'stop': minima_lateral, 'realizou_50': False
        }
        return (
            f"🚀 INÍCIO LONG - {symbol}\n"
            f"6h de lado | Squeeze | Volume {vol_mult:.1f}x | Rompeu {maxima_lateral:.4f}\n"
            f"Entrada: {close:.4f} | Stop: {minima_lateral:.4f}\n"
            f"RSI: {rsi_v:.0f} | ADX: {adx_v:.0f} | MA21: {ma21:.4f}\n"
            f"Alvo: SURFAR - sai só se perder MA21"
        )

    # ===== SHORT =====
    if close < minima_lateral and close < ma21 and adx_v > 20 and 32 <= rsi_v <= 45:
        ultimo_sinal[symbol] = time.time()
        posicoes_abertas[symbol] = {
            'lado': 'SHORT', 'entrada': close, 'fundo': close,
            'stop': maxima_lateral, 'realizou_50': False
        }
        return (
            f"🔻 INÍCIO SHORT - {symbol}\n"
            f"6h de lado | Squeeze | Volume {vol_mult:.1f}x | Perdeu {minima_lateral:.4f}\n"
            f"Entrada: {close:.4f} | Stop: {maxima_lateral:.4f}\n"
            f"RSI: {rsi_v:.0f} | ADX: {adx_v:.0f} | MA21: {ma21:.4f}\n"
            f"Alvo: SURFAR - sai só se voltar pra MA21"
        )

    return None

# ============ ANALISAR SAÍDA / TRAILING ============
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
            return f"💰 REALIZA 50% - {symbol}\nEntrou: {pos['entrada']:.4f} | Agora: {close:.4f} | Lucro: +{lucro:.1f}%\nTira metade, resto roda sem risco"
        queda_do_topo = (pos['topo'] - close) / pos['topo'] * 100
        if close < ma21 or queda_do_topo >= 10 or vol_atual < vol_media * 0.5:
            del posicoes_abertas[symbol]
            return f"🚨 SAI DE TUDO LONG - {symbol}\nEntrou: {pos['entrada']:.4f} | Saiu: {close:.4f} | Lucro: +{lucro:.1f}%\nMotivo: Perdeu MA21 / Caiu 10% do topo / Volume secou"

    if pos['lado'] == 'SHORT':
        lucro = (pos['entrada'] - close) / pos['entrada'] * 100
        if close < pos['fundo']:
            pos['fundo'] = close
        if lucro >= 25 and not pos['realizou_50']:
            pos['realizou_50'] = True
            return f"💰 REALIZA 50% - {symbol}\nEntrou: {pos['entrada']:.4f} | Agora: {close:.4f} | Lucro: +{lucro:.1f}%\nTira metade, resto roda sem risco"
        subida_do_fundo = (close - pos['fundo']) / pos['fundo'] * 100
        if close > ma21 or subida_do_fundo >= 10 or vol_atual < vol_media * 0.5:
            del posicoes_abertas[symbol]
            return f"🚨 SAI DE TUDO SHORT - {symbol}\nEntrou: {pos['entrada']:.4f} | Saiu: {close:.4f} | Lucro: +{lucro:.1f}%\nMotivo: Voltou pra MA21 / Subiu 10% do fundo / Volume secou"
    return None

# ============ LOOP PRINCIPAL ============
def rodar():
    symbols = get_symbols_blofin()
    print(f"Varrendo {len(symbols)} moedas na Blofin...")
    for sym in symbols:
        try:
            saida = analisar_saida(sym)
            if saida:
                print(saida)
                time.sleep(0.3)
                continue
            sinal = analisar(sym)
            if sinal:
                print(sinal)
        except Exception as e:
            print(f"Erro {sym}: {e}")
            continue
        time.sleep(0.3)  # pausa pra Blofin não bloquear

print("BOT CAÇADOR BLOFIN INICIADO - LONG + SHORT")
while True:
    try:
        rodar()
    except Exception as e:
        print(f"Erro geral: {e}")
    print("Aguardando 15min...")
    time.sleep(900)
