# BOT PACIENTE V7 - FONTE GECKOTERMINAL
import time
import os
import requests
import threading
from datetime import datetime, timezone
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
INTERVALO = 90
RESUMO_CADA = 300
CHECA_CADA = 20

HEAD = {"User-Agent": "Mozilla/5.0"}
HEAD["Accept"] = "application/json"
LINHA = "━━━━━━━━━━━━━━"
GT = "https://api.geckoterminal.com/api/v2"
GT += "/networks/solana"

posicoes = {}
vistos = {}
wins = 0
losses = 0
fechado = 0.0
ultimo_resumo = 0
rodizio = [0]
trava_thread = threading.Lock()

def get_json(url):
    try:
        r = requests.get(url, headers=HEAD, timeout=15)
        if r.status_code == 429:
            print("429, esperando 60s")
            time.sleep(60)
            return None
        if r.status_code == 200:
            return r.json()
        print("http", r.status_code)
    except Exception as e:
        print("Erro http:", e)
    return None

def num(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0

def pools_fonte():
    fontes = ["/trending_pools", "/new_pools"]
    caminho = fontes[rodizio[0] % 2]
    rodizio[0] += 1
    d = get_json(GT + caminho)
    if not d:
        return []
    return d.get("data", [])

def pools_lote(enderecos):
    if not enderecos:
        return {}
    url = GT + "/pools/multi/"
    url += ",".join(enderecos)
    d = get_json(url)
    resultado = {}
    if not d:
        return resultado
    for item in d.get("data", []):
        attr = item.get("attributes", {})
        resultado[attr.get("address")] = item
    return resultado

def dados_pool(item):
    attr = item.get("attributes", {})
    rel = item.get("relationships", {})
    base = rel.get("base_token", {})
    base = base.get("data", {})
    mint = base.get("id", "")
    if mint.startswith("solana_"):
        mint = mint[7:]
    nome = attr.get("name", "?")
    nome = nome.split("/")[0].strip()
    criado_txt = attr.get("pool_created_at", "")
    idade = 9999
    try:
        criado = datetime.fromisoformat(
            criado_txt.replace("Z", "+00:00"))
        agora = datetime.now(timezone.utc)
        idade = (agora - criado).total_seconds() / 60
    except Exception:
        pass
    mud = attr.get("price_change_percentage", {})
    tx = attr.get("transactions", {})
    tx1h = tx.get("h1", {})
    return {
        "mint": mint,
        "pool": attr.get("address"),
        "nome": nome,
        "idade": idade,
        "fdv": num(attr.get("fdv_usd")),
        "liq": num(attr.get("reserve_in_usd")),
        "preco": num(attr.get("base_token_price_usd")),
        "var1h": num(mud.get("h1")),
        "var5m": num(mud.get("m5")),
        "compras": int(tx1h.get("buys") or 0),
        "vendas": int(tx1h.get("sells") or 0),
    }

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

def analisar(d):
    mint = d["mint"]
    if not mint or not d["pool"]:
        return
    if d["idade"] <= 240 and d["fdv"] >= FDV_MIN:
        print(d["nome"], "%.0fmin" % d["idade"])
        print("  FDV", int(d["fdv"]))
        print(" ", d["compras"], "x", d["vendas"])
        print("  1h %+.0f%%" % d["var1h"])
        print("  5m %+.0f%%" % d["var5m"])
    if d["idade"] < 10 or d["idade"] > 240:
        return
    if d["fdv"] < FDV_MIN or d["fdv"] > FDV_MAX:
        return
    if d["liq"] < d["fdv"] * 0.05:
        return
    if d["var1h"] <= 0 or d["var1h"] > 100:
        return
    if d["var5m"] < -2:
        return
    if d["vendas"] == 0:
        return
    if d["compras"] < d["vendas"] * 1.2:
        return
    if d["preco"] <= 0:
        return
    with trava_thread:
        if mint in posicoes:
            return
        if len(posicoes) >= MAX_GEMAS:
            return
        if livre() < ENTRADA:
            return
        posicoes[mint] = {
            "nome": d["nome"],
            "pool": d["pool"],
            "entrada": d["preco"],
            "t": time.time(),
            "topo": 0.0,
            "var": 0.0,
        }
    msg = "🎯 PACIENTE ENTROU - " + d["nome"] + "/SOL\n"
    msg += LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro\n"
    msg += "👶 Idade: %.0fmin\n" % d["idade"]
    msg += "💰 Market cap entrada: $%s" % format(int(d["fdv"]), ",")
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
    if not posicoes:
        return
    enderecos = []
    for pos in list(posicoes.values()):
        enderecos.append(pos["pool"])
    pools = pools_lote(enderecos)
    for mint in list(posicoes):
        pos = posicoes.get(mint)
        if not pos:
            continue
        item = pools.get(pos["pool"])
        if not item:
            continue
        d = dados_pool(item)
        preco = d["preco"]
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
            if var <= pos["topo"] * 0.8:
                motivo = "Trava"
        if motivo is None and idade_pos >= TEMPO_MAX:
            motivo = "Tempo"
        if motivo:
            with trava_thread:
                if mint not in posicoes:
                    continue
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

def loop_posicoes():
    while True:
        try:
            checar()
        except Exception as e:
            print("Erro posicoes:", e)
        time.sleep(CHECA_CADA)

def placar():
    if not posicoes:
        return
    msg = "🎯 PLACAR PACIENTE\n" + LINHA + "\n"
    aberto = 0.0
    for pos in list(posicoes.values()):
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
    msg = "🎯 PACIENTE V7 LIGADO\n" + LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro\n"
    msg += "💰 Banca $%.0f" % BANCA
    msg += " | %d entradas de $%.0f\n\n" % (MAX_GEMAS, ENTRADA)
    msg += rodape()
    tg(msg)
    while True:
        try:
            agora = time.time()
            itens = pools_fonte()
            print("pools:", len(itens))
            print("gemas:", len(posicoes))
            for item in itens:
                d = dados_pool(item)
                mint = d["mint"]
                if not mint:
                    continue
                if mint in posicoes:
                    continue
                if vistos.get(mint, 0) > agora:
                    continue
                vistos[mint] = agora + 300
                analisar(d)
            if agora - ultimo_resumo >= RESUMO_CADA:
                ultimo_resumo = agora
                placar()
        except Exception as e:
            print("Erro geral:", e)
        time.sleep(INTERVALO)

threading.Thread(target=loop_posicoes, daemon=True).start()
threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
