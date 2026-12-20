import requests
import time
import os
import threading
import builtins
import functools
print = functools.partial(builtins.print, flush=True)
from collections import deque, defaultdict
from flask import Flask
app = Flask(__name__)
CAPITAL_INICIAL = 50.0
MARGEM = 5.0
LEV = 10
MAX_POS = 6
RESERVA = 20.0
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
def keepalive():
    url = os.getenv("RENDER_EXTERNAL_URL")
    print("KEEPALIVE URL", url)
    while True:
        time.sleep(300)
        if url:
            try:
                r = requests.get(url, timeout=20)
                print("KEEPALIVE", r.status_code)
            except Exception as e:
                print("KEEPALIVE ERRO", e)
def enviar(msg):
    print(msg)
    if not TOKEN or not CHAT:
        print("SEM TOKEN OU CHAT", bool(TOKEN), bool(CHAT))
        return
    try:
        r = requests.post("https://api.telegram.org/bot" + TOKEN + "/sendMessage", json={"chat_id": CHAT, "text": msg}, timeout=15)
        print("TELEGRAM", r.status_code)
    except Exception as e:
        print("TELEGRAM ERRO", e)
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
    return [{"ts": num(d[0]), "o": num(d[1]), "h": num(d[2]), "l": num(d[3]), "c": num(d[4]), "v": num(d[5])} for d in reversed(r.json().get("data", []))]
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
        s = sum(x[:n])
        for v in x[n:]:
            s = s - s / n + v
        return s
    tr, p, m = suaviza(trs), suaviza(pdm), suaviza(mdm)
    if tr == 0 or (p + m) == 0:
        return 0.0
    pdi, mdi = 100 * p / tr, 100 * m / tr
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
    if faixa > FAIXA_MAX:
        return None
    if preco > topo and preco <= topo * 1.03:
        lado = "LONG"
    elif preco < fundo and preco >= fundo * 0.97:
        lado = "SHORT"
    else:
        return None
    decorrido = (time.time() * 1000 - velas[-1]["ts"]) / 900000
    decorrido = min(max(decorrido, 0.25), 1.0)
    vol_medio = sum(v["v"] for v in lateral) / len(lateral)
    vol_projetado = velas[-1]["v"] / decorrido
    vol_atual = max(vol_projetado, velas[-2]["v"])
    volx = vol_atual / vol_medio if vol_medio else 0
    if volx < VOL_MIN or velas[-1]["v"] < vol_medio * 0.5:
        print(inst, lado, "SEM VOLUME", round(volx, 1), "real", round(velas[-1]["v"] / vol_medio, 2) if vol_medio else 0)
        return None
    r = rsi(fech)
    if lado == "LONG" and r >= 70:
        print(inst, "BLOQUEADO RSI ESTOURADO", round(r))
        return None
    if lado == "SHORT" and r <= 30:
        print(inst, "BLOQUEADO RSI ESTOURADO", round(r))
        return None
    pontos = 2
    def largura(vals):
        media = sum(vals) / len(vals)
        dp = (sum((x - media) ** 2 for x in vals) / len(vals)) ** 0.5
        return 4 * dp / media * 100 if media else 99
    if largura(fech[-17:-1]) < largura(fech[-49:-17]):
        pontos += 1
    ma21 = sma(fech, 21)
    if ma21 and ((lado == "LONG" and preco > ma21) or (lado == "SHORT" and preco < ma21)):
        pontos += 1
    if (lado == "LONG" and 52 <= r <= 80) or (lado == "SHORT" and 20 <= r <= 48):
        pontos += 1
    a = adx(velas)
    if a >= 15:
        pontos += 1
    print(inst, lado, "pontos", pontos, "/6 faixa", round(faixa, 1), "vol", round(volx, 1), "rsi", round(r), "adx", round(a))
    if pontos < 4:
        return None
    return {"lado": lado, "faixa": faixa, "fundo": fundo, "topo": topo, "volx": volx, "rsi": r, "adx": a, "baleia": False}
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
    media_min = max(vol24 - v0, 0) / max((agora - t0) / 60, 1)
    if media_min <= 0:
        return None
    explosao = vol_1min / media_min
    moveu = (preco / p1 - 1) * 100
    if explosao < 4.0 or vol_1min < 30000 or abs(moveu) < 0.8:
        return None
    if moveu > 0 and v24 >= 30:
        return None
    if moveu < 0 and v24 <= -30:
        return None
    try:
        velas = candles(inst, "15m", 40)
        r = rsi([v["c"] for v in velas]) if len(velas) >= 15 else 50.0
    except Exception:
        return None
    if moveu > 0 and r >= 70:
        print("BALEIA BLOQUEADA RSI", inst, round(r))
        return None
    if moveu < 0 and r <= 30:
        print("BALEIA BLOQUEADA RSI", inst, round(r))
        return None
    lado = "LONG" if moveu > 0 else "SHORT"
    print("BALEIA", lado, inst, round(explosao, 1), "x RSI", round(r), sinal(moveu), "%/min")
    return {"lado": lado, "faixa": 0, "fundo": preco * 0.97, "topo": preco * 1.03, "volx": explosao, "rsi": r, "adx": 0, "baleia": True}
