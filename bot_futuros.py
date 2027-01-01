# BOT CRIPTO V5.5.1 - BANCA $50, MARGEM $10, SEM META, STOP DIA -$4, 24H
# V5.5: contexto BTC 15m, so opera tendencia forte (30m confirma)
# V5.5.1: prints com flush pra aparecer no log do Render
# V5.4: zero a zero = empate, nao conta como stop
import time
import os
import requests
import threading
from datetime import datetime, timedelta
from flask import Flask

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

BANCA = 50.0
MARGEM = 10.0
ALAV = 10
POSICAO = MARGEM * ALAV   # $100: 10x ganho, 10x perda
TAXA = 0.12               # ida + volta sobre $100
MAX_POS = 2
STOP_DIA = -4.0           # so para se perder $4 no dia
ESPERA = 300
CASTIGO = 1800
ATR_STOP = 1.25
ATR_ALVO = 2.25           # 1.8x o stop
ALVO_MIN_PCT = 0.35
ESTICADO = 1.5
PAUSA = 1800
TEMPO_MAX = 5400
MOVEL_ATIVA = 0.25        # ativa com +0.25% a favor
MOVEL_DIST = 0.18         # segue 0.18% atras do maximo
MOVEL_PISO = 0.12         # minimo garantido, cobre a taxa
# --- V5.5: filtro de tendencia forte no BTC 15m ---
SEP_MIN = 0.06    # separacao minima EMA9 x EMA21 no 15m (%)
INCL_MIN = 0.04   # inclinacao minima da EMA9 em 4 velas 15m (%)
LINHA = "━━━━━━━━━━━━━━"
HEAD = {"User-Agent": "Mozilla/5.0"}

CRIPTOS = ["BTC", "ETH", "XRP", "SOL", "BNB", "DOGE",
           "ADA", "TRX", "LINK", "AVAX", "XLM", "SUI",
           "HBAR", "LTC", "BCH", "DOT", "UNI", "NEAR",
           "ICP", "ETC", "AAVE", "ATOM", "FIL", "ARB",
           "OP", "INJ", "APT", "TON", "PEPE", "SHIB"]
ESPECIAIS = {"SUI": "SUI20947-USD",
             "PEPE": "PEPE24478-USD",
             "TON": "TON11419-USD",
             "APT": "APT21794-USD"}
ATIVOS = []
for moeda in CRIPTOS:
    simbolo = ESPECIAIS.get(moeda, moeda + "-USD")
    ATIVOS.append({"nome": moeda, "simbolo": simbolo})

posicoes = {}
castigo_ate = {}
trava = threading.Lock()
stats = {"wins": 0, "losses": 0, "empates": 0,
         "fechado": 0.0, "pnl_dia": 0.0}
periodo = {"MADRUGADA": {"w": 0, "l": 0, "pnl": 0.0},
           "MANHA": {"w": 0, "l": 0, "pnl": 0.0},
           "TARDE": {"w": 0, "l": 0, "pnl": 0.0},
           "NOITE": {"w": 0, "l": 0, "pnl": 0.0}}
ultima_entrada = 0
dia_atual = ""
rodizio = 0
stops_seguidos = 0
pausa_ate = 0
contexto = "NEUTRO"   # contexto do mercado pelo BTC 15m
contexto_forca = ""   # texto com separacao e inclinacao

def agora_br():
    return datetime.utcnow() - timedelta(hours=3)

def no_fluxo():
    return True   # 24h, sem trava de horario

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
    txt += "⚽ %dW x %dL x %dE | Acerto %s" % (
        stats["wins"], stats["losses"], stats["empates"], acerto)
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

def ema_serie(valores, periodo_ema):
    k = 2 / (periodo_ema + 1)
    serie = [valores[0]]
    for v in valores[1:]:
        serie.append(v * k + serie[-1] * (1 - k))
    return serie

