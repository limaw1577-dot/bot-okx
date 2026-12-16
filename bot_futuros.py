import requests
import time
import os
import threading
from flask import Flask
app = Flask(__name__)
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
def sinal(x):
    if x >= 0:
        return "+" + str(
            round(x, 1))
    return str(round(x, 1))
def num(x):
    if not x:
        return 0.0
    return float(x)
def pega(url):
    try:
        h = {}
        h["Accept"] = "application"
        h["Accept"] += "/json"
        r = requests.get(
            url, timeout=15,
            headers=h)
        time.sleep(3)
        if r.status_code != 200:
            print(r.status_code)
            return {}
        return r.json()
    except Exception as e:
        print(e)
        return {}
def extrai(item):
    try:
        at = item.get(
            "attributes", {})
        nome = at.get("name", "?")
        sim = nome.split("/")[0]
        sim = sim.strip().upper()
        preco = num(at.get(
            "base_token_price_usd"))
        vol_d = at.get(
            "volume_usd", {})
        vol = num(vol_d.get("h24"))
        liq = num(at.get(
            "reserve_in_usd"))
        pc = at.get(
            "price_change_percentage",
            {})
        v5 = num(pc.get("m5"))
        v24 = num(pc.get("h24"))
        pool = at.get("address", "")
        rel = item.get(
            "relationships", {})
        rede_d = rel.get(
            "network", {})
        rede_i = rede_d.get(
            "data", {})
        chain = rede_i.get("id", "?")
        base_d = rel.get(
            "base_token", {})
        base_i = base_d.get(
            "data", {})
        tok = base_i.get("id", "")
        if vol < 50000:
            return None
        if liq < 20000:
            return None
        if preco <= 0:
            return None
        if pool == "":
            return None
        if v24 < 20 and v5 < 5:
            return None
        it = {}
        it["s"] = sim
        it["p"] = preco
        it["v24"] = v24
        it["v5"] = v5
        it["vol"] = vol
        it["pair"] = pool
        it["chain"] = chain
        it["tok"] = tok
        return it
    except:
        return None
def busca():
    u = "https://api."
    u += "geckoterminal.com/"
    u += "api/v2/networks/"
    u += "trending_pools"
    dj = pega(u)
    dados = dj.get("data", [])
    todas = []
    for item in dados[:20]:
        it = extrai(item)
        if it:
            todas.append(it)
    vistos = {}
    for m in todas:
        chave = m["tok"]
        if chave not in vistos:
            vistos[chave] = m
    lista = list(vistos.values())
    lista.sort(
        key=lambda x: x["v24"],
        reverse=True)
    lista = lista[:5]
    print("Achou", len(lista))
    return lista
def preco_pool(chain, pool):
    u = "https://api."
    u += "geckoterminal.com/"
    u += "api/v2/networks/"
    u += chain + "/pools/"
    u += pool
    dj = pega(u)
    dados = dj.get("data", {})
    at = dados.get(
        "attributes", {})
    preco = at.get(
        "base_token_price_usd")
    preco = num(preco)
    if preco <= 0:
        return None
    return preco
def verifica():
    global capital
    for chave in list(pos.keys()):
        info = pos[chave]
        sim = info["s"]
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
            del pos[chave]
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
    t += "🔥 Trending Gecko\n"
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
                        novo["s"] = m["s"]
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
                        t += "🔥 Alta 24h: "
                        t += sinal(m["v24"])
                        t += "%\n"
                        t += "⚡ Alta 5min: "
                        t += sinal(m["v5"])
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
