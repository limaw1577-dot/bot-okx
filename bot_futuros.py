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
TOKEN = os.getenv("TOKEN")
if not TOKEN:
    TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID")
if not CHAT:
    CHAT = os.getenv("TELEGRAM_CHAT_ID")
capital = CAPITAL_INICIAL - RESERVA
pos = {}
pausa = {}
hist = defaultdict(lambda: deque(maxlen=40))
hist_vol = defaultdict(lambda: deque(maxlen=40))
ultimo_candle = {}
stats = {"fechados": 0, "wins": 0, "losses": 0, "alvos": 0, "stops": 0, "bloqueados": 0, "pnl": 0.0, "lucro_bruto": 0.0, "prejuizo_bruto": 0.0}
@app.route("/")
def home():
    return "BLOFIN TENDENCIA LIGADO"
def enviar(msg):
    print(msg)
    if not TOKEN or not CHAT:
        print("SEM TOKEN OU CHAT")
        return
    try:
        u = "https://api.telegram.org/bot" + TOKEN + "/sendMessage"
        requests.post(u, json={"chat_id": CHAT, "text": msg}, timeout=15)
    except Exception as e:
        print(e)
def fmt(p):
    if p >= 1:
        return str(round(p, 4))
    if p >= 0.01:
        return str(round(p, 6))
    return "{:.8f}".format(p).rstrip("0").rstrip(".")
def sinal(x):
    if x >= 0:
        return "+" + str(round(x, 2))
    return str(round(x, 2))
def num(x):
    try:
        return float(x)
    except:
        return 0.0
def contador():
    abertas = len(pos)
    livres = MAX_POS - abertas
    t = "━━━━━━━━━━━━━━\n"
    t += "📦 Posicoes abertas: " + str(abertas) + "/" + str(MAX_POS) + "\n"
    t += "🟢 Vagas livres: " + str(livres) + "\n"
    t += "💰 Capital livre: $" + str(round(capital, 2)) + "\n"
    t += "🏦 Reserva: $" + str(round(RESERVA, 2))
    return t
def placar():
    s = stats
    t = "⚽ PLACAR: "
    if s["fechados"] == 0:
        t += "0x0"
    else:
        wr = s["wins"] / s["fechados"] * 100
        t += str(s["wins"]) + "W x " + str(s["losses"]) + "L (" + str(round(wr, 1)) + "%)"
    t += "\n🎯 Parciais: " + str(s["alvos"]) + " 🛑 Stops: " + str(s["stops"])
    t += "\n💵 PnL: $" + str(round(s["pnl"], 2))
    if s["prejuizo_bruto"] != 0:
        pf = s["lucro_bruto"] / abs(s["prejuizo_bruto"])
        t += " PF " + str(round(pf, 2))
    return t
def tickers():
    u = "https://openapi.blofin.com/api/v1/market/tickers"
    try:
        r = requests.get(u, timeout=20, headers={"User-Agent": "Mozilla"})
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
            bid = num(t.get("bidPrice"))
            ask = num(t.get("askPrice"))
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
    u = "https://openapi.blofin.com/api/v1/market/candles"
    p = {"instId": inst, "bar": bar, "limit": str(limite)}
    r = requests.get(u, params=p, timeout=20, headers={"User-Agent": "Mozilla"})
    if r.status_code != 200:
        return []
    velas = []
    for d in reversed(r.json().get("data", [])):
        velas.append({"o": num(d[1]), "h": num(d[2]), "l": num(d[3]), "c": num(d[4]), "v": num(d[5])})
    return velas
def sma(valores, n):
    if len(valores) < n:
        return None
    return sum(valores[-n:]) / n
