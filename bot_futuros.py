# BOT INDICE + FOREX V2.4 - BANCA DE TESTE 500
import time
import os
import requests
import threading
from datetime import datetime, timedelta
from flask import Flask

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")

def tg(msg):
    print(msg)
    if not TOKEN or not CHAT:
        return
    try:
        url = "https://api.telegram.org/bot" + TOKEN
        url += "/sendMessage"
        dados = {"chat_id": CHAT, "text": msg}
        dados["disable_web_page_preview"] = True
        requests.post(url, json=dados, timeout=10)
    except Exception as e:
        print("Erro Telegram:", e)

app = Flask(__name__)

@app.route('/')
def home():
    return "BOT RODANDO"

BANCA = 500.0
ENTRADA = 20.0
MAX_POS = 3
META_DIA = 200.0
STOP_DIA = -200.0
ESPERA_ENTRADA = 900
CASTIGO = 1800
LINHA = "━━━━━━━━━━━━━━"
HEAD = {"User-Agent": "Mozilla/5.0"}

ATIVOS = [
    {"nome": "IBOVESPA", "simbolo": "^BVSP", "modulo": "INDICE"},
    {"nome": "S&P500", "simbolo": "ES=F", "modulo": "INDICE"},
    {"nome": "DOLAR", "simbolo": "BRL=X", "modulo": "INDICE"},
    {"nome": "OURO", "simbolo": "GC=F", "modulo": "FOREX"},
    {"nome": "EUR/USD", "simbolo": "EURUSD=X", "modulo": "FOREX"},
    {"nome": "GBP/USD", "simbolo": "GBPUSD=X", "modulo": "FOREX"},
]

posicoes = {}
castigo_ate = {}
trava = threading.Lock()
stats = {}
ultima_entrada = {}
for modulo in ["INDICE", "FOREX"]:
    stats[modulo] = {"wins": 0, "losses": 0,
                     "fechado": 0.0, "pnl_dia": 0.0}
    ultima_entrada[modulo] = 0
dia_atual = ""

def agora_br():
    return datetime.utcnow() - timedelta(hours=3)

def minutos_agora():
    a = agora_br()
    return a.hour * 60 + a.minute

def sessao_inicio(modulo):
    m = minutos_agora()
    if modulo == "INDICE":
        if 600 <= m <= 720:
            return 600
        if 870 <= m <= 990:
            return 870
        return None
    if 240 <= m <= 480:
        return 240
    if 570 <= m <= 780:
        return 570
    return None

def no_fluxo(modulo):
    if agora_br().weekday() >= 5:
        return False
    return sessao_inicio(modulo) is not None

def pos_modulo(modulo):
    total = 0
    for pos in posicoes.values():
        if pos["ativo"]["modulo"] == modulo:
            total += 1
    return total

def livre(modulo):
    s = stats[modulo]
    usado = pos_modulo(modulo) * ENTRADA
    return BANCA + s["fechado"] - usado

def rodape(modulo):
    s = stats[modulo]
    total = s["wins"] + s["losses"]
    if total:
        acerto = "%.0f%%" % (s["wins"] / total * 100)
    else:
        acerto = "--"
    txt = "📦 Posicoes: %d/%d\n" % (pos_modulo(modulo), MAX_POS)
    txt += "💰 Capital livre: $%.1f\n" % livre(modulo)
    txt += "⚽ %dW x %dL | Acerto %s" % (s["wins"], s["losses"], acerto)
    txt += " | Dia $%+.1f" % s["pnl_dia"]
    return txt

def candles(simbolo):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/"
    url += requests.utils.quote(simbolo)
    url += "?interval=5m&range=5d"
    try:
        r = requests.get(url, headers=HEAD, timeout=15)
        if r.status_code != 200:
            print(simbolo, "http", r.status_code)
            return []
        res = r.json()["chart"]["result"][0]
        tempos = res["timestamp"]
        q = res["indicators"]["quote"][0]
        lista = []
        for i in range(len(tempos)):
            if q["close"][i] is None:
                continue
            lista.append({"t": tempos[i], "high": q["high"][i],
                          "low": q["low"][i], "close": q["close"][i],
                          "vol": q["volume"][i] or 0})
        return lista
    except Exception as e:
        print("Erro candles", simbolo, e)
        return []

def ema(valores, periodo):
    k = 2 / (periodo + 1)
    atual = valores[0]
    for v in valores[1:]:
        atual = v * k + atual * (1 - k)
    return atual

def fmt(v):
    if v >= 1000:
        return format(int(round(v)), ",").replace(",", ".")
    if v >= 10:
        return "%.2f" % v
    return "%.4f" % v

