import requests
import time
import os
import threading
from datetime import datetime
from flask import Flask
app = Flask(__name__)
@app.route("/")
def home():
    return "ROBO LIGADO"
TOKEN = os.environ.get("TOKEN")
if not TOKEN:
    TOKEN = os.environ.get("TELEGRAM_TOKEN")
if not TOKEN:
    TOKEN = os.environ.get("BOT_TOKEN")
CHAT = os.environ.get("CHAT_ID")
if not CHAT:
    CHAT = os.environ.get("TELEGRAM_CHAT_ID")
if TOKEN:
    TOKEN = TOKEN.strip()
if CHAT:
    CHAT = str(CHAT).strip()
capital = 100.0
posicoes = {}
def enviar(msg):
    if not TOKEN:
        print("TOKEN VAZIO")
        return
    if not CHAT:
        print("CHAT VAZIO")
        return
    try:
        base = "https://api.telegram.org/bot"
        url = base + TOKEN + "/sendMessage"
        dados = {"chat_id": CHAT, "text": msg}
        r = requests.post(url, json=dados, timeout=15)
        print("TELEGRAM")
        print(r.status_code)
    except Exception as e:
        print("Erro telegram")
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
    s = s.rstrip(".")
    return s
def extrai(p):
    try:
        v = p.get("volume", {})
        vol = float(v.get("h24", 0) or 0)
        li = p.get("liquidity", {})
        liq = float(li.get("usd", 0) or 0)
        pc = p.get("priceChange", {})
        v5 = float(pc.get("m5", 0) or 0)
        v1 = float(pc.get("h1", 0) or 0)
        v24 = float(pc.get("h24", 0) or 0)
        bt = p.get("baseToken", {})
        sim = bt.get("symbol", "?").upper()
        preco = float(p.get("priceUsd", 0) or 0)
        pair = p.get("pairAddress", "")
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
        it["simbolo"] = sim
        it["preco"] = preco
        it["variacao"] = v24
        it["var5"] = v5
        it["var1"] = v1
        it["volume"] = vol
        it["pair"] = pair
        it["chain"] = chain
        it["token"] = tok
        return it
    except:
        return None
def busca():
    try:
        todas = []
        hdr = {"User-Agent": "Mozilla/5.0"}
        try:
            ub = "https://api.dexscreener.com/token-boosts/top"
            rb = requests.get(ub, timeout=15, headers=hdr)
            if rb.status_code == 200:
                boosts = rb.json()
                if isinstance(boosts, list):
                    for b in boosts[:10]:
                        try:
                            tok = b.get("tokenAddress", "")
                            if tok == "":
                                continue
                            up = "https://api.dexscreener.com/latest/dex/tokens/" + tok
                            rp = requests.get(up, timeout=15, headers=hdr)
                            time.sleep(2)
                            if rp.status_code != 200:
                                continue
                            pares = rp.json().get("pairs", [])
                            for p in pares:
                                it = extrai(p)
                                if it:
                                    todas.append(it)
                        except:
                            continue
        except:
            pass
        try:
            up2 = "https://api.dexscreener.com/token-profiles/latest"
            rp2 = requests.get(up2, timeout=15, headers=hdr)
            time.sleep(2)
            if rp2.status_code == 200:
                profs = rp2.json()
                if isinstance(profs, list):
                    for b in profs[:10]:
                        try:
                            tok = b.get("tokenAddress", "")
                            if tok == "":
                                continue
                            up = "https://api.dexscreener.com/latest/dex/tokens/" + tok
                            rp = requests.get(up, timeout=15, headers=hdr)
                            time.sleep(2)
                            if rp.status_code != 200:
                                continue
                            pares = rp.json().get("pairs", [])
                            for p in pares:
                                it = extrai(p)
                                if it:
                                    todas.append(it)
                        except:
                            continue
        except:
            pass
        termos = ["pepe", "doge", "trump", "moon", "eth", "sol"]
        for termo in termos:
            try:
                base = "https://api.dexscreener.com/latest/dex/search?q=" + termo
                r = requests.get(base, timeout=15, headers=hdr)
                if r.status_code != 200:
                    time.sleep(3)
                    continue
                dados = r.json().get("pairs", [])
                for p in dados:
                    it = extrai(p)
                    if it:
                        todas.append(it)
                time.sleep(2)
            except:
                time.sleep(2)
                continue
        vistos = {}
        for m in todas:
            chave = m["token"] + m["chain"]
            if chave == "":
                chave = m["simbolo"]
            if chave not in vistos:
                vistos[chave] = m
            else:
                velho = vistos[chave]
                if m["variacao"] > velho["variacao"]:
                    vistos[chave] = m
        lista = []
        for v in vistos.values():
            lista.append(v)
        lista.sort(key=lambda x: x["variacao"], reverse=True)
        lista = lista[:5]
        print("Achou")
        print(len(lista))
        for x in lista:
            print(x["simbolo"])
            print(x["chain"])
            print(x["variacao"])
        return lista
    except Exception as e:
        print("Erro busca")
        print(e)
        return []