def rsi(fech, n=14):
    if len(fech) < n + 1:
        return 50.0
    ganhos = 0.0
    perdas = 0.0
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
    trs = []
    pdm = []
    mdm = []
    for i in range(1, len(velas)):
        h = velas[i]["h"]
        l = velas[i]["l"]
        pc = velas[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        up = h - velas[i - 1]["h"]
        dn = velas[i - 1]["l"] - l
        pdm.append(up if up > dn and up > 0 else 0.0)
        mdm.append(dn if dn > up and dn > 0 else 0.0)
    def suaviza(x):
        s = sum(x[:n])
        for v in x[n:]:
            s = s - s / n + v
        return s
    tr = suaviza(trs)
    p = suaviza(pdm)
    m = suaviza(mdm)
    if tr == 0 or (p + m) == 0:
        return 0.0
    pdi = 100 * p / tr
    mdi = 100 * m / tr
    return 100 * abs(pdi - mdi) / (pdi + mdi)
def confirma(inst, preco):
    velas = candles(inst, "15m", 120)
    if len(velas) < 60:
        return None
    fech = [v["c"] for v in velas]
    lateral = velas[-17:-1]
    topo = max(v["h"] for v in lateral)
    fundo = min(v["l"] for v in lateral)
    faixa = (topo - fundo) / fundo * 100
    if preco <= topo or preco > topo * 1.03:
        return None
    vol_atual = velas[-1]["v"] + velas[-2]["v"]
    vol_medio = sum(v["v"] for v in lateral) / len(lateral) * 2
    volx = vol_atual / vol_medio if vol_medio else 0
    if volx < 2.0:
        print(inst, "BLOQUEADO sem volume vol", round(volx, 1))
        return None
    pontos = 0
    if faixa <= 6.0:
        pontos += 1
    def largura(vals):
        media = sum(vals) / len(vals)
        dp = (sum((x - media) ** 2 for x in vals) / len(vals)) ** 0.5
        return 4 * dp / media * 100 if media else 99
    if largura(fech[-17:-1]) < largura(fech[-49:-17]):
        pontos += 1
    pontos += 1
    ma21 = sma(fech, 21)
    if ma21 and preco > ma21:
        pontos += 1
    r = rsi(fech)
    if 52 <= r <= 80:
        pontos += 1
    a = adx(velas)
    if a >= 15:
        pontos += 1
    print(inst, "pontos", pontos, "/6 faixa", round(faixa, 1), "vol", round(volx, 1), "rsi", round(r), "adx", round(a))
    if pontos < 4:
        return None
    return {"faixa": faixa, "fundo": fundo, "volx": volx, "rsi": r, "adx": a, "baleia": False}
def detecta_baleia(inst, preco, vol24, v24, agora):
    h = hist_vol[inst]
    h.append((agora, vol24, preco))
    if len(h) < 20:
        return None
    velhos = [(t, v, p) for t, v, p in h if agora - t >= 55]
    if not velhos:
        return None
    t1, v1, p1 = velhos[-1]
    vol_1min = max(vol24 - v1, 0)
    t0, v0, p0 = h[0]
    minutos = max((agora - t0) / 60, 1)
    media_min = max(vol24 - v0, 0) / minutos
    if media_min <= 0:
        return None
    explosao = vol_1min / media_min
    subiu = (preco / p1 - 1) * 100
    if explosao >= 4.0 and vol_1min >= 30000 and subiu >= 0.8 and v24 < 30:
        print("BALEIA", inst, round(explosao, 1), "x $", round(vol_1min), "/min", sinal(subiu), "%/min")
        return {"faixa": 0, "fundo": preco * 0.97, "volx": explosao, "rsi": 0, "adx": 0, "baleia": True}
    return None
def abre_posicao(inst, preco, info):
    global capital
    stop = max(info["fundo"] * 0.997, preco * (1 - STOP_PCT / 100))
    pos[inst] = {"entrada": preco, "stop": stop, "parcial": False, "lucro_parcial": 0.0, "abriu": time.time(), "topo": preco}
    capital -= MARGEM
    t = "🌊 BLOFIN TENDENCIA LONG - " + inst + "\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "🧪 Teste, sem dinheiro\n"
    t += "📈 LONG " + str(LEV) + "x Margem $15 Posicao $150\n"
    t += "💰 Entrada: $" + fmt(preco) + "\n"
    t += "🎯 Parcial +5%: $" + fmt(preco * 1.05) + " vende 30%\n"
    t += "🛑 Stop " + sinal((stop / preco - 1) * 100) + "%: $" + fmt(stop) + "\n"
    t += "📈 Trail: ultimo fundo 15min, sem teto\n"
    if info.get("baleia"):
        t += "🐋 BALEIA: volume " + str(round(info["volx"], 1)) + "x a media\n"
        t += "⚡ Entrou no meio da vela\n"
    else:
        t += "🧱 Lateral 4h: faixa " + str(round(info["faixa"], 1)) + "%\n"
        t += "🔥 Volume: " + str(round(info["volx"], 1)) + "x a media\n"
        t += "📊 ADX: " + str(round(info["adx"])) + " RSI: " + str(round(info["rsi"])) + "\n"
    t += contador()
    enviar(t)
def fecha(inst, preco):
    global capital
    p = pos.pop(inst)
    resto = 1 - PARCIAL_FRAC if p["parcial"] else 1.0
    pct = (preco / p["entrada"] - 1) * 100
    lucro = MARGEM * resto * LEV * pct / 100
    lucro -= MARGEM * resto * LEV * 0.001
    capital += MARGEM * resto + lucro
    total = lucro + p["lucro_parcial"]
    stats["fechados"] += 1
    stats["pnl"] += total
    if total > 0:
        stats["wins"] += 1
        stats["lucro_bruto"] += total
        tit = "🔒 BLOFIN LUCRO - "
        pausa[inst] = time.time() - 5400
    else:
        stats["losses"] += 1
        stats["prejuizo_bruto"] += total
        stats["stops"] += 1
        tit = "🛑 BLOFIN STOP - "
        pausa[inst] = time.time()
    mins = int((time.time() - p["abriu"]) / 60)
    if mins >= 60:
        tempo = str(mins // 60) + "h" + str(mins % 60).zfill(2) + "min"
    else:
        tempo = str(mins) + "min"
    t = tit + inst + "\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "📈 LONG " + str(LEV) + "x\n"
    t += "💰 Entrada: $" + fmt(p["entrada"]) + "\n"
    t += "💰 Saida: $" + fmt(preco) + "\n"
    t += "🔝 Topo a favor: " + sinal((p["topo"] / p["entrada"] - 1) * 100) + "%\n"
    t += "📊 Saida a favor: " + sinal(pct) + "%\n"
    t += "⏱️ Ficou " + tempo + " na posicao\n"
    if p["parcial"]:
        t += "🎯 Parcial: $" + str(round(p["lucro_parcial"], 2)) + "\n"
    t += "💵 Lucro total: $" + str(round(total, 2)) + "\n"
    t += "━━━━━━━━━━━━━━\n"
    t += placar() + "\n"
    t += contador()
    enviar(t)
def atualiza_trail(inst, preco):
    agora = time.time()
    if agora - ultimo_candle.get(inst, 0) < 300:
        return
    ultimo_candle[inst] = agora
    try:
        velas = candles(inst, "15m", 40)
    except Exception:
        return
    if len(velas) < 10 or inst not in pos:
        return
    fundo = min(v["l"] for v in velas[-7:-1])
    novo_stop = fundo * 0.997
    p = pos[inst]
    if p["parcial"] and novo_stop > p["stop"] and novo_stop < preco:
        p["stop"] = novo_stop
        print("TRAIL", inst, "stop ->", fmt(novo_stop))
def verifica(mapa):
    global capital
    for inst in list(pos.keys()):
        if inst not in mapa:
            continue
        preco = mapa[inst][0]
        p = pos[inst]
        p["topo"] = max(p["topo"], preco)
        pct = (preco / p["entrada"] - 1) * 100
        if not p["parcial"] and pct >= 5.0:
            p["parcial"] = True
            stats["alvos"] += 1
            lucro = MARGEM * PARCIAL_FRAC * LEV * pct / 100
            lucro -= MARGEM * PARCIAL_FRAC * LEV * 0.001
            p["lucro_parcial"] = lucro
            capital += MARGEM * PARCIAL_FRAC + lucro
            p["stop"] = max(p["stop"], p["entrada"])
            t = "🎯 BLOFIN PARCIAL - " + inst + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += "✅ Vendeu 30% no +5%\n"
            t += "💰 Entrada: $" + fmt(p["entrada"]) + "\n"
            t += "💰 Agora: $" + fmt(preco) + "\n"
            t += "💵 Embolsou: $" + str(round(lucro, 2)) + "\n"
            t += "🔒 Stop do resto: ENTRADA\n"
            t += "📈 Resto surfando sem teto\n"
            t += contador()
            enviar(t)
        atualiza_trail(inst, preco)
        print("CHECK", inst, "LONG", round(pct, 2))
        if preco <= p["stop"]:
            fecha(inst, preco)
def procura(mapa):
    agora = time.time()
    despertados = []
    for inst in mapa:
        preco, v24, vol24 = mapa[inst]
        hist[inst].append((agora, preco))
        baleia = detecta_baleia(inst, preco, vol24, v24, agora)
        pode_baleia = baleia and inst not in pos and len(pos) < MAX_POS and capital >= MARGEM
        em_pausa = inst in pausa and agora - pausa[inst] < 7200
        if pode_baleia and not em_pausa:
            abre_posicao(inst, preco, baleia)
            continue
        antigos = [p for t, p in hist[inst] if agora - t >= 840]
        if antigos and preco / antigos[0] - 1 >= 0.012:
            despertados.append(inst)
    print("despertados", len(despertados), "posicoes", len(pos))
    for inst in despertados:
        if len(pos) >= MAX_POS or capital < MARGEM:
            break
        if inst in pos:
            continue
        if inst in pausa and agora - pausa[inst] < 7200:
            continue
        try:
            info = confirma(inst, mapa[inst][0])
        except Exception as e:
            print("erro confirma", inst, e)
            continue
        if info:
            abre_posicao(inst, mapa[inst][0], info)
        else:
            pausa[inst] = agora - 6900
            stats["bloqueados"] += 1
            print("BLOQUEADO", inst)
def main():
    t = "🌊 BLOFIN TENDENCIA LIGADO\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "🧪 So mentirinha, sem dinheiro\n"
    t += "💰 Capital teste: $100.00\n"
    t += "💵 Margem: $15.00 x 10x\n"
    t += "📦 Maximo 6 posicoes, reserva $10\n"
    t += "🔺 So LONG, cacando pump grande\n"
    t += "🐋 Baleia: volume 4x entra no meio da vela\n"
    t += "🧱 Rompimento lateral 4h, 4 de 6 pontos, volume 2x obrigatorio\n"
    t += "🎯 Parcial +5% vende 30%\n"
    t += "🛑 Stop -3%, trail fundo 15min sem teto\n"
    t += "🔇 Bloqueio silencioso\n"
    t += "⏰ Checa a cada 30s\n"
    t += "⏳ Aquecimento baleia 10min\n"
    t += contador()
    enviar(t)
    while True:
        try:
            mapa = tickers()
            if mapa:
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
