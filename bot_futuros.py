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
        url = base + TOKEN
        url = url + "/sendMessage"
        dados = {}
        dados["chat_id"] = CHAT
        dados["text"] = msg
        r = requests.post(
            url,
            json=dados,
            timeout=15
        )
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
        vol = v.get("h24", 0)
        vol = float(vol or 0)
        li = p.get("liquidity", {})
        liq = li.get("usd", 0)
        liq = float(liq or 0)
        pc = p.get("priceChange", {})
        v5 = pc.get("m5", 0)
        var = float(v5 or 0)
        v1 = pc.get("h1", 0)
        varh = float(v1 or 0)
        bt = p.get("baseToken", {})
        sim = bt.get("symbol", "?")
        sim = sim.upper()
        pv = p.get("priceUsd", 0)
        preco = float(pv or 0)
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
        item = {}
        item["simbolo"] = sim
        item["preco"] = preco
        item["variacao"] = var
        item["varh"] = varh
        item["volume"] = vol
        item["pair"] = pair
        item["chain"] = chain
        item["token"] = tok
        return item
    except:
        return None

def busca():
    try:
        todas = []
        try:
            ub = "https://api.dexscreener.com/"
            ub = ub + "token-boosts/top"
            rb = requests.get(
                ub,
                timeout=15,
                headers={"User-Agent": "Mozilla/5.0"}
            )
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
                            up = "https://api.dexscreener.com/"
                            up = up + "latest/dex/tokens/"
                            up = up + tok
                            rp = requests.get(
                                up,
                                timeout=15,
                                headers={"User-Agent": "Mozilla/5.0"}
                            )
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
        termos = ["solana", "SOL", "pump"]
        termos += ["moon", "pepe", "doge"]
        termos += ["trump", "bonk"]
        for termo in termos:
            try:
                base = "https://api.dexscreener.com/"
                base = base + "latest/dex/search?q="
                url = base + termo
                r = requests.get(
                    url,
                    timeout=15,
                    headers={"User-Agent": "Mozilla/5.0"}
                )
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
        lista = sorted(
            lista,
            key=lambda x: x["variacao"],
            reverse=True
        )
        lista = lista[:5]
        print("Achou")
        print(len(lista))
        for x in lista:
            print(x["simbolo"])
            print(x
