# BOT CRIPTO V5.5 - FOLGADO, 45 ATIVOS, MEDINDO VOLUME E ADX
import time
import os
import sys
import requests
import threading
from datetime import datetime, timedelta
from flask import Flask

sys.stdout.reconfigure(line_buffering=True)

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")

def tg(msg):
    print(msg, flush=True)
    if not TOKEN or not CHAT:
        return
    try:
        url = "https://api.telegram.org/bot" + TOKEN
        url += "/sendMessage"
        dados = {"chat_id": CHAT, "text": msg}
        dados["disable_web_page_preview"] = True
        requests.post(url, json=dados, timeout=10)
    except Exception as e:
        print("Erro Telegram:", e, flush=True)

app = Flask(__name__)

@app.route('/')
def home():
    return "BOT RODANDO"

BANCA = 500.0
MARGEM = 50.0
ALAV = 10
POSICAO = MARGEM * ALAV
TAXA = 0.60
MAX_POS = 2
META_DIA = 30.0
STOP_DIA = -20.0
ESPERA = 300
CASTIGO = 1800
ATR_STOP = 1.25
ATR_ALVO = 2.25
ALVO_MIN_PCT = 0.54
ESTICADO = 1.5
PAUSA = 1800
TEMPO_MAX = 7200
MOVEL_ATIVA = 0.25
MOVEL_DIST = 0.18
MOVEL_PISO = 0.12
LINHA = "━━━━━━━━━━━━━━"
HEAD = {"User-Agent": "Mozilla/5.0"}

CRIPTOS = ["BTC", "ETH", "XRP", "SOL", "BNB", "DOGE",
           "ADA", "TRX", "LINK", "AVAX", "XLM", "SUI",
           "HBAR", "LTC", "BCH", "DOT", "UNI", "NEAR",
           "ICP", "ETC", "AAVE", "ATOM", "FIL", "ARB",
           "OP", "INJ", "APT", "TON", "PEPE", "SHIB",
           "TAO", "RENDER", "FET", "BONK", "IMX",
           "RUNE", "KAS", "JUP", "LDO",
           "ALGO", "VET", "XTZ", "ZEC", "WLD", "CRO"]
ESPECIAIS = {"SUI": "SUI20947-USD",
             "PEPE": "PEPE24478-USD",
             "TON": "TON11419-USD",
             "APT": "APT21794-USD",
             "TAO": "TAO22974-USD",
             "RENDER": "RENDER-USD",
             "IMX": "IMX10603-USD",
             "JUP": "JUP29210-USD"}
ATIVOS = []
for moeda in CRIPTOS:
    simbolo = ESPECIAIS.get(moeda, moeda + "-USD")
    ATIVOS.append({"nome": moeda, "simbolo": simbolo})

posicoes = {}
castigo_ate = {}
trava = threading.Lock()
stats = {"wins": 0, "losses": 0, "fechado": 0.0, "pnl_dia": 0.0}
periodo = {"MADRUGADA": {"w": 0, "l": 0, "pnl": 0.0},
           "MANHA": {"w": 0, "l": 0, "pnl": 0.0},
           "TARDE": {"w": 0, "l": 0, "pnl": 0.0},
           "NOITE": {"w": 0, "l": 0, "pnl": 0.0}}
ultima_entrada = 0
dia_atual = ""
rodizio = 0
stops_seguidos = 0
pausa_ate = 0
contexto = "NEUTRO"
adx_btc = 0.0

def agora_br():
    return datetime.utcnow() - timedelta(hours=3)

def nome_periodo():
    h = agora_br().hour
    if h < 6:
        return "MADRUGADA"
    if h < 12:
        return "MANHA"
    if h < 18:
        return "TARDE"
    return "NOITE"

def livre():
    usado = len(posicoes) * MARGEM
    return BANCA + stats["fechado"] - usado

