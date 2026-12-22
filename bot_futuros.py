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
CAPITAL_INICIAL = 30.0
MARGEM = 5.0
LEV = 10
MAX_POS = 6
RESERVA = 0.0
STOP_PCT = 2.5
PARCIAL_FRAC = 0.25
ADX_MIN = 25
TOKEN = os.getenv("TOKEN") or os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
capital = CAPITAL_INICIAL - RESERVA
pos = {}
pausa = {}
hist = defaultdict(lambda: deque(maxlen=40))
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
    t += "💰 Capital livre: $" + str(round(capital, 2))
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
def btc_4h():
    try:
        velas = candles("BTC-USDT", "15m", 20)
        if len(velas) >= 18:
            return (velas[-2]["c"] / velas[-18]["c"] - 1) * 100
    except Exception as e:
        print("erro btc", e)
    return 0.0
def confirma(inst, preco, v24, b4h):
    velas = candles(inst, "15m", 120)
    velas1h = candles(inst, "1H", 80)
    if len(velas) < 60 or len(velas1h) < 55:
        return None
    fech = [v["c"] for v in velas[:-1]]
    fech1h = [v["c"] for v in velas1h[:-1]]
    ma21 = sma(fech, 21)
    ma21_1h = sma(fech1h, 21)
    ma50_1h = sma(fech1h, 50)
    if not ma21 or not ma21_1h or not ma50_1h:
        return None
    a = adx(velas[:-1])
    a_ant = adx(velas[:-2])
    if a < ADX_MIN or a <= a_ant:
        print(inst, "SEM TENDENCIA adx", round(a, 1), "ant", round(a_ant, 1))
        return None
    var4h = (fech[-1] / fech[-17] - 1) * 100
    forca = var4h - b4h
    r = rsi(fech)
    recentes = velas[-7:-1]
    fundo = min(v["l"] for v in recentes)
    topo = max(v["h"] for v in recentes)
    vol_medio = sum(v["v"] for v in velas[-18:-2]) / 16
    volx = velas[-2]["v"] / vol_medio if vol_medio else 0
    if preco > ma21_1h > ma50_1h and 3 <= v24 <= 40 and forca >= 2:
        lado = "LONG"
        corrigiu = fundo <= ma21 * 1.005
        retomou = velas[-2]["c"] > velas[-3]["h"] and ma21 < preco <= ma21 * 1.03
        if r >= 75:
            print(inst, "BLOQUEADO RSI", round(r))
            return None
    elif preco < ma21_1h < ma50_1h and -40 <= v24 <= -3 and forca <= -2:
        lado = "SHORT"
        corrigiu = topo >= ma21 * 0.995
        retomou = velas[-2]["c"] < velas[-3]["l"] and ma21 * 0.97 <= preco < ma21
        if r <= 25:
            print(inst, "BLOQUEADO RSI", round(r))
            return None
    else:
        print(inst, "FORA DO RADAR v24", round(v24, 1), "forca", round(forca, 1), "adx", round(a))
        return None
    print(inst, lado, "adx", round(a, 1), "forca", round(forca, 1), "corrigiu", corrigiu, "retomou", retomou, "vol", round(volx, 1), "rsi", round(r))
    if not corrigiu or not retomou or volx < 1.2:
        return None
    return {"lado": lado, "fundo": fundo, "topo": topo, "volx": volx, "rsi": r, "adx": a, "forca": forca, "v24": v24}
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
    t += "🎯 Parcial 3% a favor: $" + fmt(parcial_preco) + " fecha 25%\n"
    pct_stop = (stop / preco - 1) * 100 if lado == "LONG" else (1 - stop / preco) * 100
    t += "🛑 Stop " + sinal(pct_stop) + "%: $" + fmt(stop) + "\n"
    t += "🔒 Trava no zero nos +3%\n"
    t += "📈 Trail: MA21 15min, sem teto\n"
    t += "📊 ADX: " + str(round(info["adx"])) + " subindo RSI: " + str(round(info["rsi"])) + "\n"
    t += "💪 Forca vs BTC 4h: " + sinal(info["forca"]) + " pontos\n"
    t += "📅 24h: " + sinal(info["v24"]) + "% Volume retomada: " + str(round(info["volx"], 1)) + "x\n"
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
    if len(velas) < 25 or inst not in pos:
        return
    p = pos[inst]
    if not p["travou"]:
        return
    ma21 = sma([v["c"] for v in velas[:-1]], 21)
    if not ma21:
        return
    if p["lado"] == "LONG":
        novo = ma21 * 0.997
        if p["stop"] < novo < preco:
            p["stop"] = novo
            print("TRAIL MA21", inst, "stop ->", fmt(novo))
    else:
        novo = ma21 * 1.003
        if preco < novo < p["stop"]:
            p["stop"] = novo
            print("TRAIL MA21", inst, "stop ->", fmt(novo))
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
            t += "✅ Fechou 25% do " + p["lado"] + " no +3%\n"
            t += "💰 Entrada: $" + fmt(p["entrada"]) + "\n💰 Agora: $" + fmt(preco) + "\n"
            t += "💵 Embolsou: $" + str(round(lucro, 2)) + "\n🔒 Stop do resto: ENTRADA\n📈 75% surfando sem teto\n" + contador()
            enviar(t)
        atualiza_trail(inst, preco)
        print("CHECK", inst, p["lado"], round(pct, 2))
        if (p["lado"] == "LONG" and preco <= p["stop"]) or (p["lado"] == "SHORT" and preco >= p["stop"]):
            fecha(inst, preco)
