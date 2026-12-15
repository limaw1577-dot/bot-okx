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
        var = float(pc.get("m5", 0) or 0)
        varh = float(pc.get("h1", 0) or 0)
        bt = p.get("baseToken", {})
        sim = bt.get("symbol", "?").upper()
        preco = float(p.get("priceUsd", 0) or 0)
        pair = p.get("pairAddress", "")
        chain = p.get("chainId", "solana")
        tok = bt.get("address", "")
        if chain != "solana":
            return None
        if vol < 2000:
            return None
        if liq < 2000:
            return None
        if preco <= 0:
            return None
        if pair == "":
            return None
        if var <= 0:
            return None
        it = {}
        it["simbolo"] = sim
        it["preco"] = preco
        it["variacao"] = var
        it["varh"] = varh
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
        try:
            ub = "https://api.dexscreener.com/token-boosts/top"
            hdr = {"User-Agent": "Mozilla/5.0"}
            rb = requests.get(ub, timeout=15, headers=hdr)
            if rb.status_code == 200:
                boosts = rb.json()
                if isinstance(boosts, list):
                    for b in boosts[:10]:
                        try:
                            tok = b.get("tokenAddress", "")
                            ch = b.get("chainId", "solana")
                            if ch != "solana":
                                continue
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
        termos = ["solana", "SOL", "pump", "moon", "pepe", "doge", "trump", "bonk"]
        for termo in termos:
            try:
                base = "https://api.dexscreener.com/latest/dex/search?q=" + termo
                hdr = {"User-Agent": "Mozilla/5.0"}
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
            chave = m["token"]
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
                    titulo = "✅ LUCRO - " + sim
                    emoji = "📈"
                else:
                    titulo = "🛑 STOP - " + sim
                    emoji = "📉"
                t = titulo + "\n"
                t = t + "Entrada: $" + fmt(entrada) + "\n"
                t = t + "Saida: $" + fmt(atual) + "\n"
                t = t + emoji + " PNL: " + str(round(pnl_pct, 2)) + "%\n"
                t = t + "Lucro: $" + str(round(lucro, 2)) + "\n"
                t = t + "Capital: $" + str(round(capital, 2))
                enviar(t)
                del posicoes[sim]
        except Exception as e:
            print("Erro saida")
            print(e)
def main():
    global capital
    print("BOT INICIANDO")
    t1 = "🤖 ROBO AGRESSIVO LIGADO\n"
    t1 = t1 + "Capital: $100\n"
    t1 = t1 + "Por trade: $20\n"
    t1 = t1 + "Alvo: +8% Stop: -5%\n"
    t1 = t1 + "Alta 5min - Max 3\n"
    t1 = t1 + "Checando a cada 90s"
    enviar(t1)
    while True:
        try:
            print("Ciclo")
            print(datetime.now())
            verifica()
            if len(posicoes) < 3 and capital > 20:
                moedas = busca()
                for m in moedas:
                    if m["simbolo"] in posicoes:
                        continue
                    if len(posicoes) >= 3:
                        break
                    valor = 20.0
                    if capital < valor:
                        break
                    preco = m["preco"]
                    qtd = valor / preco
                    alvo = preco * 1.08
                    stop = preco * 0.95
                    novo = {}
                    novo["entrada"] = preco
                    novo["qtd"] = qtd
                    novo["valor"] = valor
                    novo["pair"] = m["pair"]
                    novo["chain"] = m["chain"]
                    novo["alvo"] = alvo
                    novo["stop"] = stop
                    posicoes[m["simbolo"]] = novo
                    capital = capital - valor
                    t = "🚀 COMPRA - " + m["simbolo"] + "\n"
                    t = t + "Entrada: $" + fmt(preco) + "\n"
                    t = t + "Alvo: $" + fmt(alvo) + "\n"
                    t = t + "Stop: $" + fmt(stop) + "\n"
                    t = t + "Alta 5m: +" + str(round(m["variacao"], 1)) + "%\n"
                    t = t + "Alta 1h: +" + str(round(m["varh"], 1)) + "%\n"
                    t = t + "Vol: $" + str(round(m["volume"], 0)) + "\n"
                    t = t + "Valor: $20\n"
                    t = t + "Capital: $" + str(round(capital, 2))
                    enviar(t)
                    time.sleep(2)
            time.sleep(90)
        except Exception as e:
            print("Erro loop")
            print(e)
            time.sleep(30)
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    print("Subindo Flask")
    print(port)
    def sobe():
        app.run(host="0.0.0.0", port=port)
    th = threading.Thread(target=sobe, daemon=True)
    th.start()
    main()