def rodape():
    total = stats["wins"] + stats["losses"]
    if total:
        acerto = "%.0f%%" % (stats["wins"] / total * 100)
    else:
        acerto = "--"
    txt = "📦 Posicoes: %d/%d\n" % (len(posicoes), MAX_POS)
    txt += "💰 Capital livre: $%.1f\n" % livre()
    txt += "⚽ %dW x %dL | Acerto %s" % (
        stats["wins"], stats["losses"], acerto)
    txt += " | Dia $%+.1f\n" % stats["pnl_dia"]
    md = periodo["MADRUGADA"]
    m = periodo["MANHA"]
    t = periodo["TARDE"]
    n = periodo["NOITE"]
    txt += "🦉 Madrugada $%+.1f (%dW/%dL)" % (md["pnl"], md["w"], md["l"])
    txt += " | 🌅 Manha $%+.1f (%dW/%dL)\n" % (m["pnl"], m["w"], m["l"])
    txt += "🌇 Tarde $%+.1f (%dW/%dL)" % (t["pnl"], t["w"], t["l"])
    txt += " | 🌙 Noite $%+.1f (%dW/%dL)" % (n["pnl"], n["w"], n["l"])
    return txt

def candles(simbolo):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/"
    url += requests.utils.quote(simbolo)
    url += "?interval=5m&range=5d"
    try:
        r = requests.get(url, headers=HEAD, timeout=15)
        if r.status_code != 200:
            print(simbolo, "http", r.status_code, flush=True)
            return []
        res = r.json()["chart"]["result"][0]
        tempos = res["timestamp"]
        q = res["indicators"]["quote"][0]
        lista = []
        for i in range(len(tempos)):
            if q["close"][i] is None or q["open"][i] is None:
                continue
            lista.append({"t": tempos[i], "open": q["open"][i],
                          "high": q["high"][i], "low": q["low"][i],
                          "close": q["close"][i],
                          "vol": q["volume"][i] or 0})
        return lista
    except Exception as e:
        print("Erro candles", simbolo, e, flush=True)
        return []

def ema(valores, periodo_ema):
    k = 2 / (periodo_ema + 1)
    atual = valores[0]
    for v in valores[1:]:
        atual = v * k + atual * (1 - k)
    return atual

def calcular_adx(cs, n=14):
    if len(cs) < n * 2 + 1:
        return 0.0
    tr_s = 0.0
    mais_s = 0.0
    menos_s = 0.0
    adx = 0.0
    for i in range(1, len(cs)):
        h = cs[i]["high"]
        l = cs[i]["low"]
        pc = cs[i-1]["close"]
        tr = max(h - l, abs(h - pc), abs(l - pc))
        sobe = h - cs[i-1]["high"]
        desce = cs[i-1]["low"] - l
        mais = sobe if (sobe > desce and sobe > 0) else 0.0
        menos = desce if (desce > sobe and desce > 0) else 0.0
        if i == 1:
            tr_s, mais_s, menos_s = tr, mais, menos
        else:
            tr_s += (tr - tr_s) / n
            mais_s += (mais - mais_s) / n
            menos_s += (menos - menos_s) / n
        if tr_s == 0:
            continue
        di_mais = 100 * mais_s / tr_s
        di_menos = 100 * menos_s / tr_s
        soma = di_mais + di_menos
        if soma == 0:
            continue
        dx = 100 * abs(di_mais - di_menos) / soma
        if adx == 0.0:
            adx = dx
        else:
            adx += (dx - adx) / n
    return adx

def volume_relativo(cs):
    if len(cs) < 22:
        return 0.0
    ult = cs[-2]["vol"]
    anteriores = [c["vol"] for c in cs[-22:-2] if c["vol"] > 0]
    if not anteriores or ult == 0:
        return 0.0
    media = sum(anteriores) / len(anteriores)
    if media == 0:
        return 0.0
    return ult / media

