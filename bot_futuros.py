# ============================================================
# BOT FUTUROS OKX - VERSÃO COMPLETA + FAKE WEB SERVER
# Pra rodar como Web Service no Render sem erro de porta
# Sem limite | 15min | Filtro Folgado | Alerta de SAÍDA
# ============================================================
import os
import time
import ccxt
import pandas as pd
import requests
import numpy as np
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime, timezone

# ===== CONFIG TELEGRAM =====
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def enviar(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        r = requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"}, timeout=15)
        print(f"Telegram enviado: {r.status_code}")
    except Exception as e:
        print("Erro telegram:", e)

def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)

# ===== FAKE WEB SERVER PRO RENDER NÃO RECLAMAR DA PORTA =====
def keep_alive():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Bot OK - rodando")
        def do_HEAD(self):
            self.send_response(200)
            self.end_headers()
        def log_message(self, format, *args):
            return
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"Servidor fake ligado na porta {port}", flush=True)
    server.serve_forever()

threading.Thread(target=keep_alive, daemon=True).start()

# ===== CONFIG GERAL =====
TIMEFRAME = '15m'
INTERVALO_SEGUNDOS = 900
COOLDOWN_HORAS = 1

# ===== FILTRO FOLGADO =====
ADX_MIN = 15
ADX_MAX = 50
RSI_MIN = 30
RSI_MAX = 70
MIN_VOLUME_24H = 500000
MAX_DIST_EMA20 = 1.15
MAX_DIST_MINIMA_24H = 1.30
MIN_DIST_EMA = 0.002

# ===== EXCHANGE OKX =====
exchange = ccxt.okx({
    'enableRateLimit': True,
    'options': {'defaultType': 'swap'}
})

ultimo_sinal = {}
sinais_ativos = {}
estatisticas = {'varreduras': 0, 'analisadas': 0, 'rejeitadas_volume': 0, 'rejeitadas_adx': 0, 'sinais_enviados': 0}

# ===== INDICADORES =====
def calcular_adx(df, periodo=14):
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
        atr = tr.rolling(periodo).mean()
        plus_di = 100 * (plus_dm.rolling(periodo).mean() / atr)
        minus_di = 100 * (minus_dm.rolling(periodo).mean() / atr)
        dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
        dx = dx.replace([np.inf, -np.inf], 0).fillna(0)
        adx = dx.rolling(periodo).mean()
        return adx.iloc[-1], plus_di.iloc[-1], minus_di.iloc[-1]
    except Exception as e:
        print(f"Erro ADX: {e}")
        return 0, 0, 0

def calcular_rsi(close, periodo=14):
    try:
        delta = close.diff()
        gain = delta.where(delta > 0, 0).rolling(periodo).mean()
        loss = -delta.where(delta < 0, 0).rolling(periodo).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi.iloc[-1]
    except:
        return 50

def calcular_ema(close, periodo):
    return close.ewm(span=periodo, adjust=False).mean().iloc[-1]

def calcular_bollinger(close, periodo=20):
    ma = close.rolling(periodo).mean()
    std = close.rolling(periodo).std()
    upper = ma.iloc[-1] + (2 * std.iloc[-1])
    lower = ma.iloc[-1] - (2 * std.iloc[-1])
    return upper, ma.iloc[-1], lower

def limpar_nome(moeda):
    return moeda.replace('/USDT:USDT', '').replace('/', '') + 'USDT'

