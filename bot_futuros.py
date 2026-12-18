import requests
import time
import os
import threading
from collections import deque, defaultdict
from flask import Flask
app = Flask(__name__)
CAPITAL_INICIAL = 100.0
MARGEM = 15.0
LEV = 10
MAX_POS = 6
RESERVA = 10.0
STOP_PCT = 3.0
PARCIAL_FRAC = 0.30
VOL_MIN = 1.5
FAIXA_MAX = 4.0
TOKEN = os.getenv("TOKEN") or os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
capital = CAPITAL_INICIAL - RESERVA
pos = {}
pausa = {}
hist = defaultdict(lambda: deque(maxlen=40))
hist_vol = defaultdict(lambda: deque(maxlen=40))
ultimo_candle = {}
stats = {"fechados": 0, "wins": 0, "losses": 0, "alvos": 0, "stops": 0, "bloqueados": 0, "pnl": 0.0, "lucro_bruto": 0.0, "prejuizo_bruto": 0.0}
lado_stats = {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "SHORT": {"w": 0, "l": 0, "pnl": 0.0}}
@app.route("/")
def home():
    return "BLOFIN TENDENCIA LIGADO"
def enviar(msg):
    print(msg)
    if not TOKEN or not CHAT:
        print("SEM TOKEN OU CHAT")
        return
    try:
        requests.post("https://api.telegram.org/bot" + TOKEN + "/sendMessage", json={"chat_id": CHAT, "text": msg}, timeout=15)
    except Exception as e:
        print(e)
def fmt(p):
    if p >= 1:
        return str(round(p, 4))
    if p >= 0.01:
        return str(round(p, 6))
    return "{:.8f}".format(p).rstrip("0").rstrip(".")
def sinal(x):
    return ("+" if x >= 0 else "") + str(round(x, 2))
def num(x):
    try:
        return float(x)
    except:
        return 0.0
def contador():
    abertas = len(pos)
    t = "━━━━━━━━━━━━━━\n"
    t += "📦 Posicoes abertas: " + str(abertas) + "/" + str(MAX_POS) + "\n"
    t += "🟢 Vagas livres: " + str(MAX_POS - abertas) + "\n"
    t += "💰 Capital livre: $" + str(round(capital, 2)) + "\n"
    t += "🏦 Reserva: $" + str(round(RESERVA, 2))
    return t
def placar():
    s = stats
    t = "⚽ PLACAR: "
    if s["fechados"] == 0:
        t += "0x0"
    else:
        t += str(s["wins"]) + "W x " + str(s["losses"]) + "L (" + str(round(s["wins"] / s["fechados"] * 100, 1)) + "%)"
    t += "\n📈 LONG: " + str(lado_stats["LONG"]["w"]) + "W x " + str(lado_stats["LONG"]["l"]) + "L $" + str(round(lado_stats["LONG"]["pnl"], 2))
    t += "\n📉 SHORT: " + str(lado_stats["SHORT"]["w"]) + "W x " + str(lado_stats["SHORT"]["l"]) + "L $" + str(round(lado_stats["SHORT"]["pnl"], 2))
    t += "\n🎯 Parciais: " + str(s["alvos"]) + " 🛑 Stops: " + str(s["stops"])
    t += "\n💵 PnL: $" + str(round(s["pnl"], 2))
    if s["prejuizo_bruto"] != 0:
        t += " PF " + str(round(s["lucro_bruto"] / abs(s["prejuizo_bruto"]), 2))
    return t
def tickers():
    try:
        r = requests.get("https://openapi.blofin.com/api/v1/market/tickers", timeout=20, headers={"User-Agent": "Mozilla"})
        print("tickers", r.status_code)
        if r.status_code != 200:
            return {}
        mapa = {}
        for t in r.json().get("data", []):
            inst = t.get("instId", "")
            if not inst.endswith("-USDT"):
                continue
            preco = num(t.get("last")) or num(t.get("lastPrice"))
            if preco <= 0:
                continue
            bid, ask = num(t.get("bidPrice")), num(t.get("askPrice"))
            if inst not in pos and bid > 0 and ask > 0 and (ask - bid) / bid * 100 > 0.3:
                continue
            vol24 = num(t.get("volCurrency24h"))
            if inst not in pos and vol24 < 500000:
                continue
            abertura = num(t.get("open24h"))
            v24 = (preco - abertura) / abertura * 100 if abertura > 0 else 0.0
            mapa[inst] = (preco, v24, vol24)
        print("moedas", len(mapa))
        return mapa
    except Exception as e:
        print("erro tickers", e)
        return {}
def candles(inst, bar, limite):
    r = requests.get("https://openapi.blofin.com/api/v1/market/candles", params={"instId": inst, "bar": bar, "limit": str(limite)}, timeout=20, headers={"User-Agent": "Mozilla"})
    if r.status_code != 200:
        return []
    return [{"o": num(d[1]), "h": num(d[2]), "l": num(d[3]), "c": num(d[4]), "v": num(d[5])} for d in reversed(r.json().get("data", []))]
def sma(valores, n):
    return sum(valores[-n:]) / n if len(valores) >= n else None
def rsi(fech, n=14):
    if len(fech) < n + 1:
        return 50.0
    ganhos = perdas = 0.0
    for i in range(-n, 0):
        dif = fech[i] - fech[i - 1]
        ganhos += max(dif, 0)
        perdas += max(-dif, 0)
    if perdas == 0:
        return 100.0
    return 100 - 100 / (1 + (ganhos / n) / (perdas / n))
def adx(velas, n=14):
    if len(velas) < 2 * n + 1:
        return 0.0
    trs, pdm, mdm = [], [], []
    for i in range(1, len(velas)):
        h, l, pc = velas[i]["h"], velas[i]["l"], velas[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        up, dn = h - velas[i - 1]["h"], velas[i - 1]["l"] - l
        pdm.append(up if up > dn and up > 0 else 0.0)
        mdm.append(dn if dn > up and dn > 0 else 0.0)
    def suaviza(x):
