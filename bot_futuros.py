import requests
import time
import os
import threading
from flask import Flask
app = Flask(__name__)
VALOR = 15.0
MAXIMO = 5
ALVO = 100.0
TOKEN = os.getenv("TOKEN")
if not TOKEN:
    TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID")
if not CHAT:
    CHAT = os.getenv("TELEGRAM_CHAT_ID")
capital = 100.0
pos = {}
pausa = {}
pausa_tempo = {}
cache_seg = {}
tomou_429 = False
REDES = {}
REDES["ethereum"] = "1"
REDES["bsc"] = "56"
REDES["polygon"] = "137"
REDES["arbitrum"] = "42161"
REDES["optimism"] = "10"
REDES["base"] = "8453"
REDES["avalanche"] = "43114"
@app.route("/")
def home():
    return "ROBO LIGADO"
def enviar(msg):
    if not TOKEN or not CHAT:
        return
    try:
        u = "https://api.telegram.org/bot"
        u += TOKEN + "/sendMessage"
        d = {"chat_id": CHAT, "text": msg}
        requests.post(u, json=d, timeout=15)
    except Exception as e:
        print(e)
def fmt(p):
    if p >= 1:
        return str(round(p, 4))
    if p >= 0.01:
        return str(round(p, 6))
    if p >= 0.0001:
        return str(round(p, 8))
    s = "{:.10f}".format(p)
    return s.rstrip("0").rstrip(".")
def sinal(x):
    if x >= 0:
        return "+" + str(round(x, 1))
    return str(round(x, 1))
def num(x):
    return float(x) if x else 0.0
def extrai(p):
    try:
        vol = num(p.get("volume", {}).get("h24"))
        liq = num(p.get("liquidity", {}).get("usd"))
        pc = p.get("priceChange", {})
        v5 = num(pc.get("m5"))
        v1 = num(pc.get("h1"))
        v24 = num(pc.get("h24"))
        bt = p.get("baseToken", {})
        preco = num(p.get("priceUsd"))
        if vol < 10000 or liq < 10000:
            return None
        if preco <= 0:
            return None
        if not p.get("pairAddress"):
            return None
        if not bt.get("address"):
            return None
        if v5 < 2 or v5 > 15:
            return None
        if v1 < 0 or v1 > 80:
            return None
        if v24 > 100:
            return None
        it = {}
        it["s"] = bt.get("symbol", "?").upper()
        it["p"] = preco
        it["v5"] = v5
        it["v1"] = v1
        it["v24"] = v24
        it["vol"] = vol
        it["pair"] = p["pairAddress"]
        it["chain"] = p.get("chainId", "?")
        it["tok"] = bt["address"]
        return it
    except:
        return None
def pega(url):
    global tomou_429
    try:
        h = {"User-Agent": "Mozilla"}
        r = requests.get(url, timeout=15, headers=h)
        if r.status_code == 429:
            print("429 pulou")
            tomou_429 = True
            return []
        time.sleep(1)
        if r.status_code != 200:
            print(r.status_code)
            return []
        return r.json()
    except:
        return []
def seguro_solana(tok):
    u = "https://api.rugcheck.xyz/v1/tokens/"
    u += tok + "/report/summary"
    try:
        h = {"User-Agent": "Mozilla"}
        r = requests.get(u, timeout=20, headers=h)
        if r.status_code != 200:
            return "rugcheck falhou"
        for risco in r.json().get("risks", []):
            if risco.get("level") == "danger":
                return risco.get("name", "danger")
        return ""
    except:
        return "rugcheck erro"
def seguro_evm(chain, tok):
    if chain not in REDES:
        return "rede desconhecida"
    u = "https://api.gopluslabs.io/api/v1/"
    u += "token_security/" + REDES[chain]
    u += "?contract_addresses=" + tok
    try:
        h = {"User-Agent": "Mozilla"}
        r = requests.get(u, timeout=20, headers=h)
        if r.status_code != 200:
            return "goplus falhou"
        res = r.json().get("result", {})
        info = res.get(tok.lower(), {})
        if not info:
            return "goplus sem dados"
        if info.get("is_honeypot") == "1":
            return "honeypot"
        if info.get("cannot_sell_all") == "1":
            return "nao vende tudo"
        if info.get("hidden_owner") == "1":
            return "dono escondido"
        if info.get("selfdestruct") == "1":
            return "selfdestruct"
        if num(info.get("sell_tax")) > 0.1:
            return "taxa venda alta"
        if num(info.get("buy_tax")) > 0.1:
            return "taxa compra alta"
        return ""
    except:
        return "goplus erro"
