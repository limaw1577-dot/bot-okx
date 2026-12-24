import subprocess, sys
try:
    import websocket
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "websocket-client", "-q"])
    import websocket
import requests, time, os, threading, builtins, functools, json
print = functools.partial(builtins.print, flush=True)
from flask import Flask
app = Flask(__name__)

CAPITAL = 30.0
MARGEM = 5.0
MAX_POS = 6
ESPERA_MIN = 12
TOKEN = os.getenv("TOKEN") or os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
capital = CAPITAL
pos = {}
vistos = set()
fila = {}
stats = {"w": 0, "l": 0, "pnl": 0.0}
H = {"User-Agent": "Mozilla", "Accept": "application/json"}
espera = {}
trava = threading.Lock()

@app.route("/")
def home():
    return "RADAR TENDENCIA LIGADO"

def keepalive():
    url = os.getenv("RENDER_EXTERNAL_URL")
    while True:
        time.sleep(300)
        if url:
            try: requests.get(url, timeout=20)
            except: pass

def enviar(msg):
    print(msg)
    if TOKEN and CHAT:
        try:
            requests.post("https://api.telegram.org/bot" + TOKEN + "/sendMessage",
                json={"chat_id": CHAT, "text": msg, "disable_web_page_preview": True}, timeout=15)
        except Exception as e:
            print("telegram erro", e)

def num(x):
    try: return float(x)
    except: return 0.0

def fmt(p):
    return "{:.8f}".format(p).rstrip("0").rstrip(".") if p < 0.01 else str(round(p, 6))

def sinal(x):
    return ("+" if x >= 0 else "") + str(round(x, 1))

def placar():
    return ("━━━━━━━━━━━━━━\n📦 Gemas: " + str(len(pos)) + "/" + str(MAX_POS) +
        "\n💰 Livre: $" + str(round(capital, 2)) +
        "\n⚽ " + str(stats["w"]) + "W x " + str(stats["l"]) + "L PnL $" + str(round(stats["pnl"], 2)))

def get_json(url, fonte):
    if time.time() < espera.get(fonte, 0):
        return None
    try:
        r = requests.get(url, timeout=20, headers=H)
        if r.status_code == 429:
            espera[fonte] = time.time() + 60
            print("429 em", fonte, "pausa 60s so nela")
            return None
        if r.status_code != 200:
            print("status", r.status_code, fonte)
            return None
        return r.json()
    except Exception as e:
        print("erro", fonte, e)
        return None

def contrato(ca, liq):
    d = get_json("https://api.rugcheck.xyz/v1/tokens/" + ca + "/report", "rugcheck")
    if not d:
        return {"ok": True, "txt": "sem dados no RugCheck"}
    if d.get("rugged"):
        return {"ok": False, "txt": "ja rugou"}
    if d.get("freezeAuthority"):
        return {"ok": False, "txt": "freeze ativo"}
    if d.get("mintAuthority"):
        return {"ok": False, "txt": "mint ativo"}
    riscos = d.get("risks") or []
    graves = [r.get("name", "") for r in riscos if r.get("level") == "danger"]
    if graves:
        return {"ok": False, "txt": ", ".join(graves)}
    lp_travada = None
    for m in d.get("markets") or []:
        pct = num((m.get("lp") or {}).get("lpLockedPct"))
        if lp_travada is None or pct > lp_travada:
            lp_travada = pct
    if liq > 0 and lp_travada is not None and lp_travada < 80:
        return {"ok": False, "txt": "liquidez travada so " + str(round(lp_travada)) + "%"}
    holders = []
    for h in d.get("topHolders") or []:
        pct = num(h.get("pct"))
        if 0 < pct < 50:
            holders.append(pct)
    holders.sort(reverse=True)
    maior = holders[0] if holders else 0
    top10 = sum(holders[:10])
    if maior > 20:
        return {"ok": False, "txt": "maior carteira " + str(round(maior, 1)) + "%"}
    if top10 > 40:
        return {"ok": False, "txt": "top10 com " + str(round(top10, 1)) + "%"}
    supply = num((d.get("token") or {}).get("supply"))
    criador = num(d.get("creatorBalance"))
    criador_pct = criador / supply * 100 if supply > 0 and criador > 0 else 0
    if criador_pct > 5:
        return {"ok": False, "txt": "criador segura " + str(round(criador_pct, 1)) + "%"}
    txt = "limpo"
    if lp_travada is not None and liq > 0:
        txt += ", LP travada " + str(round(lp_travada)) + "%"
    if maior > 0:
        txt += ", maior carteira " + str(round(maior, 1)) + "%"
    print("contrato ok", ca[:8], txt)
    return {"ok": True, "txt": txt}

