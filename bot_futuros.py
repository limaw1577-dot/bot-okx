import requests
import time
import os
import threading
from flask import Flask
app = Flask(__name__)
MARGEM = 10.0
LEV = 10
MAX_POR_ESTRATEGIA = 2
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
capital = {"ARRANQUE": 50.0, "TENDENCIA": 50.0}
pos = {}
pausa = {}
pausa_bloqueio = {}
ultimo_tendencia = {}
hist = {}
ultimo_mapa = {}
def novo_stats():
    return {"fechados": 0, "wins": 0, "losses": 0,
            "alvos": 0, "stops": 0, "bloqueados": 0,
            "pnl": 0.0, "lucro_bruto": 0.0,
            "prejuizo_bruto": 0.0}
stats = {"ARRANQUE": novo_stats(),
         "TENDENCIA": novo_stats()}
@app.route("/")
def home():
    return "BLOFIN ARRANQUE + TENDENCIA LIGADO"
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
def placar_estrategia(nome):
    s = stats[nome]
    if nome == "ARRANQUE":
        t = "⚡ ARRANQUE: "
    else:
        t = "📈 TENDENCIA: "
    f = s["fechados"]
    if f == 0:
        t += "0x0"
    else:
        wr = s["wins"] / f * 100
        t += str(s["wins"]) + "W x "
        t += str(s["losses"]) + "L ("
        t += str(round(wr, 1)) + "%)"
    t += " PnL $"
    t += str(round(s["pnl"], 2))
    if s["prejuizo_bruto"] != 0:
        pf = s["lucro_bruto"]
        pf = pf / abs(s["prejuizo_bruto"])
        t += " PF " + str(round(pf, 2))
    t += " | Bolso $"
    t += str(round(capital[nome], 2))
    return t
def placar():
    t = "⚽ PLACAR\n"
    t += placar_estrategia("ARRANQUE") + "\n"
    t += placar_estrategia("TENDENCIA")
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
def conta_pos(estrategia):
    n = 0
    for inst in pos:
        if pos[inst]["estrategia"] == estrategia:
            n += 1
    return n
def abre_posicao(inst, lado, preco, estrategia,
                 alvo, stop_inicial, trail, extra):
    novo = {}
    novo["lado"] = lado
    novo["entrada"] = preco
    novo["topo"] = 0.0
    novo["parcial"] = False
    novo["lucro_parcial"] = 0.0
    novo["estrategia"] = estrategia
    novo["alvo"] = alvo
    novo["stop_inicial"] = stop_inicial
    novo["trail"] = trail
    pos[inst] = novo
    capital[estrategia] -= MARGEM
    if estrategia == "ARRANQUE":
        icone = "⚡"
    else:
        icone = "📈"
    if lado == "LONG":
        t = icone + " BLOFIN " + estrategia
        t += " LONG - " + inst + "\n"
    else:
        t = icone + " BLOFIN " + estrategia
        t += " SHORT - " + inst + "\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "🧪 Teste, sem dinheiro\n"
    t += "📈 " + lado + " " + str(LEV) + "x"
    t += " Margem $10 Posicao $100\n"
    t += "💰 Entrada: $" + fmt(preco) + "\n"
    t += "🎯 Alvo +" + str(alvo) + "%: $"
    t += fmt(preco_alvo(preco, lado, alvo))
    t += " vende 50%\n"
    t += "🛑 Stop " + str(stop_inicial) + "%: $"
    t += fmt(preco_alvo(preco, lado, stop_inicial))
    t += "\n"
    t += "🔒 Bateu alvo: stop na entrada\n"
    t += "📈 Depois stop " + str(trail)
    t += "% atras do topo\n"
    t += extra
    t += "━━━━━━━━━━━━━━\n"
    t += "💰 Bolso " + estrategia + " livre: $"
    t += str(round(capital[estrategia], 2))
    enviar(t)
