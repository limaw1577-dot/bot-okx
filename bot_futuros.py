import requests
import time
import os
import threading
import builtins
import functools
from datetime import datetime, timezone
print = functools.partial(builtins.print, flush=True)
from flask import Flask
app = Flask(__name__)

CAPITAL_INICIAL = 30.0
MARGEM = 5.0
MAX_POS = 6
IDADE_MAX_MIN = 20
LIQ_MIN = 8000
FDV_MIN = 20000
FDV_MAX = 800000
VOL5_MIN = 2000
STOP_INICIAL = 25.0
ATIVA_TRAILING = 30.0
DIST_TRAILING = 20.0

TOKEN = os.getenv("TOKEN") or os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
capital = CAPITAL_INICIAL
pos = {}
vistos = set()
stats = {"fechados": 0, "wins": 0, "losses": 0, "pnl": 0.0}
headers = {"User-Agent": "Mozilla", "Accept": "application/json"}

@app.route("/")
def home():
    return "GEMA LIGADO"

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

def num(x):
    try:
        return float(x)
    except:
        return 0.0

def fmt(p):
    if p >= 1:
        return str(round(p, 4))
    if p >= 0.01:
        return str(round(p, 6))
    return "{:.8f}".format(p).rstrip("0").rstrip(".")

def sinal(x):
    return ("+" if x >= 0 else "") + str(round(x, 1))

def contador():
    return ("━━━━━━━━━━━━━━\n📦 Gemas: " + str(len(pos)) + "/" + str(MAX_POS) +
            "\n💰 Capital livre: $" + str(round(capital, 2)) +
            "\n⚽ " + str(stats["wins"]) + "W x " + str(stats["losses"]) + "L PnL $" + str(round(stats["pnl"], 2)))

def pools_novos():
    try:
        r = requests.get("https://api.geckoterminal.com/api/v2/networks/solana/new_pools",
                         params={"page": "1"}, timeout=20, headers=headers)
        if r.status_code != 200:
            print("gecko status", r.status_code)
            return []
        return r.json().get("data", [])
    except Exception as e:
        print("erro pools", e)
        return []

def analisa(pool):
    a = pool.get("attributes", {})
    nome = a.get("name", "?")
    endereco = a.get("address", "")
    rel = pool.get("relationships", {}).get("base_token", {}).get("data", {})
    ca = rel.get("id", "").replace("solana_", "")
    preco = num(a.get("base_token_price_usd"))
    liq = num(a.get("reserve_in_usd"))
    fdv = num(a.get("fdv_usd"))
    criado = a.get("pool_created_at", "")
    try:
        idade = (datetime.now(timezone.utc) -
                 datetime.fromisoformat(criado.replace("Z", "+00:00"))).total_seconds() / 60
    except:
        idade = 999
    vol5 = num(a.get("volume_usd", {}).get("m5"))
    tx = a.get("transactions", {}).get("m5", {})
    compras = num(tx.get("buys"))
    vendas = num(tx.get("sells"))
    var5 = num(a.get("price_change_percentage", {}).get("m5"))
    print(nome, "idade", round(idade), "liq", round(liq), "fdv", round(fdv),
          "vol5", round(vol5), "buys", compras, "sells", vendas, "5m", round(var5, 1))
    if preco <= 0 or not endereco or not ca:
        return None
    if idade > IDADE_MAX_MIN or liq < LIQ_MIN:
        return None
    if fdv < FDV_MIN or fdv > FDV_MAX:
        return None
    if vol5 < VOL5_MIN or compras < 10 or compras <= vendas:
        return None
    if var5 > 300:
        return None
    score = 0
    score += 2 if liq > 20000 else 1
    score += 2 if compras > vendas * 1.5 else 1
    score += 2 if vol5 > liq * 0.3 else 1
    score += 1 if idade < 10 else 0
    return {"nome": nome, "endereco": endereco, "ca": ca, "preco": preco, "liq": liq,
            "fdv": fdv, "idade": idade, "vol5": vol5, "compras": compras,
            "vendas": vendas, "var5": var5, "score": score}

