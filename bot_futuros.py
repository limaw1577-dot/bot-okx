import requests, time, os, threading
from datetime import datetime
from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "ROBO LIGADO", 200

TOKEN = os.environ.get("TOKEN") or os.environ.get("TELEGRAM_TOKEN") or os.environ.get("BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID") or os.environ.get("TELEGRAM_CHAT_ID") or os.environ.get("CHATID") or os.environ.get("TELEGRAM_CHATID")

if TOKEN:
    TOKEN = TOKEN.strip()
if CHAT_ID:
    CHAT_ID = str(CHAT_ID).strip()

CAPITAL_INICIAL = 1000.0
capital = CAPITAL_INICIAL
posicoes = {}

def enviar_msg(msg):
    if not TOKEN or not CHAT_ID:
        print("ERRO: TOKEN ou CHAT_ID vazio", flush=True)
        return
    try:
        url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
        r = requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=15)
        print(f"TELEGRAM RESPOSTA: {r.status_code}", flush=True)
    except Exception as e:
        print(f"Erro telegram: {e}", flush=True)

def busca_moedas():
    try:
        todas = []
        for termo in ["solana", "BONK", "WIF", "PEPE", "DOGE"]:
            try:
                url = f"https://api.dexscreener.com/latest/dex/search?q={termo}"
                r = requests.get(url, timeout=15)
                dados = r.json().get("pairs", [])
                for p in dados:
                    try:
                        vol = float(p.get("volume", {}).get("h24", 0) or 0)
                        liq = float(p.get("liquidity", {}).get("usd", 0) or 0)
                        var = float(p.get("priceChange", {}).get("h1", 0) or 0)
                        simbolo = p.get("baseToken", {}).get("symbol", "?").upper()
                        preco = float(p.get("priceUsd", 0) or 0)
                        pair = p.get("pairAddress", "")
                        chain = p.get("chainId", "solana")
                        token_addr = p.get("baseToken", {}).get("address", "")
                        if vol > 10000 and liq > 5000 and preco > 0 and pair:
                            todas.append({"simbolo": simbolo, "pre
