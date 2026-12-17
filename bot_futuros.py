import time, requests
from collections import deque, defaultdict

BASE = "https://openapi.blofin.com"
CAPITAL = 100.0
MARGEM = 10.0
ALAV = 10
MAX_POS = 3
TAXA = 0.0005  # 0.05% por lado

capital = CAPITAL
posicoes = {}          # inst -> dict
cooldown = {}          # inst -> timestamp liberacao
historico = defaultdict(deque)   # inst -> deque[(ts, preco)]
cache_ctx = {}         # inst -> (ts, contexto)
ultimo_log = {}
placar = {"w": 0, "l": 0, "pnl": 0.0}

def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)

def get(path, params):
    r = requests.get(BASE + path, params=params, timeout=10)
    r.raise_for_status()
    return r.json()["data"]

def candles(inst, bar, limit):
    # BloFin devolve do mais novo pro mais velho; invertemos
    dados = get("/api/v1/market/candles",
                {"instId": inst, "bar": bar, "limit": str(limit)})
    velas = []
    for d in reversed(dados):
        velas.append({"ts": int(d[0]), "o": float(d[1]), "h": float(d[2]),
                      "l": float(d[3]), "c": float(d[4])})
    return velas

def contexto(inst):
    """Suporte/resistencia/ATR/ADR da moeda. Cache 10min."""
    agora = time.time()
    if inst in cache_ctx and agora - cache_ctx[inst][0] < 600:
        return cache_ctx[inst][1]

    h1 = candles(inst, "1H", 100)
    dia = candles(inst, "1D", 16)

    # ATR 1H (14)
    trs = []
    for i in range(1, len(h1)):
        trs.append(max(h1[i]["h"] - h1[i]["l"],
                       abs(h1[i]["h"] - h1[i-1]["c"]),
                       abs(h1[i]["l"] - h1[i-1]["c"])))
    atr = sum(trs[-14:]) / min(14, len(trs))

    # ADR: media do range dos ultimos 14 dias fechados, em %
    ranges = [(d["h"] - d["l"]) / d["o"] * 100 for d in dia[:-1][-14:]]
    adr = sum(ranges) / len(ranges) if ranges else 999
    abertura_dia = dia[-1]["o"] if dia else None

    # Resistencias/suportes: topos/fundos pivot agrupados (0.3%)
    def niveis(pontos):
        grupos = []
        for p in sorted(pontos):
            if grupos and abs(p - grupos[-1][0]) / grupos[-1][0] <= 0.003:
                media, toques = grupos[-1]
                grupos[-1] = ((media * toques + p) / (toques + 1), toques + 1)
            else:
                grupos.append((p, 1))
        return [(preco, t) for preco, t in grupos if t >= 3]

    topos, fundos = [], []
    corpo = h1[:-2]  # ignora as 2 velas mais recentes
    for i in range(2, len(corpo) - 2):
        if corpo[i]["h"] == max(v["h"] for v in corpo[i-2:i+3]):
            topos.append(corpo[i]["h"])
        if corpo[i]["l"] == min(v["l"] for v in corpo[i-2:i+3]):
            fundos.append(corpo[i]["l"])

    ctx = {"atr": atr, "adr": adr, "abertura_dia": abertura_dia,
           "resistencias": niveis(topos), "suportes": niveis(fundos)}
    cache_ctx[inst] = (agora, ctx)
    return ctx

def aprova(inst, preco, v24):
    """Retorna (ok, motivo, stop_pct, info)"""
    if time.time() < cooldown.get(inst, 0):
        return False, "cooldown", None, ""
    if v24 <= 0:
        return False, f"24h {v24:+.2f}% (moeda fraca no dia)", None, ""

    ctx = contexto(inst)

    # ADR: ja andou quase tudo hoje?
    if ctx["abertura_dia"]:
        andou = (preco - ctx["abertura_dia"]) / ctx["abertura_dia"] * 100
        if andou > 0.8 * ctx["adr"]:
            return False, f"ADR gasto: andou {andou:.2f}% de {ctx['adr']:.2f}%", None, ""

    # Resistencia logo acima = teto, nao entra
    acima = [(p, t) for p, t in ctx["resistencias"] if p > preco * 1.001]
    rompimento = any(preco * 0.993 <= p <= preco for p, t in ctx["resistencias"])
    if acima:
        p, toques = min(acima)
        dist = (p - preco) / preco * 100
        if dist < 2.0:
            return False, f"resistencia a {dist:.2f}% ({toques} toques)", None, ""

    # Stop pelo ATR da moeda, entre 0.8% e 1.8%
    atr_pct = ctx["atr"] / preco * 100
    stop_pct = max(0.8, min(1.8, 0.7 * atr_pct))
    info = f"ATR {atr_pct:.2f}% ADR {ctx['adr']:.2f}%" + (" ROMPIMENTO" if rompimento else "")
    return True, "ok", stop_pct, info

