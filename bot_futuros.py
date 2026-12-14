# BOT CACADOR - BLOFIN - COMPLETO - SO LONG - ROMPIMENTO + EMA 21/50/200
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
        url = "https://api.telegram.org/bot" + TELEGRAM_TOKEN + "/sendMessage"
        requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
        print("Telegram enviado")
    except Exception as e:
        print("Erro Telegram: " + str(e))

app = Flask(__name__)

@app.route('/')
def home():
    return "BOT BLOFIN RODANDO - SO LONG - ROMPIMENTO + EMA 21/50/200"

BASE = "https://openapi.blofin.com"
COOLDOWN_MIN = 240
MAX_MOVE_24H = 85
VOLUME_MULT = 1.5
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
            print("Retry falhou: " + str(e))
            time.sleep(1)
    return {"data": []}

def get_symbols_blofin():
    url1 = BASE + "/api/v1/market/instruments?instType=SWAP"
    data = get_json_com_retry(url1)
    symbols = []
    for s in data.get('data', []):
        if s['instId'].endswith('USDT'):
            symbols.append(s['instId'])
    if not symbols:
        url2 = BASE + "/api/v1/market/tickers?instType=SWAP"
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
            print("OKX falhou: " + str(e))
    print("Achou " + str(len(symbols)) + " moedas")
    if not symbols:
        return ["BTC-USDT", "ETH-USDT", "SOL-USDT", "DOGE-USDT", "XRP-USDT"]
    return symbols

def get_klines_blofin(instId, limit=250):
    url = BASE + "/api/v1/market/candles?instId=" + instId + "&bar=15m&limit=" + str(limit)
    data = get_json_com_retry(url, tentativas=2)
    rows = data.get('data', [])
    if not rows:
        try:
            okx_id = instId + "-SWAP"
            url_okx = "https://www.okx.com/api/v5/market/candles?instId=" + okx_id + "&bar=15m&limit=" + str(limit)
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
    if df is None or len(df) < 210:
        return None
    close = df['close'].iloc[-1]
    open_candle = df['open'].iloc[-1]
    prev_close = df['close'].iloc[-2]

    ema21 = df['close'].ewm(span=21, adjust=False).mean()
    ema50 = df['close'].ewm(span=50, adjust=False).mean()
    ema200 = df['close'].ewm(span=200, adjust=False).mean()
    ema21_now = ema21.iloc[-1]
    ema50_now = ema50.iloc[-1]
    ema200_now = ema200.iloc[-1]
    ema21_prev = ema21.iloc[-2]
    ema50_prev = ema50.iloc[-2]
    ma21 = ema21_now

    rsi_series = calc_rsi(df)
    rsi_v = rsi_series.iloc[-1]
    adx_v = calc_adx(df).iloc[-1]
    vol_atual = df['vol'].iloc[-1]
    vol_media = df['vol'].tail(20).mean()
    vol_mult = vol_atual / vol_media if vol_media > 0 else 0

    if symbol in ultimo_sinal and time.time() - ultimo_sinal[symbol] < COOLDOWN_MIN * 60:
        return None

    alav = "3x"

    # --- FILTRO 24H: nao pega moeda que ja bombou demais ---
    if len(df) >= 96:
        variacao_24h = (close - df['close'].iloc[-96]) / df['close'].iloc[-96] * 100
        if abs(variacao_24h) > MAX_MOVE_24H:
            return None

    # ========== 1. ROMPIMENTO DO RANGE COM VOLUME - SO LONG ==========
    # Pega o comeco: moeda andando de lado, rompe o teto com volume
    # Olha as ultimas 40 velas sem contar a atual
    range_df = df.iloc[-41:-1]
    topo_range = range_df['high'].max()
    fundo_range = range_df['low'].min()
    # Tem que ter ficado de lado antes (range nao muito largo)
    altura_range = (topo_range - fundo_range) / fundo_range * 100 if fundo_range > 0 else 999

    rompeu_topo = prev_close <= topo_range and close > topo_range
    # Nao pode ter estourado demais ja (max 3% acima do topo)
    nao_estourado = close <= topo_range * 1.03

    if rompeu_topo and nao_estourado and vol_mult >= 2.0 and close > ema200_now and 45 <= rsi_v <= 72 and altura_range <= 12:
        ultimo_sinal[symbol] = time.time()
        # Stop abaixo do topo rompido (vira suporte) ou minima das ultimas 10 velas
        stop_romp = min(topo_range * 0.97, df['low'].tail(10).min())
        posicoes_abertas[symbol] = {'lado': 'LONG', 'entrada': close, 'topo': close, 'stop': stop_romp, 'realizou_50': False, 'alav': alav, 'ultimo_stop_aviso': stop_romp}
        msg = "🚀 ROMPIMENTO LONG - " + symbol + " - BLOFIN\n"
        msg += "💥 Rompeu o range com volume!\n"
        msg += "━━━━━━━━━━━━━━━\n"
        msg += "🎯 Entrada: " + str(round(close, 4)) + "\n"
        msg += "⚡ Alavancagem: " + alav + "\n"
        msg += "📦 Teto rompido: " + str(round(topo_range, 4)) + "\n"
        msg += "🛑 Stop: " + str(round(stop_romp, 4)) + "\n"
        msg += "📊 RSI: " + str(round(rsi_v, 0)) + " | Vol: " + str(round(vol_mult, 1)) + "x\n"
        msg += "✅ Entra no comeco, nao no topo"
        return msg

    # ========== 2. INICIO - CRUZAMENTO 21 / 50 / 200 - SO LONG ==========
    cruzou_cima = ema21_prev <= ema50_prev and ema21_now > ema50_now
    if cruzou_cima and close > ema200_now and vol_mult >= 1.5 and 40 <= rsi_v <= 70:
        ultimo_sinal[symbol] = time.time()
        stop_inicio = df['low'].tail(10).min()
        posicoes_abertas[symbol] = {'lado': 'LONG', 'entrada': close, 'topo': close, 'stop': stop_inicio, 'realizou_50': False, 'alav': alav, 'ultimo_stop_aviso': stop_inicio}
        msg = "🌱 INICIO LONG - " + symbol + " - BLOFIN\n"
        msg += "📈 Cruzamento 21 x 50 acima da 200\n"
        msg += "━━━━━━━━━━━━━━━\n"
        msg += "🎯 Entrada: " + str(round(close, 4)) + "\n"
        msg += "⚡ Alavancagem: " + alav + "\n"
        msg += "🛑 Stop: " + str(round(stop_inicio, 4)) + "\n"
        msg += "📊 RSI: " + str(round(rsi_v, 0)) + " | Vol: " + str(round(vol_mult, 1)) + "x"
        return msg

    return None