def ler_contexto():
    global contexto, adx_btc
    cs = candles("BTC-USD")
    if len(cs) < 30:
        print("CONTEXTO sem candles:", len(cs), flush=True)
        return
    adx_btc = calcular_adx(cs)
    hoje = agora_br().date()
    da_sessao = []
    for c in cs:
        momento = datetime.utcfromtimestamp(c["t"])
        momento = momento - timedelta(hours=3)
        if momento.date() == hoje:
            da_sessao.append(c)
    if len(da_sessao) < 7:
        print("CONTEXTO sessao curta:", len(da_sessao), flush=True)
        return
    preco = da_sessao[-1]["close"]
    soma_pv = 0
    soma_v = 0
    for c in da_sessao:
        tipico = (c["high"] + c["low"] + c["close"]) / 3
        soma_pv += tipico * max(c["vol"], 1)
        soma_v += max(c["vol"], 1)
    vwap = soma_pv / soma_v
    fech = [c["close"] for c in cs[-60:]]
    ema9 = ema(fech, 9)
    ema21 = ema(fech, 21)
    if preco > vwap and ema9 > ema21:
        contexto = "ALTA"
    elif preco < vwap and ema9 < ema21:
        contexto = "BAIXA"
    else:
        contexto = "NEUTRO"
    print("CONTEXTO BTC:", contexto,
          "ADX %.0f" % adx_btc, flush=True)

def fmt(v):
    if v >= 1000:
        return "%.0f" % v
    if v >= 10:
        return "%.2f" % v
    if v >= 1:
        return "%.4f" % v
    if v >= 0.01:
        return "%.6f" % v
    return "%.8f" % v

def analisar(ativo):
    if time.time() < pausa_ate:
        return None
    if ativo["nome"] in posicoes:
        return None
    if time.time() < castigo_ate.get(ativo["nome"], 0):
        return None
    if contexto == "NEUTRO":
        return None
    cs = candles(ativo["simbolo"])
    if len(cs) < 30:
        return None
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
            da_sessao.append(c)
    if len(do_dia) < 6 or len(da_sessao) < 7:
        return None
    preco = do_dia[-1]["close"]
    soma_pv = 0
    soma_v = 0
    for c in da_sessao:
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
    if atr * ATR_ALVO / preco * 100 < ALVO_MIN_PCT:
        return None
    ranges = []
    for dia, lista in dias.items():
        if dia == hoje or len(lista) < 10:
            continue
        ranges.append(max(c["high"] for c in lista)
                      - min(c["low"] for c in lista))
    adr = sum(ranges) / len(ranges) if ranges else atr * 20
    max_dia = max(c["high"] for c in do_dia)
    min_dia = min(c["low"] for c in do_dia)
    andou = max_dia - min_dia
    adr_pct = andou / adr * 100 if adr else 100
    abertura = da_sessao[:6]
    max_ab = max(c["high"] for c in abertura)
    min_ab = min(c["low"] for c in abertura)
    if adr_pct > 95:
        return None
    perto = abs(preco - ema9) < atr * 0.8
    esticado = abs(preco - vwap) > atr * ESTICADO
    ult = cs[-2]
    conf_compra = ult["close"] > ult["open"] and ult["close"] > ema9
    conf_venda = ult["close"] < ult["open"] and ult["close"] < ema9
    direcao = None
    gatilho = ""
    if preco > vwap and ema9 > ema21:
        if preco > max_ab and not esticado:
            direcao = "COMPRA"
            gatilho = "Rompeu range da abertura"
        elif perto and conf_compra:
            direcao = "COMPRA"
            gatilho = "Repique confirmado na media de 9"
    if preco < vwap and ema9 < ema21:
        if preco < min_ab and not esticado:
            direcao = "VENDA"
            gatilho = "Perdeu range da abertura"
        elif perto and conf_venda:
            direcao = "VENDA"
            gatilho = "Repique confirmado na media de 9"
    if not direcao:
        return None
    if contexto == "ALTA" and direcao == "VENDA":
        print("BARRADO pelo contexto", ativo["nome"], direcao, flush=True)
        return None
    if contexto == "BAIXA" and direcao == "COMPRA":
        print("BARRADO pelo contexto", ativo["nome"], direcao, flush=True)
        return None
    if max_dia > min_dia:
        pos_range = (preco - min_dia) / (max_dia - min_dia)
    else:
        pos_range = 0.5
    if direcao == "COMPRA" and pos_range > 0.75:
        print("BARRADO no topo", ativo["nome"], round(pos_range, 2), flush=True)
        return None
    if direcao == "VENDA" and pos_range < 0.25:
        print("BARRADO no fundo", ativo["nome"], round(pos_range, 2), flush=True)
        return None
    estrelas = 2
    if adr_pct < 70:
        estrelas += 1
    if abs(ema9 - ema21) > atr * 0.2:
        estrelas += 1
    estrelas = min(estrelas, 5)
    if estrelas < 3:
        return None
    vol_rel = volume_relativo(cs)
    adx = calcular_adx(cs)
    print("SINAL", ativo["nome"], direcao, estrelas, "estrelas",
          "vol %.1fx" % vol_rel, "adx %.0f" % adx, flush=True)
    return {"ativo": ativo, "direcao": direcao, "preco": preco,
            "atr": atr, "gatilho": gatilho,
            "adr_pct": adr_pct, "estrelas": estrelas,
            "pos_range": pos_range, "vol_rel": vol_rel,
            "adx": adx}

