import os
import time
import ccxt
import pandas as pd
import requests
import numpy as np
from datetime import datetime

# ===== CONFIG TELEGRAM =====
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def enviar(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"}, timeout=10)
    except Exception as e:
        print("Erro telegram:", e)

# ===== CONFIG FILTRO FOLGADO =====
ADX_MIN = 15
ADX_MAX = 50
MIN_VOLUME_24H = 500000
COOLDOWN_HORAS = 1
MAX_DIST_EMA20 = 1.15
MAX_DIST_MINIMA_24H = 1.30
RSI_MIN = 30
RSI_MAX = 70

exchange = ccxt.binanceusdm({'enableRateLimit': True})
ultimo_sinal = {}
sinais_ativos = {}  # moeda -> {'lado': 'LONG'/'SHORT', 'preco': float}

def calcular_adx(df, periodo=14):
    try:
        high = df['high']; low = df['low']; close = df['close']
        plus_dm = high.diff(); minus_dm = low.diff() * -1
        plus_dm[plus_dm < 0] = 0; minus_dm[minus_dm < 0] = 0
        tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
        atr = tr.rolling(periodo).mean()
        plus_di = 100 * (plus_dm.rolling(periodo).mean() / atr)
        minus_di = 100 * (minus_dm.rolling(periodo).mean() / atr)
        dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
        adx = dx.rolling(periodo).mean()
        return adx.iloc[-1], plus_di.iloc[-1], minus_di.iloc[-1]
    except:
        return 0, 0, 0

def calcular_rsi(close, periodo=14):
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(periodo).mean()
    loss = -delta.where(delta < 0, 0).rolling(periodo).mean()
    rs = gain / loss
    return (100 - (100 / (1 + rs))).iloc[-1]

def analisar(moeda):
    try:
        # Pega dados 15m
        ohlcv = exchange.fetch_ohlcv(moeda, '15m', limit=100)
        df = pd.DataFrame(ohlcv, columns=['time','open','high','low','close','volume'])
        preco = df['close'].iloc[-1]
        vol24 = df['volume'].tail(96).sum() * preco

        if vol24 < MIN_VOLUME_24H:
            return None

        # Cooldown 1h
        agora = time.time()
        if moeda in ultimo_sinal and (agora - ultimo_sinal[moeda]) < COOLDOWN_HORAS * 3600:
            return None

        ma21 = df['close'].rolling(21).mean().iloc[-1]
        adx, plus_di, minus_di = calcular_adx(df)
        rsi = calcular_rsi(df['close'])
        minima_24h = df['low'].tail(96).min()
        maxima_24h = df['high'].tail(96).max()

        # Filtro folgado
        if adx < ADX_MIN or adx > ADX_MAX:
            return None
        if preco > ma21 * MAX_DIST_EMA20 and preco < ma21 / MAX_DIST_EMA20:
            pass
        if preco > minima_24h * MAX_DIST_MINIMA_24H and preco < maxima_24h:
            pass

        # Define tendência pela DI
        tendencia = 1 if plus_di > minus_di else -1

        # LONG: preço acima da MA21 e tendência pra cima
        if tendencia > 0 and preco > ma21:
            if rsi < RSI_MAX:
                return {'lado': 'LONG', 'preco': preco, 'adx': round(adx,1), 'rsi': round(rsi,1), 'ma21': ma21}

        # SHORT: preço abaixo da MA21 e tendência pra baixo
        if tendencia < 0 and preco < ma21:
            if rsi > RSI_MIN:
                return {'lado': 'SHORT', 'preco': preco, 'adx': round(adx,1), 'rsi': round(rsi,1), 'ma21': ma21}

        return None
    except Exception as e:
        print(f"Erro {moeda}: {e}")
        return None

def verificar_saida(moeda):
    # Se tem sinal ativo, vê se virou
    if moeda not in sinais_ativos:
        return
    try:
        ohlcv = exchange.fetch_ohlcv(moeda, '15m', limit=50)
        df = pd.DataFrame(ohlcv, columns=['time','open','high','low','close','volume'])
        preco = df['close'].iloc[-1]
        ma21 = df['close'].rolling(21).mean().iloc[-1]
        adx, plus_di, minus_di = calcular_adx(df)
        ativo = sinais_ativos[moeda]

        virou = False
        novo_lado = ""
        # Estava SHORT e virou pra cima
        if ativo['lado'] == 'SHORT' and preco > ma21 and plus_di > minus_di:
            virou = True
            novo_lado = "LONG"
        # Estava LONG e virou pra baixo
        if ativo['lado'] == 'LONG' and preco < ma21 and minus_di > plus_di:
            virou = True
            novo_lado = "SHORT"

        if virou:
            enviar(f"⚠️ *SAIA DO {ativo['lado']} {moeda}*\n\nTendência virou!\nPreço agora: `{preco}`\nMA21: `{round(ma21,6)}`\n\nPode virar pra `{novo_lado}` - aguarde novo sinal.")
            del sinais_ativos[moeda]
            # Libera pra mandar sinal contrário na hora
            if moeda in ultimo_sinal:
                del ultimo_sinal[moeda]
    except Exception as e:
        print(f"Erro saída {moeda}: {e}")

def main():
    enviar("🤖 Bot ligado - Sem limite | 15min | Com alerta de SAÍDA / VIRADA")
    while True:
        try:
            mercados = exchange.load_markets()
            # Só USDT Perpétuas
            moedas = [s for s in mercados if s.endswith('/USDT') and mercados[s].get('contract')]
            print(f"{datetime.now()} - Varrendo {len(moedas)} moedas... Ativos: {list(sinais_ativos.keys())}")

            # 1. Primeiro checa SAÍDA dos que já estão ativos
            for moeda in list(sinais_ativos.keys()):
                verificar_saida(moeda)

            # 2. Depois procura novos sinais - SEM LIMITE
            for moeda in moedas:
                res = analisar(moeda)
                if res:
                    lado = res['lado']
                    preco = res['preco']
                    ultimo_sinal[moeda] = time.time()
                    sinais_ativos[moeda] = {'lado': lado, 'preco': preco}

                    emoji = "🟢" if lado == "LONG" else "🔴"
                    enviar(
                        f"{emoji} *NOVO SINAL {lado} {moeda}*\n\n"
                        f"Preço: `{preco}`\n"
                        f"ADX: `{res['adx']}` | RSI: `{res['rsi']}`\n"
                        f"MA21: `{round(res['ma21'],6)}`\n"
                        f"⏳ AGUARDANDO RETESTE\n\n"
                        f"Vou te avisar quando virar pra sair."
                    )
                    print(f"Sinal {lado} {moeda} {preco}")
                    time.sleep(1)

            print("Varredura feita, esperando 15 min...")
            time.sleep(900)  # 15 minutos
        except Exception as e:
            print("Erro loop:", e)
            time.sleep(60)

if __name__ == "__main__":
    main()