def analisar(ativo):
    modulo = ativo["modulo"]
    inicio = sessao_inicio(modulo)
    if inicio is None:
        return
    if time.time() < castigo_ate.get(ativo["nome"], 0):
        print(ativo["nome"], "de castigo")
        return
    if time.time() - ultima_entrada[modulo] < ESPERA_ENTRADA:
        print(modulo, "esperando parcelar")
        return
    cs = candles(ativo["simbolo"])
    if len(cs) < 30:
        return
    hoje = agora_br().date()
    do_dia = []
    da_sessao = []
    dias = {}
    for c in cs:
        momento = datetime.utcfromtimestamp(c["t"])
        momento = momento - timedelta(hours=3)
        dia = momento.date()
        dias.setdefault(dia, []).append(c)
        if dia == hoje:
            do_dia.append(c)
            minutos = momento.hour * 60 + momento.minute
            if minutos >= inicio:
                da_sessao.append(c)
    if len(do_dia) < 6 or len(da_sessao) < 7:
        print(ativo["nome"], "sessao ainda formando")
        return
    preco = do_dia[-1]["close"]
    soma_pv = 0
    soma_v = 0
    for c in do_dia:
        tipico = (c["high"] + c["low"] + c["close"]) / 3
        soma_pv += tipico * max(c["vol"], 1)
        soma_v += max(c["vol"], 1)
    vwap = soma_pv / soma_v
    fech = [c["close"] for c in cs[-60:]]
    ema9 = ema(fech, 9)
    ema21 = ema(fech, 21)
    trs = []
    for i in range(1, len(cs)):
        tr = cs[i]["high"] - cs[i]["low"]
        tr = max(tr, abs(cs[i]["high"] - cs[i-1]["close"]))
        tr = max(tr, abs(cs[i]["low"] - cs[i-1]["close"]))
        trs.append(tr)
    atr = sum(trs[-14:]) / min(14, len(trs))
    ranges = []
    for dia, lista in dias.items():
        if dia == hoje or len(lista) < 10:
            continue
        ranges.append(max(c["high"] for c in lista)
                      - min(c["low"] for c in lista))
    adr = sum(ranges) / len(ranges) if ranges else atr * 20
    andou = max(c["high"] for c in do_dia)
    andou -= min(c["low"] for c in do_dia)
    adr_pct = andou / adr * 100 if adr else 100
    abertura = da_sessao[:6]
    max_ab = max(c["high"] for c in abertura)
    min_ab = min(c["low"] for c in abertura)
    print(ativo["nome"], fmt(preco), "VWAP", fmt(vwap))
    print("  ADR andou %.0f%%" % adr_pct)
    if adr_pct > 95:
        return
    perto = abs(preco - ema9) < atr * 0.8
    direcao = None
    gatilho = ""
    if preco > vwap and ema9 > ema21:
        if preco > max_ab:
            direcao = "COMPRA"
            gatilho = "Rompeu range da abertura"
        elif perto:
            direcao = "COMPRA"
            gatilho = "Repique na media de 9"
    if preco < vwap and ema9 < ema21:
        if preco < min_ab:
            direcao = "VENDA"
            gatilho = "Perdeu range da abertura"
        elif perto:
            direcao = "VENDA"
            gatilho = "Repique na media de 9"
    if not direcao:
        return
    estrelas = 2
    if adr_pct < 70:
        estrelas += 1
    if abs(ema9 - ema21) > atr * 0.2:
        estrelas += 1
    estrelas = min(estrelas, 5)
    if estrelas < 3:
        print("  so", estrelas, "estrelas")
        return
    entrar(ativo, direcao, preco, atr, gatilho,
           adr_pct, estrelas)

