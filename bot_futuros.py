import requests
import time
import os
import threading
import builtins
import functools
print = functools.partial(builtins.print, flush=True)
from flask import Flask
app = Flask(__name__)

CAPITAL_INICIAL = 30.0
MARGEM = 5.0
LEV = 25
MAX_POS = 6
VOL_MIN_24H = 500000
VOLX_EXPLOSAO = 1.8
ATIVA_TRAILING = 1.5
DIST_TRAILING = 1.0

TOKEN = os.getenv("TOKEN") or os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
capital = CAPITAL_INICIAL
pos = {}
pausa = {}
farejou = {}
stats = {"fechados": 0, "wins": 0, "losses": 0, "pnl": 0.0, "lucro_bruto": 0.0, "prejuizo_bruto": 0.0}
lado_stats = {"LONG": {"w": 0, "l": 0, "pnl": 0.0}, "SHORT": {"w": 0, "l": 0, "pnl": 0.0}}
rodizio = 0

@app.route("/")
def home():
    return "BLOFIN TRAILING SEM TETO LIGADO"

def keepalive():
    url = os.getenv("RENDER_EXTERNAL_URL")
    while True:
        time.sleep(300)
        if url:
            try:
                requests.get(url, timeout=20)
            except Exception as e:
                print("KEEPALIVE ERRO", e)

def enviar(msg):
    print(msg)
    if not TOKEN or not CHAT:
        return
    try:
        requests.post("https://api.telegram.org/bot" + TOKEN + "/sendMessage",
                      json={"chat_id": CHAT, "text": msg}, timeout=15)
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
    return ("━━━━━━━━━━━━━━\n📦 Posicoes: " + str(len(pos)) + "/" + str(MAX_POS) +
            "\n💰 Capital livre: $" + str(round(capital, 2)))

def placar():
    s = stats
    t = "⚽ PLACAR: " + (str(s["wins"]) + "W x " + str(s["losses"]) + "L" if s["fechados"] else "0x0")
    t += "\n📈 LONG: " + str(lado_stats["LONG"]["w"]) + "W x " + str(lado_stats["LONG"]["l"]) + "L $" + str(round(lado_stats["LONG"]["pnl"], 2))
    t += "\n📉 SHORT: " + str(lado_stats["SHORT"]["w"]) + "W x " + str(lado_stats["SHORT"]["l"]) + "L $" + str(round(lado_stats["SHORT"]["pnl"], 2))
    t += "\n💵 PnL: $" + str(round(s["pnl"], 2))
    if s["prejuizo_bruto"] != 0:
        t += " PF " + str(round(s["lucro_bruto"] / abs(s["prejuizo_bruto"]), 2))
    return t

def tickers():
    try:
        r = requests.get("https://openapi.blofin.com/api/v1/market/tickers", timeout=20,
                         headers={"User-Agent": "Mozilla"})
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
            if inst not in pos and vol24 < VOL_MIN_24H:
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
    r = requests.get("https://openapi.blofin.com/api/v1/market/candles",
                     params={"instId": inst, "bar": bar, "limit": str(limite)},
                     timeout=20, headers={"User-Agent": "Mozilla"})
    if r.status_code != 200:
        return []
    return [{"ts": num(d[0]), "o": num(d[1]), "h": num(d[2]), "l": num(d[3]),
             "c": num(d[4]), "v": num(d[5])} for d in reversed(r.json().get("data", []))]

def atr(velas, n=14):
    if len(velas) < n + 1:
        return 0.0
    trs = []
    for i in range(1, len(velas)):
        h, l, pc = velas[i]["h"], velas[i]["l"], velas[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs[-n:]) / n