def verifica(mapa):
    for inst in list(pos.keys()):
        if inst not in mapa:
            continue
        info = pos[inst]
        estrategia = info["estrategia"]
        s = stats[estrategia]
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
        if not info["parcial"] and pct >= info["alvo"]:
            info["parcial"] = True
            s["alvos"] += 1
            lucro = MARGEM * 0.5 * LEV * pct / 100
            lucro -= MARGEM * 0.5 * LEV * 0.001
            info["lucro_parcial"] = lucro
            capital[estrategia] += MARGEM * 0.5 + lucro
            t = "🎯 BLOFIN ALVO " + estrategia
            t += " - " + inst + "\n"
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
            stop_pct = topo - info["trail"]
            if stop_pct < 0:
                stop_pct = 0.0
        else:
            stop_pct = info["stop_inicial"]
        print("CHECK", estrategia, inst, lado,
              round(pct, 2), "topo",
              round(topo, 2), "stop",
              round(stop_pct, 2))
        if pct <= stop_pct:
            resto = 0.5
            if not info["parcial"]:
                resto = 1.0
                s["stops"] += 1
            lucro = MARGEM * resto * LEV * pct / 100
            lucro -= MARGEM * resto * LEV * 0.001
            capital[estrategia] += MARGEM * resto + lucro
            total = lucro + info["lucro_parcial"]
            s["fechados"] += 1
            s["pnl"] += total
            if total > 0:
                s["wins"] += 1
                s["lucro_bruto"] += total
                tit = "🔒 BLOFIN LUCRO "
            else:
                s["losses"] += 1
                s["prejuizo_bruto"] += total
                tit = "🛑 BLOFIN STOP "
            t = tit + estrategia + " - " + inst + "\n"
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
            t += placar()
            enviar(t)
            pausa[inst] = time.time()
            del pos[inst]
def procura_arranque(mapa):
    if conta_pos("ARRANQUE") >= MAX_POR_ESTRATEGIA:
        return
    if capital["ARRANQUE"] < MARGEM:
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
        if conta_pos("ARRANQUE") >= MAX_POR_ESTRATEGIA:
            break
        if capital["ARRANQUE"] < MARGEM:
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
            if inst in pausa_bloqueio:
                if time.time() - pausa_bloqueio[inst] < 900:
                    continue
            pausa_bloqueio[inst] = time.time()
            stats["ARRANQUE"]["bloqueados"] += 1
            print("BLOQUEADO", inst, lado, motivo)
            continue
        extra = "⚡ Arranque 1min: "
        extra += sinal(v1) + "%\n"
        extra += "⚡ Arranque 3min: "
        extra += sinal(v3) + "%\n"
        if v5 is not None:
            extra += "🔥 5min: " + sinal(v5) + "%\n"
        extra += "🔥 24h: " + sinal(v24) + "% ✅\n"
        abre_posicao(inst, lado, preco, "ARRANQUE",
                     1.5, -1.0, 1.5, extra)
def candles(inst):
    u = "https://openapi.blofin.com"
    u += "/api/v1/market/candles"
    u += "?instId=" + inst
    u += "&bar=15m&limit=100"
    try:
        h = {"User-Agent": "Mozilla"}
        r = requests.get(u, timeout=15, headers=h)
        if r.status_code != 200:
            return None
        rows = r.json().get("data", [])
        rows = sorted(rows, key=lambda x: int(x[0]))
        lista = []
        for x in rows:
            lista.append((num(x[1]), num(x[2]),
                          num(x[3]), num(x[4]),
                          num(x[5])))
        return lista
    except Exception as e:
        print("erro candles", inst, e)
        return None
def media(valores):
    return sum(valores) / len(valores)
