import os, time, requests
from datetime import datetime, timezone, timedelta

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
BASE = "https://www.okx.com"

CAPITAL = 100.0
MAX_POS = 6
MARGEM = 15.0
ALAV = 10
RESERVA = CAPITAL - MAX_POS * MARGEM   # 10

pos = {}          # inst -> dict
hist = {}         # inst -> [(ts, preco)]
vol_hist = {}     # inst -> [(ts, vol24_acumulado)]
cooldown = {}     # inst -> ts libera
ultima_tentativa = {}
placar = {"w": 0, "l": 0, "pnl": 0.0, "ganhos": 0.0, "perdas": 0.0}
inicio = time.time()

def num(x):
    try: return float(x)
    except: return 0.0

def agora():
    return datetime.now(timezone(timedelta(hours=-3))).strftime("%H:%M")

def contador():
    abertas = len(pos)
    livres = MAX_POS - abertas
    return (f"📦 Posições: {abertas}/{MAX_POS} | vagas livres: {livres}\n"
            f"💵 Capital livre: ${livres * MARGEM:.2f} | reserva: ${RESERVA:.2f}")

def tg(msg):
    print(msg.replace("\n", " | "), flush=True)
    if TOKEN and CHAT:
        try:
            requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                          json={"chat_id": CHAT, "text": msg}, timeout=10)
        except Exception as e:
            print("telegram erro", e, flush=True)

def get(path, params):
    try:
        r = requests.get(BASE + path, params=params, timeout=10)
        return r.json().get("data", [])
    except Exception as e:
        print("api erro", e, flush=True)
        return []

def tickers():
    dados = get("/api/v5/market/tickers", {"instType": "SWAP"})
    mapa = {}
    for t in dados:
        inst = t.get("instId", "")
        if not inst.endswith("-USDT-SWAP"):
            continue
        inst = inst.replace("-SWAP", "")
        preco = num(t.get("last")); bid = num(t.get("bidPx")); ask = num(t.get("askPx"))
        if preco <= 0:
            continue
        # CONSERTO 1 e 2: posicao aberta nunca e filtrada
        if inst not in pos and bid > 0 and ask > 0 and (ask - bid) / bid * 100 > 0.3:
            continue
        vol24 = num(t.get("volCcy24h")) * preco
        if inst not in pos and vol24 < 500000:
            continue
        mapa[inst] = {"preco": preco, "vol24": vol24,
                      "open24": num(t.get("open24h"))}
    return mapa

def candles(inst, bar="15m", limite=100):
    dados = get("/api/v5/market/candles",
                {"instId": inst + "-SWAP", "bar": bar, "limit": str(limite)})
    velas = []
    for c in reversed(dados):
        velas.append({"o": num(c[1]), "h": num(c[2]), "l": num(c[3]),
                      "c": num(c[4]), "v": num(c[5]) * num(c[4])})
    return velas

def rsi(fech, periodo=14):
    if len(fech) < periodo + 1: return 50.0
    ganhos = perdas = 0.0
    for i in range(-periodo, 0):
        d = fech[i] - fech[i - 1]
        if d > 0: ganhos += d
        else: perdas -= d
    if perdas == 0: return 100.0
    return 100 - 100 / (1 + (ganhos / periodo) / (perdas / periodo))

