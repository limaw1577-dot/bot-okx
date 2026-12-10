# BOT V3 - PEGA O INICIO DA TENDENCIA - OKX
# Com site falso pra Render nao dar Timed Out

import requests
import time
import pandas as pd
import numpy as np

import os
import threading
from datetime import datetime, timedelta, timezone
# ===== SITE FALSO PRO RENDER NAO DERRUBAR =====
from flask import Flask
app = Flask(__name__)
@app.route('/')
def home():
    return "BOT V3 LIGADO - PEGA O INICIO DA TENDENCIA"
def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
threading.Thread(target=run_web, daemon=True).start()
# ===============================================

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

OKX_URL = "https://www.okx.com/api/v5"
MIN_VOLUME_24H = 50_000_000
VOLUME_SPIKE = 1.8
ADX_MIN = 20
MAX_SINAIS_POR_DIA = 15
COOLDOWN_HORAS = 2
MAX_DIST_MINIMA_24H = 1.05
MAX_DIST_EMA20 = 1.02
ADX_MAX = 40
HORA_INICIO = 7
HORA_FIM = 19
sinais_hoje = 0
ultimo_sinal = {}
rompimento_pendente = {}
dia_atual = datetime.now().day

def enviar_telegram(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": CHAT_ID, "text": msg} ,timeout=10)
        print("Telegram enviado!")
    except Exception as e:
        print(f"Erro telegram: {e}")

def get_tickers():
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(f"{OKX_URL}/market/tickers?instType=SWAP", headers=headers, timeout=20)
        print(f"OKX tickers status: {r.status_code} len: {len(r.text)}")
        data = r.json().get("data", [])
        print(f"OKX tickers retornados: {len(data)}")
        return data
    except Exception as e:
        print(f"ERRO get_tickers: {e}")
        return []

def get_candles(inst_id, limit=100):
    try:
        r = requests.get(f"{OKX_URL}/market/candles?instId={inst_id}&bar=1H&limit={limit}", timeout=15).json()
        data = r.get("data", [])
        if not data:
            return None
        df = pd.DataFrame(data, columns=["ts","o","h","l","c","vol","volCcy","volCcyQuote","confirm"])
        df = df.iloc[::-1].copy()
        for col in ["o","h","l","c","vol"]:
            df[col] = df[col].astype(float)
        return df
    except:
        return None

def calc_adx(df, period=14):
    df = df.copy()
    df['tr'] = np.maximum(df['h']-df['l'], np.maximum(abs(df['h']-df['c'].shift(1)), abs(df['l']-df['c'].shift(1))))
    df['plus_dm'] = np.where((df['h']-df['h'].shift(1)) > (df['l'].shift(1)-df['l']), np.maximum(df['h']-df['h'].shift(1), 0), 0)
    df['minus_dm'] = np.where((df['l'].shift(1)-df['l']) > (df['h']-df['h'].shift(1)), np.maximum(df['l'].shift(1)-df['l'], 0), 0)
    tr_smooth = df['tr'].rolling(period).sum()
    plus_smooth = df['plus_dm'].rolling(period).sum()
    minus_smooth = df['minus_dm'].rolling(period).sum()
    plus_di = 100 * (plus_smooth / tr_smooth)
    minus_di = 100 * (minus_smooth / tr_smooth)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.rolling(period).mean()
    return adx.iloc[-1] if len(adx) > 0 else 0

def analisar(ticker):
    inst_id = ticker['instId']
    if "USDT" not in inst_id:
        return None
    moeda = inst_id.replace("-USDT-SWAP", "")
    vol24 = float(ticker.get("volCcy24h", 0))
    if vol24 < MIN_VOLUME_24H:
        return None

    agora = time.time()
    if moeda in ultimo_sinal and (agora - ultimo_sinal[moeda]) < COOLDOWN_HORAS * 3600:
        return None

    df = get_candles(inst_id)
    if df is None or len(df) < 60:
        return None

    df['ma21'] = df['c'].rolling(21).mean()
    df['ma50'] = df['c'].rolling(50).mean()
    last = df.iloc[-1]
    prev = df.iloc[-2]
    preco = last['c']
    ma21, ma50 = last['ma21'], last['ma50']
    ma21_prev, ma50_prev = prev['ma21'], prev['ma50']

    adx = calc_adx(df)
    if adx < ADX_MIN:
        return None
            # --- TRAVA NOVA ---
    if adx > ADX_MAX:
        return None
    if preco > ma21 * MAX_DIST_EMA20:
        return None
    minima_24h = df['l'].iloc[-96:].min()
    if preco > minima_24h * MAX_DIST_MINIMA_24H:
        return None

    vol_medio = df['vol'].iloc[-21:-1].mean()
    vol_mult = last['vol'] / vol_medio if vol_medio > 0 else 0
    if vol_mult < VOLUME_SPIKE:
        return None

    max_24h = df['h'].iloc[-25:-1].max()
    min_24h = df['l'].iloc[-25:-1].min()

    direcao = None
    motivo_extra = ""
    if (ma21_prev <= ma50_prev and ma21 > ma50) or (preco > max_24h):
        direcao = "LONG"
        if ma21_prev <= ma50_prev:
            motivo_extra = "✅ MA21 cruzou pra cima da MA50\n"
        motivo_extra += "✅ Rompeu máxima de 24h\n✅ Saiu da acumulação"
    elif (ma21_prev >= ma50_prev and ma21 < ma50) or (preco < min_24h):
        direcao = "SHORT"
        if ma21_prev >= ma50_prev:
            motivo_extra = "✅ MA21 cruzou pra baixo da MA50\n"
        motivo_extra += "✅ Perdeu mínima de 24h\n✅ Saiu da acumulação"
    else:
        return None

    if direcao == "LONG":
        entrada = preco
        tp1 = entrada * 1.10
        tp2 = entrada * 1.20
        tp3 = entrada * 1.40
        stop = entrada * 0.92
        emoji = "🟢"
    else:
        entrada = preco
        tp1 = entrada * 0.90
        tp2 = entrada * 0.80
        tp3 = entrada * 0.60
        stop = entrada * 1.08
        emoji = "🔴"

    return {"moeda": moeda, "direcao": direcao, "emoji": emoji, "entrada": entrada, "preco": preco, "tp1": tp1, "tp2": tp2, "tp3": tp3, "stop": stop, "adx": adx, "vol_mult": vol_mult, "vol24": vol24, "motivo": motivo_extra}

def montar_sinal(s):
    if s["direcao"] == "LONG":
        pct_tp1, pct_tp2, pct_tp3 = "+10%", "+20%", "+40%"
        pct_stop = f"{((s['stop']/s['entrada']-1)*100):.1f}%"
    else:
        pct_tp1, pct_tp2, pct_tp3 = "-10%", "-20%", "-40%"
        pct_stop = f"{((s['stop']/s['entrada']-1)*100):.1f}%"

    msg = f"""🔥 INÍCIO DE TENDÊNCIA! - {s['moeda']}/USDT

Direção: {s['emoji']} {s['direcao']} - Entrando no começo
Preço de Entrada: {s['entrada']:.4f}
Preço Atual: {s['preco']:.4f}
Alavancagem: 5x Isolada

Por que entrou?
{s['motivo']}
✅ Volume {s['vol_mult']:.1f}x acima da média
✅ ADX: {s['adx']:.0f} (Começando a ficar forte)
✅ Volume 24h: {s['vol24']/1_000_000:.0f}M

Alvos:
🎯 TP1: {s['tp1']:.4f} ({pct_tp1})
🎯 TP2: {s['tp2']:.4f} ({pct_tp2})
🎯 TP3: {s['tp3']:.4f} ({pct_tp3})

🛑 STOP: {s['stop']:.4f} ({pct_stop})

Como fazer:
Entrar com 2% da banca. Realizar 50% no TP1, mover STOP pra entrada, deixar o resto correr.

⏰ Validade: 4h.
"""
    return msg

def main():
    global sinais_hoje, dia_atual
    print("🚀 BOT V3 INICIO DE TENDENCIA LIGADO")
    enviar_telegram("🚀 BOT V3 LIGADO\nAgora pego o INÍCIO da tendência!\nFiltros: Cruzamento MA21/MA50 | Rompimento 24h | Vol 1.8x | ADX > 20")

    while True:
        try:
            agora = datetime.now(timezone(timedelta(hours=-3)))
            if agora.hour < HORA_INICIO or agora.hour >= HORA_FIM:
                print(f"Fora do horario {agora.hour}h, dormindo...")
                time.sleep(600)
                continue
            if datetime.now().day != dia_atual:
                dia_atual = datetime.now().day
                sinais_hoje = 0
            if sinais_hoje >= MAX_SINAIS_POR_DIA:
                print(f"Já bateu {MAX_SINAIS_POR_DIA} sinais hoje.")
                time.sleep(600)
                continue

            tickers = get_tickers()
            tickers = sorted([t for t in tickers if t.get("instId", "").endswith("-USDT-SWAP") and float(t.get("volCcy24h", 0) or 0) >= 5000000], key=lambda x: float(x.get("volCcy24h", 0) or 0), reverse=True)[:350]
            print(f"[{datetime.now().strftime('%H:%M')}] Analisando {len(tickers)} moedas... Sinais: {sinais_hoje}/3")

            for t in tickers:
                if sinais_hoje >= MAX_SINAIS_POR_DIA:
                    break
                                sinal = analisar(t)
                if sinal:
                    moeda = sinal["moeda"]
                    agora = time.time()
                    # 1 - ROMPEU, SÓ AVISA
                    if moeda not in rompimento_pendente:
                        rompimento_pendente[moeda] = {"direcao": sinal["direcao"], "nivel": sinal["entrada"], "hora": agora}
                        enviar_telegram(f"👀 {moeda}/USDT - ROMPEU, AGUARDANDO RETESTE\n\nDirecao: {sinal['direcao']}\nPreco: {sinal['preco']:.4f}\nNivel rompido: {sinal['entrada']:.4f}\n\nNao entra agora. Espera segurar no nivel.")
                        continue
                    # 2 - CONFIRMOU?
                    pend = rompimento_pendente[moeda]
                    if agora - pend["hora"] > 14400:
                        del rompimento_pendente[moeda]
                        continue
                    confirmou = (pend["direcao"] == "LONG" and sinal["preco"] > pend["nivel"]) or (pend["direcao"] == "SHORT" and sinal["preco"] < pend["nivel"])
                    if not confirmou:
                        continue
                    # CONFIRMOU, MANDA ENTRAR
                    msg = montar_sinal(sinal)
                    enviar_telegram(msg)
                    ultimo_sinal[moeda] = agora
                    sinais_hoje += 1
                    print(f"✅ SINAL CONFIRMADO: {moeda} {sinal['direcao']}")
                    del rompimento_pendente[moeda]
                    time.sleep(5)
                    break
        
            print("⏳ Aguardando 15 min...")
            time.sleep(900)
        except Exception as e:
            print(f"Erro: {e}")
            time.sleep(60)

if __name__ == "__main__":
    main()
