import requests, time, os, threading
from flask import Flask
app = Flask(__name__)
VALOR, MAXIMO, ALVO = 15.0, 5, 12.0
TOKEN = os.getenv("TOKEN") or os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
capital = 100.0
pos, pausa, pausa_tempo, cache_seg = {}, {}, {}, {}
bloqueio_busca = 0
vez_busca = 0
REDES = {"ethereum":"1","bsc":"56","polygon":"137","arbitrum":"42161","optimism":"10","base":"8453","avalanche":"43114"}
@app.route("/")
def home(): return "ROBO LIGADO"
def enviar(msg):
    if not TOKEN or not CHAT: return
    try:
        u = "https://api.telegram.org/bot" + TOKEN + "/sendMessage"
        requests.post(u, json={"chat_id":CHAT,"text":msg}, timeout=15)
    except Exception as e: print(e)
def fmt(p):
    if p >= 1: return str(round(p,4))
    if p >= 0.01: return str(round(p,6))
    if p >= 0.0001: return str(round(p,8))
    return "{:.10f}".format(p).rstrip("0").rstrip(".")
def sinal(x): return ("+" if x >= 0 else "") + str(round(x,1))
def num(x): return float(x) if x else 0.0
def extrai(p):
    try:
        vol = num(p.get("volume",{}).get("h24"))
        liq = num(p.get("liquidity",{}).get("usd"))
        pc = p.get("priceChange",{})
        v5, v1, v24 = num(pc.get("m5")), num(pc.get("h1")), num(pc.get("h24"))
        bt = p.get("baseToken",{})
        preco = num(p.get("priceUsd"))
        if vol < 10000 or liq < 10000 or preco <= 0: return None
        if not p.get("pairAddress") or not bt.get("address"): return None
        if v5 < 2 or v5 > 15 or v1 < 0 or v1 > 80 or v24 > 100: return None
        return {"s":bt.get("symbol","?").upper(),"p":preco,"v5":v5,"v1":v1,"v24":v24,"vol":vol,"pair":p["pairAddress"],"chain":p.get("chainId","?"),"tok":bt["address"]}
    except: return None
def pega(url, eh_busca=False):
    global bloqueio_busca
    if eh_busca and time.time() < bloqueio_busca:
        print("Busca em espera 429"); return []
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent":"Mozilla"})
        if r.status_code == 429:
            print("429 pulou")
            if eh_busca: bloqueio_busca = time.time() + 120
            return []
        time.sleep(2)
        if r.status_code != 200:
            print(r.status_code); return []
        return r.json()
    except: return []
def seguro_solana(tok):
    u = "https://api.rugcheck.xyz/v1/tokens/" + tok + "/report/summary"
    try:
        r = requests.get(u, timeout=20, headers={"User-Agent":"Mozilla"})
        if r.status_code != 200: return "rugcheck falhou"
        for risco in r.json().get("risks",[]):
            if risco.get("level") == "danger": return risco.get("name","danger")
        return ""
    except: return "rugcheck erro"
def seguro_evm(chain, tok):
    if chain not in REDES: return "rede desconhecida"
    u = "https://api.gopluslabs.io/api/v1/token_security/" + REDES[chain] + "?contract_addresses=" + tok
    try:
        r = requests.get(u, timeout=20, headers={"User-Agent":"Mozilla"})
        if r.status_code != 200: return "goplus falhou"
        info = r.json().get("result",{}).get(tok.lower(),{})
        if not info: return "goplus sem dados"
        if info.get("is_honeypot") == "1": return "honeypot"
        if info.get("cannot_sell_all") == "1": return "nao vende tudo"
        if info.get("hidden_owner") == "1": return "dono escondido"
        if info.get("selfdestruct") == "1": return "selfdestruct"
        if num(info.get("sell_tax")) > 0.1: return "taxa venda alta"
        if num(info.get("buy_tax")) > 0.1: return "taxa compra alta"
        return ""
    except: return "goplus erro"
def seguro(chain, tok):
    chave = chain + tok
    if chave in cache_seg: return cache_seg[chave]
    motivo = seguro_solana(tok) if chain == "solana" else seguro_evm(chain, tok)
    cache_seg[chave] = motivo
    return motivo
def busca():
    global vez_busca
    fontes = ["token-profiles/latest/v1","token-boosts/top/v1"]
    caminho = fontes[vez_busca % 2]
    vez_busca += 1
    print("Buscando", caminho)
    toks = []
    dados = pega("https://api.dexscreener.com/" + caminho, True)
    if isinstance(dados, list):
        for b in dados[:30]:
            tok = b.get("tokenAddress","")
            if tok and tok not in toks: toks.append(tok)
    todas = []
    for i in range(0, len(toks), 30):
        lote = ",".join(toks[i:i+30])
        dj = pega("https://api.dexscreener.com/latest/dex/tokens/" + lote, True)
        if dj:
            for p in dj.get("pairs",[]) or []:
                it = extrai(p)
                if it: todas.append(it)
    vistos = {}
    for m in todas: vistos.setdefault(m["tok"]+m["chain"], m)
    lista = sorted(vistos.values(), key=lambda x: x["v5"], reverse=True)[:8]
    print("Achou", len(lista))
    return lista
