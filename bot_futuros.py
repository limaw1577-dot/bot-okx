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
stats = {"fechados": 0, "wins": 0, "losses": 0, "alvos": 0, "stops": 0, "bloqueados": 0, "pnl": 0.0, "lucro_bruto": 0.0, "prejuizo_bruto": 0.0}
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
        t += str(s["wins"]) + "W x " + str(s["losses"]) + "L (" + str(round(wr, 1)) + "%)"
    t += "\n🎯 Alvos: " + str(s["alvos"]) + " 🛑 Stops: " + str(s["stops"])
    t += "\n💵 PnL: $" + str(round(s["pnl"], 2))
    if s["prejuizo_bruto"] != 0:
        pf = s["lucro_bruto"] / abs(s["prejuizo_bruto"])
        t += " PF " + str(round(pf, 2))
    t += "\n💰 Capital livre: $" + str(round(capital, 2))
    return t
def tickers():
    u = "https://openapi.blofin.com/api/v1/market/tickers"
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
                v24 = (preco - abertura) / abertura * 100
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
        hist[inst] = [x for x in hist[inst] if x[0] >= corte]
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
    pos[inst] = {"lado": lado, "entrada": preco, "topo": 0.0, "parcial": False, "lucro_parcial": 0.0}
    capital -= MARGEM
    t = "⚡ BLOFIN ARRANQUE " + lado + " - " + inst + "\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "🧪 Teste, sem dinheiro\n"
    t += "📈 " + lado + " " + str(LEV) + "x Margem $10 Posicao $100\n"
    t += "💰 Entrada: $" + fmt(preco) + "\n"
    t += "🎯 Alvo +1.5%: $" + fmt(preco_alvo(preco, lado, 1.5)) + " vende 50%\n"
    t += "🛑 Stop -1.0%: $" + fmt(preco_alvo(preco, lado, -1.0)) + "\n"
    t += "🔒 Bateu alvo: stop na entrada\n"
    t += "📈 Depois stop 1.5% atras do topo\n"
    t += "⚡ Arranque 1min: " + sinal(v1) + "%\n"
    t += "⚡ Arranque 3min: " + sinal(v3) + "%\n"
    if v5 is not None:
        t += "🔥 5min: " + sinal(v5) + "%\n"
    t += "🔥 24h: " + sinal(v24) + "% ✅\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "💰 Capital livre: $" + str(round(capital, 2))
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
            pct = (atual - entrada) / entrada * 100
        else:
            pct = (entrada - atual) / entrada * 100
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
            t += "📊 Preco a favor: " + sinal(pct) + "%\n"
            t += "💵 Embolsou: $" + str(round(lucro, 2)) + "\n"
            t += "🔒 Stop do resto: ENTRADA\n"
            t += "📈 Stop vai acompanhando o topo"
            enviar(t)
        if info["parcial"]:
            stop_pct = topo - 1.5
            if stop_pct < 0:
                stop_pct = 0.0
        else:
            stop_pct = -1.0
        print("CHECK", inst, lado, round(pct, 2))
        if pct <= stop_pct:
            resto = 0.5
            if not info["parcial"]:
                resto = 1.0
                stats["stops"] += 1
            lucro = MARGEM * resto * LEV * pct / 100
            lucro -= MARGEM * resto * LEV * 0.001
            capital += MARGEM * resto + lucro
            total = lucro + info["lucro_parcial"]
            stats["fechados"] += 1
            stats["pnl"] += total
            if total > 0:
                stats["wins"] += 1
                stats["lucro_bruto"] += total
                tit = "🔒 BLOFIN LUCRO - "
            else:
                stats["losses"] += 1
                stats["prejuizo_bruto"] += total
                tit = "🛑 BLOFIN STOP - "
            t = tit + inst + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += "📈 " + lado + " " + str(LEV) + "x\n"
            t += "💰 Entrada: $" + fmt(entrada) + "\n"
            t += "💰 Saida: $" + fmt(atual) + "\n"
            t += "🔝 Topo a favor: " + sinal(topo) + "%\n"
            t += "📊 Saida a favor: " + sinal(pct) + "%\n"
            if info["parcial"]:
                t += "🎯 Parcial: $" + str(round(info["lucro_parcial"], 2)) + "\n"
            t += "💵 Lucro total: $" + str(round(total, 2)) + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += placar()
            enviar(t)
            pausa[inst] = time.time()
            del pos[inst]
def procura(mapa):
    if len(pos) >= MAX_POS:
        return
    if capital < MARGEM:
        return
    candidatos = []
    for inst in mapa:
        if inst in pos:
            continue
        if inst in pausa and time.time() - pausa[inst] < 900:
            continue
        preco, v24 = mapa[inst]
        v1 = variacao(inst, 60)
        v3 = variacao(inst, 180)
        v5 = variacao(inst, 300)
        if v1 is None or v3 is None:
            continue
        if v5 is not None and abs(v5) > 8:
            continue
        if v1 >= 0.6 and v3 >= 1.2:
            candidatos.append((abs(v3), inst, "LONG", v1, v3, v5, v24))
        elif v1 <= -0.6 and v3 <= -1.2:
            candidatos.append((abs(v3), inst, "SHORT", v1, v3, v5, v24))
    candidatos.sort(reverse=True)
    print("arranques", len(candidatos))
    for item in candidatos:
        if len(pos) >= MAX_POS:
            break
        if capital < MARGEM:
            break
        inst = item[1]
        if inst in pos:
            continue
        lado = item[2]
        v1 = item[3]
        v3 = item[4]
        v5 = item[5]
        v24 = item[6]
        preco = mapa[inst][0]
        motivo = ""
        if abs(v1) > MAX_1MIN or abs(v3) > MAX_3MIN:
            motivo = "Perseguicao"
        elif lado == "LONG":
            if not (LONG_24H_MIN <= v24 <= LONG_24H_MAX):
                motivo = "24h contra"
        else:
            if not (SHORT_24H_MIN <= v24 <= SHORT_24H_MAX):
                motivo = "24h contra"
        if motivo:
            if inst in pausa_bloqueio and time.time() - pausa_bloqueio[inst] < 900:
                continue
            pausa_bloqueio[inst] = time.time()
            stats["bloqueados"] += 1
            print("BLOQUEADO", inst, lado, motivo)
            continue
        abre_posicao(inst, lado, preco, v1, v3, v5, v24)
def main():
    t = "🤖 BLOFIN ARRANQUE TESTE LIGADO\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "🧪 So mentirinha, sem dinheiro\n"
    t += "💰 Capital teste: $100.00\n"
    t += "💵 Margem: $10.00 x 10x\n"
    t += "📦 Maximo 3 posicoes\n"
    t += "⚡ Arranque 1min 0.6% e 3min 1.2%\n"
    t += "🛡️ Filtro 24h e anti-perseguicao\n"
    t += "🔇 Bloqueio silencioso\n"
    t += "🎯 Alvo +1.5% vende 50%\n"
    t += "🛑 Stop -1% | Trail 1.5% do topo\n"
    t += "⏰ Checa a cada 30s\n"
    t += "⏳ Aquecimento 3min"
    enviar(t)
    while True:
        try:
            mapa = tickers()
            if mapa:
                guarda(mapa)
                verifica(mapa)
                procura(mapa)
            time.sleep(30)
        except Exception as e:
            print("Erro", e)
            time.sleep(30)
if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    def sobe():
        app.run(host="0.0.0.0", port=port)
    th = threading.Thread(target=sobe, daemon=True)
    th.start()
    main()
