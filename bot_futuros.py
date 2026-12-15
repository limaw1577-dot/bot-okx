import requests, time, os, threading
from datetime import datetime
from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "ROBO LIGADO", 200

TOKEN = os.environ.get("TOKEN")
if not TOKEN:
    TOKEN = os.environ.get("TELEGRAM_TOKEN")
if not TOKEN:
    TOKEN = os.environ.get("BOT_TOKEN")

CHAT_ID = os.environ.get("CHAT_ID")
if not CHAT_ID:
    CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

if TOKEN:
    TOKEN = TOKEN.strip()
if CHAT_ID:
    CHAT_ID = str(CHAT_ID).strip()

CAPITAL_INICIAL = 1000.0
capital = CAPITAL_INICIAL
posicoes = {}
total_vendas = 0
total_ganhos = 0
total_perdas = 0
lucro_total = 0.0

def enviar_msg(msg):
    if not TOKEN:
        print("ERRO TOKEN VAZIO", flush=True)
        return
    if not CHAT_ID:
        print("ERRO CHAT_ID VAZIO", flush=True)
        return
    try:
        url = "https://api.telegram.org/bot"
        url = url + TOKEN + "/sendMessage"
        r = requests.post(
            url,
            json={"chat_id": CHAT_ID, "text": msg},
            timeout=15
        )
        print("TELEGRAM RESPOSTA:", flush=True)
        print(r.status_code, flush=True)
    except Exception as e:
        print("Erro telegram:", flush=True)
        print(e, flush=True)

def busca_moedas():
    try:
        todas = []
        termos = ["solana", "BONK", "WIF", "PEPE", "DOGE"]
        for termo in termos:
            try:
                base = "https://api.dexscreener.com/latest/dex/search?q="
                url = base + termo
                r = requests.get(
                    url,
                    timeout=15,
                    headers={"User-Agent": "Mozilla/5.0"}
                )
                if r.status_code != 200:
                    continue
                dados = r.json().get("pairs", [])
                for p in dados:
                    try:
                        vol = p.get("volume", {})
                        vol24 = vol.get("h24", 0)
                        vol = float(vol24 or 0)
                        liq_obj = p.get("liquidity", {})
                        liq_val = liq_obj.get("usd", 0)
                        liq = float(liq_val or 0)
                        pc = p.get("priceChange", {})
                        var_val = pc.get("h1", 0)
                        var = float(var_val or 0)
                        base_tok = p.get("baseToken", {})
                        simbolo = base_tok.get("symbol", "?")
                        simbolo = simbolo.upper()
                        preco_val = p.get("priceUsd", 0)
                        preco = float(preco_val or 0)
                        pair = p.get("pairAddress", "")
                        chain = p.get("chainId", "solana")
                        token_addr = base_tok.get("address", "")
                        if vol > 10000:
                            if liq > 5000:
                                if preco > 0:
                                    if pair != "":
                                        item = {}
                                        item["simbolo"] = simbolo
                                        item["preco"] = preco
                                        item["variacao"] = var
                                        item["volume"] = vol
                                        item["pair"] = pair
                                        item["chain"] = chain
                                        item["token"] = token_addr
                                        todas.append(item)
                    except:
                        continue
            except:
                continue
        vistos = {}
        for m in todas:
            chave = m["token"]
            if chave == "":
                chave = m["simbolo"]
            if chave not in vistos:
                vistos[chave] = m
            else:
                if m["volume"] > vistos[chave]["volume"]:
                    vistos[chave] = m
        lista = []
        for v in vistos.values():
            lista.append(v)
        lista = sorted(
            lista,
            key=lambda x: x["volume"],
            reverse=True
        )
        lista = lista[:5]
        print("Achou moedas:", flush=True)
        print(len(lista