def entrar(sinal):
    global ultima_entrada
    ativo = sinal["ativo"]
    nome = ativo["nome"]
    preco = sinal["preco"]
    atr = sinal["atr"]
    direcao = sinal["direcao"]
    with trava:
        if nome in posicoes:
            return
        if time.time() < castigo_ate.get(nome, 0):
            return
        if time.time() < pausa_ate:
            return
        if len(posicoes) >= MAX_POS:
            return
        if contexto == "NEUTRO":
            return
        alinhado = (contexto == "ALTA" and direcao == "COMPRA") or \
                   (contexto == "BAIXA" and direcao == "VENDA")
        if not alinhado:
            return
        if time.time() - ultima_entrada < ESPERA:
            return
        if stats["pnl_dia"] >= META_DIA:
            return
        if stats["pnl_dia"] <= STOP_DIA:
            return
        dist_stop = atr * ATR_STOP
        dist_alvo = atr * ATR_ALVO
        if direcao == "COMPRA":
            stop = preco - dist_stop
            alvo = preco + dist_alvo
        else:
            stop = preco + dist_stop
            alvo = preco - dist_alvo
        posicoes[nome] = {"ativo": ativo, "direcao": direcao,
                          "entrada": preco, "stop": stop,
                          "alvo": alvo, "dist_stop": dist_stop,
                          "dist_alvo": dist_alvo,
                          "periodo": nome_periodo(),
                          "t": time.time(), "lucro": 0.0,
                          "max_favor": 0.0, "max_contra": 0.0,
                          "movel": False,
                          "vol_rel": sinal["vol_rel"],
                          "adx": sinal["adx"],
                          "adx_btc": adx_btc}
        ultima_entrada = time.time()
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
    msg += " Margem $%.0f %dx (posicao $%.0f)\n" % (
        MARGEM, ALAV, POSICAO)
    msg += "💰 Entrada: " + fmt(preco) + "\n"
    msg += "🎯 Alvo +%.2f%%: " % pct_alvo
    msg += fmt(alvo)
    msg += " (+$%.2f bruto / +$%.2f liquido)\n" % (
        POSICAO * pct_alvo / 100,
        POSICAO * pct_alvo / 100 - TAXA)
    msg += "🔴 Stop -%.2f%%: " % pct_stop
    msg += fmt(stop)
    msg += " (-$%.2f bruto / -$%.2f liquido)\n" % (
        POSICAO * pct_stop / 100,
        POSICAO * pct_stop / 100 + TAXA)
    msg += "🛡️ Movel ativa em +%.2f%%, protege +%.2f%%\n" % (
        MOVEL_ATIVA, MOVEL_PISO)
    msg += "🔥 " + sinal["gatilho"] + ", " + lado_vwap + "\n"
    msg += "🧭 Contexto BTC: " + contexto
    msg += " (ADX %.0f)\n" % adx_btc
    msg += "📊 Volume: %.1fx | ADX ativo: %.0f\n" % (
        sinal["vol_rel"], sinal["adx"])
    msg += "📍 Range do dia: %.0f%%" % (sinal["pos_range"] * 100)
    msg += " | ADR: andou %.0f%%" % sinal["adr_pct"]
    msg += " | Confianca: %d/5\n" % sinal["estrelas"]
    msg += LINHA + "\n" + rodape()
    tg(msg)

