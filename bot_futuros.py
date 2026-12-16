import requests
import time
import os
import threading
from flask import Flask
app = Flask(__name__)
KP = "pairs"
KT = "tokenAddress"
VALOR = 15.0
MAXIMO = 5
ALVO = 12.0
@app.route("/")
def home():
    return "ROBO LIGADO"
TOKEN = os.getenv("TOKEN")
if not TOKEN:
    TOKEN = os.getenv(
        "TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID")
if not CHAT:
    CHAT = os.getenv(
        "TELEGRAM_CHAT_ID")
capital = 100.0
pos = {}
pausa = {}
pausa_tempo = {}
cache_seg = {}
REDES = {}
REDES["ethereum"] = "1"
REDES["bsc"] = "56"
REDES["polygon"] = "137"
REDES["arbitrum"] = "42161"
REDES["optimism"] = "10"
REDES["base"] = "8453"
REDES["avalanche"] = "43114"
def enviar(msg):
    if not TOKEN:
        return
    if not CHAT:
        return
    try:
        u = "https://api."
        u += "telegram.org/bot"
        u += TOKEN
        u += "/sendMessage"
        d = {}
        d["chat_id"] = CHAT
        d["text"] = msg
        requests.post(
            u, json=d, timeout=15)
    except Exception as e:
        print(e)
def fmt(p):
    if p >= 1:
        return str(round(p, 4))
    if p >= 0.01:
        return str(round(p, 6))
    if p >= 0.0001:
        return str(round(p, 8))
    s = "{:.10f}".format(p)
    s = s.rstrip("0")
    return s.rstrip(".")
def sinal(x):
    if x >= 0:
        return "+" + str(
            round(x, 1))
    return str(round(x, 1))
def num(x):
    if not x:
        return 0.0
    return float(x)
def extrai(p):
    try:
        v = p.get("volume", {})
        vol = num(v.get("h24"))
        li = p.get(
            "liquidity", {})
        liq = num(li.get("usd"))
        pc = p.get(
            "priceChange", {})
        v5 = num(pc.get("m5"))
        v1 = num(pc.get("h1"))
        v24 = num(pc.get("h24"))
        bt = p.get(
            "baseToken", {})
        sim = bt.get("symbol", "?")
        sim = sim.upper()
        preco = num(
            p.get("priceUsd"))
        pair = p.get(
            "pairAddress", "")
        chain = p.get("chainId", "?")
        tok = bt.get("address", "")
        if vol < 20000:
            return None
        if liq < 10000:
            return None
        if preco <= 0:
            return None
        if pair == "":
            return None
        if tok == "":
            return None
        if v5 < 2:
            return None
        if v5 > 15:
            return None
        if v1 < 0:
            return None
        if v1 > 80:
            return None
        if v24 > 100:
            return None
        it = {}
        it["s"] = sim
        it["p"] = preco
        it["v24"] = v24
        it["v5"] = v5
        it["v1"] = v1
        it["vol"] = vol
        it["pair"] = pair
        it["chain"] = chain
        it["tok"] = tok
        return it
    except:
        return None
def pega(url):
    try:
        h = {}
        h["User-Agent"] = "Mozilla"
        r = requests.get(
            url, timeout=15,
            headers=h)
        if r.status_code == 429:
            print("429 pulou")
            return []
        time.sleep(1)
        if r.status_code != 200:
            print(r.status_code)
            return []
        return r.json()
    except:
        return []
def seguro_solana(tok):
    u = "https://api."
    u += "rugcheck.xyz/v1/"
    u += "tokens/" + tok
    u += "/report/summary"
    try:
        h = {}
        h["User-Agent"] = "Mozilla"
        r = requests.get(
            u, timeout=20,
            headers=h)
        if r.status_code != 200:
            return "rugcheck falhou"
        d = r.json()
        riscos = d.get("risks", [])
        for risco in riscos:
            nivel = risco.get(
                "level", "")
            if nivel == "danger":
                nome = risco.get(
                    "name", "danger")
                return nome
        return ""
    except:
        return "rugcheck erro"
