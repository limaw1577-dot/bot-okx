import requests
import time
import os
import threading
from flask import Flask
app = Flask(__name__)
KP = "pairs"
KT = "tokenAddress"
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
        if vol < 50000:
            return None
        if liq < 20000:
            return None
        if preco <= 0:
            return None
        if pair == "":
            return None
        if v24 < 20 and v5 < 5:
            return None
        it = {}
        it["s"] = sim
        it["p"] = preco
        it["v24"] = v24
        it["v5"] = v5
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
        time.sleep(2)
        if r.status_code != 200:
            print(r.status_code)
            return []
        return r.json()
    except:
        return []
def pares_de(tok):
    u = "https://api."
    u += "dexscreener.com/"
    u += "latest/dex/tokens/"
    u += tok
    dj = pega(u)
    if not dj:
        return []
    return dj.get(KP, [])
def busca():
    todas = []
    u = "https://api."
    u += "dexscreener.com/"
    u += "token-boosts/top"
    boosts = pega(u)
    if isinstance(boosts, list):
        for b in boosts[:10]:
            tok = b.get(KT, "")
            if not tok:
                continue
            for p in pares_de(tok):
                it = extrai(p)
                if it:
                    todas.append(it)
    u = "https://api."
    u += "dexscreener.com/"
    u += "token-profiles/latest"
    profs = pega(u)
    if isinstance(profs, list):
        for b in profs[:10]:
            tok = b.get(KT, "")
            if not tok:
                continue
            for p in pares_de(tok):
                it = extrai(p)
                if it:
                    todas.append(it)
    termos = ["pepe", "doge",
        "trump", "moon",
        "eth", "sol"]
    for termo in termos:
        u = "https://api."
        u += "dexscreener.com/"
        u += "latest/dex/search?q="
        u += termo
        dj = pega(u)
        if not dj:
            continue
        for p in dj.get(KP, []):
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
        key=lambda x: x["v24"],
        reverse=True)
    lista = lista[:5]
    print("Achou", len(lista))
    return lista
def preco_pool(chain, pair):
    u = "https://api."
    u += "dexscreener.com/"
    u += "latest/dex/pairs/"
    u += chain + "/" + pair
    dj = pega(u)
    if not dj:
        return None
    pares = dj.get(KP, [])
    if not pares:
        return None
    primeiro = pares[0]
    preco = primeiro.get(
        "priceUsd")
    preco = num(preco)
    return preco
def verifica():
    global capital
    for sim in list(pos.keys()):
        info = pos[sim]
        atual = preco_pool(
            info["chain"],
            info["pair"])
        if not atual:
            continue
        entrada = info["entrada"]
        pnl = atual - entrada
        pct = pnl / entrada * 100
        print("CHECK", sim, pct)
        if pct >= 8 or pct <= -5:
            venda = info["qtd"]
            venda = venda * atual
            capital += venda
            lucro = venda - 20
            if lucro > 0:
                tit = "✅ VENDA COM "
                tit += "LUCRO - " + sim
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
            del pos[sim]
def main():
    global capital
    t = "🤖 ROBO EXPLORADOR "
    t += "LIGADO\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "💰 Capital: $100.00\n"
    t += "💵 Por trade: $20.00\n"
    t += "🎯 Alvo: +8%\n"
    t += "🛑 Stop: -5%\n"
    t += "🌐 Todas as redes\n"
    t += "📊 Vol 50k Liq 20k\n"
    t += "🔥 Alta 24h +20% "
    t += "ou 5min +5%\n"
    t += "📊 Max: 3 moedas\n"
    t += "⏰ Checando 90s"
    enviar(t)
    while True:
        try:
            verifica()
            if len(pos) < 3:
                if capital > 20:
                    moedas = busca()
                    for m in moedas:
                        chave = m["s"]
                        chave += m["chain"]
                        if chave in pos:
                            continue
                        if len(pos) >= 3:
                            break
                        preco = m["p"]
                        alvo = preco * 1.08
                        stop = preco * 0.95
                        novo = {}
                        novo["entrada"] = preco
                        novo["qtd"] = 20 / preco
                        novo["pair"] = m["pair"]
                        novo["chain"] = m["chain"]
                        pos[chave] = novo
                        capital -= 20
                        t = "🚀 COMPRA - "
                        t += m["s"] + "\n"
                        t += "━━━━━━━━━━━━━━\n"
                        t += "🌐 Rede: "
                        t += m["chain"] + "\n"
                        t += "💰 Entrada: $"
                        t += fmt(preco) + "\n"
                        t += "🎯 Alvo (+8%): $"
                        t += fmt(alvo) + "\n"
                        t += "🛑 Stop (-5%): $"
                        t += fmt(stop) + "\n"
                        t += "🔥 Alta 24h: +"
                        t += str(round(
                            m["v24"], 1))
                        t += "%\n"
                        t += "⚡ Alta 5min: +"
                        t += str(round(
                            m["v5"], 1))
                        t += "%\n"
                        t += "📊 Volume 24h: $"
                        t += str(round(
                            m["vol"], 0))
                        t += "\n"
                        t += "💵 Valor: $20.00\n"
                        t += "━━━━━━━━━━━━━━\n"
                        t += "💰 Capital "
                        t += "restante: $"
                        t += str(round(
                            capital, 2))
                        enviar(t)
            time.sleep(90)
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