def abre_posicao(inst, preco, info):
    global capital
    lado = info["lado"]
    if lado == "LONG":
        stop = max(info["fundo"] * 0.997, preco * (1 - STOP_PCT / 100))
        parcial_preco = preco * 1.03
    else:
        stop = min(info["topo"] * 1.003, preco * (1 + STOP_PCT / 100))
        parcial_preco = preco * 0.97
    pos[inst] = {"lado": lado, "entrada": preco, "stop": stop, "parcial": False, "travou": False, "lucro_parcial": 0.0, "abriu": time.time(), "topo": preco}
    capital -= MARGEM
    icone = "📈" if lado == "LONG" else "📉"
    t = "🌊 BLOFIN TENDENCIA " + lado + " - " + inst + "\n━━━━━━━━━━━━━━\n🧪 Teste, sem dinheiro\n"
    t += icone + " " + lado + " " + str(LEV) + "x Margem $" + str(round(MARGEM, 2)) + " Posicao $" + str(round(MARGEM * LEV, 2)) + "\n"
    t += "💰 Entrada: $" + fmt(preco) + "\n"
    t += "🎯 Parcial 3% a favor: $" + fmt(parcial_preco) + " fecha 30%\n"
    pct_stop = (stop / preco - 1) * 100 if lado == "LONG" else (1 - stop / preco) * 100
    t += "🛑 Stop " + sinal(pct_stop) + "%: $" + fmt(stop) + "\n"
    t += "🔒 Trava no zero nos +3%\n"
    t += "📈 Trail apertado: ultimo " + ("fundo" if lado == "LONG" else "topo") + " 3 velas 15min, sem teto\n"
    if info.get("baleia"):
        t += "🐋 BALEIA: volume " + str(round(info["volx"], 1)) + "x RSI " + str(round(info["rsi"])) + "\n⚡ Entrou no meio da vela\n"
    else:
        t += "🧱 Lateral 4h: faixa " + str(round(info["faixa"], 1)) + "%\n"
        t += "🔥 Volume: " + str(round(info["volx"], 1)) + "x a media\n"
        t += "📊 ADX: " + str(round(info["adx"])) + " RSI: " + str(round(info["rsi"])) + "\n"
    t += contador()
    enviar(t)
def pct_favor(p, preco):
    bruto = (preco / p["entrada"] - 1) * 100
    return bruto if p["lado"] == "LONG" else -bruto
