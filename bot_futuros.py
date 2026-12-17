import requests
import time
import os
import threading
from flask import Flask
app = Flask(__name__)
MARGEM = 10.0
MAXIMO = 3
LEV = 10
ALVO = 1.5
STOP_INICIAL = -1.0
TRAIL = 1.5
LONG_24H_MIN = -3.0
LONG_24H_MAX = 25.0
SHORT_24H_MIN = -25.0
SHORT_24H_MAX = 3.0
TOKEN = os.getenv("TOKEN")
if not TOKEN:
    TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID")
if not CHAT:
    CHAT = os.getenv("TELEGRAM_CHAT_ID")
capital = 100.0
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
    return "BLOFIN TESTE LIGADO"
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
    f = stats["fechados"]
    t = "⚽ PLACAR\n"
    if f == 0:
        t += "0x0 nenhum fechado\n"
    else:
        wr = stats["wins"] / f * 100
        t += str(stats["wins"]) + "W x "
        t += str(stats["losses"]) + "L ("
        t += str(round(wr, 1)) + "% acerto)\n"
    t += "🎯 Alvos: " + str(stats["alvos"])
    t += " 🛑 Stops: " + str(stats["stops"]) + "\n"
    t += "🛡️ Bloqueados: "
    t += str(stats["bloqueados"]) + "\n"
    t += "💵 PnL total: $"
    t += str(round(stats["pnl"], 2))
    if stats["prejuizo_bruto"] != 0:
        pf = stats["lucro_bruto"]
        pf = pf / abs(stats["prejuizo_bruto"])
        t += "\n📊 Profit Factor: "
        t += str(round(pf, 2))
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
        if not info["parcial"] and pct >= ALVO:
            info["parcial"] = True
            stats["alvos"] += 1
            lucro = MARGEM * 0.5 * LEV * pct / 100
            lucro -= MARGEM * 0.5 * LEV * 0.001
            info["lucro_parcial"] = lucro
            capital += MARGEM * 0.5 + lucro
            t = "🎯 BLOFIN ALVO 1 - " + inst + "\n"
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
            stop_pct = topo - TRAIL
            if stop_pct < 0:
                stop_pct = 0.0
        else:
            stop_pct = STOP_INICIAL
        print("CHECK", inst, lado,
              round(pct, 2), "topo",
              round(topo, 2), "stop",
              round(stop_pct, 2))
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
                tit = "🔒 BLOFIN SAIU LUCRO - "
            else:
                stats["losses"] += 1
                stats["prejuizo_bruto"] += total
                tit = "🛑 BLOFIN STOP - "
            t = tit + inst + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += "📈 " + lado + " " + str(LEV) + "x\n"
            t += "💰 Entrada: $" + fmt(entrada) + "\n"
            t += "💰 Saida: $" + fmt(atual) + "\n"
            t += "🔝 Topo a favor: "
            t += sinal(topo) + "%\n"
            t += "📊 Saida a favor: "
            t += sinal(pct) + "%\n"
            if info["parcial"]:
                t += "🎯 Parcial: $"
                t += str(round(info["lucro_parcial"], 2))
                t += "\n"
            t += "💵 Lucro total: $"
            t += str(round(total, 2)) + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += "💰 Capital teste: $"
            t += str(round(capital, 2)) + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += placar()
            enviar(t)
            pausa[inst] = time.time()
            del pos[inst]
