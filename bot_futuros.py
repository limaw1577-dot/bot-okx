# BOT PACIENTE V4 - MEIO TERMO
import time
import os
import requests
import threading
from flask import Flask

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")

def tg(msg):
    print(msg)
    if not TOKEN or not CHAT:
        return
    try:
        url = "https://api.telegram.org/bot"
        url += TOKEN + "/sendMessage"
        dados = {"chat_id": CHAT, "text": msg}
        dados["disable_web_page_preview"] = True
        dados["link_preview_options"] = {
            "is_disabled": True
        }
        requests.post(url, json=dados, timeout=10)
    except Exception as e:
        print("Erro Telegram:", e)

app = Flask(__name__)

@app.route('/')
def home():
    return "BOT PACIENTE RODANDO"

BANCA = 30.0
ENTRADA = 5.0
MAX_GEMAS = 6
FDV_MIN = 15000
FDV_MAX = 800000
STOP = -25
TRAVA_LIGA = 30
TRAVA_ATRAS = 20
TEMPO_MAX = 180
INTERVALO = 60
RESUMO_CADA = 300

HEAD = {"User-Agent": "Mozilla/5.0"}
LINHA = "━━━━━━━━━━━━━━"

posicoes = {}
vistos = {}
wins = 0
losses = 0
fechado = 0.0
ultimo_resumo = 0

def get_json(url):
    try:
        r = requests.get(url, headers=HEAD, timeout=15)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print("Erro http:", e)
    return None

def fonte(caminho):
    url = "https://api.dexscreener.com" + caminho
    d = get_json(url)
    if not d:
        return []
    lista = []
    for x in d:
        if x.get("chainId") == "solana":
            if x.get("tokenAddress"):
                lista.append(x["tokenAddress"])
    return lista

def candidatos_fonte():
    lista = fonte("/token-profiles/latest/v1")
    lista += fonte("/token-boosts/latest/v1")
    lista += fonte("/token-boosts/top/v1")
    unicos = []
    for m in lista:
        if m not in unicos:
            unicos.append(m)
    return unicos

def melhor_par(mint):
    url = "https://api.dexscreener.com"
    url += "/latest/dex/tokens/" + mint
    d = get_json(url)
    if not d or not d.get("pairs"):
        return None
    pares = []
    for p in d["pairs"]:
        if p.get("chainId") == "solana":
            pares.append(p)
    if not pares:
        return None
    def liq(p):
        return (p.get("liquidity") or {}).get("usd") or 0
    return max(pares, key=liq)

