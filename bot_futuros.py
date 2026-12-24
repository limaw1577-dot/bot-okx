# BOT INDICE V1.2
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
    return "BOT INDICE RODANDO"

BANCA = 50.0
ENTRADA = 10.0
MAX_POS = 3
META_DIA = 30.0
STOP_DIA = -20.0
LINHA = "━━━━━━━━━━━━━━"
ATIVOS = [
    {"nome": "IBOVESPA", "simbolo": "^BVSP"},
    {"nome": "S&P500", "simbolo": "ES=F"},
    {"nome": "DOLAR", "simbolo": "BRL=X"},
]
HEAD = {"User-Agent": "Mozilla/5.0"}
posicoes = {}
wins = 0
losses = 0
fechado = 0.0
pnl_dia = 0.0
dia_atual = ""
vies = 0
bloqueio_ate = 0
vistas = set()
trava = threading.Lock()
RUINS = ["guerra", "ataque", "missil", "invasao",
         "sancao", "tarifa", "crise", "war", "attack"]
BOAS = ["cessar-fogo", "acordo", "corte de juros",
        "ceasefire", "rate cut"]
FEEDS = ["https://www.infomoney.com.br/feed/",
         "https://g1.globo.com/rss/g1/economia/"]

def agora_br():
    return datetime.utcnow() - timedelta(hours=3)

def no_fluxo():
    a = agora_br()
    if a.weekday() >= 5:
        return False
    m = a.hour * 60 + a.minute
    return (600 <= m <= 720) or (870 <= m <= 990)

def livre():
    return BANCA + fechado - len(posicoes) * ENTRADA

def rodape():
    total = wins + losses
    if total:
        acerto = "%.0f%%" % (wins / total * 100)
    else:
        acerto = "--"
    txt = "🧪 Teste | Banca $%.0f" % (BANCA + fechado)
    txt += " | Dia $%+.0f\n" % pnl_dia
    txt += "⚽ %dW x %dL | Acerto %s" % (wins, losses, acerto)
    txt += " | Posicoes %d/%d" % (len(posicoes), MAX_POS)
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
    return "%.2f" % v

def analisar(ativo):
    cs = candles(ativo["simbolo"])
    if len(cs) < 30:
        return
    hoje = agora_br().date()
    do_dia = []
    dias = {}
    for c in cs:
        dia = datetime.utcfromtimestamp(c["t"])
        dia = (dia - timedelta(hours=3)).date()
        dias.setdefault(dia, []).append(c)
        if dia == hoje:
            do_dia.append(c)
    if len(do_dia) < 6:
        print(ativo["nome"], "pouco candle hoje")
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
    max_1h = max(c["high"] for c in do_dia[:12])
    min_1h = min(c["low"] for c in do_dia[:12])
    print(ativo["nome"], fmt(preco), "VWAP", fmt(vwap))
    print("  ADR andou %.0f%%" % adr_pct)
    if adr_pct > 90:
        return
    perto = abs(preco - ema9) < atr * 0.6
    direcao = None
    gatilho = ""
    if preco > vwap and ema9 > ema21:
        if preco > max_1h:
            direcao = "COMPRA"
            gatilho = "Rompeu o range da 1a hora"
        elif perto and preco > ema21:
            direcao = "COMPRA"
            gatilho = "Repique na media de 9"
    if preco < vwap and ema9 < ema21:
        if preco < min_1h:
            direcao = "VENDA"
            gatilho = "Perdeu o range da 1a hora"
        elif perto and preco < ema21:
            direcao = "VENDA"
            gatilho = "Repique na media de 9"
    if not direcao:
        return
    if vies < 0 and direcao == "COMPRA":
        return
    if vies > 0 and direcao == "VENDA":
        return
    if time.time() < bloqueio_ate and direcao == "COMPRA":
        return
    estrelas = 2
    motivos = []
    if direcao == "COMPRA":
        motivos.append("Acima da VWAP")
    else:
        motivos.append("Abaixo da VWAP")
    motivos.append(gatilho)
    if adr_pct < 60:
        estrelas += 1
        motivos.append("ADR com espaco: andou %.0f%%" % adr_pct)
    favor = direcao == "COMPRA" and vies > 0
    favor = favor or (direcao == "VENDA" and vies < 0)
    if favor:
        estrelas += 1
        motivos.append("Noticia a favor")
    elif vies == 0:
        estrelas += 1
        motivos.append("Noticia: clima neutro")
    if abs(ema9 - ema21) > atr * 0.3:
        estrelas += 1
        motivos.append("Tendencia forte nas medias")
    estrelas = min(estrelas, 5)
    if estrelas < 4:
        print("  so", estrelas, "estrelas")
        return
    entrar(ativo, direcao, preco, atr, motivos, estrelas)