def procura(mapa):
    global capital
    if len(pos) >= MAXIMO:
        return
    if capital < MARGEM:
        return
    candidatos = []
    for inst in mapa:
        if inst in pos:
            continue
        if inst in pausa:
            if time.time() - pausa[inst] < 900:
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
            candidatos.append((abs(v3), inst,
                               "LONG", v1, v3, v5, v24))
        elif v1 <= -0.6 and v3 <= -1.2:
            candidatos.append((abs(v3), inst,
                               "SHORT", v1, v3, v5, v24))
    candidatos.sort(reverse=True)
    print("arranques", len(candidatos))
    for item in candidatos:
        if len(pos) >= MAXIMO:
            break
        if capital < MARGEM:
            break
        inst = item[1]
        lado = item[2]
        v1 = item[3]
        v3 = item[4]
        v5 = item[5]
        v24 = item[6]
        preco = mapa[inst][0]
        if lado == "LONG":
            passou = LONG_24H_MIN <= v24 <= LONG_24H_MAX
        else:
            passou = SHORT_24H_MIN <= v24 <= SHORT_24H_MAX
        if not passou:
            if inst in pausa_bloqueio:
                if time.time() - pausa_bloqueio[inst] < 900:
                    continue
            pausa_bloqueio[inst] = time.time()
            stats["bloqueados"] += 1
            t = "🛡️ BLOFIN BLOQUEADO - " + inst + "\n"
            t += "━━━━━━━━━━━━━━\n"
            if lado == "LONG":
                t += "🚀 Seria LONG\n"
            else:
                t += "🔻 Seria SHORT\n"
            t += "⚡ Arranque 1min: "
            t += sinal(v1) + "%\n"
            t += "⚡ Arranque 3min: "
            t += sinal(v3) + "%\n"
            t += "🔥 24h contra: "
            t += sinal(v24) + "% ❌\n"
            t += "🛡️ Filtro barrou, nao entrou\n"
            t += "Bloqueados: "
            t += str(stats["bloqueados"])
            enviar(t)
            continue
        novo = {}
        novo["lado"] = lado
        novo["entrada"] = preco
        novo["topo"] = 0.0
        novo["parcial"] = False
        novo["lucro_parcial"] = 0.0
        pos[inst] = novo
        capital -= MARGEM
        if lado == "LONG":
            t = "🚀 BLOFIN SINAL LONG - "
        else:
            t = "🔻 BLOFIN SINAL SHORT - "
        t += inst + "\n"
        t += "━━━━━━━━━━━━━━\n"
        t += "🧪 Teste, sem dinheiro\n"
        t += "📈 " + lado + " " + str(LEV) + "x"
        t += " Margem $10 Posicao $100\n"
        t += "💰 Entrada: $" + fmt(preco) + "\n"
        t += "🎯 Alvo 1 +1.5%: $"
        t += fmt(preco_alvo(preco, lado, ALVO))
        t += " vende 50%\n"
        t += "🛑 Stop -1%: $"
        t += fmt(preco_alvo(preco, lado, -1.0))
        t += "\n"
        t += "🔒 Bateu alvo: stop na entrada\n"
        t += "📈 Depois stop 1.5% atras do topo\n"
        t += "⚡ Arranque 1min: "
        t += sinal(v1) + "%\n"
        t += "⚡ Arranque 3min: "
        t += sinal(v3) + "%\n"
        if v5 is not None:
            t += "🔥 5min: " + sinal(v5) + "%\n"
        t += "🔥 24h: " + sinal(v24) + "% ✅\n"
        t += "━━━━━━━━━━━━━━\n"
        t += "💰 Capital teste livre: $"
        t += str(round(capital, 2))
        enviar(t)
def main():
    t = "🤖 BLOFIN TESTE LIGADO\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "🧪 So mentirinha, sem dinheiro\n"
    t += "💰 Capital teste: $100.00\n"
    t += "💵 Margem: $10.00 x 10x\n"
    t += "📊 Max: 3 posicoes\n"
    t += "🚀 LONG arranque pra cima\n"
    t += "🔻 SHORT arranque pra baixo\n"
    t += "⚡ 1min 0.6% e 3min 1.2%\n"
    t += "🛡️ Filtro 24h ligado\n"
    t += "🚀 LONG so se 24h entre -3% e +25%\n"
    t += "🔻 SHORT so se 24h entre -25% e +3%\n"
    t += "🎯 Alvo +1.5% vende 50%\n"
    t += "🔒 Stop sobe pra entrada\n"
    t += "📈 Stop 1.5% atras do topo\n"
    t += "🛑 Stop inicial -1%\n"
    t += "⏸ Pausa 15min apos sair\n"
    t += "⏰ Todas moedas a cada 30s\n"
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