def procura(mapa):
    agora = time.time()
    candidatos = []
    for inst in mapa:
        preco, v24, vol24 = mapa[inst]
        if inst in pos or (inst in pausa and agora - pausa[inst] < 7200):
            continue
        if 3 <= v24 <= 40 or -40 <= v24 <= -3:
            candidatos.append(inst)
    candidatos.sort(key=lambda i: abs(mapa[i][1]), reverse=True)
    candidatos = candidatos[:20]
    print("candidatos tendencia", len(candidatos), "posicoes", len(pos))
    if not candidatos or len(pos) >= MAX_POS or capital < MARGEM:
        return
    b4h = btc_4h()
    print("BTC 4h", round(b4h, 2))
    for inst in candidatos:
        if len(pos) >= MAX_POS or capital < MARGEM:
            break
        try:
            info = confirma(inst, mapa[inst][0], mapa[inst][1], b4h)
        except Exception as e:
            print("erro confirma", inst, e)
            continue
        if info:
            abre_posicao(inst, mapa[inst][0], info)
        else:
            pausa[inst] = agora - 6900
            stats["bloqueados"] += 1
def main():
    print("MAIN COMECOU token", bool(TOKEN), "chat", bool(CHAT))
    t = "🌊 BLOFIN TENDENCIA NOVA LIGADO\n━━━━━━━━━━━━━━\n🧪 So mentirinha, sem dinheiro\n"
    t += "💰 Capital teste: $" + str(round(CAPITAL_INICIAL, 2)) + " seco, sem reserva\n💵 Margem: $" + str(round(MARGEM, 2)) + " x " + str(LEV) + "x\n📦 Maximo " + str(MAX_POS) + " posicoes\n"
    t += "📈 LONG e 📉 SHORT, so tendencia formada\n"
    t += "📊 1h: preco e MA21 do lado certo da MA50\n"
    t += "🔥 ADX 15min >= 25 e subindo\n"
    t += "💪 Forca vs BTC 4h: 2 pontos a favor\n"
    t += "📅 24h entre 3% e 40% a favor\n"
    t += "↩️ Espera corrigir na MA21 e retomar, volume 1.2x\n"
    t += "🎯 Parcial +3% fecha 25%, trava no zero\n🛑 Stop max 2.5%, trail MA21 sem teto\n"
    t += "🔇 Bloqueio silencioso, reavalia em 5min\n⏰ Checa a cada 30s\n" + contador()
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