def precos_todos():
    precos, por_rede = {}, {}
    for info in pos.values(): por_rede.setdefault(info["chain"],[]).append(info["pair"])
    for rede, pares in por_rede.items():
        dj = pega("https://api.dexscreener.com/latest/dex/pairs/" + rede + "/" + ",".join(pares))
        if dj:
            for p in dj.get("pairs",[]) or []:
                preco = num(p.get("priceUsd"))
                if preco > 0: precos[p.get("pairAddress","")] = preco
    return precos
def verifica():
    global capital
    if not pos: return
    precos = precos_todos()
    for chave in list(pos.keys()):
        info, atual = pos[chave], precos.get(pos[chave]["pair"])
        if not atual: continue
        pct = (atual - info["entrada"]) / info["entrada"] * 100
        info["topo"] = max(info["topo"], pct)
        topo = info["topo"]
        stop_pct = 2.0 if topo >= 6 else -4.0
        print("CHECK", info["s"], round(pct,2), "topo", round(topo,2), "stop", stop_pct)
        if pct >= ALVO or pct <= stop_pct:
            venda = info["qtd"] * atual
            capital += venda
            lucro = venda - VALOR
            tit = "🎯 ALVO BATIDO - " if pct >= ALVO else ("🔒 TRAVA LUCRO - " if lucro > 0 else "🛑 VENDA COM STOP - ")
            t = tit + info["s"] + "\n━━━━━━━━━━━━━━\n"
            t += "🌐 Rede: " + info["chain"] + "\n💰 Entrada: $" + fmt(info["entrada"])
            t += "\n💰 Saida: $" + fmt(atual) + "\n🔝 Topo: " + sinal(topo) + "%"
            t += "\n📊 PNL: " + str(round(pct,2)) + "%\n💵 Lucro trade: $" + str(round(lucro,2))
            t += "\n━━━━━━━━━━━━━━\n💰 Capital agora: $" + str(round(capital,2))
            enviar(t)
            pausa[chave] = time.time()
            pausa_tempo[chave] = 1800 if (lucro > 0 or topo >= 8) else 7200
            del pos[chave]
def main():
    global capital
    enviar("🤖 ROBO PUMP LIGADO\n━━━━━━━━━━━━━━\n💰 Capital: $100.00\n💵 Por trade: $15.00\n📊 Max: 5 moedas\n🎯 Alvo: +12%\n🛑 Stop: -4%\n🔒 Topo +6% trava +2%\n🔁 Reentra apos 30min\n⚡ 5min +2% a +15%\n🚫 1h +80% ignora\n🚫 24h +100% ignora\n📊 Vol 10k Liq 10k\n🛡️ Contrato checado\n⏸ Forte 30min Fraca 2h\n⏰ Preco 30s Busca 3min alternando\n🚦 Anti-429 ligado")
    ultima_busca = 0
    while True:
        try:
            verifica()
            if time.time() - ultima_busca >= 180 and len(pos) < MAXIMO and capital >= VALOR:
                ultima_busca = time.time()
                for m in busca():
                    chave = m["s"] + m["chain"]
                    if chave in pos or len(pos) >= MAXIMO or capital < VALOR: continue
                    if chave in pausa and time.time() - pausa[chave] < pausa_tempo.get(chave,7200): continue
                    motivo = seguro(m["chain"], m["tok"])
                    if motivo:
                        print("REPROVOU", m["s"], motivo); continue
                    print("APROVOU", m["s"])
                    preco = m["p"]
                    pos[chave] = {"s":m["s"],"entrada":preco,"qtd":VALOR/preco,"pair":m["pair"],"chain":m["chain"],"topo":0.0}
                    capital -= VALOR
                    t = "🚀 COMPRA - " + m["s"] + "\n━━━━━━━━━━━━━━\n🌐 Rede: " + m["chain"]
                    t += "\n🛡️ Contrato: OK\n💰 Entrada: $" + fmt(preco)
                    t += "\n🎯 Alvo (+12%): $" + fmt(preco*1.12) + "\n🛑 Stop (-4%): $" + fmt(preco*0.96)
                    t += "\n🔒 Trava +2% se topo +6%\n⚡ Alta 5min: " + sinal(m["v5"]) + "%"
                    t += "\n🔥 Alta 1h: " + sinal(m["v1"]) + "%\n🔥 Alta 24h: " + sinal(m["v24"]) + "%"
                    t += "\n📊 Volume 24h: $" + str(round(m["vol"],0)) + "\n💵 Valor: $15.00"
                    t += "\n━━━━━━━━━━━━━━\n💰 Capital restante: $" + str(round(capital,2))
                    enviar(t)
            time.sleep(30)
        except Exception as e:
            print("Erro", e); time.sleep(30)
if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True).start()
    main()
