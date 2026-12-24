# BOT INDICE V1 - CONSISTENCIA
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
    return "BOT INDICE RODANDO"

BANCA = 50.0
ENTRADA = 10.0
MAX_POS = 3
META_DIA = 30.0
STOP_DIA = -20.0
INTERVALO = 60
RESUMO_CADA = 600
LINHA = "━━━━━━━━━━━━━━"

ATIVOS = [
    {"nome": "IBOVESPA", "simbolo": "^BVSP"},
    {"nome": "S&P500", "simbolo": "ES=F"},
    {"nome": "DOLAR", "simbolo": "BRL=X"},
]

HEAD = {"User-Agent": "Mozilla/5.0"}
HEAD["Accept"] = "application/json"

posicoes = {}
wins = 0
losses = 0
fechado = 0.0
pnl_dia = 0.0
dia_atual = ""
ultimo_resumo = 0
vies_noticia = 0
bloqueio_ate = 0
manchetes_vistas = set()
trava_thread = threading.Lock()

RUINS = ["guerra", "ataque", "missil", "míssil",
         "invasao", "invasão", "sancao", "sanção",
         "tarifa", "crise", "falencia", "falência",
         "war", "attack", "missile", "invasion"]
BOAS = ["cessar-fogo", "acordo", "corte de juros",
        "estimulo", "estímulo", "ceasefire",
        "rate cut", "stimulus"]
FEEDS = ["https://www.infomoney.com.br/feed/",
         "https://g1.globo.com/rss/g1/economia/"]

def agora_br():
    return datetime.utcnow() - timedelta(hours=3)

def horario_fluxo():
    agora = agora_br()
    if agora.weekday() >= 5:
        return False
    m = agora.hour * 60 + agora.minute
    return (600 <= m <= 720) or (870 <= m <= 990)

def nome_fluxo():
    if agora_br().hour < 13:
        return "Fluxo da manha"
    return "Fluxo da tarde"

def livre():
    return BANCA + fechado - len(posicoes) * ENTRADA

def acerto_txt():
    total = wins + losses
    if total == 0:
        return "--"
    return "%.0f%%" % (wins / total * 100)

def rodape():
    txt = "🧪 Teste | Banca $%.0f" % (BANCA + fechado)
    txt += " | Dia $%+.0f\n" % pnl_dia
    txt += "⚽ %dW x %dL | Acerto %s" % (wins, losses, acerto_txt())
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
            lista.append({
                "t": tempos[i],
                "high": q["high"][i],
                "low": q["low"][i],
                "close": q["close"][i],
                "vol": q["volume"][i] or 0,
            })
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

def analisar_ativo(ativo):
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
    andou = (max(c["high"] for c in