def analisa(g):
    print(g["nome"], round(g["idade"]), "min liq", round(g["liq"]), "fdv", round(g["fdv"]),
          "vol5", round(g["vol5"]), int(g["compras"]), "x", int(g["vendas"]),
          "5m", round(g["var5"]), "1h", round(g["var1h"]))
    if g["preco"] <= 0 or not g["ca"]: return False
    if g["idade"] > 60: return False
    if 0 < g["liq"] < 8000: return False
    if g["fdv"] < 15000 or g["fdv"] > 800000: return False
    if g["compras"] <= g["vendas"]: return False
    if g["var5"] > 80: return False
    if g["var1h"] <= 0:
        print("SEM TENDENCIA", g["nome"], "1h", round(g["var1h"]))
        return False
    if g["vendas"] > 0 and g["compras"] > g["vendas"] * 5:
        print("WASH DESCARTADA", g["nome"], int(g["compras"]), "x", int(g["vendas"]))
        return False
    ref = g["liq"] if g["liq"] > 0 else g["fdv"]
    if g["vol5"] > ref * 3:
        print("WASH DESCARTADA", g["nome"], "vol5", round(g["vol5"]), "ref", round(ref))
        return False
    g["score"] = (2 if ref > 30000 else 1) + (2 if g["compras"] > g["vendas"] * 1.5 else 1)
    g["score"] += (2 if g["vol5"] > ref * 0.1 else 1) + (1 if g["var1h"] > 20 else 0)
    return True

def abre(g, seg):
    global capital
    pos[g["endereco"]] = {"nome": g["nome"], "ca": g["ca"], "entrada": g["preco"],
        "topo": g["preco"], "stop": -25.0, "abriu": time.time(), "travou": False}
    capital -= MARGEM
    liq_txt = "$" + str(round(g["liq"])) if g["liq"] > 0 else "curva Pump"
    t = "📈 TENDENCIA - " + g["nome"] + "\n━━━━━━━━━━━━━━\n🧪 Teste, sem dinheiro\n"
    t += "⭐ Score " + str(g["score"]) + "/7 | Idade " + str(round(g["idade"])) + "min\n"
    t += "🛡️ Contrato: " + seg["txt"] + "\n"
    t += "💰 Entrada: $" + fmt(g["preco"]) + " Margem $" + str(MARGEM) + "\n"
    t += "💧 Liquidez: " + liq_txt + " | FDV: $" + str(round(g["fdv"])) + "\n"
    t += "🔥 Vol 5min: $" + str(round(g["vol5"])) + " | Compras " + str(int(g["compras"])) + " x Vendas " + str(int(g["vendas"])) + "\n"
    t += "📊 5min: " + sinal(g["var5"]) + "% | 1h: " + sinal(g["var1h"]) + "%\n"
    t += "🚀 Sem teto: +30% trava, persegue topo 20% atras\n🛑 Stop inicial -25%\n"
    t += "📄 CA: " + g["ca"] + "\n"
    t += "🟢 COMPRAR: https://jup.ag/swap/SOL-" + g["ca"] + "\n"
    t += "🔗 Grafico: https://dexscreener.com/solana/" + g["endereco"] + "\n"
    enviar(t + placar())

def fecha(endereco, preco):
    global capital
    p = pos.pop(endereco)
    pct = (preco / p["entrada"] - 1) * 100
    lucro = MARGEM * pct / 100 - MARGEM * 0.01
    capital += MARGEM + lucro
    stats["pnl"] += lucro
    if lucro > 0:
        stats["w"] += 1
        tit = "✅ TENDENCIA PAGOU - "
    else:
        stats["l"] += 1
        tit = "🛑 TENDENCIA MORREU - "
    mins = int((time.time() - p["abriu"]) / 60)
    t = tit + p["nome"] + "\n━━━━━━━━━━━━━━\n"
    t += "💰 Entrada: $" + fmt(p["entrada"]) + "\n💰 Saida: $" + fmt(preco) + "\n"
    t += "🔝 Topo: " + sinal((p["topo"] / p["entrada"] - 1) * 100) + "%\n"
    t += "📊 Saida: " + sinal(pct) + "% | Ficou " + str(mins) + "min\n"
    t += "💵 Lucro: $" + str(round(lucro, 2)) + "\n"
    t += "🔴 VENDER: https://jup.ag/swap/" + p["ca"] + "-SOL\n"
    enviar(t + placar())

def verifica():
    if not pos: return
    dados = get_json("https://api.dexscreener.com/latest/dex/pairs/solana/" + ",".join(pos.keys()), "dexpreco")
    if not dados: return
    for par in dados.get("pairs") or []:
        endereco = par.get("pairAddress", "")
        if endereco not in pos: continue
        preco = num(par.get("priceUsd"))
        if preco <= 0: continue
        p = pos[endereco]
        p["topo"] = max(p["topo"], preco)
        pct = (preco / p["entrada"] - 1) * 100
        topo_pct = (p["topo"] / p["entrada"] - 1) * 100
        if topo_pct >= 30:
            trava_pct = max(5.0, topo_pct - 20)
            if trava_pct > p["stop"]:
                p["stop"] = trava_pct
                if not p["travou"]:
                    p["travou"] = True
                    enviar("🔒 TENDENCIA TRAVOU - " + p["nome"] + "\nTopo " + sinal(topo_pct) +
                        "% | travado " + sinal(trava_pct) + "%\nDeixa correr, sem teto\n" +
                        "🔴 VENDER: https://jup.ag/swap/" + p["ca"] + "-SOL")
        if pct <= p["stop"]:
            fecha(endereco, preco)