def analisar_saida(symbol):
    if symbol not in posicoes_abertas:
        return None
    pos = posicoes_abertas[symbol]
    df = get_klines_blofin(symbol)
    if df is None or len(df) < 22:
        return None
    close = df['close'].iloc[-1]
    entrada = pos['entrada']
    # SO LONG - sem SHORT
    lucro = (close - entrada) / entrada * 100
    if close > pos['topo']:
        pos['topo'] = close
    if lucro >= 4 and not pos['realizou_50']:
        pos['realizou_50'] = True
        pos['stop'] = entrada
        pos['ultimo_stop_aviso'] = entrada
        msg = "💰 REALIZA 50% - " + symbol + " - BLOFIN\n"
        msg += "🎉 Ja lucrou, bora garantir!\n"
        msg += "━━━━━━━━━━━━━━━\n"
        msg += "🎯 Entrou: " + str(round(entrada, 4)) + "\n"
        msg += "💲 Agora: " + str(round(close, 4)) + "\n"
        msg += "📈 Lucro: +" + str(round(lucro, 1)) + "%\n"
        msg += "✂️ Vende METADE agora\n"
        msg += "🏃 Resto deixa correr, stop no lucro"
        return msg
    if pos['realizou_50']:
        novo_stop = pos['topo'] * 0.95
        if novo_stop > pos['stop']:
            pos['stop'] = novo_stop
            if 'ultimo_stop_aviso' not in pos:
                pos['ultimo_stop_aviso'] = entrada
            if novo_stop >= pos['ultimo_stop_aviso'] * 1.02:
                pos['ultimo_stop_aviso'] = novo_stop
                msg = "🔒 STOP SUBIU - " + symbol + "\n"
                msg += "🛡️ Teu lucro ta travado!\n"
                msg += "━━━━━━━━━━━━━━━\n"
                msg += "🛑 Novo stop: " + str(round(novo_stop, 4)) + "\n"
                msg += "💲 Preco atual: " + str(round(close, 4)) + "\n"
                msg += "👍 Deixa correr, sobe o stop na corretora"
                return msg
    perdeu_stop = close <= pos['stop']
    if perdeu_stop:
        del posicoes_abertas[symbol]
        msg = "🚪 SAI DE TUDO - " + symbol + " - BLOFIN\n"
        msg += "🏁 Fim da operacao\n"
        msg += "━━━━━━━━━━━━━━━\n"
        msg += "🎯 Entrou: " + str(round(entrada, 4)) + "\n"
        msg += "💲 Saiu: " + str(round(close, 4)) + "\n"
        msg += "📊 Lucro: " + str(round(lucro, 1)) + "%\n"
        msg += "📝 Motivo: Perdeu o stop - parte pra proxima"
        return msg
    return None

def rodar():
    symbols = get_symbols_blofin()
    print("Varrendo " + str(len(symbols)) + " moedas")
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
            print("Erro " + sym + ": " + str(e))
            continue
        time.sleep(0.3)
    print("Varredura concluida - " + str(len(symbols)) + " ativos - " + str(sinais_hoje) + " sinais - " + str(len(posicoes_abertas)) + " posicoes abertas")

def loop_bot():
    print("BOT CACADOR BLOFIN INICIADO - SO LONG - ROMPIMENTO + EMA 21/50/200")
    enviar_telegram("🤖 BOT LIGADO - SO LONG 🚀\n\n👀 Varrendo 498 moedas\n🚀 ROMPIMENTO do range + volume\n🌱 INICIO 21x50 acima da 200\n💰 Realiza 50% em +4%\n🔒 Trailing stop 5%\n\nBora cacar subida! 🟢")
    while True:
        try:
            rodar()
        except Exception as e:
            print("Erro geral: " + str(e))
        print("Aguardando 15min...")
        time.sleep(900)

threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    print("Flask rodando na porta " + str(port))
    app.run(host="0.0.0.0", port=port)
