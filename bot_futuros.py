import requests
import time
import os
import threading
from datetime import datetime
from flask import Flask
app = Flask(__name__)
KP = "pairs"
KT = "tokenAddress"
KC = "chainId"
KV = "volume"
KL = "liquidity"
KPC = "priceChange"
KBT = "baseToken"
KS = "symbol"
KPR = "priceUsd"
KPA = "pairAddress"
KA = "address"
KH = "h24"
KU = "usd"
K5 = "m5"
K1 = "h1"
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
        v = p.get(KV, {})
        vol = float(v.get(KH, 0) or 0)
        li = p.get(KL, {})
        liq = float(li.get(KU, 0) or 0)
        pc = p.get(KPC, {})
        v5 = float(pc.get(K5, 0) or 0)
        v1 = float(pc.get(K1, 0) or 0)
        v24 = float(pc.get(KH, 0) or 0)
        bt = p.get(KBT, {})
        sim = bt.get(KS, "?").upper()
        preco = float(p.get(KPR, 0) or 0)
        pair = p.get(KPA, "")
        chain = p.get(KC, "?")
        tok = bt.get(KA, "")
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
                            tok = b.get(KT, "")
                            if tok == "":
                                continue
                            up = "https://api.dexscreener.com/latest/dex/tokens/" + tok
                            rp = requests.get(up, timeout=15, headers=hdr)
                            time.sleep(2)
                            if rp.status_code != 200:
                                continue
                            dj = rp.json()
                            pares = dj.get(KP, [])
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
                            tok = b.get(KT, "")
                            if tok == "":
                                continue
                            up = "https://api.dexscreener.com/latest/dex/tokens/" + tok
                            rp = requests.get(up, timeout=15, headers=hdr)
                            time.sleep(2)
                            if rp.status_code != 200:
                                continue
                            dj = rp.json()
                            pares = dj.get(KP, [])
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
                dj = r.json()
                dados = dj.get(KP, [])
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
        dj = r.json()
        pares = dj.get(KP, [])
        if not pares:
            return None
        primeiro = pares[0]
        preco = float(primeiro
