import requests, time, os, threading, builtins, functools
print = functools.partial(builtins.print, flush=True)
from flask import Flask
app = Flask(__name__)

CAPITAL = 30.0
MARGEM = 5.0
MAX_POS = 6
TOKEN = os.getenv("TOKEN") or os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
capital = CAPITAL
pos = {}
vistos = set()
pendentes = []
stats = {"w": 0, "l": 0, "pnl": 0.0}
H = {"User-Agent": "Mozilla", "Accept": "application/json"}
espera = {}

@app.route("/")
def home():
    return "GEMA TENDENCIA LIGADO"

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
    if g["idade"] >= 15 and g["var1h"] <= 0:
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
    stats