def checar():
    global stops_seguidos, pausa_ate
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
        favor_pct = andou / pos["entrada"] * 100
        if favor_pct > pos["max_favor"]:
            pos["max_favor"] = favor_pct
        if favor_pct < pos["max_contra"]:
            pos["max_contra"] = favor_pct
        if pos["max_favor"] >= MOVEL_ATIVA:
            piso_pct = max(MOVEL_PISO,
                           pos["max_favor"] - MOVEL_DIST)
            if pos["direcao"] == "COMPRA":
                novo_stop = pos["entrada"] * (1 + piso_pct / 100)
                if novo_stop > pos["stop"]:
                    pos["stop"] = novo_stop
            else:
                novo_stop = pos["entrada"] * (1 - piso_pct / 100)
                if novo_stop < pos["stop"]:
                    pos["stop"] = novo_stop
            if not pos["movel"]:
                pos["movel"] = True
                msg = "🛡️ STOP MOVEL ATIVO - " + nome + "\n"
                msg += "Chegou a %+.2f%% a favor\n" % pos["max_favor"]
                msg += "Pior resultado agora: +%.2f%%" % piso_pct
                msg += " (nao perde mais)"
                tg(msg)
        lucro = POSICAO * andou / pos["entrada"]
        teto = POSICAO * pos["dist_alvo"] / pos["entrada"]
        if pos["movel"]:
            piso_pct = max(MOVEL_PISO,
                           pos["max_favor"] - MOVEL_DIST)
            piso = POSICAO * piso_pct / 100
        else:
            piso = -POSICAO * pos["dist_stop"] / pos["entrada"]
        lucro = max(piso, min(teto, lucro))
        pos["lucro"] = lucro
        motivo = None
        if pos["direcao"] == "COMPRA":
            if preco >= pos["alvo"]:
                motivo = "ALVO BATIDO"
            elif preco <= pos["stop"]:
                motivo = "STOP MOVEL" if pos["movel"] else "STOP"
        else:
            if preco <= pos["alvo"]:
                motivo = "ALVO BATIDO"
            elif preco >= pos["stop"]:
                motivo = "STOP MOVEL" if pos["movel"] else "STOP"
        if motivo is None:
            if time.time() - pos["t"] > TEMPO_MAX:
                motivo = "TEMPO ESGOTADO"
        if motivo:
            duracao = int((time.time() - pos["t"]) / 60)
            pct = andou / pos["entrada"] * 100
            bruto = lucro
            lucro = lucro - TAXA
            pausou = False
            with trava:
                if nome not in posicoes:
                    continue
                stats["fechado"] += lucro
                stats["pnl_dia"] += lucro
                per = periodo[pos["periodo"]]
                per["pnl"] += lucro
                if lucro > 0:
                    stats["wins"] += 1
                    per["w"] += 1
                    stops_seguidos = 0
                else:
                    stats["losses"] += 1
                    per["l"] += 1
                    stops_seguidos += 1
                    castigo_ate[nome] = time.time() + CASTIGO
                    if stops_seguidos >= 3:
                        pausa_ate = time.time() + PAUSA
                        stops_seguidos = 0
                        pausou = True
                del posicoes[nome]
            msg = "🏁 FECHOU - " + nome + "\n"
            msg += LINHA + "\n"
            msg += "🧪 Teste, sem dinheiro\n"
            if lucro >= 0:
                msg += "✅ " + motivo
            else:
                msg += "❌ " + motivo
            msg += " $%+.2f liquido (%+.2f%% no preco, 10x)\n" % (
                lucro, pct)
            msg += "🧾 Bruto $%+.2f - taxa $%.2f\n" % (bruto, TAXA)
            msg += "📐 Chegou a %+.2f%% a favor\n" % pos["max_favor"]
            msg += "📐 Chegou a %+.2f%% contra\n" % pos["max_contra"]
            msg += "📊 Entrada com Volume %.1fx | ADX %.0f" % (
                pos["vol_rel"], pos["adx"])
            msg += " | ADX BTC %.0f\n" % pos["adx_btc"]
            msg += "💰 Entrada: " + fmt(pos["entrada"])
            msg += " -> Saida: " + fmt(preco) + "\n"
            msg += "⏱️ Durou %d minutos | %s\n" % (
                duracao, pos["periodo"])
            if lucro < 0:
                msg += "🚫 " + nome + " de castigo por 30min\n"
            if pausou:
                msg += "😴 3 stops seguidos, pausa de 30min\n"
            if stats["pnl_dia"] >= META_DIA:
                msg += "🎉 META DO DIA BATIDA\n"
            if stats["pnl_dia"] <= STOP_DIA:
                msg += "⛔ STOP DO DIA\n"
            msg += LINHA + "\n" + rodape()
            tg(msg)