def entrar(ativo, direcao, preco, atr, gatilho,
           adr_pct, estrelas):
    nome = ativo["nome"]
    modulo = ativo["modulo"]
    s = stats[modulo]
    with trava:
        if nome in posicoes:
            return
        if time.time() < castigo_ate.get(nome, 0):
            return
        if nome == "EUR/USD" and "GBP/USD" in posicoes:
            return
        if nome == "GBP/USD" and "EUR/USD" in posicoes:
            return
        if pos_modulo(modulo) >= MAX_POS:
            return
        if time.time() - ultima_entrada[modulo] < ESPERA_ENTRADA:
            return
        if s["pnl_dia"] >= META_DIA:
            return
        if s["pnl_dia"] <= STOP_DIA:
            return
        dist_stop = atr * 2.5
        if direcao == "COMPRA":
            stop = preco - dist_stop
            alvo = preco + atr * 5.0
        else:
            stop = preco + dist_stop
            alvo = preco - atr * 5.0
        posicoes[nome] = {"ativo": ativo, "direcao": direcao,
                          "entrada": preco, "stop": stop,
                          "alvo": alvo, "dist_stop": dist_stop,
                          "t": time.time(), "lucro": 0.0}
        ultima_entrada[modulo] = time.time()
    pct_alvo = abs(alvo - preco) / preco * 100
    pct_stop = abs(preco - stop) / preco * 100
    if direcao == "COMPRA":
        msg = "🟢 COMPRA - " + nome + "\n"
        seta = "📈"
        lado_vwap = "acima da VWAP"
    else:
        msg = "🔴 VENDA - " + nome + "\n"
        seta = "📉"
        lado_vwap = "abaixo da VWAP"
    msg += LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro\n"
    msg += seta + " " + direcao
    msg += " Margem $%.1f\n" % ENTRADA
    msg += "💰 Entrada: " + fmt(preco) + "\n"
    msg += "🎯 Alvo +%.2f%%: " % pct_alvo
    msg += fmt(alvo) + " fecha tudo\n"
    msg += "🔴 Stop -%.2f%%: " % pct_stop
    msg += fmt(stop) + "\n"
    msg += "🔥 " + gatilho + ", " + lado_vwap + "\n"
    msg += "📊 ADR: andou %.0f%%" % adr_pct
    msg += " | Confianca: %d/5\n" % estrelas
    msg += LINHA + "\n" + rodape(modulo)
    tg(msg)

def checar():
    for nome in list(posicoes):
        pos = posicoes.get(nome)
        if not pos:
            continue
        cs = candles(pos["ativo"]["simbolo"])
        if not cs:
            continue
        preco = cs[-1]["close"]
        if pos["direcao"] == "COMPRA":
            andou = preco - pos["entrada"]
        else:
            andou = pos["entrada"] - preco
        lucro = ENTRADA * andou / pos["dist_stop"]
        pos["lucro"] = lucro
        motivo = None
        if pos["direcao"] == "COMPRA":
            if preco >= pos["alvo"]:
                motivo = "ALVO BATIDO"
            elif preco <= pos["stop"]:
                motivo = "STOP"
        else:
            if preco <= pos["alvo"]:
                motivo = "ALVO BATIDO"
            elif preco >= pos["stop"]:
                motivo = "STOP"
        if motivo is None:
            if not no_fluxo(pos["ativo"]["modulo"]):
                motivo = "FIM DO FLUXO"
        if motivo:
            modulo = pos["ativo"]["modulo"]
            s = stats[modulo]
            duracao = int((time.time() - pos["t"]) / 60)
            pct = andou / pos["entrada"] * 100
            with trava:
                if nome not in posicoes:
                    continue
                s["fechado"] += lucro
                s["pnl_dia"] += lucro
                if lucro > 0:
                    s["wins"] += 1
                else:
                    s["losses"] += 1
                    castigo_ate[nome] = time.time() + CASTIGO
                del posicoes[nome]
            msg = "🏁 FECHOU - " + nome + "\n"
            msg += LINHA + "\n"
            msg += "🧪 Teste, sem dinheiro\n"
            if lucro >= 0:
                msg += "✅ " + motivo
            else:
                msg += "❌ " + motivo
            msg += " $%+.2f (%+.2f%%)\n" % (lucro, pct)
            msg += "💰 Entrada: " + fmt(pos["entrada"])
            msg += " -> Saida: " + fmt(preco) + "\n"
            msg += "⏱️ Durou %d minutos\n" % duracao
            if lucro < 0:
                msg += "🚫 " + nome + " de castigo por 30min\n"
            if s["pnl_dia"] >= META_DIA:
                msg += "🎉 META DO DIA BATIDA\n"
            if s["pnl_dia"] <= STOP_DIA:
                msg += "⛔ STOP DO DIA\n"
            msg += LINHA + "\n" + rodape(modulo)
            tg(msg)

def loop_bot():
    global dia_atual
    msg = "📈 BOT INDICE + FOREX V2.4 LIGADO\n"
    msg += LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro, so grafico\n"
    msg += "💰 Banca $500 cada | Entradas de $20\n"
    msg += "🎯 Alvo +$40 | 🔴 Stop -$20\n"
    msg += "🕙 INDICE 10h-12h e 14h30-16h30\n"
    msg += "🕙 FOREX 4h-8h e 9h30-13h"
    tg(msg)
    ciclo = 0
    while True:
        try:
            hoje = agora_br().strftime("%Y-%m-%d")
            if hoje != dia_atual:
                dia_atual = hoje
                for s in stats.values():
                    s["pnl_dia"] = 0.0
            checar()
            ciclo += 1
            if ciclo % 2 == 0:
                for ativo in ATIVOS:
                    if no_fluxo(ativo["modulo"]):
                        analisar(ativo)
                print("ciclo", agora_br().strftime("%H:%M"))
        except Exception as e:
            print("Erro geral:", e)
        time.sleep(30)

threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
