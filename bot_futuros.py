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

CHAT_ID = os.environ.get("CHAT_ID")
if not CHAT_ID:
    CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

if TOKEN:
    TOKEN = TOKEN.strip()
if CHAT_ID:
    CHAT_ID = str(CHAT_ID).strip()

capital = 100.0
posicoes = {}

def enviar_msg(msg):
    if not TOKEN:
        print("ERRO TOKEN VAZIO")
        return
    if not CHAT_ID:
        print("ERRO CHAT_ID VAZIO")
        return
    try:
        url = "https://api.telegram.org/bot"
        url = url + TOKEN
        url = url + "/sendMessage"
        r = requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=15)
        print("TELEGRAM")
        print(r.status_code)
    except Exception as e:
        print("Erro telegram")
        print(e)

def busca_moedas():
    try:
        todas = []
        termos = ["solana", "SOL", "pump", "moon", "pepe", "doge", "shib", "trump"]
        for termo in termos:
            try:
                base = "https://api.dexscreener.com/latest/dex/search?q="
                url = base + termo
                r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
                if r.status_code != 200:
                    print("Busca bloqueada")
                    print(r.status_code)
                    time.sleep(2)
                    continue
                dados = r.json().get("pairs", [])
                for p in dados:
                    try:
                        v1 = p.get("volume", {})
                        v2 = v1.get("h24", 0)
                        vol = float(v2 or 0)
                        l1 = p.get("liquidity", {})
                        l2 = l1.get("usd", 0)
                        liq = float(l2 or 0)
                        pc = p.get("priceChange", {})
                        var1 = pc.get("h1", 0)
                        var = float(var1 or 0)
                        bt = p.get("baseToken", {})
                        simbolo = bt.get("symbol", "?")
                        simbolo = simbolo.upper()
                        pv = p.get("priceUsd", 0)
                        preco = float(pv or 0)
                        pair = p.get("pairAddress", "")
                        chain = p.get("chainId", "solana")
                        token_addr = bt.get("address", "")
                        if chain != "solana":
                            continue
                        if vol < 10000:
                            continue
                        if liq < 5000:
                            continue
                        if preco <= 0:
                            continue
                        if pair == "":
                            continue
                        if var <= 0:
                            continue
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
                time.sleep(1)
            except:
                time.sleep(1)
                continue
        vistos = {}
        for m in todas:
            chave = m["token"]
            if chave == "":
                chave = m["simbolo"]
            if chave not in vistos:
                vistos[chave] = m
            else:
                if m["variacao"] > vistos[chave]["variacao"]:
                    vistos[chave] = m
        lista = []
        for v in vistos.values():
            lista.append(v)
        lista = sorted(lista, key=lambda x: x["variacao"], reverse=True)
        lista = lista[:5]
        print("Varredura achou")
        print(len(lista))
        for x in lista:
            print(x["simbolo"])
            print(x["variacao"])
        return lista
    except Exception as e:
        print("Erro busca")
        print(e)
        return []

def preco_do_pool(chain, pair):
    try:
        base = "https://api.dexscreener.com/latest/dex/pairs/"
        url = base + chain + "/" + pair
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200:
            print("Pool bloqueado")
            print(r.status_code)
            return None
        texto = r.text
        if texto == "":
            print("Pool vazio")
            return None
        dados = r.json()
        pairs = dados.get("pairs", [])
        if not pairs:
            return None
        primeiro = pairs[0]
        pv = primeiro.get("priceUsd", 0)
        preco = float(pv or 0)
        return preco
    except Exception as e:
        print("Erro preco pool")
        print(e)
        return None

def verificar_saida():
    global capital
    for simbolo in list(posicoes.keys()):
        try:
            info = posicoes[simbolo]
            preco_atual = preco_do_pool(info["chain"], info["pair"])
            time.sleep(2)
            if preco_atual is None:
                continue
            if preco_atual <= 0:
                continue
            entrada = info["entrada"]
            qtd = info["qtd"]
            valor_entrada = info["valor"]
            pnl = preco_atual - entrada
            pnl_pct = pnl / entrada * 100
            print("CHECK")
            print(simbolo)
            print(pnl_pct)
            if pnl_pct >= 8 or pnl_pct <= -5:
                valor_venda = qtd * preco_atual
                capital = capital + valor_venda
                lucro_trade = valor_venda - valor_entrada
                if lucro_trade > 0:
                    titulo = "✅ VENDA COM LUCRO - " + simbolo
                    emoji = "📈"
                else:
                    titulo = "🛑 VENDA COM STOP - " + simbolo
                    emoji = "📉"
                texto = titulo + "\n"
                texto = texto + "━━━━━━━━━━━━━━\n"
                texto = texto + "💰 Entrada: $" + str(round(entrada, 6)) + "\n"
                texto = texto + "💰 Saida: $" + str(round(preco_atual, 6)) + "\n"
                texto = texto + emoji + " PNL: " + str(round(pnl_pct, 2)) + "%\n"
                texto = texto + "💵 Lucro trade: $" + str(round(lucro_trade, 2)) + "\n"
                texto = texto + "━━━━━━━━━━━━━━\n"
                texto = texto + "💰 Capital agora: $" + str(round(capital, 2))
                enviar_msg(texto)
                del posicoes[simbolo]
        except Exception as e:
            print("Erro saida")
            print(e)

def main():
    global capital
    print("BOT INICIANDO")
    txt1 = "🤖 ROBO VARREDURA LIGADO\n"
    txt1 = txt1 + "━━━━━━━━━━━━━━\n"
    txt1 = txt1 + "💰 Capital: $100.00\n"
    txt1 = txt1 + "💵 Por trade: $20.00\n"
    txt1 = txt1 + "🎯 Alvo: +8%\n"
    txt1 = txt1 + "🛑 Stop: -5%\n"
    txt1 = txt1 + "🔍 Varredura: Maiores altas 1h\n"
    txt1 = txt1 + "📊 Max: 3 moedas por vez\n"
    txt1 = txt1 + "⏰ Checando a cada 1 min"
    enviar_msg(txt1)
    while True:
        try:
            print("Ciclo")
            print(datetime.now())
            verificar_saida()
            if len(posicoes) < 3 and capital > 20:
                moedas = busca_moedas()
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
                    texto = "🚀 COMPRA - " + m["simbolo"] + "\n"
                    texto = texto + "━━━━━━━━━━━━━━\n"
                    texto = texto + "💰 Entrada: $" + str(round(preco, 6)) + "\n"
                    texto = texto + "🎯 Alvo (+8%): $" + str(round(alvo, 6)) + "\n"
                    texto = texto + "🛑 Stop (-5%): $" + str(round(stop, 6)) + "\n"
                    texto = texto + "📊 Variacao 1h: +" + str(round(m["variacao"], 1)) + "%\n"
                    texto = texto + "📊 Volume 24h: $" + str(round(m["volume"], 0)) + "\n"
                    texto = texto + "💵 Valor: $20.00\n"
                    texto = texto + "━━━━━━━━━━━━━━\n"
                    texto = texto + "💰 Capital restante: $" + str(round(capital, 2))
                    enviar_msg(texto)
                    time.sleep(2)
            time.sleep(60)
        except Exception as e:
            print("Erro loop")
            print(e)
            time.sleep(30)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    print("Subindo Flask")
    print(port)
    t = threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True)
    t.start()
    main()