def seguro(chain, tok):
    chave = chain + tok
    if chave in cache_seg:
        return cache_seg[chave]
    if chain == "solana":
        motivo = seguro_solana(tok)
    else:
        motivo = seguro_evm(chain, tok)
    cache_seg[chave] = motivo
    return motivo
def busca():
    toks = []
    fontes = ["token-profiles/latest/v1",
              "token-boosts/top/v1"]
    for caminho in fontes:
        u = "https://api.dexscreener.com/" + caminho
        dados = pega(u)
        if isinstance(dados, list):
            for b in dados[:30]:
                tok = b.get("tokenAddress", "")
                if tok and tok not in toks:
                    toks.append(tok)
    todas = []
    for i in range(0, len(toks), 30):
        lote = ",".join(toks[i:i+30])
        u = "https://api.dexscreener.com/"
        u += "latest/dex/tokens/" + lote
        dj = pega(u)
        if dj:
            for p in dj.get("pairs", []) or []:
                it = extrai(p)
                if it:
                    todas.append(it)
    vistos = {}
    for m in todas:
        chave = m["tok"] + m["chain"]
        if chave not in vistos:
            vistos[chave] = m
    lista = list(vistos.values())
    lista.sort(key=lambda x: x["v5"], reverse=True)
    lista = lista[:8]
    print("Achou", len(lista))
    return lista
def precos_todos():
    precos = {}
    por_rede = {}
    for info in pos.values():
        rede = info["chain"]
        if rede not in por_rede:
            por_rede[rede] = []
        por_rede[rede].append(info["pair"])
    for rede in por_rede:
        pares = ",".join(por_rede[rede])
        u = "https://api.dexscreener.com/"
        u += "latest/dex/pairs/"
        u += rede + "/" + pares
        dj = pega(u)
        if dj:
            for p in dj.get("pairs", []) or []:
                preco = num(p.get("priceUsd"))
                if preco > 0:
                    par = p.get("pairAddress", "")
                    precos[par] = preco
    return precos
def verifica():
    global capital
    if not pos:
        return
    precos = precos_todos()
    for chave in list(pos.keys()):
        info = pos[chave]
        atual = precos.get(info["pair"])
        if not atual:
            continue
        entrada = info["entrada"]
        pct = (atual - entrada) / entrada * 100
        if pct > info["topo"]:
            info["topo"] = pct
        topo = info["topo"]
        if topo >= 10:
            stop_pct = topo - 6
        elif topo >= 6:
            stop_pct = 2.0
        else:
            stop_pct = -4.0
        print("CHECK", info["s"], round(pct, 2),
              "topo", round(topo, 2),
              "stop", round(stop_pct, 2))
        if pct >= ALVO or pct <= stop_pct:
            venda = info["qtd"] * atual
            capital += venda
            lucro = venda - VALOR
            if lucro > 0:
                tit = "🔒 TRAVA LUCRO - "
            else:
                tit = "🛑 VENDA COM STOP - "
            t = tit + info["s"] + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += "🌐 Rede: " + info["chain"] + "\n"
            t += "💰 Entrada: $" + fmt(entrada) + "\n"
            t += "💰 Saida: $" + fmt(atual) + "\n"
            t += "🔝 Topo: " + sinal(topo) + "%\n"
            t += "📊 PNL: " + str(round(pct, 2)) + "%\n"
            t += "💵 Lucro trade: $"
            t += str(round(lucro, 2)) + "\n"
            t += "━━━━━━━━━━━━━━\n"
            t += "💰 Capital agora: $"
            t += str(round(capital, 2))
            enviar(t)
            pausa[chave] = time.time()
            if lucro > 0 or topo >= 8:
                pausa_tempo[chave] = 1800
            else:
                pausa_tempo[chave] = 7200
            del pos[chave]