def variacao(inst, segundos, preco):
    hist = historico[inst]
    alvo = time.time() - segundos
    antigo = None
    for ts, p in hist:
        if ts <= alvo:
            antigo = p
        else:
            break
    if antigo is None:
        return None
    return (preco - antigo) / antigo * 100

def fechar(inst, preco, motivo):
    pos = posicoes.pop(inst)
    pct = (preco - pos["entrada"]) / pos["entrada"] * 100
    resto = 0.5 if pos["metade"] else 1.0
    notional = MARGEM * ALAV * resto
    pnl = notional * pct / 100 - notional * TAXA
    total = pos["realizado"] + pnl
    global capital
    capital += total
    placar["pnl"] += total
    placar["w" if total > 0 else "l"] += 1
    if total <= 0:
        cooldown[inst] = time.time() + 3600  # 1h de castigo
    log(f"FECHOU {inst} {motivo} saida {preco} ({pct:+.2f}%) "
        f"PnL ${total:+.2f} | {placar['w']}W x {placar['l']}L "
        f"total ${placar['pnl']:+.2f} capital ${capital:.2f}")

def gerencia(precos):
    for inst in list(posicoes):
        if inst not in precos:
            continue
        preco = precos[inst]
        pos = posicoes[inst]
        pct = (preco - pos["entrada"]) / pos["entrada"] * 100
        pos["topo"] = max(pos["topo"], pct)

        if not pos["metade"] and pct >= pos["alvo"]:
            notional = MARGEM * ALAV * 0.5
            pos["realizado"] = notional * pct / 100 - notional * TAXA * 2
            pos["metade"] = True
            log(f"METADE {inst} +{pct:.2f}% embolsou ${pos['realizado']:+.2f}, stop na entrada")
        elif pos["metade"] and pct <= 0:
            fechar(inst, preco, "stop na entrada")
        elif pos["metade"] and pct <= pos["topo"] - pos["stop"]:
            fechar(inst, preco, "trail")
        elif not pos["metade"] and pct <= -pos["stop"]:
            fechar(inst, preco, "STOP")

def procura(tickers, precos):
    if len(posicoes) >= MAX_POS:
        return
    candidatos = []
    for t in tickers:
        inst = t["instId"]
        if inst in posicoes or not inst.endswith("-USDT"):
            continue
        if float(t.get("volCurrency24h") or 0) < 1_000_000:
            continue
        preco = precos[inst]
        v1 = variacao(inst, 60, preco)
        v3 = variacao(inst, 180, preco)
        v5 = variacao(inst, 300, preco)
        if None in (v1, v3, v5):
            continue
        if v1 >= 0.6 and v3 >= 1.2 and v5 <= 2.0:   # so LONG, sem perseguir esticada
            v24 = (preco - float(t["open24h"])) / float(t["open24h"]) * 100
            candidatos.append((v3, inst, preco, v1, v3, v5, v24))

    for _, inst, preco, v1, v3, v5, v24 in sorted(candidatos, reverse=True)[:5]:
        if len(posicoes) >= MAX_POS:
            break
        try:
            ok, motivo, stop_pct, info = aprova(inst, preco, v24)
        except Exception as e:
            log(f"erro contexto {inst}: {e}")
            continue
        if not ok:
            if time.time() - ultimo_log.get(inst, 0) > 300:
                ultimo_log[inst] = time.time()
                log(f"RECUSOU {inst} arranque {v1:+.2f}/{v3:+.2f} -> {motivo}")
            continue
        alvo = stop_pct * 1.5
        posicoes[inst] = {"entrada": preco, "stop": stop_pct, "alvo": alvo,
                          "metade": False, "realizado": 0.0, "topo": 0.0}
        log(f"ENTROU LONG {inst} a {preco} | 1m {v1:+.2f}% 3m {v3:+.2f}% "
            f"5m {v5:+.2f}% 24h {v24:+.2f}% | stop -{stop_pct:.2f}% alvo +{alvo:.2f}% | {info}")

log("Arranque 2.0 ligado. Aquecendo historico (5min)...")
while True:
    try:
        tickers = get("/api/v1/market/tickers", {"instType": "SWAP"})
        agora = time.time()
        precos = {}
        for t in tickers:
            inst, preco = t["instId"], float(t["last"])
            precos[inst] = preco
            historico[inst].append((agora, preco))
            while historico[inst] and historico[inst][0][0] < agora - 360:
                historico[inst].popleft()
        gerencia(precos)
        procura(tickers, precos)
    except Exception as e:
        log(f"erro no loop: {e}")
    time.sleep(15)