def num(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0

def livre():
    usado = len(posicoes) * ENTRADA
    return BANCA + fechado - usado

def acerto_txt():
    total = wins + losses
    if total == 0:
        return "--"
    pct = wins / total * 100
    return "%.0f%%" % pct

def rodape():
    txt = "🎯 Gemas: %d/%d\n" % (len(posicoes), MAX_GEMAS)
    txt += "💰 Livre: $%.1f\n" % livre()
    txt += "⚽ %dW x %dL PnL $%+.1f" % (wins, losses, fechado)
    txt += " | Acerto " + acerto_txt()
    return txt

def analisar(mint):
    p = melhor_par(mint)
    if not p:
        return
    criado = p.get("pairCreatedAt")
    if not criado:
        return
    idade = (time.time() * 1000 - criado) / 60000
    base = p.get("baseToken") or {}
    nome = base.get("symbol", "?")
    fdv = num(p.get("fdv"))
    liq = num((p.get("liquidity") or {}).get("usd"))
    tx = (p.get("txns") or {}).get("h1") or {}
    compras = int(tx.get("buys") or 0)
    vendas = int(tx.get("sells") or 0)
    mud = p.get("priceChange") or {}
    var1h = num(mud.get("h1"))
    var5m = num(mud.get("m5"))
    preco = num(p.get("priceUsd"))
    if idade <= 240 and fdv >= FDV_MIN:
        print(nome, "%.0fmin" % idade, "FDV", int(fdv))
        print(" ", compras, "x", vendas)
        print("  1h %+.0f%% 5m %+.0f%%" % (var1h, var5m))
    if idade < 10 or idade > 240:
        return
    if fdv < FDV_MIN or fdv > FDV_MAX:
        return
    if liq < fdv * 0.05:
        return
    if var1h <= 0 or var1h > 100:
        return
    if var5m < -2:
        return
    if vendas == 0:
        return
    if compras < vendas * 1.2:
        return
    if preco <= 0:
        return
    if len(posicoes) >= MAX_GEMAS:
        return
    if livre() < ENTRADA:
        return
    posicoes[mint] = {
        "nome": nome,
        "entrada": preco,
        "t": time.time(),
        "topo": 0.0,
        "var": 0.0,
    }
    msg = "🎯 PACIENTE ENTROU - " + nome + "/SOL\n"
    msg += LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro\n"
    msg += "👶 Idade: %.0fmin\n" % idade
    msg += "💰 Market cap entrada: $%s" % format(int(fdv), ",")
    msg += " | Margem $%.1f\n" % ENTRADA
    msg += "🚀 Sem teto: +%d%% trava," % TRAVA_LIGA
    msg += " persegue topo %d%% atras\n" % TRAVA_ATRAS
    msg += "🔴 Stop %d%%\n" % STOP
    msg += "📄 CA: " + mint + "\n"
    msg += "🟢 COMPRAR: https://jup.ag/swap/SOL-"
    msg += mint + "\n"
    msg += "🔗 Pump: https://pump.fun/coin/"
    msg += mint + "\n\n"
    msg += rodape()
    tg(msg)

def checar():
    global wins, losses, fechado
    for mint in list(posicoes):
        pos = posicoes[mint]
        p = melhor_par(mint)
        if not p:
            continue
        preco = num(p.get("priceUsd"))
        if preco <= 0:
            continue
        var = (preco / pos["entrada"] - 1) * 100
        pos["var"] = var
        if var > pos["topo"]:
            pos["topo"] = var
        idade_pos = (time.time() - pos["t"]) / 60
        motivo = None
        if var <= STOP:
            motivo = "Stop"
        elif pos["topo"] >= TRAVA_LIGA:
            limite = pos["topo"] * 0.8
            if var <= limite:
                motivo = "Trava"
        if motivo is None and idade_pos >= TEMPO_MAX:
            motivo = "Tempo"
        if motivo:
            lucro = ENTRADA * var / 100
            fechado += lucro
            if var > 0:
                wins += 1
            else:
                losses += 1
            nome = pos["nome"]
            del posicoes[mint]
            vistos[mint] = time.time() + 3600
            msg = "🎯 PACIENTE SAIU - " + nome + "/SOL\n"
            msg += LINHA + "\n"
            msg += "🧪 Teste, sem dinheiro\n"
            if lucro >= 0:
                msg += "✅ GANHO "
            else:
                msg += "❌ PERDA "
            msg += "$%+.2f (%+.0f%%)" % (lucro, var)
            msg += " | " + motivo + "\n"
            msg += "🎯 Acerto " + acerto_txt()
            msg += " (%dW x %dL)\n" % (wins, losses)
            msg += "📄 CA: " + mint + "\n"
            msg += "🔴 VENDER: https://jup.ag/swap/"
            msg += mint + "-SOL\n\n"
            msg += rodape()
            tg(msg)

def placar():
    if not posicoes and wins + losses == 0:
        return
    msg = "🎯 PLACAR PACIENTE\n" + LINHA + "\n"
    aberto = 0.0
    for pos in posicoes.values():
        lucro = ENTRADA * pos["var"] / 100
        aberto += lucro
        msg += pos["nome"]
        msg += " %+.0f%%" % pos["var"]
        msg += " ($%+.2f)\n" % lucro
    banca_agora = BANCA + fechado + aberto
    msg += "💵 Aberto $%+.2f" % aberto
    msg += " | Fechado $%+.2f\n" % fechado
    msg += "🏦 Banca $%.2f\n\n" % banca_agora
    msg += rodape()
    tg(msg)

def loop_bot():
    global ultimo_resumo
    msg = "🎯 PACIENTE V4 LIGADO\n" + LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro\n"
    msg += "💰 Banca $%.0f" % BANCA
    msg += " | %d entradas de $%.0f\n\n" % (MAX_GEMAS, ENTRADA)
    msg += rodape()
    tg(msg)
    while True:
        try:
            checar()
            agora = time.time()
            candidatos = []
            for m in candidatos_fonte():
                if m in posicoes:
                    continue
                if vistos.get(m, 0) < agora - 300:
                    candidatos.append(m)
            print("candidatos:", len(candidatos))
            print("gemas:", len(posicoes))
            for mint in candidatos[:40]:
                vistos[mint] = agora
                analisar(mint)
                time.sleep(1)
            if agora - ultimo_resumo >= RESUMO_CADA:
                ultimo_resumo = agora
                placar()
        except Exception as e:
            print("Erro geral:", e)
        time.sleep(INTERVALO)

threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