def entrar(ativo, direcao, preco, atr, motivos, estrelas):
    nome = ativo["nome"]
    with trava:
        if nome in posicoes or len(posicoes) >= MAX_POS:
            return
        if livre() < ENTRADA:
            return
        if pnl_dia >= META_DIA or pnl_dia <= STOP_DIA:
            return
        dist_stop = atr * 1.5
        if direcao == "COMPRA":
            stop = preco - dist_stop
            alvo = preco + atr * 3.0
        else:
            stop = preco + dist_stop
            alvo = preco - atr * 3.0
        posicoes[nome] = {"ativo": ativo, "direcao": direcao,
                          "entrada": preco, "stop": stop,
                          "alvo": alvo, "dist_stop": dist_stop,
                          "t": time.time(), "lucro": 0.0}
    if direcao == "COMPRA":
        msg = "🟢🟢🟢 COMPRA 🟢🟢🟢\n📈 " + nome + "\n"
    else:
        msg = "🔴🔴🔴 VENDA 🔴🔴🔴\n📉 " + nome + "\n"
    msg += LINHA + "\n"
    msg += "🕙 " + agora_br().strftime("%H:%M") + "\n\n"
    msg += "💵 Entrada: " + fmt(preco) + "\n"
    msg += "🎯 Alvo:    " + fmt(alvo) + "  ➜ +$20\n"
    msg += "🔴 Stop:    " + fmt(stop) + "  ➜ -$10\n\n"
    msg += "📊 Por que?\n"
    for m in motivos:
        msg += "✅ " + m + "\n"
    msg += "\n⭐ Confianca: " + "⭐" * estrelas
    msg += " %d de 5\n" % estrelas
    msg += LINHA + "\n" + rodape()
    tg(msg)

def checar():
    global wins, losses, fechado, pnl_dia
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
        if motivo is None and not no_fluxo():
            motivo = "FIM DO FLUXO"
        if motivo:
            duracao = int((time.time() - pos["t"]) / 60)
            with trava:
                if nome not in posicoes:
                    continue
                fechado += lucro
                pnl_dia += lucro
                if lucro > 0:
                    wins += 1
                else:
                    losses += 1
                del posicoes[nome]
            msg = "🏁 FECHOU - " + nome + "\n" + LINHA + "\n"
            if lucro >= 0:
                msg += "✅ " + motivo + "  $%+.2f\n" % lucro
            else:
                msg += "❌ " + motivo + "  $%+.2f\n" % lucro
            msg += fmt(pos["entrada"]) + " ➜ " + fmt(preco) + "\n"
            msg += "⏱️ Durou %d minutos\n\n" % duracao
            if pnl_dia >= META_DIA:
                msg += "🎉 META DO DIA BATIDA\n"
            if pnl_dia <= STOP_DIA:
                msg += "⛔ STOP DO DIA\n"
            msg += rodape()
            tg(msg)

def noticias():
    global vies, bloqueio_ate
    for feed in FEEDS:
        try:
            r = requests.get(feed, headers=HEAD, timeout=15)
            titulos = r.text.lower().split("<title>")[1:15]
            for titulo in titulos:
                titulo = titulo.split("</title>")[0]
                titulo = titulo.replace("<![cdata[", "")
                titulo = titulo.replace("]]>", "").strip()
                if not titulo or titulo in vistas:
                    continue
                vistas.add(titulo)
                if any(p in titulo for p in RUINS):
                    vies = -1
                    bloqueio_ate = time.time() + 3600
                    msg = "📰 SENTINELA - NOTICIA PESADA\n"
                    msg += LINHA + "\n🔴 RISK-OFF: "
                    msg += titulo[:150] + "\n"
                    msg += "⛔ Compras bloqueadas 60min"
                    tg(msg)
                elif any(p in titulo for p in BOAS):
                    vies = 1
                    msg = "📰 SENTINELA - NOTICIA BOA\n"
                    msg += LINHA + "\n🟢 RISK-ON: "
                    msg += titulo[:150]
                    tg(msg)
        except Exception as e:
            print("Erro feed:", e)

def loop_bot():
    global pnl_dia, dia_atual, vies
    msg = "📈 BOT INDICE LIGADO\n" + LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro\n"
    msg += "💰 Banca $50 | Entrada $10 | Ate 3 posicoes\n"
    msg += "🎯 Meta +$30 | Stop do dia -$20\n"
    msg += "🕙 Fluxo: 10h-12h e 14h30-16h30\n"
    msg += "👀 IBOVESPA, S&P500, DOLAR\n\n" + rodape()
    tg(msg)
    ultima_noticia = 0
    while True:
        try:
            hoje = agora_br().strftime("%Y-%m-%d")
            if hoje != dia_atual:
                dia_atual = hoje
                pnl_dia = 0.0
                vies = 0
            if time.time() - ultima_noticia > 300:
                ultima_noticia = time.time()
                noticias()
            checar()
            if no_fluxo():
                for ativo in ATIVOS:
                    analisar(ativo)
            else:
                print("Fora do fluxo", agora_br().strftime("%H:%M"))
        except Exception as e:
            print("Erro geral:", e)
        time.sleep(60)

threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