# ===== ANÁLISE PRINCIPAL =====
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

        estatisticas['analisadas'] += 1

        if vol24 < MIN_VOLUME_24H:
            estatisticas['rejeitadas_volume'] += 1
            return None

        agora = time.time()
        if moeda in ultimo_sinal and (agora - ultimo_sinal[moeda]) < COOLDOWN_HORAS * 3600:
            return None

        ma21 = float(df['close'].rolling(21).mean().iloc[-1])
        ma50 = float(df['close'].rolling(50).mean().iloc[-1])
        ema20 = calcular_ema(df['close'], 20)
        ema50 = calcular_ema(df['close'], 50)
        adx, plus_di, minus_di = calcular_adx(df)
        rsi = calcular_rsi(df['close'])
        upper_bb, mid_bb, lower_bb = calcular_bollinger(df['close'])

        minima_24h = float(df['low'].tail(96).min())
        maxima_24h = float(df['high'].tail(96).max())
        variacao_24h = ((maxima_24h - minima_24h) / minima_24h * 100) if minima_24h > 0 else 0

        dist_ema20 = preco / ema20 if ema20 > 0 else 1
        dist_minima = preco / minima_24h if minima_24h > 0 else 1
        dist_ma21_pct = abs(preco - ma21) / ma21 * 100 if ma21 > 0 else 0

        if adx < ADX_MIN or adx > ADX_MAX:
            estatisticas['rejeitadas_adx'] += 1
            return None

        if dist_ema20 > MAX_DIST_EMA20 or dist_ema20 < (1 / MAX_DIST_EMA20):
            return None
        if dist_minima > MAX_DIST_MINIMA_24H:
            return None
        if dist_ma21_pct < (MIN_DIST_EMA * 100):
            return None

        tendencia_cima = (plus_di > minus_di) and (ema20 > ema50)
        tendencia_baixo = (minus_di > plus_di) and (ema20 < ema50)

        if plus_di > minus_di + 2:
            tendencia_cima = True
        if minus_di > plus_di + 2:
            tendencia_baixo = True

        # ===== SINAL LONG =====
        if tendencia_cima and preco > ma21:
            if rsi < RSI_MAX:
                if preco < upper_bb * 1.02:
                    return {
                        'lado': 'LONG', 'preco': preco, 'adx': round(float(adx),1),
                        'rsi': round(float(rsi),1), 'ma21': round(ma21,6),
                        'ema20': round(float(ema20),6), 'ema50': round(float(ema50),6),
                        'vol24': int(vol24), 'vol_ratio': round(float(vol_ratio),2),
                        'minima_24h': round(minima_24h,6), 'maxima_24h': round(maxima_24h,6),
                        'variacao_24h': round(float(variacao_24h),2),
                        'upper_bb': round(float(upper_bb),6), 'lower_bb': round(float(lower_bb),6)
                    }

        # ===== SINAL SHORT =====
        if tendencia_baixo and preco < ma21:
            if rsi > RSI_MIN:
                if preco > lower_bb * 0.98:
                    return {
                        'lado': 'SHORT', 'preco': preco, 'adx': round(float(adx),1),
                        'rsi': round(float(rsi),1), 'ma21': round(ma21,6),
                        'ema20': round(float(ema20),6), 'ema50': round(float(ema50),6),
                        'vol24': int(vol24), 'vol_ratio': round(float(vol_ratio),2),
                        'minima_24h': round(minima_24h,6), 'maxima_24h': round(maxima_24h,6),
                        'variacao_24h': round(float(variacao_24h),2),
                        'upper_bb': round(float(upper_bb),6), 'lower_bb': round(float(lower_bb),6)
                    }
        return None
    except Exception as e:
        if '429' not in str(e) and 'rate' not in str(e).lower():
            print(f"Erro {moeda}: {e}")
        return None

# ===== VERIFICAR SAÍDA / VIRADA =====
def verificar_saida(moeda):
    if moeda not in sinais_ativos:
        return
    try:
        ohlcv = exchange.fetch_ohlcv(moeda, TIMEFRAME, limit=60)
        df = pd.DataFrame(ohlcv, columns=['time','open','high','low','close','volume'])
        preco = float(df['close'].iloc[-1])
        ma21 = float(df['close'].rolling(21).mean().iloc[-1])
        ema20 = calcular_ema(df['close'], 20)
        ema50 = calcular_ema(df['close'], 50)
        adx, plus_di, minus_di = calcular_adx(df)
        ativo = sinais_ativos[moeda]
        preco_entrada = ativo['preco']

        if ativo['lado'] == 'LONG':
            pnl_pct = (preco - preco_entrada) / preco_entrada * 100
        else:
            pnl_pct = (preco_entrada - preco) / preco_entrada * 100

        virou = False
        novo_lado = ""
        motivo = ""

        if ativo['lado'] == 'SHORT' and preco > ma21 and plus_di > minus_di and ema20 > ema50:
            virou = True
            novo_lado = "LONG"
            motivo = "Preço rompeu MA21 pra cima + DI+ > DI-"

        if ativo['lado'] == 'LONG' and preco < ma21 and minus_di > plus_di and ema20 < ema50:
            virou = True
            novo_lado = "SHORT"
            motivo = "Preço perdeu MA21 pra baixo + DI- > DI+"

        if adx < 12:
            virou = True
            novo_lado = "AGUARDAR"
            motivo = "ADX morreu (<12) - tendência perdeu força"

        if virou:
            nome = limpar_nome(moeda)
            enviar(
                f"⚠️ *SAIA DO {ativo['lado']} {nome}*\n\n"
                f"Motivo: {motivo}\n"
                f"Entrada do sinal: `{preco_entrada}`\n"
                f"Preço agora: `{preco}`\n"
                f"PnL aprox: `{round(pnl_pct,2)}%`\n"
                f"MA21: `{round(ma21,6)}`\n"
                f"ADX: `{round(float(adx),1)}`\n\n"
                f"Pode virar pra `{novo_lado}` - aguarde novo sinal."
            )
            log(f"SAÍDA {ativo['lado']} {moeda} PnL {round(pnl_pct,2)}% Motivo: {motivo}")
            del sinais_ativos[moeda]
            if moeda in ultimo_sinal:
                del ultimo_sinal[moeda]
    except Exception as e:
        print(f"Erro saída {moeda}: {e}")

