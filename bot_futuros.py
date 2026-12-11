# BOT OKX - SEM SPAM - CORRIGIDO
import os
import time
import ccxt
import pandas as pd
import requests
import numpy as np
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def enviar(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"}, timeout=15)
    except Exception as e:
        print("Erro telegram:", e)

def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)

def keep_alive():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Bot OK")
        def do_HEAD(self):
            self.send_response(200)
            self.end_headers()
        def log_message(self, format, *args):
            return
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"Servidor fake na porta {port}", flush=True)
    server.serve_forever()

threading.Thread(target=keep_alive, daemon=True).start()

TIMEFRAME = '15m'
INTERVALO = 900
COOLDOWN_HORAS = 4
MAX_POR_VARREDURA = 5
MAX_ATIVOS = 10
ADX_MIN = 20
ADX_MAX = 50
RSI_MIN = 30
RSI_MAX = 70
MIN_VOLUME_24H = 1000000

exchange = ccxt.okx({'enableRateLimit': True, 'options': {'defaultType': 'swap'}})
ultimo_sinal = {}
sinais_ativos = {}
estat = {'varreduras': 0, 'enviados': 0}

def calc_adx(df):
    try:
        high = df['high']
        low = df['low']
        close = df['close']
        plus_dm = high.diff()
        minus_dm = low.diff() * -1
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        tr1 = high - low
        tr2 = (high - close.shift()).abs()
        tr3 = (low - close.shift()).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(14).mean()
        plus_di = 100 * (plus_dm.rolling(14).mean() / atr)
        minus_di = 100 * (minus_dm.rolling(14).mean() / atr)
        dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
        dx = dx.replace([np.inf, -np.inf], 0).fillna(0)
        adx = dx.rolling(14).mean()
        return adx.iloc[-1], plus_di.iloc[-1], minus_di.iloc[-1]
    except:
        return 0, 0, 0

