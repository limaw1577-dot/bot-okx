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
MAX_POS = 6
IDADE_MAX_MIN = 60
LIQ_MIN = 8000
FDV_MIN = 15000
FDV_MAX = 800000
VOL5_MIN = 1000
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

def get_json(url):
    try:
        r = requests.get(url, timeout=20, headers=headers)
        if r.status_code != 200:
            print("dex status", r.status_code, url[:60])
            return None
        return r.json()
    except Exception as e:
        print("erro dex", e)
        return None

def analisa(par):
    base = par.get("baseToken", {})
    nome = base.get("symbol", "?") + "/SOL"
    ca = base.get("address", "")
    endereco = par.get("pairAddress", "")
    preco = num(par.get("priceUsd"))
    liq = num((par.get("liquidity") or {}).get("usd"))
    fdv = num(par.get("fdv")) or num(par.get("marketCap"))
    criado = num(par.get("pairCreatedAt"))
    idade = (time.time() * 1000 - criado) / 60000 if criado else 999
    vol5 = num(par.get("volume", {}).get("m5"))
    tx = par.get("txns", {}).get("m5", {})
    compras = num(tx.get("buys"))
    vendas = num(tx.get("sells"))
    var5 = num(par.get("priceChange", {}).get("m5"))
    print(nome, "idade", round(idade), "liq", round(liq), "fdv", round(fdv),
          "vol5", round(vol5), "buys", compras, "sells", vendas, "5m", round(var5, 1))
    if preco <= 0 or not endereco or not ca:
        return None
    if idade > IDADE_MAX_MIN:
        return None
    if liq > 0 and liq < LIQ_MIN:
        return None
    if fdv < FDV_MIN or fdv > FDV_MAX:
        return None
    if vol5 < VOL5_MIN or compras < 10 or compras <= vendas:
        return None
    if var5 > 300:
        return None
    ref = liq if liq > 0 else fdv
    score = 0
    score += 2 if ref > 30000 else 1
    score += 2 if compras > vendas * 1.5 else 1
    score += 2 if vol5 > ref * 0.1 else 1
    score += 1 if idade < 30 else 0
    return {"nome": nome, "endereco": endereco, "ca": ca, "preco": preco, "liq": liq,
            "fdv": fdv, "idade": idade, "vol5": vol5, "compras": compras,
            "vendas": vendas, "var5": var5, "score": score}

def abre(g):
    global capital
    pos[g["endereco"]] = {"nome": g["nome"], "ca": g["ca"], "entrada": g["preco"],
                          "topo": g["preco"], "stop_pct": -STOP_INICIAL,
                          "abriu": time.time(), "trailing": False}
    capital -= MARGEM
    liq_txt = "$" + str(round(g["liq"])) if g["liq"] > 0 else "curva Pump"
    t = "💎 GEMA NO LANCAMENTO - " + g["nome"] + "\n━━━━━━━━━━━━━━\n🧪 Teste, sem dinheiro\n"
    t += "⭐ Score " + str(g["score"]) + "/7 | Idade " + str(round(g["idade"])) + "min\n"
    t += "💰 Entrada: $" + fmt(g["preco"]) + " Margem $" + str(MARGEM) + "\n"
    t += "💧 Liquidez: " + liq_txt + " | FDV: $" + str(round(g["fdv"])) + "\n"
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
    dados = get_json("https://api.dexscreener.com/latest/dex/pairs/solana/" + enderecos)
    if not dados:
        return
    for par in dados.get("pairs") or []:
        endereco = par.get("pairAddress", "")
        if endereco not in pos:
            continue
        preco = num(par.get("priceUsd"))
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
    perfis = get_json("https://api.dexscreener.com/token-profiles/latest/v1")
    if not perfis:
        return
    novos = []
    for perfil in perfis:
        if perfil.get("chainId") != "solana":
            continue
        ca = perfil.get("tokenAddress", "")
        if ca and ca not in vistos:
            vistos.add(ca)
            novos.append(ca)
    if not novos:
        print("sem token novo")
        return
    print("tokens novos:", len(novos))
    for i in range(0, len(novos), 30):
        lote = ",".join(novos[i:i + 30])
        dados = get_json("https://api.dexscreener.com/latest/dex/tokens/" + lote)
        if not dados:
            continue
        melhores = {}
        for par in dados.get("pairs") or []:
            if par.get("chainId") != "solana":
                continue
            ca = par.get("baseToken", {}).get("address", "")
            liq = num((par.get("liquidity") or {}).get("usd"))
            atual = num((melhores.get(ca, {}).get("liquidity") or {}).get("usd"))
            if ca not in melhores or liq > atual:
                melhores[ca] = par
        for par in melhores.values():
            if par.get("pairAddress") in pos:
                continue
            g = analisa(par)
            if g and len(pos) < MAX_POS and capital >= MARGEM:
                abre(g)

def main():
    enviar("💎 CACADOR DE GEMA LIGADO\n━━━━━━━━━━━━━━\n🧪 So mentirinha, sem dinheiro\n"
           "👀 Tokens novos Solana via DexScreener\n"
           "💧 FDV $15k a $800k, Pump aceito\n"
           "🔥 Compra maior que venda, volume acordando\n"
           "🚀 Sem teto: +30% trava, persegue topo 20% atras\n"
           "🛑 Stop -25% | Margem $" + str(MARGEM) + " Max " + str(MAX_POS) + "\n" + contador())
    while True:
        try:
            verifica()
            procura()
            time.sleep(20)
        except Exception as e:
            print("Erro", e)
            time.sleep(20)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True).start()
    threading.Thread(target=keepalive, daemon=True).start()
    main()