def agregar(cs, segundos):
    # junta candles de 5m em candles maiores (900=15m, 1800=30m)
    baldes = {}
    ordem = []
    for c in cs:
        chave = c["t"] // segundos
        if chave not in baldes:
            baldes[chave] = {"t": chave * segundos,
                             "open": c["open"], "high": c["high"],
                             "low": c["low"], "close": c["close"],
                             "vol": c["vol"]}
            ordem.append(chave)
        else:
            b = baldes[chave]
            b["high"] = max(b["high"], c["high"])
            b["low"] = min(b["low"], c["low"])
            b["close"] = c["close"]
            b["vol"] += c["vol"]
    return [baldes[chave] for chave in ordem]

def ler_contexto():
    # V5.5: tendencia forte no BTC 15m, 30m nao pode estar contra
    global contexto, contexto_forca
    cs = candles("BTC-USD")
    if len(cs) < 120:
        print("CONTEXTO: poucos candles", len(cs), flush=True)
        return
    c15 = agregar(cs, 900)
    c30 = agregar(cs, 1800)
    if len(c15) < 40 or len(c30) < 25:
        print("CONTEXTO: poucos candles 15m/30m",
              len(c15), len(c30), flush=True)
        return
    preco = c15[-1]["close"]
    fech15 = [c["close"] for c in c15]
    serie9 = ema_serie(fech15, 9)
    ema9 = serie9[-1]
    ema21 = ema(fech15, 21)
    # separacao entre as medias e inclinacao da EMA9 (4 velas = 1h)
    sep = (ema9 - ema21) / preco * 100
    incl = (serie9[-1] - serie9[-5]) / preco * 100
    fech30 = [c["close"] for c in c30]
    ema9_30 = ema(fech30, 9)
    ema21_30 = ema(fech30, 21)
    if (ema9 > ema21 and sep >= SEP_MIN and incl >= INCL_MIN
            and preco > ema9 and ema9_30 >= ema21_30):
        contexto = "ALTA"
    elif (ema9 < ema21 and sep <= -SEP_MIN and incl <= -INCL_MIN
            and preco < ema9 and ema9_30 <= ema21_30):
        contexto = "BAIXA"
    else:
        contexto = "NEUTRO"   # sem tendencia forte, nao opera
    contexto_forca = "sep %+.2f%%, incl %+.2f%%" % (sep, incl)
    print("CONTEXTO BTC 15m:", contexto, contexto_forca, flush=True)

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
    # NEUTRO nao opera (sem tendencia forte no 15m)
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
    # confirmacao: ultimo candle fechado a favor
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
    # filtro de contexto: so a favor do BTC, neutro fora
    if contexto == "ALTA" and direcao == "VENDA":
        print("BARRADO pelo contexto", ativo["nome"],
              direcao, flush=True)
        return None
    if contexto == "BAIXA" and direcao == "COMPRA":
        print("BARRADO pelo contexto", ativo["nome"],
              direcao, flush=True)
        return None
    # filtro de localizacao: nao compra topo, nao vende fundo
    if max_dia > min_dia:
        pos_range = (preco - min_dia) / (max_dia - min_dia)
    else:
        pos_range = 0.5
    if direcao == "COMPRA" and pos_range > 0.75:
        print("BARRADO no topo", ativo["nome"],
              round(pos_range, 2), flush=True)
        return None
    if direcao == "VENDA" and pos_range < 0.25:
        print("BARRADO no fundo", ativo["nome"],
              round(pos_range, 2), flush=True)
        return None
    estrelas = 2
    if adr_pct < 70:
        estrelas += 1
    if abs(ema9 - ema21) > atr * 0.2:
        estrelas += 1
    estrelas = min(estrelas, 5)
    if estrelas < 3:
        return None
    print("SINAL", ativo["nome"], direcao,
          estrelas, "estrelas", flush=True)
    return {"ativo": ativo, "direcao": direcao, "preco": preco,
            "atr": atr, "gatilho": gatilho,
            "adr_pct": adr_pct, "estrelas": estrelas,
            "pos_range": pos_range}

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
        for p in posicoes.values():
            if p["direcao"] == direcao and not alinhado:
                return   # dobra so a favor do BTC
        if time.time() - ultima_entrada < ESPERA:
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
                          "movel": False}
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
    msg += "🧭 Contexto BTC 15m: " + contexto
    msg += " (" + contexto_forca + ")\n"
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
        # stop movel: protege e persegue o preco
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
        # 10x: lucro sobre a posicao de $100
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
            lucro = lucro - TAXA   # taxa ida + volta
            pausou = False
            with trava:
                if nome not in posicoes:
                    continue
                stats["fechado"] += lucro
                stats["pnl_dia"] += lucro
                per = periodo[pos["periodo"]]
                per["pnl"] += lucro
                if lucro > 0.01:
                    stats["wins"] += 1
                    per["w"] += 1
                    stops_seguidos = 0
                elif lucro < -0.01:
                    stats["losses"] += 1
                    per["l"] += 1
                    stops_seguidos += 1
                    castigo_ate[nome] = time.time() + CASTIGO
                    if stops_seguidos >= 3:
                        pausa_ate = time.time() + PAUSA
                        stops_seguidos = 0
                        pausou = True
                else:
                    # zero a zero: empate, nao e stop
                    stats["empates"] += 1
                    stops_seguidos = 0
                del posicoes[nome]
            msg = "🏁 FECHOU - " + nome + "\n"
            msg += LINHA + "\n"
            msg += "🧪 Teste, sem dinheiro\n"
            if lucro > 0.01:
                msg += "✅ " + motivo
            elif lucro < -0.01:
                msg += "❌ " + motivo
            else:
                msg += "➖ " + motivo + " (zero a zero)"
            msg += " $%+.2f liquido (%+.2f%% no preco, 10x)\n" % (
                lucro, pct)
            msg += "🧾 Bruto $%+.2f - taxa $%.2f\n" % (bruto, TAXA)
            msg += "📐 Chegou a %+.2f%% a favor\n" % pos["max_favor"]
            msg += "📐 Chegou a %+.2f%% contra\n" % pos["max_contra"]
            msg += "💰 Entrada: " + fmt(pos["entrada"])
            msg += " -> Saida: " + fmt(preco) + "\n"
            msg += "⏱️ Durou %d minutos | %s\n" % (
                duracao, pos["periodo"])
            if lucro < -0.01:
                msg += "🚫 " + nome + " de castigo por 30min\n"
            if pausou:
                msg += "😴 3 stops seguidos, pausa de 30min\n"
            if stats["pnl_dia"] <= STOP_DIA:
                msg += "⛔ STOP DO DIA\n"
            msg += LINHA + "\n" + rodape()
            tg(msg)