def loop_bot():
    global dia_atual, rodizio
    msg = "📈 BOT CRIPTO V5.5 LIGADO\n"
    msg += LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro, so grafico\n"
    msg += "💰 Banca $500 | Margem $50 10x (posicao $500)\n"
    msg += "🎯 Alvo 1.8 pra stop 1, minimo 0.54% (folgado)\n"
    msg += "🛡️ Stop movel: ativa +0.25%, segue 0.18% atras\n"
    msg += "📐 Medindo max favor/contra, volume e ADX\n"
    msg += "✅ Repique so com candle de confirmacao\n"
    msg += "📍 Nao compra topo, nao vende fundo do range\n"
    msg += "🧾 Taxa $0.60 descontada no placar\n"
    msg += "🧭 Contexto BTC, NEUTRO NAO OPERA\n"
    msg += "🦉🌅🌇🌙 Madrugada x manha x tarde x noite\n"
    msg += "🕙 CRIPTO 24H, 45 ativos, max 2"
    tg(msg)
    ciclo = 0
    while True:
        try:
            hoje = agora_br().strftime("%Y-%m-%d")
            if hoje != dia_atual:
                dia_atual = hoje
                stats["pnl_dia"] = 0.0
                for per in periodo.values():
                    per["w"] = 0
                    per["l"] = 0
                    per["pnl"] = 0.0
            checar()
            ciclo += 1
            if ciclo % 2 == 0:
                ler_contexto()
                lote = ATIVOS[rodizio:rodizio + 15]
                if len(lote) < 15:
                    lote += ATIVOS[:15 - len(lote)]
                rodizio = (rodizio + 15) % len(ATIVOS)
                sinais = []
                for ativo in lote:
                    sinal = analisar(ativo)
                    if sinal:
                        sinais.append(sinal)
                sinais.sort(key=lambda x: (-x["estrelas"],
                                           x["adr_pct"]))
                for sinal in sinais:
                    entrar(sinal)
                print("ciclo", agora_br().strftime("%H:%M"),
                      contexto, "ADX %.0f" % adx_btc, flush=True)
        except Exception as e:
            print("Erro geral:", e, flush=True)
        time.sleep(30)

threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