def fareja(inst, preco, v24):
    velas = candles(inst, "15m", 70)
    if len(velas) < 55:
        return None
    fechadas = velas[:-1]
    ultima = fechadas[-1]
    caixa = fechadas[-13:-1]
    topo_caixa = max(v["h"] for v in caixa)
    fundo_caixa = min(v["l"] for v in caixa)
    largura = (topo_caixa - fundo_caixa) / preco * 100
    caixa_antiga = fechadas[-37:-13]
    largura_antiga = (max(v["h"] for v in caixa_antiga) - min(v["l"] for v in caixa_antiga)) / preco * 100
    comprimiu = largura < largura_antiga * 0.6 and largura < 4.0
    vol_medio = sum(v["v"] for v in fechadas[-21:-1]) / 20
    volx = ultima["v"] / vol_medio if vol_medio else 0
    var4h = (ultima["c"] / fechadas[-17]["c"] - 1) * 100
    a = atr(fechadas)
    if a <= 0:
        return None
    if volx >= VOLX_EXPLOSAO:
        if ultima["c"] > topo_caixa and ultima["c"] > ultima["o"]:
            return {"lado": "LONG", "volx": volx, "var4h": var4h, "v24": v24,
                    "atr": a, "caixa": largura}
        if ultima["c"] < fundo_caixa and ultima["c"] < ultima["o"]:
            return {"lado": "SHORT", "volx": volx, "var4h": var4h, "v24": v24,
                    "atr": a, "caixa": largura}
    if comprimiu and volx >= 1.5 and fundo_caixa <= preco <= topo_caixa:
        return "FAREJANDO"
    print(inst, "quieta caixa", round(largura, 1), "vol", round(volx, 1), "4h", round(var4h, 1))
    return None

def abre_posicao(inst, preco, info):
    global capital
    lado = info["lado"]
    dist_stop = min(max(1.5 * info["atr"], preco * 0.01), preco * 0.025)
    stop = preco - dist_stop if lado == "LONG" else preco + dist_stop
    pos[inst] = {"lado": lado, "entrada": preco, "stop": stop, "topo": preco,
                 "abriu": time.time(), "trailing": False}
    capital -= MARGEM
    pct_stop = dist_stop / preco * 100
    t = "👹 PUMP " + lado + " - " + inst + "\n━━━━━━━━━━━━━━\n🧪 Teste, sem dinheiro\n"
    t += ("📈 " if lado == "LONG" else "📉 ") + lado + " " + str(LEV) + "x Margem $" + str(MARGEM) + "\n"
    t += "💰 Entrada: $" + fmt(preco) + "\n"
    t += "🚀 Sem teto: +1.5% stop na entrada, depois persegue topo 1% atras\n"
    t += "🛑 Stop inicial " + sinal(-pct_stop) + "%: $" + fmt(stop) + "\n"
    t += "🔥 Rompeu caixa de " + str(round(info["caixa"], 1)) + "% com volume " + str(round(info["volx"], 1)) + "x\n"
    t += "📊 4h: " + sinal(info["var4h"]) + "% | 24h: " + sinal(info["v24"]) + "%\n"
    t += contador()
    enviar(t)

def pct_favor(p, preco):
    bruto = (preco / p["entrada"] - 1) * 100
    return bruto if p["lado"] == "LONG" else -bruto

