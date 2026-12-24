# BOT PACIENTE V9.1 - COLHEITA FILTRO SOLTO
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
FDV_MIN = 5000
FDV_MAX = 2000000
STOP = -15
TRAVA_LIGA = 15
TRAVA_ATRAS = 33
TEMPO_MAX = 90
INTERVALO = 120
RESUMO_CADA = 300
CHECA_CADA = 30

HEAD = {"User-Agent": "Mozilla/5.0"}
HEAD["Accept"] = "application/json"
LINHA = "━━━━━━━━━━━━━━"
JUP = "https://lite-api.jup.ag/tokens/v2"

posicoes = {}
vistos = {}
motivos = {}
wins = 0
losses = 0
fechado = 0.0
ultimo_resumo = 0
rodizio = [0]
trava_thread = threading.Lock()

def get_json(url):
    for tentativa in range(2):
        try:
            r = requests.get(url, headers=HEAD, timeout=15)
            if r.status_code == 429:
                print("429, tenta em 20s")
                time.sleep(20)
                continue
            if r.status_code == 200:
                return r.json()
            print("http", r.status_code)
            return None
        except Exception as e:
            print("Erro http:", e)
            return None
    return None

def num(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0

def tokens_fonte():
    fontes = [
        "/recent",
        "/toporganicscore/1h?limit=50",
        "/toptraded/1h?limit=50",
    ]
    caminho = fontes[rodizio[0] % 3]
    rodizio[0] += 1
    d = get_json(JUP + caminho)
    if not d or not isinstance(d, list):
        return []
    return d

def token_por_mint(mint):
    url = JUP + "/search?query=" + mint
    d = get_json(url)
    if not d or not isinstance(d, list):
        return None
    for t in d:
        if t.get("id") == mint:
            return t
    return None

def dados_token(t):
    pool = t.get("firstPool") or {}
    criado_txt = pool.get("createdAt", "")
    idade = 9999
    try:
        criado = datetime.fromisoformat(
            criado_txt.replace("Z", "+00:00"))
        agora = datetime.now(timezone.utc)
        idade = (agora - criado).total_seconds() / 60
    except Exception:
        pass
    s1h = t.get("stats1h") or {}
    s5m = t.get("stats5m") or {}
    return {
        "mint": t.get("id"),
        "nome": t.get("symbol", "?"),
        "idade": idade,
        "fdv": num(t.get("mcap")),
        "liq": num(t.get("liquidity")),
        "preco": num(t.get("usdPrice")),
        "var1h": num(s1h.get("priceChange")),
        "var5m": num(s5m.get("priceChange")),
        "compras": int(s1h.get("numBuys") or 0),
        "vendas": int(s1h.get("numSells") or 0),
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

def rejeita(motivo):
    motivos[motivo] = motivos.get(motivo, 0) + 1

def analisar(d):
    mint = d["mint"]
    if not mint:
        return
    if d["idade"] < 3 or d["idade"] > 720:
        rejeita("idade")
        return
    if d["fdv"] < FDV_MIN or d["fdv"] > FDV_MAX:
        rejeita("mcap")
        return
    print(d["nome"], "%.0fmin" % d["idade"])
    print("  MCAP", int(d["fdv"]))
    print(" ", d["compras"], "x", d["vendas"])
    print("  1h %+.0f%%" % d["var1h"])
    print("  5m %+.0f%%" % d["var5m"])
    if d["liq"] < d["fdv"] * 0.03:
        rejeita("liquidez")
        return
    if d["var1h"] > 10000:
        rejeita("1h explodiu")
        return
    if d["var5m"] < -10:
        rejeita("5m caindo")
        return
    if d["var5m"] > 50:
        rejeita("5m explodiu")
        return
    if d["vendas"] == 0:
        rejeita("sem venda")
        return
    if d["compras"] < d["vendas"] * 0.9:
        rejeita("venda ganha")
        return
    if d["preco"] <= 0:
        rejeita("sem preco")
        return
    with trava_thread:
        if mint in posicoes:
            return
        if len(posicoes) >= MAX_GEMAS:
            rejeita("cheio")
            return
        if livre() < ENTRADA:
            rejeita("sem banca")
            return
        posicoes[mint] = {
            "nome": d["nome"],
            "entrada": d["preco"],
            "t": time.time(),
            "topo": 0.0,
            "var": 0.0,
        }
    msg = "🎯 COLHEITA ENTROU - " + d["nome"] + "/SOL\n"
    msg += LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro\n"
    msg += "👶 Idade: %.0fmin\n" % d["idade"]
    msg += "💰 Market cap entrada: $%s" % format(int(d["fdv"]), ",")
    msg += " | Margem $%.1f\n" % ENTRADA
    msg += "🌾 Colhe nos +%d%%," % TRAVA_LIGA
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
        pos = posicoes.get(mint)
        if not pos:
            continue
        t = token_por_mint(mint)
        if not t:
            continue
        preco = num(t.get("usdPrice"))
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
            limite = pos["topo"] * (1 - TRAVA_ATRAS / 100)
            if var <= limite:
                motivo = "Colheita"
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
            msg = "🎯 COLHEITA SAIU - " + nome + "/SOL\n"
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
    msg = "🎯 PLACAR COLHEITA\n" + LINHA + "\n"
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
    global ultimo_resumo, motivos
    msg = "🎯 COLHEITA V9.1 LIGADO\n" + LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro\n"
    msg += "🌾 Trava +%d%% | Stop %d%%\n" % (TRAVA_LIGA, STOP)
    msg += "💰 Banca $%.0f" % BANCA
    msg += " | %d entradas de $%.0f\n\n" % (MAX_GEMAS, ENTRADA)
    msg += rodape()
    tg(msg)
    while True:
        try:
            agora = time.time()
            tokens = tokens_fonte()
            motivos = {}
            print("tokens:", len(tokens))
            print("gemas:", len(posicoes))
            for t in tokens:
                d = dados_token(t)
                mint = d["mint"]
                if not mint:
                    continue
                if mint in posicoes:
                    continue
                if vistos.get(mint, 0) > agora:
                    continue
                vistos[mint] = agora + 120
                analisar(d)
            print("rejeicoes:", motivos)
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
