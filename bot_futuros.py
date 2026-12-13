# BOT CACADOR - BLOFIN - COMPLETO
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
def get_klines_blofin(instId, limit=100):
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
noticias_cache = {"tempo": 0, "moedas": set()}
def get_moedas_com_noticia():
    if time.time() - noticias_cache["tempo"] < 600 and noticias_cache["moedas"]:
        return noticias_cache["moedas"]
    moedas = set()
    try:
        r = requests.get("https://min-api.cryptocompare.com/data/v2/news/?lang=EN", headers=HEADERS, timeout=10).json()
        for post in r.get("Data", [])[:30]:
            cats = post.get("categories", "")
            for c in cats.split("|"):
                c = c.strip().upper()
                if len(c) >= 2 and len(c) <= 6 and c.isalpha():
                    moedas.add(c + "-USDT")
    except Exception as e:
        print("Erro CryptoCompare: " + str(e))
    try:
        r2 = requests.get("https://api.coingecko.com/api/v3/search/trending", headers=HEADERS, timeout=10).json()
        for item in r2.get("coins", [])[:15]:
            sym = item["item"]["symbol"].upper()
            moedas.add(sym + "-USDT")
    except Exception as e:
        print("Erro trending: " + str(e))
    noticias_cache["tempo"] = time.time()
    noticias_cache["moedas"] = moedas
    print("Noticias + Trending: " + str(len(moedas)) + " moedas quentes")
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
    moedas_quentes = get_moedas_com_noticia()
    tem_noticia = symbol in moedas_quentes
    if tem_noticia and adx_v > 30 and vol_mult >= 2.5:
        alav = "5x"
    else:
        alav = "3x"
    if tem_noticia:
        tag_noticia = "COM NOTICIA"
    else:
        tag_noticia = "SEM NOTICIA - ARRANQUE FORTE"
    var_candle = (close - open_candle) / open_candle * 100
    arranque_long_noticia = tem_noticia and var_candle >= 3 and vol_mult >= 1.5 and close > ma21
    arranque_long_forte = (not tem_noticia) and var_candle >= 5 and vol_mult >= 2 and close > ma21
    if arranque_long_noticia or arranque_long_forte:
        ultimo_sinal[symbol] = time.time()
        stop_arranque = df['low'].iloc[-1]
        posicoes_abertas[symbol] = {'lado': 'LONG', 'entrada': close, 'topo': close, 'stop': stop_arranque, 'realizou_50': False, 'alav': alav, 'ultimo_stop_aviso': stop_arranque}
        msg = "ARRANQUE LONG - " + symbol + " - BLOFIN"
        msg = msg + " | Entrada: " + str(round(close, 4))
        msg = msg + " | Alav: " + alav
        msg = msg + " | " + tag_noticia
        msg = msg + " | Vela: " + str(round(var_candle, 1)) + "%"
        msg = msg + " | Vol: " + str(round(vol_mult, 1)) + "x"
        msg = msg + " | RSI: " + str(round(rsi_v, 0))
        msg = msg + " | Stop: " + str(round(stop_arranque, 4))
        return msg
    arranque_short_noticia = tem_noticia and var_candle <= -3 and vol_mult >= 1.5 and close < ma21
    arranque_short_forte = (not tem_noticia) and var_candle <= -5 and vol_mult >= 2 and close < ma21
    if arranque_short_noticia or arranque_short_forte:
        ultimo_sinal[symbol] = time.time()
        stop_arranque = df['high'].iloc[-1]
        posicoes_abertas[symbol] = {'lado': 'SHORT', 'entrada': close, 'fundo': close, 'stop': stop_arranque, 'realizou_50': False, 'alav': alav, 'ultimo_stop_aviso': stop_arranque}
        msg = "ARRANQUE SHORT - " + symbol + " - BLOFIN"
        msg = msg + " | Entrada: " + str(round(close, 4))
        msg = msg + " | Alav: " + alav
        msg = msg + " | " + tag_noticia
        msg = msg + " | Vela: " + str(round(var_candle, 1)) + "%"
        msg = msg + " | Vol: " + str(round(vol_mult, 1)) + "x"
        msg = msg + " | RSI: " + str(round(rsi_v, 0))
        msg = msg + " | Stop: " + str(round(stop_arranque, 4))
        return msg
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
        posicoes_abertas[symbol] = {'lado': 'LONG', 'entrada': close, 'topo': close, 'stop': minima_lateral, 'realizou_50': False, 'alav': alav, 'ultimo_stop_aviso': minima_lateral}
        msg = "INICIO LONG - " + symbol + " - BLOFIN"
        msg = msg + " | Entrada: " + str(round(close, 4))
        msg = msg + " | Alav: " + alav
        msg = msg + " | " + tag_noticia
        msg = msg + " | Stop: " + str(round(minima_lateral, 4))
        msg = msg + " | RSI: " + str(round(rsi_v, 0))
        msg = msg + " | ADX: " + str(round(adx_v, 0))
        msg = msg + " | Vol: " + str(round(vol_mult, 1)) + "x"
        return msg
    if close < minima_lateral and close < ma21 and adx_v > 20 and 32 <= rsi_v <= 45:
        ultimo_sinal[symbol] = time.time()
        posicoes_abertas[symbol] = {'lado': 'SHORT', 'entrada': close, 'fundo': close, 'stop': maxima_lateral, 'realizou_50': False, 'alav': alav, 'ultimo_stop_aviso': maxima_lateral}
        msg = "INICIO SHORT - " + symbol + " - BLOFIN"
        msg = msg + " | Entrada: " + str(round(close, 4))
        msg = msg + " | Alav: " + alav
        msg = msg + " | " + tag_noticia
        msg = msg + " | Stop: " + str(round(maxima_lateral, 4))
        msg = msg + " | RSI: " + str(round(rsi_v, 0))
        msg = msg + " | ADX: " + str(round(adx_v, 0))
        msg = msg + " | Vol: " + str(round(vol_mult, 1)) + "x"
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
    ma21 = df['close'].rolling(21).mean().iloc[-1]
    ma9 = df['close'].rolling(9).mean().iloc[-1]
    rsi_series = calc_rsi(df)
    rsi_v = rsi_series.iloc[-1]
    rsi_prev = rsi_series.iloc[-2]
    adx_series = calc_adx(df)
    adx_v = adx_series.iloc[-1]
    adx_prev = adx_series.iloc[-2]
    vol_atual = df['vol'].iloc[-1]
    vol_media = df['vol'].tail(20).mean()
    lado = pos['lado']
    entrada = pos['entrada']
    if lado == 'LONG':
        lucro = (close - entrada) / entrada * 100
        if close > pos['topo']:
            pos['topo'] = close
        if lucro >= 4 and not pos['realizou_50']:
            pos['realizou_50'] = True
            pos['stop'] = entrada
            pos['ultimo_stop_aviso'] = entrada
            msg = "REALIZA 50% - " + symbol + " - BLOFIN"
            msg = msg + " | Entrou: " + str(round(entrada, 4))
            msg = msg + " | Agora: " + str(round(close, 4))
            msg = msg + " | Lucro: +" + str(round(lucro, 1)) + "%"
            msg = msg + " | Resto deixa correr, stop no lucro"
            return msg
        if pos['realizou_50']:
            novo_stop = pos['topo'] * 0.95
            if novo_stop > pos['stop']:
                pos['stop'] = novo_stop
                if 'ultimo_stop_aviso' not in pos:
                    pos['ultimo_stop_aviso'] = entrada
                if novo_stop >= pos['ultimo_stop_aviso'] * 1.02:
                    pos['ultimo_stop_aviso'] = novo_stop
                    msg = "Stop subiu - " + symbol
                    msg = msg + " | Novo stop: " + str(round(novo_stop, 4))
                    msg = msg + " | Preco atual: " + str(round(close, 4))
                    msg = msg + " | Lucro travado, deixa correr"
                    return msg
        perdeu_stop = close <= pos['stop']
        perdeu_ma21 = close < ma21
        perdeu_ma9 = close < ma9
        rsi_fraco = rsi_v < rsi_prev and rsi_v < 55
        adx_fraco = adx_v < adx_prev and adx_v < 22
        queda = (pos['topo'] - close) / pos['topo'] * 100
        if pos['realizou_50'] and perdeu_stop and perdeu_ma21:
            del posicoes_abertas[symbol]
            msg = "SAI DE TUDO LONG - " + symbol + " - BLOFIN"
            msg = msg + " | Entrou: " + str(round(entrada, 4))
            msg = msg + " | Saiu: " + str(round(close, 4))
            msg = msg + " | Lucro: +" + str(round(lucro, 1)) + "%"
            msg = msg + " | Motivo: Perdeu stop + MA21"
            return msg
        if pos['realizou_50'] and queda >= 5 and rsi_fraco and adx_fraco:
            del posicoes_abertas[symbol]
            msg = "SAI DE TUDO LONG - " + symbol + " - BLOFIN"
            msg = msg + " | Entrou: " + str(round(entrada, 4))
            msg = msg + " | Saiu: " + str(round(close, 4))
            msg = msg + " | Lucro: +" + str(round(lucro, 1)) + "%"
            msg = msg + " | Motivo: Topo + RSI + ADX fracos"
            return msg
        if not pos['realizou_50'] and perdeu_ma21 and perdeu_ma9:
            del posicoes_abertas[symbol]
            msg = "SAI DE TUDO LONG - " + symbol + " - BLOFIN"
            msg = msg + " | Entrou: " + str(round(entrada, 4))
            msg = msg + " | Saiu: " + str(round(close, 4))
            msg = msg + " | Lucro: +" + str(round(lucro, 1)) + "%"
            msg = msg + " | Motivo: Perdeu MA21 + MA9, nao pagou"
            return msg
    if lado == 'SHORT':
        lucro = (entrada - close) / entrada * 100
        if close < pos['fundo']:
            pos['fundo'] = close
        if lucro >= 4 and not pos['realizou_50']:
            pos['realizou_50'] = True
            pos['stop'] = entrada
            pos['ultimo_stop_aviso'] = entrada
            msg = "REALIZA 50% - " + symbol + " - BLOFIN"
            msg = msg + " | Entrou: " + str(round(entrada, 4))
            msg = msg + " | Agora: " + str(round(close, 4))
            msg = msg + " | Lucro: +" + str(round(lucro, 1)) + "%"
            msg = msg + " | Resto deixa correr, stop no lucro"
            return msg
        if pos['realizou_50']:
            novo_stop = pos['fundo'] * 1.05
            if novo_stop < pos['stop']:
                pos['stop'] = novo_stop
                if 'ultimo_stop_aviso' not in pos:
                    pos['ultimo_stop_aviso'] = entrada
                if novo_stop <= pos['ultimo_stop_aviso'] * 0.98:
                    pos['ultimo_stop_aviso'] = novo_stop
                    msg = "Stop subiu - " + symbol
                    msg = msg + " | Novo stop: " + str(round(novo_stop, 4))
                    msg = msg + " | Preco atual: " + str(round(close, 4))
                    msg = msg + " | Lucro travado, deixa correr"
                    return msg
        perdeu_stop = close >= pos['stop']
        perdeu_ma21 = close > ma21
        perdeu_ma9 = close > ma9
        rsi_fraco = rsi_v > rsi_prev and rsi_v > 45
        adx_fraco = adx_v < adx_prev and adx_v < 22
        subida = (close - pos['fundo']) / pos['fundo'] * 100
        if pos['realizou_50'] and perdeu_stop and perdeu_ma21:
            del posicoes_abertas[symbol]
            msg = "SAI DE TUDO SHORT - " + symbol + " - BLOFIN"
            msg = msg + " | Entrou: " + str(round(entrada, 4))
            msg = msg + " | Saiu: " + str(round(close, 4))
            msg = msg + " | Lucro: +" + str(round(lucro, 1)) + "%"
            msg = msg + " | Motivo: Perdeu stop + MA21"
            return msg
        if pos['realizou_50'] and subida >= 5 and rsi_fraco and adx_fraco:
            del posicoes_abertas[symbol]
            msg = "SAI DE TUDO SHORT - " + symbol + " - BLOFIN"
            msg = msg + " | Entrou: " + str(round(entrada, 4))
            msg = msg + " | Saiu: " + str(round(close, 4))
            msg = msg + " | Lucro: +" + str(round(lucro, 1)) + "%"
            msg = msg + " | Motivo: Fundo + RSI + ADX fracos"
            return msg
        if not pos['realizou_50'] and perdeu_ma21 and perdeu_ma9:
            del posicoes_abertas[symbol]
            msg = "SAI DE TUDO SHORT - " + symbol + " - BLOFIN"
            msg = msg + " | Entrou: " + str(round(entrada, 4))
            msg = msg + " | Saiu: " + str(round(close, 4))
            msg = msg + " | Lucro: +" + str(round(lucro, 1)) + "%"
            msg = msg + " | Motivo: Perdeu MA21 + MA9, nao pagou"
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
    print("BOT CACADOR BLOFIN INICIADO - LONG + SHORT + ARRANQUE")
    enviar_telegram("BOT LIGADO - Varrendo 498 moedas - LONG + SHORT + ARRANQUE - BLOFIN")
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