def fecha(inst, preco):
    global capital
    p = pos.pop(inst)
    resto = 1 - PARCIAL_FRAC if p["parcial"] else 1.0
    pct = pct_favor(p, preco)
    lucro = MARGEM * resto * LEV * pct / 100 - MARGEM * resto * LEV * 0.001
    capital += MARGEM * resto + lucro
    total = lucro + p["lucro_parcial"]
    stats["fechados"] += 1
    stats["pnl"] += total
    lado_stats[p["lado"]]["pnl"] += total
    if total > 0:
        stats["wins"] += 1
        lado_stats[p["lado"]]["w"] += 1
        stats["lucro_bruto"] += total
        tit = "🔒 BLOFIN LUCRO - "
        pausa[inst] = time.time() - 5400
    else:
        stats["losses"] += 1
        lado_stats[p["lado"]]["l"] += 1
        stats["prejuizo_bruto"] += total
        stats["stops"] += 1
        tit = "🛑 BLOFIN STOP - "
        pausa[inst] = time.time()
    mins = int((time.time() - p["abriu"]) / 60)
    tempo = str(mins // 60) + "h" + str(mins % 60).zfill(2) + "min" if mins >= 60 else str(mins) + "min"
    t = tit + inst + "\n━━━━━━━━━━━━━━\n"
    t += ("📈 " if p["lado"] == "LONG" else "📉 ") + p["lado"] + " " + str(LEV) + "x\n"
    t += "💰 Entrada: $" + fmt(p["entrada"]) + "\n💰 Saida: $" + fmt(preco) + "\n"
    t += "🔝 Topo a favor: " + sinal(pct_favor(p, p["topo"])) + "%\n"
    t += "📊 Saida a favor: " + sinal(pct) + "%\n⏱️ Ficou " + tempo + " na posicao\n"
    if p["parcial"]:
        t += "🎯 Parcial: $" + str(round(p["lucro_parcial"], 2)) + "\n"
    t += "💵 Lucro total: $" + str(round(total, 2)) + "\n━━━━━━━━━━━━━━\n" + placar() + "\n" + contador()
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
    p = pos[inst]
    if not p["travou"]:
        return
    if p["lado"] == "LONG":
        novo = min(v["l"] for v in velas[-4:-1]) * 0.997
        if p["stop"] < novo < preco:
            p["stop"] = novo
            print("TRAIL", inst, "stop ->", fmt(novo))
    else:
        novo = max(v["h"] for v in velas[-4:-1]) * 1.003
        if preco < novo < p["stop"]:
            p["stop"] = novo
            print("TRAIL", inst, "stop ->", fmt(novo))
def verifica(mapa):
    global capital
    for inst in list(pos.keys()):
        if inst not in mapa:
            continue
        preco = mapa[inst][0]
        p = pos[inst]
        p["topo"] = max(p["topo"], preco) if p["lado"] == "LONG" else min(p["topo"], preco)
        pct = pct_favor(p, preco)
        if not p.get("travou") and pct >= 3.0:
            p["travou"] = True
            p["stop"] = max(p["stop"], p["entrada"]) if p["lado"] == "LONG" else min(p["stop"], p["entrada"])
            print("TRAVOU NO ZERO", inst)
        if not p["parcial"] and pct >= 3.0:
            p["parcial"] = True
            stats["alvos"] += 1
            lucro = MARGEM * PARCIAL_FRAC * LEV * pct / 100 - MARGEM * PARCIAL_FRAC * LEV * 0.001
            p["lucro_parcial"] = lucro
            capital += MARGEM * PARCIAL_FRAC + lucro
            p["stop"] = max(p["stop"], p["entrada"]) if p["lado"] == "LONG" else min(p["stop"], p["entrada"])
            t = "🎯 BLOFIN PARCIAL - " + inst + "\n━━━━━━━━━━━━━━\n"
            t += "✅ Fechou 30% do " + p["lado"] + " no +3%\n"
            t += "💰 Entrada: $" + fmt(p["entrada"]) + "\n💰 Agora: $" + fmt(preco) + "\n"
            t += "💵 Embolsou: $" + str(round(lucro, 2)) + "\n🔒 Stop do resto: ENTRADA\n📈 Resto surfando sem teto\n" + contador()
            enviar(t)
        atualiza_trail(inst, preco)
        print("CHECK", inst, p["lado"], round(pct, 2))
        if (p["lado"] == "LONG" and preco <= p["stop"]) or (p["lado"] == "SHORT" and preco >= p["stop"]):
            fecha(inst, preco)
def procura(mapa):
    agora = time.time()
    despertados = []
    for inst in mapa:
        preco, v24, vol24 = mapa[inst]
        hist[inst].append((agora, preco))
        baleia = detecta_baleia(inst, preco, vol24, v24, agora)
        em_pausa = inst in pausa and agora - pausa[inst] < 7200
        if baleia and inst not in pos and len(pos) < MAX_POS and capital >= MARGEM and not em_pausa:
            abre_posicao(inst, preco, baleia)
            continue
        antigos = [p for t, p in hist[inst] if agora - t >= 840]
        if antigos and abs(preco / antigos[0] - 1) >= 0.008:
            despertados.append(inst)
    print("despertados", len(despertados), "posicoes", len(pos))
    for inst in despertados:
        if len(pos) >= MAX_POS or capital < MARGEM:
            break
        if inst in pos or (inst in pausa and agora - pausa[inst] < 7200):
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
    print("MAIN COMECOU token", bool(TOKEN), "chat", bool(CHAT))
    t = "🌊 BLOFIN TENDENCIA LIGADO\n━━━━━━━━━━━━━━\n🧪 So mentirinha, sem dinheiro\n"
    t += "💰 Capital teste: $" + str(round(CAPITAL_INICIAL, 2)) + "\n💵 Margem: $" + str(round(MARGEM, 2)) + " x " + str(LEV) + "x\n📦 Maximo " + str(MAX_POS) + " posicoes, reserva $" + str(round(RESERVA, 2)) + "\n"
    t += "📈 LONG e 📉 SHORT, rompimento dos dois lados\n"
    t += "🐋 Baleia: volume 4x, RSI long <70, short >30\n"
    t += "📊 RSI estourado bloqueia: long >=70, short <=30\n"
    t += "🧱 Lateral 4h faixa max 4%, volume min 1.5x projetado\n"
    t += "⚡ Gatilho: 0.8% em 14min pra qualquer lado\n"
    t += "🔒 Trava no zero nos +3%\n"
    t += "🎯 Parcial +3% a favor fecha 30%\n🛑 Stop 3%, trail apertado 3 velas 15min sem teto\n"
    t += "🔇 Bloqueio silencioso\n⏰ Checa a cada 30s\n⏳ Aquecimento baleia 10min\n" + contador()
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
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True).start()
    threading.Thread(target=keepalive, daemon=True).start()
    main()