def seguro_evm(chain, tok):
    if chain not in REDES:
        return "rede desconhecida"
    cid = REDES[chain]
    u = "https://api."
    u += "gopluslabs.io/api/v1/"
    u += "token_security/"
    u += cid
    u += "?contract_addresses="
    u += tok
    try:
        h = {}
        h["User-Agent"] = "Mozilla"
        r = requests.get(
            u, timeout=20,
            headers=h)
        if r.status_code != 200:
            return "goplus falhou"
        d = r.json()
        res = d.get("result", {})
        info = res.get(
            tok.lower(), {})
        if not info:
            return "goplus sem dados"
        if info.get(
            "is_honeypot") == "1":
            return "honeypot"
        if info.get(
            "cannot_sell_all") == "1":
            return "nao vende tudo"
        if info.get(
            "hidden_owner") == "1":
            return "dono escondido"
        if info.get(
            "selfdestruct") == "1":
            return "selfdestruct"
        venda = num(
            info.get("sell_tax"))
        if venda > 0.1:
            return "taxa venda alta"
        compra = num(
            info.get("buy_tax"))
        if compra > 0.1:
            return "taxa compra alta"
        return ""
    except:
        return "goplus erro"
def seguro(chain, tok):
    chave = chain + tok
    if chave in cache_seg:
        return cache_seg[chave]
    if chain == "solana":
        motivo = seguro_solana(tok)
    else:
        motivo = seguro_evm(
            chain, tok)
    cache_seg[chave] = motivo
    return motivo
def busca():
    toks = []
    u = "https://api."
    u += "dexscreener.com/"
    u += "token-profiles/"
    u += "latest/v1"
    novos = pega(u)
    if isinstance(novos, list):
        for b in novos[:20]:
            tok = b.get(KT, "")
            if tok:
                if tok not in toks:
                    toks.append(tok)
    u = "https://api."
    u += "dexscreener.com/"
    u += "token-boosts/top/v1"
    boosts = pega(u)
    if isinstance(boosts, list):
        for b in boosts[:20]:
            tok = b.get(KT, "")
            if tok:
                if tok not in toks:
                    toks.append(tok)
    todas = []
    if toks:
        toks = toks[:30]
        juntos = ",".join(toks)
        u = "https://api."
        u += "dexscreener.com/"
        u += "latest/dex/tokens/"
        u += juntos
        dj = pega(u)
        if dj:
            pares = dj.get(KP, [])
            for p in pares:
                it = extrai(p)
                if it:
                    todas.append(it)
    vistos = {}
    for m in todas:
        chave = m["tok"]
        chave += m["chain"]
        if chave not in vistos:
            vistos[chave] = m
    lista = list(vistos.values())
    lista.sort(
        key=lambda x: x["v5"],
        reverse=True)
    lista = lista[:8]
    print("Achou", len(lista))
    return lista
def precos_todos():
    precos = {}
    por_rede = {}
    for chave in pos:
        info = pos[chave]
        rede = info["chain"]
        if rede not in por_rede:
            por_rede[rede] = []
        por_rede[rede].append(
            info["pair"])
    for rede in por_rede:
        pares = por_rede[rede]
        juntos = ",".join(pares)
        u = "https://api."
        u += "dexscreener.com/"
        u += "latest/dex/pairs/"
        u += rede + "/" + juntos
        dj = pega(u)
        if not dj:
            continue
        lista = dj.get(KP, [])
        for p in lista:
            pair = p.get(
                "pairAddress", "")
            preco = num(
                p.get("priceUsd"))
            if preco > 0:
                precos[pair] = preco
    return precos
def verifica():
    global capital
    if not pos:
        return
    precos = precos_todos()
    for chave in list(pos.keys()):
        info = pos[chave]
        sim = info["s"]
        atual = precos.get(
            info["pair"])
        if not atual:
            continue
        entrada = info["entrada"]
        pnl = atual - entrada
        pct = pnl / entrada * 100
        if pct > info["topo"]:
            info["topo"] = pct
        topo = info["topo"]
        stop_pct = -4.0
        if topo >= 6:
            stop_pct = 2.0
        print("CHECK", sim,
            round(pct, 2),
            "topo", round(topo, 2),
            "stop", stop_pct)
        bateu_alvo = pct >= ALVO
        bateu_stop = pct <= stop_pct
        if bateu_alvo or bateu_stop:
            venda = info["qtd"]
            venda = venda * atual
            capital += venda
            lucro = venda - VALOR
            if bateu_alvo:
                tit = "🎯 ALVO BATIDO - "
                tit += sim
                em = "📈"
            elif lucro > 0:
                tit = "🔒 TRAVA LUCRO - "
                tit += sim
                em = "📈"
            else:
                tit = "🛑 VENDA COM "
                tit += "STOP - " + sim
                em = "📉"
            t = tit + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += "🌐 Rede: "
            t += info["chain"] + "\n"
            t += "💰 Entrada: $"
            t += fmt(entrada) + "\n"
            t += "💰 Saida: $"
            t += fmt(atual) + "\n"
            t += "🔝 Topo: "
            t += sinal(topo) + "%\n"
            t += em + " PNL: "
            t += str(round(pct, 2))
            t += "%\n"
            t += "💵 Lucro trade: $"
            t += str(round(lucro, 2))
            t += "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += "💰 Capital agora: $"
            t += str(round(capital, 2))
            enviar(t)
            pausa[chave] = time.time()
            if lucro > 0:
                pausa_tempo[chave] = 1800
            elif topo >= 8:
                pausa_tempo[chave] = 1800
            else:
                pausa_tempo[chave] = 7200
            del pos[chave]
