# BOT CAÇADOR DE INÍCIO DE TENDÊNCIA - LONG + SHORT
# Filtros: lateral + squeeze + volume + rompimento + ADX + RSI + MA21

import time, requests, pandas as pd

# CONFIG
TIMEFRAME = "15m"
COOLDOWN_MIN = 120  # 2h por moeda
MAX_MOVE_24H = 15  # se já andou mais de 15%, bloqueia
VOLUME_MULT = 3.0  # volume tem que ser 3x a média

ultimo_sinal = {}

def get_klines(symbol, limit=100):
    url = f"https://fapi.binance.com/fapi/v1/klines?symbol={symbol}&interval={TIMEFRAME}&limit={limit}"
    data = requests.get(url).json()
    df = pd.DataFrame(data, columns=['time','open','high','low','close','vol','a','b','c','d','e','f'])
    for c in ['open','high','low','close','vol']:
        df[c] = df[c].astype(float)
    return df

def rsi(df, period=14):
    delta = df['close'].diff()
    gain = delta.where(delta>0, 0).rolling(period).mean()
    loss = -delta.where(delta<0, 0).rolling(period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def adx(df, period=14):
    # simplificado: usa variação da MA para medir força
    tr = (df['high'] - df['low']).rolling(period).mean()
    dm = abs(df['close'] - df['close'].shift(1)).rolling(period).mean()
    return (dm / tr * 100).fillna(0)

def analisar(symbol):
    df = get_klines(symbol)
    if len(df) < 50: return None

    close = df['close'].iloc[-1]
    ma21 = df['close'].rolling(21).mean().iloc[-1]
    rsi_v = rsi(df).iloc[-1]
    adx_v = adx(df).iloc[-1]

    # 1. Lateralização 6-12h = últimos 24-48 candles de 15m
    lateral = df.tail(32)
    range_lateral = (lateral['high'].max() - lateral['low'].min()) / lateral['close'].mean() * 100
    if range_lateral > 4:  # andou mais de 4% de lado, não tá quieta
        return None

    # 2. Bollinger Squeeze
    ma20 = df['close'].rolling(20).mean().iloc[-1]
    std = df['close'].rolling(20).std().iloc[-1]
    upper = ma20 + 2*std
    lower = ma20 - 2*std
    largura = (upper - lower) / ma20 * 100
    if largura > 3.5:  # banda aberta, não tá apertada
        return None

    # 3. Volume explodindo
    vol_atual = df['vol'].iloc[-1]
    vol_media = df['vol'].tail(20).mean()
    if vol_atual < vol_media * VOLUME_MULT:
        return None

    # 4. Variação 24h - anti-falso
    variacao_24h = (close - df['close'].iloc[-96]) / df['close'].iloc[-96] * 100 if len(df) >= 96 else 0
    if abs(variacao_24h) > MAX_MOVE_24H:
        return None

    # 5. Cooldown
    if symbol in ultimo_sinal and time.time() - ultimo_sinal[symbol] < COOLDOWN_MIN*60:
        return None

    maxima_lateral = lateral['high'].max()
    minima_lateral = lateral['low'].min()

    # LONG
    if close > maxima_lateral and close > ma21 and adx_v > 20 and 55 <= rsi_v <= 68:
        ultimo_sinal[symbol] = time.time()
        return f"🚀 INÍCIO LONG - {symbol}\n6h de lado | Squeeze | Volume {vol_atual/vol_media:.1f}x | Rompeu {maxima_lateral:.4f}\nEntrada: {close:.4f} | Stop: {minima_lateral:.4f} | RSI: {rsi_v:.0f} | ADX: {adx_v:.0f}\nAlvo: surfar com trailing - sai só se perder MA21"

    # SHORT
    if close < minima_lateral and close < ma21 and adx_v > 20 and 32 <= rsi_v <= 45:
        ultimo_sinal[symbol] = time.time()
        return f"🔻 INÍCIO SHORT - {symbol}\n6h de lado | Squeeze | Volume {vol_atual/vol_media:.1f}x | Perdeu {minima_lateral:.4f}\nEntrada: {close:.4f} | Stop: {maxima_lateral:.4f} | RSI: {rsi_v:.0f} | ADX: {adx_v:.0f}\nAlvo: surfar com trailing - sai só se voltar pra MA21"

    return None

# LOOP
def rodar():
    # busca pares USDT da Binance Futures
    pairs = requests.get("https://fapi.binance.com/fapi/v1/exchangeInfo").json()['symbols']
    symbols = [s['symbol'] for s in pairs if s['symbol'].endswith('USDT') and s['status']=='TRADING']
    print(f"Varrendo {len(symbols)} moedas...")
    for sym in symbols:
        try:
            sinal = analisar(sym)
            if sinal:
                print(sinal)
                # aqui você manda pro Telegram / WhatsApp
        except: pass

while True:
    rodar()
    print("Aguardando 15min...")
    time.sleep(900)
