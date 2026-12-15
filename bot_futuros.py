import requests, time, os, threading
from datetime import datetime
from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "ROBO LIGADO", 200

# ACEITA QUALQUER NOME QUE TU TENHA USADO ONTEM
TOKEN = os.environ.get("TOKEN") or os.environ.get("TELEGRAM_TOKEN") or os.environ.get("BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID") or os.environ.get("TELEGRAM_CHAT_ID") or os.environ.get("CHATID") or os.environ.get("TELEGRAM_CHATID")

# Limpa espaço que as vezes vem quando copia e cola
if TOKEN:
    TOKEN = TOKEN.strip()
if CHAT_ID:
    CHAT_ID = str(CHAT_ID).strip()

CAPITAL_INICIAL = 1000.0
capital = CAPITAL_INICIAL
posicoes = {}

def enviar_msg(msg):
    print(f"TENTANDO ENVIAR TELEGRAM... TOKEN existe? {bool(TOKEN)} CHAT_ID={CHAT_ID}", flush=True)
    if not TOKEN:
        print("ERRO: TOKEN VAZIO - Nenhuma variavel TOKEN / TELEGRAM_TOKEN / BOT_TOKEN encontrada no Render", flush=True)
        return
    if not CHAT_ID:
        print("ERRO: CHAT_ID VAZIO - Nenhuma variavel CHAT_ID / TELEGRAM_CHAT_ID encontrada no Render", flush=True)
        return
    try:
        url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
        r = requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=15)
        print(f"TELEGRAM RESPOSTA: {r.status_code} - {r.text[:300]}", flush=True)
    except Exception as e:
        print(f"Erro telegram: {e}", flush=True)

def busca_moedas():
    try:
        url = "https://api.dexscreener.com/latest/dex/search?q=solana"
        r = requests.get(url, timeout=15)
        dados = r.json().get("pairs", [])[:20]
        lista = []
        for p in dados:
            try:
                vol = float(p.get("volume", {}).get("h24", 0) or 0)
                liq = float(p.get("liquidity", {}).get("usd", 0) or 0)
                var = float(p.get("priceChange", {}).get("h1", 0) or 0)
                if vol > 50000 and liq > 20000 and var > 2:
                    lista.append({
                        "simbolo": p.get("baseToken", {}).get("symbol", "?"),
                        "preco": float(p.get("priceUsd", 0) or 0),
                        "variacao": var,
                        "volume": vol
                    })
            except:
                continue
        return lista
    except Exception as e:
        print(f"Erro busca: {e}", flush=True)
        return []

def verificar_saida():
    global capital
    for simbolo in list(posicoes.keys()):
        try:
            url = f"https://api.dexscreener.com/latest/dex/search?q={simbolo}"
            r = requests.get(url, timeout=15)
            pairs = r.json().get("pairs", [])
            if