def abre(g):
    global capital
    pos[g["endereco"]] = {"nome": g["nome"], "ca": g["ca"], "entrada": g["preco"],
                          "topo": g["preco"], "stop_pct": -STOP_INICIAL,
                          "abriu": time.time(), "trailing": False}
    capital -= MARGEM
    t = "💎 GEMA NO LANCAMENTO - " + g["nome"] + "\n━━━━━━━━━━━━━━\n🧪 Teste, sem dinheiro\n"
    t += "⭐ Score " + str(g["score"]) + "/7 | Idade " + str(round(g["idade"])) + "min\n"
    t += "💰 Entrada: $" + fmt(g["preco"]) + " Margem $" + str(MARGEM) + "\n"
    t += "💧 Liquidez: $" + str(round(g["liq"])) + " | FDV: $" + str(round(g["fdv"])) + "\n"
    t += "🔥 Vol 5min: $" + str(round(g["vol5"])) + " | Compras " + str(int(g["compras"])) + " x Vendas " + str(int(g["vendas"])) + "\n"
    t += "📊 5min: " + sinal(g["var5"]) + "%\n"
    t += "🚀 Sem teto: +30% trava, persegue topo 20% atras\n"
    t += "🛑 Stop inicial -25%\n"
    t += "📄 CA: " + g["ca"] + "\n"
    t += "🟢 COMPRAR: https://jup.ag/swap/SOL-" + g["ca"] + "\n"
    t += "🔗 Grafico: https://dexscreener.com/solana/" + g["endereco"] + "\n"
    t += contador()
    enviar(t)

def fecha(endereco, preco):
    global capital
    p = pos.pop(endereco)
    pct = (preco / p["entrada"] - 1) * 100
    lucro = MARGEM * pct / 100 - MARGEM * 0.01
    capital += MARGEM + lucro
    stats["fechados"] += 1
    stats["pnl"] += lucro
    if lucro > 0:
        stats["wins"] += 1
        tit = "✅ GEMA PAGOU - "
    else:
        stats["losses"] += 1
        tit = "🛑 GEMA MORREU - "
    mins = int((time.time() - p["abriu"]) / 60)
    t = tit + p["nome"] + "\n━━━━━━━━━━━━━━\n"
    t += "💰 Entrada: $" + fmt(p["entrada"]) + "\n💰 Saida: $" + fmt(preco) + "\n"
    t += "🔝 Topo: " + sinal((p["topo"] / p["entrada"] - 1) * 100) + "%\n"
    t += "📊 Saida: " + sinal(pct) + "% | Ficou " + str(mins) + "min\n"
    t += "💵 Lucro: $" + str(round(lucro, 2)) + "\n"
    t += "🔴 VENDER: https://jup.ag/swap/" + p["ca"] + "-SOL\n"
    t += contador()
    enviar(t)

def verifica():
    if not pos:
        return
    enderecos = ",".join(pos.keys())
    try:
        r = requests.get("https://api.geckoterminal.com/api/v2/networks/solana/pools/multi/" + enderecos,
                         timeout=20, headers=headers)
        if r.status_code != 200:
            return
        dados = r.json().get("data", [])
    except Exception as e:
        print("erro verifica", e)
        return
    for pool in dados:
        a = pool.get("attributes", {})
        endereco = a.get("address", "")
        if endereco not in pos:
            continue
        preco = num(a.get("base_token_price_usd"))
        if preco <= 0:
            continue
        p = pos[endereco]
        p["topo"] = max(p["topo"], preco)
        pct = (preco / p["entrada"] - 1) * 100
        topo_pct = (p["topo"] / p["entrada"] - 1) * 100
        if topo_pct >= ATIVA_TRAILING:
            trava = max(5.0, topo_pct - DIST_TRAILING)
            if trava > p["stop_pct"]:
                p["stop_pct"] = trava
                if not p["trailing"]:
                    p["trailing"] = True
                    enviar("🔒 GEMA TRAVOU - " + p["nome"] + "\nTopo " + sinal(topo_pct) +
                           "% | travado " + sinal(trava) + "%\nDeixa correr, sem teto\n"
                           "🔴 VENDER: https://jup.ag/swap/" + p["ca"] + "-SOL")
        print("CHECK", p["nome"], round(pct, 1), "topo", round(topo_pct, 1), "stop", round(p["stop_pct"], 1))
        if pct <= p["stop_pct"]:
            fecha(endereco, preco)

def procura():
    for pool in pools_novos():
        endereco = pool.get("attributes", {}).get("address", "")
        if not endereco or endereco in vistos or endereco in pos:
            continue
        vistos.add(endereco)
        g = analisa(pool)
        if g and len(pos) < MAX_POS and capital >= MARGEM:
            abre(g)

def main():
    enviar("💎 CACADOR DE GEMA LIGADO\n━━━━━━━━━━━━━━\n🧪 So mentirinha, sem dinheiro\n"
           "👀 Pools novos Solana, ate 20min de vida\n"
           "💧 Liquidez min $8k | FDV $20k a $800k\n"
           "🔥 Compra maior que venda, volume acordando\n"
           "🚀 Sem teto: +30% trava, persegue topo 20% atras\n"
           "🛑 Stop -25% | Margem $" + str(MARGEM) + " Max " + str(MAX_POS) + "\n" + contador())
    while True:
        try:
            verifica()
            procura()
            time.sleep(30)
        except Exception as e:
            print("Erro", e)
            time.sleep(30)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True).start()
    threading.Thread(target=keepalive, daemon=True).start()
    main()