# ===== LOOP PRINCIPAL =====
def main():
    enviar("🤖 *Bot ligado - OKX COMPLETO*\n\nSem limite | 15min | Filtro Folgado\nCom alerta de SAÍDA / VIRADA\nEMA20/50 + ADX + RSI + Bollinger + Volume")
    log("Bot iniciado - OKX Completo")
    while True:
        try:
            mercados = exchange.load_markets()
            # CORRIGIDO: na OKX o tipo swap vem em mercados[s]['type'], não no nome
            moedas = []
            for s in mercados:
                try:
                    info = mercados[s]
                    if s.endswith(':USDT') and info.get('type') == 'swap':
                        moedas.append(s)
                except:
                    pass
            # Fallback se type vier vazio: pega tudo que termina com :USDT
            if len(moedas) == 0:
                moedas = [s for s in mercados if s.endswith(':USDT')]
                log(f"Fallback ativado - pegando tudo com :USDT")

            estatisticas['varreduras'] += 1
            log(f"=== Varredura #{estatisticas['varreduras']} - {len(moedas)} moedas OKX ===")
            log(f"Sinais ativos agora: {list(sinais_ativos.keys())}")

            for moeda in list(sinais_ativos.keys()):
                verificar_saida(moeda)
                time.sleep(0.5)

            novos = 0
            for moeda in moedas:
                res = analisar(moeda)
                if res:
                    lado = res['lado']
                    preco = res['preco']
                    ultimo_sinal[moeda] = time.time()
                    sinais_ativos[moeda] = {'lado': lado, 'preco': preco}
                    estatisticas['sinais_enviados'] += 1
                    novos += 1

                    emoji = "🟢" if lado == "LONG" else "🔴"
                    nome = limpar_nome(moeda)
                    enviar(
                        f"{emoji} *NOVO SINAL {lado} {nome}*\n\n"
                        f"Preço: `{preco}`\n"
                        f"ADX: `{res['adx']}` | RSI: `{res['rsi']}`\n"
                        f"MA21: `{res['ma21']}`\n"
                        f"EMA20: `{res['ema20']}` | EMA50: `{res['ema50']}`\n"
                        f"Vol 24h: `${res['vol24']:,}` | Vol Ratio: `{res['vol_ratio']}x`\n"
                        f"Variação 24h: `{res['variacao_24h']}%`\n"
                        f"Mín 24h: `{res['minima_24h']}` | Máx 24h: `{res['maxima_24h']}`\n"
                        f"Bollinger: `{res['lower_bb']} - {res['upper_bb']}`\n\n"
                        f"⏳ *AGUARDANDO RETESTE*\n"
                        f"Entrada ideal no reteste da MA21 / EMA20\n\n"
                        f"Vou te avisar quando virar pra sair."
                    )
                    log(f"SINAL {lado} {moeda} {preco} ADX {res['adx']} RSI {res['rsi']}")
                    time.sleep(1)

            log(f"Varredura feita. Novos: {novos} | Total enviados: {estatisticas['sinais_enviados']} | Analisadas: {estatisticas['analisadas']} | Rej. Volume: {estatisticas['rejeitadas_volume']} | Rej. ADX: {estatisticas['rejeitadas_adx']}")
            log("Esperando 15 min...")
            time.sleep(INTERVALO_SEGUNDOS)
        except Exception as e:
            log(f"Erro loop principal: {e}")
            time.sleep(60)

if __name__ == "__main__":
    main()
