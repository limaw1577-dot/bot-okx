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
                            pares = rp.json().get("