def calc_rsi(close):
    try:
        delta = close.diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = -delta.where(delta < 0, 0).rolling(14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi.iloc[-1]
    except:
        return 50

def calc_ema(close, periodo):
    return close.ewm(span=periodo, adjust=False).mean().iloc[-1]

def limpar(moeda):
    return moeda.replace('/USDT:USDT', '').replace('/', '') + 'USDT'

def analisar(moeda):
    try:
        ohlcv = exchange.fetch_ohlcv(moeda, TIMEFRAME, limit=150)
        if len(ohlcv) < 50:
            return None
        df = pd.DataFrame(ohlcv, columns=['time','open','high','low','close','volume'])
        preco = float(df['close'].iloc[-1])
        vol_candle = float(df['volume'].iloc[-1])
        vol24 = float(df['volume'].tail(96).sum() * preco)
        vol_media = float(df['volume'].tail(20).mean())
        vol_ratio = vol_candle / vol_media if vol_media > 0 else 0

        if vol24 < MIN_VOLUME_24H:
            return None
        if vol_ratio < 1.0:
            return None
        if moeda in sinais_ativos:
            return None
        if moeda in ultimo_sinal and (time.time() - ultimo_sinal[moeda]) < COOLDOWN_HORAS * 3600:
            return None

        ma21 = float(df['close'].rolling(21).mean().iloc[-1])
        ema20 = calc_ema(df['close'], 20)
        ema50 = calc_ema(df['close'], 50)
        adx, plus_di, minus_di = calc_adx(df)
        rsi = calc_rsi(df['close'])

        ma_bb = df['close'].rolling(20).mean()
        std_bb = df['close'].rolling(20).std()
        upper_bb = float(ma_bb.iloc[-1] + (2 * std_bb.iloc[-1]))
        lower_bb = float(ma_bb.iloc[-1] - (2 * std_bb.iloc[-1]))

        minima_24h = float(df['low'].tail(96).min())
        maxima_24h = float(df['high'].tail(96).max())
        variacao = (maxima_24h - minima_24h) / minima_24h * 100 if minima_24h > 0 else 0
        dist_ema = preco / ema20 if ema20 > 0 else 1
        dist_min = preco / minima_24h if minima_24h > 0 else 1
        dist_ma21 = abs(preco - ma21) / ma21 * 100 if ma21 > 0 else 0

        if adx < ADX_MIN or adx > ADX_MAX:
            return None
        if dist_ema > 1.15 or dist_ema < 0.86:
            return None
        if dist_min > 1.30:
            return None
        if dist_ma21 < 0.2:
            return None

        cima = (plus_di > minus_di) and (ema20 > ema50)
        baixo = (minus_di > plus_di) and (ema20 < ema50)
        if plus_di > minus_di + 2:
            cima = True
        if minus_di > plus_di + 2:
            baixo = True

        score = float(adx) + (float(vol_ratio) * 5)

        dados = {}
        dados['preco'] = preco
        dados['adx'] = round(float(adx), 1)
        dados['rsi'] = round(float(rsi), 1)
        dados['ma21'] = round(ma21, 6)
        dados['ema20'] = round(float(ema20), 6)
        dados['ema50'] = round(float(ema50), 6)
        dados['vol24'] = int(vol24)
        dados['vol_ratio'] = round(float(vol_ratio), 2)
        dados['minima'] = round(minima_24h, 6)
        dados['maxima'] = round(maxima_24h, 6)
        dados['variacao'] = round(float(variacao), 2)
        dados['upper'] = round(float(upper_bb), 6)
        dados['lower'] = round(float(lower_bb), 6)
        dados['score'] = round(float(score), 1)

        if cima and preco > ma21 and rsi < RSI_MAX and preco < upper_bb * 1.02:
            dados['lado'] = 'LONG'
            return dados

        if baixo and preco < ma21 and rsi > RSI_MIN and preco > lower_bb * 0.98:
            dados['lado'] = 'SHORT'
            return dados

        return None
    except Exception as e:
        print(f"Erro {moeda}: {e}")
        return None

def verificar_saida(moeda):
    if moeda not in sinais_ativos:
        return
    try:
        ohlcv = exchange.fetch_ohlcv(moeda, TIMEFRAME, limit=60)
        df = pd.DataFrame(ohlcv, columns=['time','open','high','low','close','volume'])
        preco = float(df['close'].iloc[-1])
        ma21 = float(df['close'].rolling(21).mean().iloc[-1])
        ema20 = calc_ema(df['close'], 20)
        ema50 = calc_ema(df['close'], 50)
        adx, plus_di, minus_di = calc_adx(df)
        ativo = sinais_ativos[moeda]
        entrada = ativo['preco']
        if ativo['lado'] == 'LONG':
            pnl = (preco - entrada) / entrada * 100
        else:
            pnl = (entrada - preco) / entrada * 100

        virou = False
        novo = ""
        motivo = ""
        if ativo['lado'] == 'SHORT' and preco > ma21 and plus_di > minus_di and ema20 > ema50:
            virou = True
            novo = "LONG"
            motivo = "Rompeu MA21 pra cima"
        if ativo['lado'] == 'LONG' and preco < ma21 and minus_di > plus_di and ema20 < ema50:
            virou = True
            novo = "SHORT"
            motivo = "Perdeu MA21 pra baixo"
        if adx < 12:
            virou = True
            novo = "AGUARDAR"
            motivo = "ADX morreu"

        if virou:
            nome = limpar(moeda)
            enviar(f"⚠️ *SAIA DO {ativo['lado']} {nome}*\n\nMotivo: {motivo}\nEntrada: `{entrada}`\nAgora: `{preco}`\nPnL: `{round(pnl,2)}%`\nPode virar pra `{novo}`")
            log(f"SAIDA {moeda} PnL {round(pnl,2)}%")
            del sinais_ativos[moeda]
            if moeda in ultimo_sinal:
                del ultimo_sinal[moeda]
    except Exception as e:
        print(f"Erro saida {moeda}: {e}")

def main():
    enviar("🤖 *Bot ligado - OKX SEM SPAM*\n\nMax 5 por varredura | Cooldown 4h | ADX 20+")
    log("Bot iniciado")
    while True:
        try:
            mercados = exchange.load_markets()
            moedas = []
            for s in mercados:
                if s.endswith(':USDT') and mercados[s].get('type') == 'swap':
                    moedas.append(s)
            if len(moedas) == 0:
                moedas = [s for s in mercados if s.endswith(':USDT')]

            estat['varreduras'] += 1
            log(f"=== Varredura #{estat['varreduras']} - {len(moedas)} moedas ===")

            for m in list(sinais_ativos.keys()):
                verificar_saida(m)
                time.sleep(0.5)

            if len(sinais_ativos) >= MAX_ATIVOS:
                log("Muitos ativos, pulando")
                time.sleep(INTERVALO)
                continue

            candidatos = []
            for moeda in moedas:
                res = analisar(moeda)
                if res:
                    res['moeda'] = moeda
                    candidatos.append(res)

            candidatos.sort(key=lambda x: x['score'], reverse=True)
            top = candidatos[:MAX_POR_VARREDURA]
            log(f"Candidatos: {len(candidatos)} | Enviando: {len(top)}")

            for res in top:
                moeda = res['moeda']
                lado = res['lado']
                preco = res['preco']
                ultimo_sinal[moeda] = time.time()
                sinais_ativos[moeda] = {'lado': lado, 'preco': preco}
                estat['enviados'] += 1
                emoji = "🟢" if lado == "LONG" else "🔴"
                nome = limpar(moeda)
                msg = f"{emoji} *NOVO SINAL {lado} {nome}*\n\n"
                msg += f"Preço: `{preco}`\n"
                msg += f"ADX: `{res['adx']}` | RSI: `{res['rsi']}` | Score: `{res['score']}`\n"
                msg += f"MA21: `{res['ma21']}`\n"
                msg += f"EMA20: `{res['ema20']}` | EMA50: `{res['ema50']}`\n"
                msg += f"Vol 24h: `${res['vol24']:,}` | Vol Ratio: `{res['vol_ratio']}x`\n"
                msg += f"Variação 24h: `{res['variacao']}%`\n"
                msg += f"Mín: `{res['minima']}` | Máx: `{res['maxima']}`\n"
                msg += f"Bollinger: `{res['lower']} - {res['upper']}`\n\n"
                msg += "⏳ *AGUARDANDO RETESTE*\nEntrada no reteste da MA21 / EMA20"
                enviar(msg)
                log(f"SINAL {lado} {moeda} {preco}")
                time.sleep(1)

            log("Esperando 15 min...")
            time.sleep(INTERVALO)
        except Exception as e:
            log(f"Erro loop: {e}")
            time.sleep(60)

if __name__ == "__main__":
    main()