def adx(velas, periodo=14):
    if len(velas) < periodo * 2: return 0.0
    trs, pdms, mdms = [], [], []
    for i in range(1, len(velas)):
        h, l, pc = velas[i]["h"], velas[i]["l"], velas[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        up = h - velas[i - 1]["h"]; down = velas[i - 1]["l"] - l
        pdms.append(up if up > down and up > 0 else 0)
        mdms.append(down if down > up and down > 0 else 0)
    def suaviza(x):
        s = sum(x[:periodo])
        for v in x[periodo:]:
            s = s - s / periodo + v
        return s
    tr, pdm, mdm = suaviza(trs), suaviza(pdms), suaviza(mdms)
    if tr == 0: return 0.0
    pdi, mdi = 100 * pdm / tr, 100 * mdm / tr
    if pdi + mdi == 0: return 0.0
    return 100 * abs(pdi - mdi) / (pdi + mdi)

def confirma(inst, preco):
    velas = candles(inst, "15m", 100)
    if len(velas) < 30: return None
    fech = [v["c"] for v in velas]
    ultimas4h = velas[-17:-1]
    topo = max(v["h"] for v in ultimas4h)
    fundo = min(v["l"] for v in ultimas4h)
    faixa = (topo - fundo) / fundo * 100 if fundo else 99
    vol_atual = velas[-1]["v"]
    vol_medio = sum(v["v"] for v in velas[-21:-1]) / 20
    volx = vol_atual / vol_medio if vol_medio else 0
    # CONSERTO 3: volume obrigatorio
    if volx < 2.0:
        print(f"{inst} BLOQUEADO sem volume volx {volx:.1f}", flush=True)
        return None
    ma21 = sum(fech[-21:]) / 21
    r = rsi(fech)
    a = adx(velas)
    media20 = sum(fech[-20:]) / 20
    desvio = (sum((x - media20) ** 2 for x in fech[-20:]) / 20) ** 0.5
    largura = (4 * desvio) / media20 * 100 if media20 else 99
    pontos = 0
    if faixa <= 6: pontos += 1
    if volx >= 2: pontos += 1
    if preco > ma21: pontos += 1
    if 55 <= r <= 80: pontos += 1
    if a >= 25: pontos += 1
    if largura <= 8: pontos += 1
    print(f"{inst} pontos {pontos}/6 faixa {faixa:.1f}% vol {volx:.1f}x "
          f"RSI {r:.0f} ADX {a:.0f}", flush=True)
    if pontos >= 4 and preco > topo:
        return {"faixa": faixa, "volx": volx, "rsi": r, "adx": a, "pontos": pontos}
    return None

def abre(inst, preco, motivo, extra=""):
    pos[inst] = {"entrada": preco, "stop": preco * 0.97,
                 "parcial_feita": False, "restante": 1.0, "pnl_parcial": 0.0}
    tg(f"🟢 ABERTURA {inst} {agora()}\n{motivo} {extra}\n"
       f"Entrada ${preco:.6g} | margem ${MARGEM:.0f} {ALAV}x\n"
       f"Parcial +5% em ${preco * 1.05:.6g} | stop -3% em ${preco * 0.97:.6g}\n"
       + contador())

def fecha(inst, preco, motivo):
    p = pos.pop(inst)
    var = (preco / p["entrada"] - 1) * 100
    pnl = p["pnl_parcial"] + MARGEM * ALAV * p["restante"] * var / 100
    placar["pnl"] += pnl
    if pnl >= 0:
        placar["w"] += 1; placar["ganhos"] += pnl
    else:
        placar["l"] += 1; placar["perdas"] -= pnl
        cooldown[inst] = time.time() + 2 * 3600
    pf = placar["ganhos"] / placar["perdas"] if placar["perdas"] else 0
    emoji = "✅" if pnl >= 0 else "🛑"
    tg(f"{emoji} FECHAMENTO {inst} {agora()}\n{motivo} | variação {var:+.2f}%\n"
       f"PnL da posição: ${pnl:+.2f}\n"
       f"🏆 Placar: {placar['w']}W x {placar['l']}L | PnL total ${placar['pnl']:+.2f} | PF {pf:.2f}\n"
       + contador())

def verifica(mapa):
    for inst in list(pos.keys()):
        if inst not in mapa:
            continue
        preco = mapa[inst]["preco"]
        p = pos[inst]
        var = (preco / p["entrada"] - 1) * 100
        print(f"CHECK {inst} {var:+.2f}%", flush=True)
        if not p["parcial_feita"] and var >= 5:
            p["parcial_feita"] = True
            p["restante"] = 0.7
            p["pnl_parcial"] = MARGEM * ALAV * 0.3 * var / 100
            p["stop"] = p["entrada"]
            tg(f"💰 PARCIAL {inst} {agora()}\nVendeu 30% a {var:+.2f}% "
               f"(${p['pnl_parcial']:+.2f}), stop subiu pra entrada\n" + contador())
        if p["parcial_feita"]:
            velas = candles(inst, "15m", 10)
            if len(velas) >= 5:
                fundo = min(v["l"] for v in velas[-5:-1])
                if fundo > p["stop"]:
                    p["stop"] = fundo
        if preco <= p["stop"]:
            fecha(inst, preco, "Stop/trailing atingido")

def baleia(inst, dados, ts):
    vh = vol_hist.setdefault(inst, [])
    vh.append((ts, dados["vol24"]))
    while vh and ts - vh[0][0] > 15 * 60:
        vh.pop(0)
    if ts - inicio < 10 * 60 or len(vh) < 10:
        return False
    # volume do ultimo minuto x media dos minutos anteriores
    def vol_entre(t0, t1):
        pontos = [v for t, v in vh if t0 <= t <= t1]
        return (max(pontos) - min(pontos)) if len(pontos) >= 2 else 0
    vol_1m = vol_entre(ts - 60, ts)
    vol_base = vol_entre(ts - 11 * 60, ts - 60) / 10
    h = hist.get(inst, [])
    if not h or vol_base <= 0:
        return False
    preco_1m_atras = min(h, key=lambda x: abs(x[0] - (ts - 60)))[1]
    subiu = (dados["preco"] / preco_1m_atras - 1) * 100
    subiu_dia = (dados["preco"] / dados["open24"] - 1) * 100 if dados["open24"] else 0
    if vol_1m >= 4 * vol_base and vol_1m >= 30000 and subiu >= 0.8 and subiu_dia < 30:
        abre(inst, dados["preco"], "🐋 BALEIA",
             f"vol {vol_1m / vol_base:.1f}x | ${vol_1m:,.0f} no minuto | +{subiu:.2f}%")
        return True
    return False

tg(f"🤖 BOT LIGADO {agora()}\nCapital teste ${CAPITAL:.0f} | "
   f"{MAX_POS} posições de ${MARGEM:.0f} {ALAV}x\n" + contador())

while True:
    try:
        ts = time.time()
        mapa = tickers()
        verifica(mapa)
        despertados = 0
        for inst, dados in mapa.items():
            h = hist.setdefault(inst, [])
            h.append((ts, dados["preco"]))
            while h and ts - h[0][0] > 16 * 60:
                h.pop(0)
            if inst in pos or len(pos) >= MAX_POS:
                continue
            if cooldown.get(inst, 0) > ts:
                continue
            if baleia(inst, dados, ts):
                continue
            if len(h) < 20 or ts - h[0][0] < 14 * 60:
                continue
            preco_15m = min(h, key=lambda x: abs(x[0] - (ts - 15 * 60)))[1]
            if (dados["preco"] / preco_15m - 1) * 100 < 1.2:
                continue
            despertados += 1
            if ts - ultima_tentativa.get(inst, 0) < 5 * 60:
                continue
            ultima_tentativa[inst] = ts
            info = confirma(inst, dados["preco"])
            if info:
                abre(inst, dados["preco"], "🧱 ROMPIMENTO",
                     f"{info['pontos']}/6 | faixa {info['faixa']:.1f}% | "
                     f"vol {info['volx']:.1f}x | RSI {info['rsi']:.0f} | ADX {info['adx']:.0f}")
        print(f"tickers {len(mapa)} despertados {despertados} posicoes {len(pos)}",
              flush=True)
    except Exception as e:
        print("erro loop", e, flush=True)
    time.sleep(30)