def procura():
    agora = time.time()
    with trava:
        prontos = [ca for ca, quando in fila.items() if agora >= quando][:30]
        for ca in prontos:
            del fila[ca]
            vistos.add(ca)
        esperando = len(fila)
    print("radar: esperando", esperando, "| revisitando", len(prontos))
    if not prontos:
        return
    dados = get_json("https://api.dexscreener.com/latest/dex/tokens/" + ",".join(prontos), "dextoken")
    if not dados:
        with trava:
            for ca in prontos:
                fila[ca] = agora + 60
                vistos.discard(ca)
        return
    melhores = {}
    for par in dados.get("pairs") or []:
        if par.get("chainId") != "solana": continue
        ca = par.get("baseToken", {}).get("address", "")
        liq = num((par.get("liquidity") or {}).get("usd"))
        atual = num((melhores.get(ca, {}).get("liquidity") or {}).get("usd"))
        if ca not in melhores or liq > atual:
            melhores[ca] = par
    for par in melhores.values():
        if par.get("pairAddress") in pos: continue
        criado = num(par.get("pairCreatedAt"))
        idade = (time.time() * 1000 - criado) / 60000 if criado else 999
        tx = par.get("txns", {}).get("m5", {})
        g = {"nome": par.get("baseToken", {}).get("symbol", "?") + "/SOL",
             "endereco": par.get("pairAddress", ""),
             "ca": par.get("baseToken", {}).get("address", ""),
             "preco": num(par.get("priceUsd")),
             "liq": num((par.get("liquidity") or {}).get("usd")),
             "fdv": num(par.get("fdv")) or num(par.get("marketCap")), "idade": idade,
             "vol5": num(par.get("volume", {}).get("m5")),
             "compras": num(tx.get("buys")), "vendas": num(tx.get("sells")),
             "var5": num(par.get("priceChange", {}).get("m5")),
             "var1h": num(par.get("priceChange", {}).get("h1"))}
        if not analisa(g): continue
        if len(pos) >= MAX_POS or capital < MARGEM: continue
        seg = contrato(g["ca"], g["liq"])
        if not seg["ok"]:
            print("FURADA DESCARTADA", g["nome"], seg["txt"])
            continue
        abre(g, seg)

def on_message(ws, msg):
    try:
        d = json.loads(msg)
    except:
        return
    if d.get("txType") != "create":
        return
    mint = d.get("mint", "")
    dev = num(d.get("solAmount"))
    if not mint or dev < 0.1 or dev > 2.0:
        return
    with trava:
        if mint in vistos or mint in fila or len(fila) > 3000:
            return
        fila[mint] = time.time() + ESPERA_MIN * 60
    print("RADAR anotou", d.get("symbol"), "dev", round(dev, 2), "SOL, revisita em", ESPERA_MIN, "min")

def on_open(ws):
    print("radar conectado na Pump.fun")
    ws.send(json.dumps({"method": "subscribeNewToken"}))

def ouve():
    while True:
        try:
            ws = websocket.WebSocketApp("wss://pumpportal.fun/api/data",
                on_open=on_open, on_message=on_message)
            ws.run_forever(ping_interval=30)
        except Exception as e:
            print("ws erro", e)
        print("radar reconectando em 5s")
        time.sleep(5)

def main():
    enviar("📡 RADAR DE TENDENCIA LIGADO\n━━━━━━━━━━━━━━\n🧪 So mentirinha, sem dinheiro\n" +
        "👶 Ouve nascimento na Pump.fun, nao compra\n" +
        "⏰ Revisita aos " + str(ESPERA_MIN) + "min: so entra com tendencia provada\n" +
        "📊 1h positiva, compras ganhando, FDV $15k a $800k\n" +
        "🛡️ Contrato completo: LP 80%, maior carteira ate 20%, criador\n" +
        "🚀 Sem teto: +30% trava, persegue topo 20% atras\n" +
        "🛑 Stop -25% | Margem $" + str(MARGEM) + " Max " + str(MAX_POS) + "\n" + placar())
    ultima = 0
    while True:
        try:
            verifica()
            if time.time() - ultima >= 60:
                ultima = time.time()
                procura()
        except Exception as e:
            print("Erro", e)
        time.sleep(10)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True).start()
    threading.Thread(target=keepalive, daemon=True).start()
    threading.Thread(target=ouve, daemon=True).start()
    main()