def preco_pool(chain, pair):
    try:
        base = "https://api.dexscreener.com/latest/dex/pairs/" + chain + "/" + pair
        hdr = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(base, timeout=15, headers=hdr)
        if r.status_code != 200:
            print("Pool bloqueado")
            print(r.status_code)
            if r.status_code == 429:
                time.sleep(15)
            return None
        dados = r.json()
        pares = dados.get("pairs", [])
        if not pares:
            return None
        primeiro = pares[0]
        preco = float(primeiro.get("priceUsd", 0) or 0)
        return preco
    except Exception as e:
        print("Erro preco")
        print(e)
        return None
def verifica():
    global capital
    for sim in list(posicoes.keys()):
        try:
            info = posicoes[sim]
            atual = preco_pool(info["chain"], info["pair"])
            time.sleep(3)
            if atual is None:
                continue
            if atual <= 0:
                continue
            entrada = info["entrada"]
            qtd = info["qtd"]
            val_ent = info["valor"]
            pnl = atual - entrada
            pnl_pct = pnl / entrada * 100
            print("CHECK")
            print(sim)
            print(pnl_pct)
            if pnl_pct >= 8 or pnl_pct <= -5:
                venda = qtd * atual
                capital = capital + venda
                lucro = venda - val_ent
                if lucro > 0:
                    titulo = "✅ VENDA COM LUCRO - " + sim
                    emoji = "📈"
                else:
                    titulo = "🛑 VENDA COM STOP - " + sim
                    emoji = "📉"
                t = titulo + "\n"
                t = t + "━━━━━━━━━━━━━━\n"
                t = t + "🌐 Rede: " + info["chain"] + "\n"
                t = t + "💰 Entrada: $" + fmt(entrada) + "\n"
                t = t + "💰 Saida: $" + fmt(atual) + "\n"
                t = t + emoji + " PNL: "
                t = t + str(round(pnl_pct, 2)) + "%\n"
                t = t + "💵 Lucro trade: $"
                t = t + str(round(lucro, 2)) + "\n"
                t = t + "━━━━━━━━━━━━━━\n"
                t = t + "💰 Capital agora: $"
                t = t + str(round(capital, 2))
                enviar(t)
                del posicoes[sim]
        except Exception as e:
            print("Erro saida")
            print(e)
def main():
    global capital
    print("BOT INICIANDO")
    t1 = "🤖 ROBO EXPLORADOR LIGADO\n"
    t1 = t1 + "━━━━━━━━━━━━━━\n"
    t1 = t1 + "💰 Capital: $100.00\n"
    t1 = t1 + "💵 Por trade: $20.00\n"
    t1 = t1 + "🎯 Alvo: +8%\n"
    t1 = t1 + "🛑 Stop: -5%\n"
    t1 = t1 + "🌐 Todas as redes\n"
    t1 = t1 + "📊 Vol 50k Liq 20k\n"
    t1 = t1 + "🔥 Alta 24h +20% ou 5min +5%\n"
    t1 = t1 + "📊 Max: 3 moedas por vez\n"
    t1 = t1 + "⏰ Checando a cada 90s"
    enviar(t1)
    while True:
        try:
            print("Ciclo")
            print(datetime.now
