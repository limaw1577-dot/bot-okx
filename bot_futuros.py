import time
import requests
import pandas as pd
import numpy as np
import threading
from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "Bot rodando - ENTRA / SAI"

NTFY_TOPIC = "wellington-okx-123"

def send_ntfy(titulo, msg):
    try:
        requests.post(
            f"https://ntfy.sh/{NTFY_TOPIC}",
            data=msg.encode("utf-8"),
            headers={"Title": titulo, "Priority": "high", "Tags": "rocket"},
            timeout=10
        )
    except Exception as e:
        print(f"Erro ntfy: {e}")

def get_symbols():
    url = "https://www.okx.com/api/v5/market/tickers?instType=SWAP"
    data = requests.get(url, timeout=10).json()["data"]
    lista = []
    for d in data:
        if d["instId"].endswith("-USDT-SWAP"):
            lista.append((d["instId"], float(d["vol24h"])))
    lista.sort(key=lambda x: x[1], reverse=True)
    return [x[0] for x in lista[:40]]

def get_candles(instId):
    url = f"https://www.okx.com/api/v5/market/candles?instId={instId}&bar=15m&limit=100"
    data = requests.get(url, timeout=10).json()["data"]
    df = pd.DataFrame(data, columns=["ts","o","h","l","c","vol","volCcy","volCcyQuote","confirm"])
    df = df.iloc[::-1]
    for col in ["o","h","l","c","vol"]:
        df[col] = df[col].astype(float)
    return df

def adx(df, period=14):
    df = df.copy()
    df["tr"] = np.maximum(df["h"]-df["l"], np.maximum(abs(df["h"]-df["c"].shift(1)), abs(df["l"]-df["c"].shift(1))))
    df["plus_dm"] = np.where((df["h"]-df["h"].shift(1)) > (df["l"].shift(1)-df["l"]), np.maximum(df["h"]-df["h"].shift(1), 0), 0)
    df["minus_dm"] = np.where((df["l"].shift(1)-df["l"]) > (df["h"]-df["h"].shift(1)), np.maximum(df["l"].shift(1)-df["l"], 0), 0)
    tr14 = df["tr"].rolling(period).sum()
    plus_di = 100 * (df["plus_dm"].rolling(period).sum() / tr14)
    minus_di = 100 * (df["minus_dm"].rolling(period).sum() / tr14)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    return dx.rolling(period).mean().iloc[-1], dx.rolling(period).mean().iloc[-2], plus_di.iloc[-1]

def calc_targets(price, atr):
    return price + atr*1.5, price + atr*3, price + atr*5

def bot_loop():
    em_posicao = {}
    print("Bot ntfy rodando no Render - so comeco de tendencia...")
    while True:
        try:
            for instId in get_symbols():
                coin = instId.split("-")[0]
                try:
                    df = get_candles(instId)
                    if len(df) < 50:
                        continue
                    close = df["c"].iloc[-1]
                    prev_close = df["c"].iloc[-2]
                    vol_atual = df["vol"].iloc[-1]
                    vol_media = df["vol"].iloc[-20:-1].mean()
                    adx_now, adx_prev, plus_di = adx(df)
                    atr = (df["h"] - df["l"]).rolling(14).mean().iloc[-1]
                    lateral = df["c"].iloc[-20:-1]
                    variacao_lateral = (lateral.max() - lateral.min()) / lateral.min() * 100
                    topo_lateral = lateral.max()
                    rompeu = close > topo_lateral
                    volume_ok = vol_atual > vol_media * 1.8
                    forca_comecando = adx_prev < 25 and adx_now > adx_prev and plus_di > 20
                    nao_esticado = (close - prev_close) / prev_close * 100 < 4
                    is_comeco = variacao_lateral < 6 and rompeu and volume_ok and forca_comecando and nao_esticado
                    if is_comeco and coin not in em_posicao:
                        alav = "10x" if adx_now > 30 and vol_atual > vol_media * 2.5 else "5x"
                        a1, a2, a3 = calc_targets(close, atr)
                        msg = f"Preco: {close}\nAlavancagem: {alav}\n\nPossiveis alvos:\nAlvo 1: {round(a1, 6)}\nAlvo 2: {round(a2, 6)}\nAlvo 3: {round(a3, 6)}"
                        send_ntfy(f"ENTRA - {coin}", msg)
                        em_posicao[coin] = {"entrada": close, "maior_preco": close}
                        print(f"ENTRA {coin} {alav}")
                    if coin in em_posicao:
                        em_posicao[coin]["maior_preco"] = max(em_posicao[coin]["maior_preco"], close)
                        maior = em_posicao[coin]["maior_preco"]
                        ma21 = df["c"].rolling(21).mean().iloc[-1]
                        caiu_do_topo = (close - maior) / maior * 100 < -2.5
                        perdeu_ma = close < ma21
                        adx_caindo = adx_now < adx_prev and adx_now < 25
                        if caiu_do_topo or perdeu_ma or adx_caindo:
                            msg = f"Preco: {close}\nTendencia enfraqueceu, sai pra nao devolver o lucro"
                            send_ntfy(f"SAI - {coin}", msg)
                            del em_posicao[coin]
                            print(f"SAI {coin}")
                except Exception:
                    continue
            print("Varredura feita, esperando 5 min...")
            time.sleep(300)
        except Exception as e:
            print(f"Erro: {e}")
            time.sleep(60)

threading.Thread(target=bot_loop, daemon=True).start()

if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
