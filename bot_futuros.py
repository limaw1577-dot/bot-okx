import requests
import time
import os
import threading
from flask import Flask
app = Flask(__name__)
CAPITAL_INICIAL = 100.0
MARGEM = 10.0
LEV = 10
MAX_POS = 3
LONG_24H_MIN = -3.0
LONG_24H_MAX = 25.0
SHORT_24H_MIN = -25.0
SHORT_24H_MAX = 0.0
MAX_1MIN = 1.5
MAX_3MIN = 3.0
TOKEN = os.getenv("TOKEN")
if not TOKEN:
    TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID")
if not CHAT:
    CHAT = os.getenv("TELEGRAM_CHAT_ID")
capital = CAPITAL_INICIAL
pos = {}
pausa = {}
pausa_bloqueio = {}
hist = {}
stats = {"fechados": 0, "wins": 0, "losses": 0,
         "alvos": 0, "stops": 0, "bloqueados": 0,
         "pnl": 0.0, "lucro_bruto": 0.0,
         "prejuizo_bruto": 0.0}
@app.route("/")
def home():
    return "BLOFIN ARRANQUE LIGADO"
def enviar(msg):
    print(msg)
    if not TOKEN or not CHAT:
        print("SEM TOKEN OU CHAT")
        return
    try:
        u = "https://api.telegram.org/bot"
        u += TOKEN + "/sendMessage"
        d = {"chat_id": CHAT, "text": msg}
        requests.post(u, json=d, timeout=15)
    except Exception as e:
        print(e)
def fmt(p):
    if p >= 1:
        return str(round(p, 4))
    if p >= 0.01:
        return str(round(p, 6))
    s = "{:.8f}".format(p)
    return s.rstrip("0").rstrip(".")
def sinal(x):
    if x >= 0:
        return "+" + str(round(x, 2))
    return str(round(x, 2))
def num(x):
    try:
        return float(x)
    except:
        return 0.0
def placar():
    s = stats
    t = "⚽ PLACAR: "
    f = s["fechados"]
    if f == 0:
        t += "0x0"
    else:
        wr = s["wins"] / f * 100
        t += str(s["wins"]) + "W x "
        t += str(s["losses"]) + "L ("
        t += str(round(wr, 1)) + "%)"
    t += "\n🎯 Alvos: " + str(s["alvos"])
    t += " 🛑 Stops: " + str(s["stops"])
    t += "\n💵 PnL: $" + str(round(s["pnl"], 2))
    if s["prejuizo_bruto"] != 0:
        pf = s["lucro_bruto"]
        pf = pf / abs(s["prejuizo_bruto"])
        t += " PF " + str(round(pf, 2))
    t += "\n💰 Capital livre: $"
    t += str(round(capital, 2))
    return t
def tickers():
    u = "https://openapi.blofin.com"
    u += "/api/v1/market/tickers"
    try:
        h = {"User-Agent": "Mozilla"}
        r = requests.get(u, timeout=20, headers=h)
        print("tickers", r.status_code)
        if r.status_code != 200:
            return {}
        dados = r.json().get("data", [])
        mapa = {}
        for t in dados:
            inst = t.get("instId", "")
            preco = num(t.get("last"))
            if not preco:
                preco = num(t.get("lastPrice"))
            if not inst or preco <= 0:
                continue
            bid = num(t.get("bidPrice"))
            ask = num(t.get("askPrice"))
            if bid > 0 and ask > 0:
                spread = (ask - bid) / bid * 100
                if spread > 0.3:
                    continue
            abertura = num(t.get("open24h"))
            v24 = 0.0
            if abertura > 0:
                v24 = (preco - abertura)
                v24 = v24 / abertura * 100
            mapa[inst] = (preco, v24)
        print("moedas", len(mapa))
        return mapa
    except Exception as e:
        print("erro tickers", e)
        return {}
def guarda(mapa):
    agora = time.time()
    for inst in mapa:
        preco = mapa[inst][0]
        if inst not in hist:
            hist[inst] = []
        hist[inst].append((agora, preco))
        corte = agora - 360
        hist[inst] = [x for x in hist[inst]
                      if x[0] >= corte]