def loop_bot():
    global dia_atual, rodizio
    msg = "📈 BOT CRIPTO V5.5.1 LIGADO\n"
    msg += LINHA + "\n"
    msg += "🧪 Teste, sem dinheiro, so grafico\n"
    msg += "💰 Banca $50 | Margem $10 10x (posicao $100)\n"
    msg += "🎯 Alvo 1.8 pra stop 1, minimo 0.35%\n"
    msg += "🛡️ Stop movel: ativa +0.25%, segue 0.18% atras\n"
    msg += "➖ Zero a zero = empate, nao conta como stop\n"
    msg += "📐 Medindo maximo a favor E contra\n"
    msg += "✅ Repique so com candle de confirmacao\n"
    msg += "📍 Nao compra topo, nao vende fundo do range\n"
    msg += "🧾 Taxa $0.12 descontada no placar\n"
    msg += "⛔ Sem meta do dia, so stop de -$4\n"
    msg += "🧭 V5.5: Contexto BTC 15m, SO TENDENCIA FORTE\n"
    msg += "💪 Medias separadas + inclinadas, 30m confirma\n"
    msg += "😴 Sem tendencia forte = NEUTRO, nao opera\n"
    msg += "🦉🌅🌇🌙 Madrugada x manha x tarde x noite\n"
    msg += "🕙 CRIPTO 24H, top 30, max 2"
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
                      flush=True)
        except Exception as e:
            print("Erro geral:", e, flush=True)
        time.sleep(30)

threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