def analisa_tendencia(inst):
    if inst in pos:
        return
    if inst in ultimo_tendencia:
        if time.time() - ultimo_tendencia[inst] < 7200:
            return
    if conta_pos("TENDENCIA") >= MAX_POR_ESTRATEGIA:
        return
    if capital["TENDENCIA"] < MARGEM:
        return
    if inst in ultimo_mapa:
        v24 = ultimo_mapa[inst][1]
        if abs(v24) > 15:
            return
    lista = candles(inst)
    if not lista or len(lista) < 60:
        return
    closes = [x[3] for x in lista]
    atual = closes[-1]
    ma21 = media(closes[-21:])
    lateral = lista[-33:-1]
    maxima = max(x[1] for x in lateral)
    minima = min(x[2] for x in lateral)
    base = media([x[3] for x in lateral])
    faixa = (maxima - minima) / base * 100
    if faixa > 4:
        return
    ult20 = closes[-21:-1]
    ma20 = media(ult20)
    var = media([(x - ma20) ** 2 for x in ult20])
    desvio = var ** 0.5
    largura = 4 * desvio / ma20 * 100
    if largura > 3.5:
        return
    vol_atual = lista[-1][4]
    vol_media = media([x[4] for x in lista[-21:-1]])
    if vol_media <= 0:
        return
    vol_mult = vol_atual / vol_media
    if vol_mult < 3.0:
        return
    ganhos = []
    perdas = []
    for i in range(len(closes) - 14, len(closes)):
        dif = closes[i] - closes[i - 1]
        if dif > 0:
            ganhos.append(dif)
            perdas.append(0.0)
        else:
            ganhos.append(0.0)
            perdas.append(-dif)
    perda_media = media(perdas)
    if perda_media == 0:
        rsi = 100.0
    else:
        rs = media(ganhos) / perda_media
        rsi = 100 - 100 / (1 + rs)
    trs = []
    movs = []
    for i in range(len(lista) - 14, len(lista)):
        trs.append(lista[i][1] - lista[i][2])
        movs.append(abs(closes[i] - closes[i - 1]))
    if media(trs) == 0:
        return
    adx = media(movs) / media(trs) * 100
    if adx <= 20:
        return
    lado = ""
    if atual > maxima and atual > ma21:
        if 55 <= rsi <= 68:
            lado = "LONG"
    elif atual < minima and atual < ma21:
        if 32 <= rsi <= 45:
            lado = "SHORT"
    if not lado:
        return
    ultimo_tendencia[inst] = time.time()
    extra = "🧱 Lateral 8h: "
    extra += str(round(faixa, 2)) + "%\n"
    extra += "🌀 Squeeze: "
    extra += str(round(largura, 2)) + "%\n"
    extra += "🔊 Volume: "
    extra += str(round(vol_mult, 1)) + "x\n"
    extra += "📊 RSI: " + str(round(rsi))
    extra += " ADX: " + str(round(adx)) + "\n"
    extra += "〰️ MA21: $" + fmt(ma21) + "\n"
    abre_posicao(inst, lado, atual, "TENDENCIA",
                 3.0, -2.0, 2.5, extra)
def loop_tendencia():
    time.sleep(60)
    while True:
        try:
            moedas = list(ultimo_mapa.keys())
            print("tendencia varrendo", len(moedas))
            for inst in moedas:
                if conta_pos("TENDENCIA") >= MAX_POR_ESTRATEGIA:
                    break
                try:
                    analisa_tendencia(inst)
                except Exception as e:
                    print("erro tendencia", inst, e)
                time.sleep(0.2)
        except Exception as e:
            print("Erro loop tendencia", e)
        time.sleep(600)
def main():
    global ultimo_mapa
    t = "🤖 BLOFIN TESTE LIGADO\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "🧪 So mentirinha, sem dinheiro\n"
    t += "💰 Capital teste: $100.00\n"
    t += "⚡ Bolso ARRANQUE: $50 max 2 posicoes\n"
    t += "📈 Bolso TENDENCIA: $50 max 2 posicoes\n"
    t += "💵 Margem: $10.00 x 10x\n"
    t += "⚡ Arranque 1min 0.6% e 3min 1.2%\n"
    t += "🛡️ Filtro 24h e anti-perseguicao\n"
    t += "🔇 Bloqueio silencioso\n"
    t += "🎯 Arranque alvo +1.5% stop -1%\n"
    t += "📈 Tendencia: lateral 8h + squeeze\n"
    t += "🔊 Volume 3x + rompimento + MA21\n"
    t += "🎯 Tendencia alvo +3% stop -2%\n"
    t += "⏰ Arranque a cada 30s\n"
    t += "⏰ Tendencia varre a cada 10min\n"
    t += "⏳ Aquecimento arranque 3min"
    enviar(t)
    th = threading.Thread(target=loop_tendencia,
                          daemon=True)
    th.start()
    while True:
        try:
            mapa = tickers()
            if mapa:
                ultimo_mapa = mapa
                guarda(mapa)
                verifica(mapa)
                procura_arranque(mapa)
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