def variacao(inst, segundos):
    lista = hist.get(inst, [])
    if len(lista) < 2:
        return None
    agora, atual = lista[-1]
    alvo = agora - segundos
    antigo = None
    for t, p in lista:
        if t <= alvo:
            antigo = p
        else:
            break
    if not antigo:
        return None
    return (atual - antigo) / antigo * 100
def preco_alvo(entrada, lado, pct):
    if lado == "LONG":
        return entrada * (1 + pct / 100)
    return entrada * (1 - pct / 100)
def abre_posicao(inst, lado, preco, v1, v3, v5, v24):
    global capital
    novo = {}
    novo["lado"] = lado
    novo["entrada"] = preco
    novo["topo"] = 0.0
    novo["parcial"] = False
    novo["lucro_parcial"] = 0.0
    pos[inst] = novo
    capital -= MARGEM
    if lado == "LONG":
        t = "⚡ BLOFIN ARRANQUE LONG - " + inst + "\n"
    else:
        t = "⚡ BLOFIN ARRANQUE SHORT - " + inst + "\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "🧪 Teste, sem dinheiro\n"
    t += "📈 " + lado + " " + str(LEV) + "x"
    t += " Margem $10 Posicao $100\n"
    t += "💰 Entrada: $" + fmt(preco) + "\n"
    t += "🎯 Alvo +1.5%: $"
    t += fmt(preco_alvo(preco, lado, 1.5))
    t += " vende 50%\n"
    t += "🛑 Stop -1.0%: $"
    t += fmt(preco_alvo(preco, lado, -1.0))
    t += "\n"
    t += "🔒 Bateu alvo: stop na entrada\n"
    t += "📈 Depois stop 1.5% atras do topo\n"
    t += "⚡ Arranque 1min: " + sinal(v1) + "%\n"
    t += "⚡ Arranque 3min: " + sinal(v3) + "%\n"
    if v5 is not None:
        t += "🔥 5min: " + sinal(v5) + "%\n"
    t += "🔥 24h: " + sinal(v24) + "% ✅\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "💰 Capital livre: $"
    t += str(round(capital, 2))
    enviar(t)
def verifica(mapa):
    global capital
    for inst in list(pos.keys()):
        if inst not in mapa:
            continue
        info = pos[inst]
        lado = info["lado"]
        entrada = info["entrada"]
        atual = mapa[inst][0]
        if lado == "LONG":
            pct = (atual - entrada)
            pct = pct / entrada * 100
        else:
            pct = (entrada - atual)
            pct = pct / entrada * 100
        if pct > info["topo"]:
            info["topo"] = pct
        topo = info["topo"]
        if not info["parcial"] and pct >= 1.5:
            info["parcial"] = True
            stats["alvos"] += 1
            lucro = MARGEM * 0.5 * LEV * pct / 100
            lucro -= MARGEM * 0.5 * LEV * 0.001
            info["lucro_parcial"] = lucro
            capital += MARGEM * 0.5 + lucro
            t = "🎯 BLOFIN ALVO - " + inst + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += "📈 " + lado + " " + str(LEV) + "x\n"
            t += "✅ Vendeu 50% no alvo\n"
            t += "💰 Entrada: $" + fmt(entrada) + "\n"
            t += "💰 Agora: $" + fmt(atual) + "\n"
            t += "📊 Preco a favor: "
            t += sinal(pct) + "%\n"
            t += "💵 Embolsou: $"
            t += str(round(lucro, 2)) + "\n"
            t += "🔒 Stop do resto: ENTRADA\n"
            t += "📈 Stop vai acompanhando o topo"
            enviar(t)
        if info["parcial"]:
            stop_pct = topo - 1.5
            if stop_pct < 0:
                stop_pct = 0.0
        else:
            stop_pct = -1.0
        print("CHECK", inst, lado,
              round(pct, 2), "topo",
              round(topo