def fecha(inst, preco):
    global capital
    p = pos.pop(inst)
    pct = pct_favor(p, preco)
    lucro = MARGEM * LEV * pct / 100 - MARGEM * LEV * 0.001
    capital += MARGEM + lucro
    stats["fechados"] += 1
    stats["pnl"] += lucro
    lado_stats[p["lado"]]["pnl"] += lucro
    if lucro > 0:
        stats["wins"] += 1
        lado_stats[p["lado"]]["w"] += 1
        stats["lucro_bruto"] += lucro
        tit = "✅ TRAILING PEGOU - "
        pausa[inst] = time.time() - 3600
    else:
        stats["losses"] += 1
        lado_stats[p["lado"]]["l"] += 1
        stats["prejuizo_bruto"] += lucro
        tit = "🛑 STOP - "
        pausa[inst] = time.time()
    mins = int((time.time() - p["abriu"]) / 60)
    tempo = str(mins // 60) + "h" + str(mins % 60).zfill(2) + "min" if mins >= 60 else str(mins) + "min"
    t = tit + inst + "\n━━━━━━━━━━━━━━\n"
    t += ("📈 " if p["lado"] == "LONG" else "📉 ") + p["lado"] + " " + str(LEV) + "x\n"
    t += "💰 Entrada: $" + fmt(p["entrada"]) + "\n💰 Saida: $" + fmt(preco) + "\n"
    t += "🔝 Topo a favor: " + sinal(pct_favor(p, p["topo"])) + "%\n"
    t += "📊 Saida a favor: " + sinal(pct) + "%\n⏱️ Ficou " + tempo + "\n"
    t += "💵 Lucro: $" + str(round(lucro, 2)) + "\n━━━━━━━━━━━━━━\n" + placar() + "\n" + contador()
    enviar(t)

def sobe_stop(inst, p):
    topo_pct = pct_favor(p, p["topo"])
    if topo_pct < ATIVA_TRAILING:
        return
    trava_pct = max(0.2, topo_pct - DIST_TRAILING)
    if p["lado"] == "LONG":
        novo = p["entrada"] * (1 + trava_pct / 100)
        if novo > p["stop"]:
            p["stop"] = novo
            if not p["trailing"]:
                p["trailing"] = True
                enviar("🔒 STOP NA ENTRADA - " + inst + "\nTopo " + sinal(topo_pct) + "% | travado " + sinal(trava_pct) + "%\nAgora deixa correr, sem teto")
    else:
        novo = p["entrada"] * (1 - trava_pct / 100)
        if novo < p["stop"]:
            p["stop"] = novo
            if not p["trailing"]:
                p["trailing"] = True
                enviar("🔒 STOP NA ENTRADA - " + inst + "\nTopo " + sinal(topo_pct) + "% | travado " + sinal(trava_pct) + "%\nAgora deixa correr, sem teto")

def verifica(mapa):
    for inst in list(pos.keys()):
        if inst not in mapa:
            continue
        preco = mapa[inst][0]
        p = pos[inst]
        p["topo"] = max(p["topo"], preco) if p["lado"] == "LONG" else min(p["topo"], preco)
        sobe_stop(inst, p)
        pct = pct_favor(p, preco)
        print("CHECK", inst, p["lado"], round(pct, 2), "topo", round(pct_favor(p, p["topo"]), 2), "stop", fmt(p["stop"]))
        if (p["lado"] == "LONG" and preco <= p["stop"]) or (p["lado"] == "SHORT" and preco >= p["stop"]):
            fecha(inst, preco)

def procura(mapa):
    global rodizio
    agora = time.time()
    livres = [i for i in mapa if i not in pos and agora - pausa.get(i, 0) >= 7200]
    quentes = sorted(livres, key=lambda i: abs(mapa[i][1]), reverse=True)[:15]
    por_volume = sorted(livres, key=lambda i: mapa[i][2], reverse=True)
    fatia = por_volume[rodizio:rodizio + 15]
    rodizio = 0 if rodizio + 15 >= min(len(por_volume), 120) else rodizio + 15
    candidatos = list(dict.fromkeys(quentes + fatia))
    print("farejando", len(candidatos), "posicoes", len(pos))
    for inst in candidatos:
        preco, v24, vol24 = mapa[inst]
        try:
            info = fareja(inst, preco, v24)
        except Exception as e:
            print("erro fareja", inst, e)
            continue
        if info == "FAREJANDO":
            if agora - farejou.get(inst, 0) > 3600:
                farejou[inst] = agora
                print("FAREJANDO em silencio:", inst)
        elif info and len(pos) < MAX_POS and capital >= MARGEM:
            abre_posicao(inst, preco, info)

def main():
    enviar("👹 BLOFIN PUMP SEM TETO LIGADO\n━━━━━━━━━━━━━━\n🧪 So mentirinha, sem dinheiro\n"
           "🚀 Rompeu com volume 1.8x: entra no pump, long ou short\n"
           "🔒 Bateu +1.5%: stop na entrada, depois persegue o topo 1% atras\n"
           "♾️ Sem limite de 3%, deixa correr ate voltar 1% do topo\n"
           "🛑 Stop inicial 1.5 ATR, teto 2.5%\n"
           "💰 Capital teste: $" + str(CAPITAL_INICIAL) + " Margem $" + str(MARGEM) +
           " x " + str(LEV) + "x Max " + str(MAX_POS) + " posicoes\n" + contador())
    ultimo_scan = 0
    while True:
        try:
            mapa = tickers()
            if mapa:
                verifica(mapa)
                if time.time() - ultimo_scan >= 60:
                    ultimo_scan = time.time()
                    procura(mapa)
            time.sleep(20)
        except Exception as e:
            print("Erro", e)
            time.sleep(20)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True).start()
    threading.Thread(target=keepalive, daemon=True).start()
    main()
