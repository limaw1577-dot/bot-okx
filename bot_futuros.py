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
                r = requests.get(url, timeout=15)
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
        print(len(lista), flush=True)
        return lista
    except Exception as e:
        print("Erro busca:", flush=True)
        print(e, flush=True)
        return []

def preco_do_pool(chain, pair):
    try:
        base = "https://api.dexscreener.com/latest/dex/pairs/"
        url = base + chain + "/" + pair
        r = requests.get(url, timeout=15)
        pairs = r.json().get("pairs", [])
        if not pairs:
            return None
        primeiro = pairs[0]
        preco_val = primeiro.get("priceUsd", 0)
        preco = float(preco_val or 0)
        return preco
    except Exception as e:
        print("Erro preco pool:", flush=True)
        print(e, flush=True)
        return None

def verificar_saida():
    global capital
    global total_vendas
    global total_ganhos
    global total_perdas
    global lucro_total
    for simbolo in list(posicoes.keys()):
        try:
            info = posicoes[simbolo]
            preco_atual = preco_do_pool(
                info["chain"],
                info["pair"]
            )
            if preco_atual is None:
                continue
            if preco_atual <= 0:
                continue
            entrada = info["entrada"]
            qtd = info["qtd"]
            valor_entrada = info["valor"]
            pnl = preco_atual - entrada
            pnl_pct = pnl / entrada * 100
            print("CHECK", flush=True)
            print(simbolo, flush=True)
            print(pnl_pct, flush=True)
            if pnl_pct >= 8 or pnl_pct <= -5:
                valor_venda = qtd * preco_atual
                capital = capital + valor_venda
                lucro_trade = valor_venda - valor_entrada
                lucro_total = lucro_total + lucro_trade
                total_vendas = total_vendas + 1
                if lucro_trade > 0:
                    total_ganhos = total_ganhos + 1
                    motivo = "LUCRO +8%"
                else:
                    total_perdas = total_perdas + 1
                    motivo = "STOP -5%"
                texto = "VENDA " + simbolo + "\n"
                texto = texto + "Motivo: " + motivo + "\n"
                texto = texto + "PNL: " + str(round(pnl_pct, 2)) + "%\n"
                texto = texto + "Capital: $" + str(round(capital, 2))
                enviar_msg(texto)
                del posicoes[simbolo]
        except Exception as e:
            print("Erro saida:", flush=True)
            print(e, flush=True)

def main():
    global capital
    print("BOT INICIANDO", flush=True)
    enviar_msg("ROBO DE MENTIRINHA V2 LIGADO Capital 1000")
    while True:
        try:
            print("Ciclo", flush=True)
            print(datetime.now(), flush=True)
            verificar_saida()
            if len(posicoes) < 3 and capital > 20:
                moedas = busca_moedas()
                for m in moedas:
                    if m["simbolo"] in posicoes:
                        continue
                    if len(posicoes) >= 3:
                        break
                    valor = 50.0
                    if capital < valor:
                        break
                    preco = m["preco"]
                    qtd = valor / preco
                    novo = {}
                    novo["entrada"] = preco
                    novo["qtd"] = qtd
                    novo["valor"] = valor
                    novo["pair"] = m["pair"]
                    novo["chain"] = m["chain"]
                    posicoes[m["simbolo"]] = novo
                    capital = capital - valor
                    texto = "COMPRA " + m["simbolo"] + "\n"
                    texto = texto + "Preco: " + str(preco) + "\n"
                    texto = texto + "Capital: " + str(round(capital, 2))
                    enviar_msg(texto)
                    time.sleep(2)
            time.sleep(60)
        except Exception as e:
            print("Erro loop:", flush=True)
            print(e, flush=True)
            time.sleep(30)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    print("Subindo Flask", flush=True)
    print(port, flush=True)
    t = threading.Thread(
        target=lambda: app.run(
            host="0.0.0.0",
            port=port
        ),
        daemon=True
    )
    t.start()
    main()