def main():
    global capital
    t = "🤖 ROBO PUMP LIGADO\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "💰 Capital: $100.00\n"
    t += "💵 Por trade: $15.00\n"
    t += "📊 Max: 5 moedas\n"
    t += "🎯 Alvo: +12%\n"
    t += "🛑 Stop: -4%\n"
    t += "🔒 Topo +6% trava +2%\n"
    t += "🔁 Reentra apos 30min\n"
    t += "⚡ 5min +2% a +15%\n"
    t += "🚫 1h +80% ignora\n"
    t += "🚫 24h +100% ignora\n"
    t += "📊 Vol 20k Liq 10k\n"
    t += "🛡️ Contrato checado\n"
    t += "⏸ Forte 30min Fraca 2h\n"
    t += "⏰ Preco 30s Busca 5min"
    enviar(t)
    ultima_busca = 0
    while True:
        try:
            verifica()
            agora = time.time()
            passou = agora
            passou -= ultima_busca
            if passou >= 300:
                if len(pos) < MAXIMO:
                    if capital >= VALOR:
                        ultima_busca = agora
                        moedas = busca()
                        for m in moedas:
                            chave = m["s"]
                            chave += m["chain"]
                            if chave in pos:
                                continue
                            if chave in pausa:
                                foi = pausa[chave]
                                dif = time.time()
                                dif -= foi
                                limite = pausa_tempo.get(
                                    chave, 7200)
                                if dif < limite:
                                    continue
                            if len(pos) >= MAXIMO:
                                break
                            if capital < VALOR:
                                break
                            motivo = seguro(
                                m["chain"],
                                m["tok"])
                            if motivo != "":
                                print("REPROVOU",
                                    m["s"],
                                    motivo)
                                continue
                            print("APROVOU",
                                m["s"])
                            preco = m["p"]
                            stop = preco * 0.96
                            alvo = preco * 1.12
                            novo = {}
                            novo["s"] = m["s"]
                            novo["entrada"] = preco
                            novo["qtd"] = VALOR / preco
                            novo["pair"] = m["pair"]
                            novo["chain"] = m["chain"]
                            novo["topo"] = 0.0
                            pos[chave] = novo
                            capital -= VALOR
                            t = "🚀 COMPRA - "
                            t += m["s"] + "\n"
                            t += "━━━━━━━━━━━━━━\n"
                            t += "🌐 Rede: "
                            t += m["chain"] + "\n"
                            t += "🛡️ Contrato: OK\n"
                            t += "💰 Entrada: $"
                            t += fmt(preco) + "\n"
                            t += "🎯 Alvo (+12%): $"
                            t += fmt(alvo) + "\n"
                            t += "🛑 Stop (-4%): $"
                            t += fmt(stop) + "\n"
                            t += "🔒 Trava +2% "
                            t += "se topo +6%\n"
                            t += "⚡ Alta 5min: "
                            t += sinal(m["v5"])
                            t += "%\n"
                            t += "🔥 Alta 1h: "
                            t += sinal(m["v1"])
                            t += "%\n"
                            t += "🔥 Alta 24h: "
                            t += sinal(m["v24"])
                            t += "%\n"
                            t += "📊 Volume 24h: $"
                            t += str(round(
                                m["vol"], 0))
                            t += "\n"
                            t += "💵 Valor: $15.00\n"
                            t += "━━━━━━━━━━━━━━\n"
                            t += "💰 Capital "
                            t += "restante: $"
                            t += str(round(
                                capital, 2))
                            enviar(t)
            time.sleep(30)
        except Exception as e:
            print("Erro", e)
            time.sleep(30)
if __name__ == "__main__":
    port = int(os.getenv(
        "PORT", 10000))
    def sobe():
        app.run(host="0.0.0.0",
            port=port)
    th = threading.Thread(
        target=sobe, daemon=True)
    th.start()
    main()
