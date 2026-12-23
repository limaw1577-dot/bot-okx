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
stats = {"w": 0, "l": 0, "pnl": 0.0}
H = {"User-Agent": "Mozilla"}
espera_ate = 0

@app.route("/")
def home():
    return "GEMA LIGADO"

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

def get_json(url):
    global espera_ate
    try:
        r = requests.get(url, timeout=20, headers=H)
        if r.status_code == 429:
            espera_ate = time.time() + 120
            print("429, esperando 2min")
            return None
        if r.status_code != 200:
            print("status", r.status_code, url[:50])
            return None
        return r.json()
    except Exception as e:
        print("erro", e)
        return None

def contrato(ca, liq):
    d = get_json("https://api.rugcheck.xyz/v1/tokens/" + ca + "/report")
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
    print(nome, round(idade), "min liq", round(liq), "fdv", round(fdv), "vol5", round(vol5), int(compras), "x", int(vendas), "5m", round(var5))
    if preco <= 0 or not ca or not endereco: return None
    if idade > 60: return None
    if 0 < liq < 8000: return None
    if fdv < 15000 or fdv > 800000: return None
    if vol5 < 1000 or compras < 10 or compras <= vendas: return None
    if var5 > 80: return None
    if vendas > 0 and compras > vendas * 5:
        print("WASH DESCARTADA", nome, int(compras), "x", int(vendas))
        return None
    ref = liq if liq > 0 else fdv
    if vol5 > ref * 3:
        print("WASH DESCARTADA", nome, "vol5", round(vol5), "ref", round(ref))
        return None
    score = (2 if ref > 30000 else 1) + (2 if compras > vendas * 1.5 else 1)
    score += (2 if vol5 > ref * 0.1 else 1) + (1 if idade < 30 else 0)
    return {"nome": nome, "endereco": endereco, "ca": ca, "preco": preco, "liq": liq,
            "fdv": fdv, "idade": idade, "vol5": vol5, "compras": compras,
            "vendas": vendas, "var5": var5, "score": score}

def abre(g, seg):
    global capital
    pos[g["endereco"]] = {"nome": g["nome"], "ca": g["ca"], "entrada": g["preco"],
        "topo": g["preco"], "stop": -25.0, "abriu": time.time(), "travou": False}
    capital -= MARGEM
    liq_txt = "$" + str(round(g["liq"])) if g["liq"] > 0 else "curva Pump"
    t = "💎 GEMA NO LANCAMENTO - " + g["nome"] + "\n━━━━━━━━━━━━━━\n🧪 Teste, sem dinheiro\n"
    t += "⭐ Score " + str(g["score"]) + "/7 | Idade " + str(round(g["idade"])) + "min\n"
    t += "🛡️ Contrato: " + seg["txt"] + "\n"
    t += "💰 Entrada: $" + fmt(g["preco"]) + " Margem $" + str(MARGEM) + "\n"
    t += "💧 Liquidez: " + liq_txt + " | FDV: $" + str(round(g["fdv"])) + "\n"
    t += "🔥 Vol 5min: $" + str(round(g["vol5"])) + " | Compras " + str(int(g["compras"])) + " x Vendas " + str(int(g["vendas"])) + "\n"
    t += "📊 5min: " + sinal(g["var5"]) + "%\n"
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
        tit = "✅ GEMA PAGOU - "
    else:
        stats["l"] += 1
        tit = "🛑 GEMA MORREU - "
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
    dados = get_json("https://api.dexscreener.com/latest/dex/pairs/solana/" + ",".join(pos.keys()))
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
            trava = max(5.0, topo_pct - 20)
            if trava > p["stop"]:
                p["stop"] = trava
                if not p["travou"]:
                    p["travou"] = True
                    enviar("🔒 GEMA TRAVOU - " + p["nome"] + "\nTopo " + sinal(topo_pct) +
                        "% | travado " + sinal(trava) + "%\nDeixa correr, sem teto\n" +
                        "🔴 VENDER: https://jup.ag/swap/" + p["ca"] + "-SOL")
        if pct <= p["stop"]:
            fecha(endereco, preco)

def procura():
    if time.time() < espera_ate:
        print("aguardando 429")
        return
    perfis = get_json("https://api.dexscreener.com/token-profiles/latest/v1")
    if not perfis: return
    novos = []
    for perfil in perfis:
        if perfil.get("chainId") != "solana": continue
        ca = perfil.get("tokenAddress", "")
        if ca and ca not in vistos:
            vistos.add(ca)
            novos.append(ca)
    if not novos:
        print("sem token novo")
        return
    print("tokens novos:", len(novos))
    for i in range(0, len(novos), 30):
        dados = get_json("https://api.dexscreener.com/latest/dex/tokens/" + ",".join(novos[i:i+30]))
        if not dados: continue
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
            g = analisa(par)
            if not g: continue
            if len(pos) >= MAX_POS or capital < MARGEM: continue
            seg = contrato(g["ca"], g["liq"])
            if not seg["ok"]:
                print("FURADA DESCARTADA", g["nome"], seg["txt"])
                continue
            abre(g, seg)

def main():
    enviar("💎 CACADOR DE GEMA LIGADO\n━━━━━━━━━━━━━━\n🧪 So mentirinha, sem dinheiro\n" +
        "👀 Tokens novos Solana via DexScreener\n💧 FDV $15k a $800k, Pump aceito\n" +
        "🛡️ Contrato completo: LP 80%, maior carteira ate 20%, criador\n" +
        "🚫 +80% em 5min, wash trading e compra 5x venda nao entra\n" +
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
    main()