def main():
    global capital, tomou_429
    t = "🤖 ROBO PUMP LIGADO\n"
    t += "━━━━━━━━━━━━━━\n"
    t += "💰 Capital: $100.00\n"
    t += "💵 Por trade: $15.00\n"
    t += "📊 Max: 5 moedas\n"
    t += "🎯 Sem teto, busca 30%+\n"
    t += "🛑 Stop: -4%\n"
    t += "🔒 Topo +6% trava +2%\n"
    t += "🔒 Topo +10% trava topo-6\n"
    t += "🔁 Reentra apos 30min\n"
    t += "⚡ 5min +2% a +15%\n"
    t += "🚫 1h +80% ignora\n"
    t += "🚫 24h +100% ignora\n"
    t += "📊 Vol 10k Liq 10k\n"
    t += "🛡️ Contrato checado\n"
    t += "⏸ Forte 30min Fraca 2h\n"
    t += "⏰ Preco 30s Busca 3min 30+30\n"
    t += "🧠 Pausa inteligente 429 v2"
    enviar(t)
    ultima_busca = 0
    while True:
        try:
            verifica()
            passou = time.time() - ultima_busca
            if passou >= 180:
                pode = len(pos) < MAXIMO
                pode = pode and capital >= VALOR
                if pode and tomou_429:
                    print("429 no preco")
                    print("pausou busca, preco segue")
                    tomou_429 = False
                    ultima_busca = time.time()
                    pode = False
                if pode:
                    ultima_busca = time.time()
                    for m in busca():
                        chave = m["s"] + m["chain"]
                        if chave in pos:
                            continue
                        if len(pos) >= MAXIMO:
                            break
                        if capital < VALOR:
                            break
                        if chave in pausa:
                            dif = time.time()
                            dif -= pausa[chave]
                            limite = pausa_tempo.get(
                                chave, 7200)
                            if dif < limite:
                                continue
                        motivo = seguro(
                            m["chain"], m["tok"])
                        if motivo:
                            print("REPROVOU",
                                  m["s"], motivo)
                            continue
                        print("APROVOU", m["s"])
                        preco = m["p"]
                        novo = {}
                        novo["s"] = m["s"]
                        novo["entrada"] = preco
                        novo["qtd"] = VALOR / preco
                        novo["pair"] = m["pair"]
                        novo["chain"] = m["chain"]
                        novo["topo"] = 0.0
                        pos[chave] = novo
                        capital -= VALOR
                        t = "🚀 COMPRA - " + m["s"] + "\n"
                        t += "━━━━━━━━━━━━━━\n"
                        t += "🌐 Rede: " + m["chain"] + "\n"
                        t += "🛡️ Contrato: OK\n"
                        t += "💰 Entrada: $"
                        t += fmt(preco) + "\n"
                        t += "🎯 Sem teto, busca 30%+\n"
                        t += "🛑 Stop (-4%): $"
                        t += fmt(preco * 0.96) + "\n"
                        t += "🔒 Trava +2% se topo +6%\n"
                        t += "🔒 Topo +10% trava topo-6\n"
                        t += "⚡ Alta 5min: "
                        t += sinal(m["v5"]) + "%\n"
                        t += "🔥 Alta 1h: "
                        t += sinal(m["v1"]) + "%\n"
                        t += "🔥 Alta 24h: "
                        t += sinal(m["v24"]) + "%\n"
                        t += "📊 Volume 24h: $"
                        t += str(round(m["vol"], 0)) + "\n"
                        t += "💵 Valor: $15.00\n"
                        t += "━━━━━━━━━━━━━━\n"
                        t += "💰 Capital restante: $"
                        t += str(round(capital, 2))
                        enviar(t)
                    if tomou_429:
                        print("429 na busca")
                        print("proxima em 6min")
                        tomou_429 = False
                        ultima_busca = time.time()
                        ultima_busca += 180
            time.sleep(30)
        except Exception as e:
            print("Erro", e)
            time.sleep(30)
if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    def sobe():
        app.run(host="0.0.0.0", port=port)
    th = threading.Thread(target=sobe, daemon=True)
    th.start()
    main()
