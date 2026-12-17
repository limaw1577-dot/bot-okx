import os, time, threading, requests
from collections import deque

# ================= CONFIGURACAO =================
CAPITAL_INICIAL = 100.0
MARGEM = 10.0
ALAVANCAGEM = 10
NOTIONAL = MARGEM * ALAVANCAGEM
MAX_POSICOES = 3
ARRANQUE_MIN = 1.2
STOP_PCT = -1.0
ALVO_PARCIAL_PCT = 1.5
TRAILING_PCT = 1.0
VOLUME_MIN_24H = 500_000
COOLDOWN_SEG = 300

LONG_24H_MIN, LONG_24H_MAX = -3.0, 25.0
SHORT_24H_MIN, SHORT_24H_MAX = -25.0, 3.0

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
# ================================================

capital_livre = CAPITAL_INICIAL
posicoes = {}
historico = {}
dados24h = {}
ultima_saida = {}
lock = threading.Lock()

stats = {"fechados": 0, "wins": 0, "losses": 0, "alvos": 0,
         "stops": 0, "bloqueados": 0, "pnl_total": 0.0,
         "lucro_bruto": 0.0, "prejuizo_bruto": 0.0}

def hora():
    return time.strftime("%H:%M:%S")

def par(simbolo):
    return simbolo.replace("USDT", "/USDT")

def capital_total():
    return capital_livre + MARGEM * len(posicoes)

def enviar_telegram(texto):
    print(texto)
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("⚠️ Telegram sem token/chat id nas variáveis de ambiente!")
        return
    def _enviar():
        try:
            requests.post(
                f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                json={"chat_id": TELEGRAM_CHAT_ID, "text": texto},
                timeout=10)
        except Exception as e:
            print(f"😵 erro ao enviar pro Telegram: {e}")
    threading.Thread(target=_enviar, daemon=True).start()

def placar_texto():
    f = stats["fechados"]
    if f == 0:
        return f"⚽ PLACAR | 0x0, nenhum trade fechado | 🛡️ bloqueados: {stats['bloqueados']}"
    win_rate = stats["wins"] / f * 100
    pf = (stats["lucro_bruto"] / abs(stats["prejuizo_bruto"])
          if stats["prejuizo_bruto"] != 0 else float("inf"))
    cor = "🟢" if stats["pnl_total"] >= 0 else "🔴"
    return (f"⚽ PLACAR | {stats['wins']}W x {stats['losses']}L "
            f"({win_rate:.1f}% de acerto) em {f} trades\n"
            f"🎯 alvos: {stats['alvos']} | 🛑 stops: {stats['stops']} | "
            f"🛡️ bloqueados: {stats['bloqueados']}\n"
            f"{cor} PnL acumulado: ${stats['pnl_total']:+.2f} "
            f"({stats['pnl_total']/CAPITAL_INICIAL*100:+.2f}%) | "
            f"Profit Factor: {pf:.2f} | capital: ${capital_total():.2f}")

def filtro_tendencia(lado, var24h):
    if lado == "LONG":
        return LONG_24H_MIN <= var24h <= LONG_24H_MAX
    return SHORT_24H_MIN <= var24h <= SHORT_24H_MAX

def fechar(simbolo, preco, motivo):
    global capital_livre
    p = posicoes.pop(simbolo)
    var = (preco / p["entrada"] - 1) * 100
    if p["lado"] == "SHORT":
        var = -var
    pnl = p["pnl_parcial"] + NOTIONAL * p["restante"] * var / 100
    capital_livre += MARGEM + NOTIONAL * p["restante"] * var / 100
    ultima_saida[simbolo] = time.time()

    stats["fechados"] += 1
    stats["pnl_total"] += pnl
    if pnl > 0:
        stats["wins"] += 1
        stats["lucro_bruto"] += pnl
        selo = "✅ WIN"
    else:
        stats["losses"] += 1
        stats["prejuizo_bruto"] += pnl
        selo = "❌ LOSS"
    if motivo == "STOP":
        stats["stops"] += 1

    enviar_telegram(
        f"🏁 FECHAMENTO [{hora()}] | {par(simbolo)} {p['lado']} {selo}\n"
        f"Saída: {var:+.2f}% | topo: {p['topo']:+.2f}% | motivo: {motivo}\n"
        f"PnL: ${pnl:+.2f} | capital: ${capital_total():.2f} | livre: ${capital_livre:.2f}\n\n"
        + placar_texto())

def verificar_posicao(simbolo, preco):
    global capital_livre
    p = posicoes.get(simbolo)
    if not p:
        return
    var = (preco / p["entrada"] - 1) * 100
    if p["lado"] == "SHORT":
        var = -var
    p["topo"] = max(p["topo"], var)

    if not p["parcial_feita"] and var >= ALVO_PARCIAL_PCT:
        p["parcial_feita"] = True
        p["restante"] = 0.5
        p["pnl_parcial"] = NOTIONAL * 0.5 * var / 100
        capital_livre += p["pnl_parcial"]
        stats["alvos"] += 1
        enviar_telegram(
            f"🎯 ALVO BATIDO [{hora()}] | {par(simbolo)} {p['lado']}\n"
            f"50% fechado a {var:+.2f}% | +${p['pnl_parcial']:.2f} no bolso 💰\n"
            f"Resto segue no trailing de {TRAILING_PCT:.1f}% 🏄")

    if not p["parcial_feita"] and var <= STOP_PCT:
        fechar(simbolo, preco, "STOP")
    elif p["parcial_feita"] and var <= max(0.0, p["topo"] - TRAILING_PCT):
        fechar(simbolo, preco, "TRAILING")

def tentar_entrar(simbolo, preco):
    global capital_livre
    if simbolo in posicoes or len(posicoes) >= MAX_POSICOES or capital_livre < MARGEM:
        return
    if time.time() - ultima_saida.get(simbolo, 0) < COOLDOWN_SEG:
        return
    hist = historico.get(simbolo)
    if not hist or len(hist) < 2 or time.time() - hist[0][0] < 55:
        return
    arranque = (preco / hist[0][1] - 1) * 100
    if abs(arranque) < ARRANQUE_MIN:
        return
    lado = "LONG" if arranque > 0 else "SHORT"
    var24h, volume = dados24h.get(simbolo, (None, 0))
    if var24h is None or volume < VOLUME_MIN_24H:
        return

    if not filtro_tendencia(lado, var24h):
        stats["bloqueados"] += 1
        enviar_telegram(
            f"🛡️ SINAL BLOQUEADO [{hora()}] | {par(simbolo)} {lado}\n"
            f"Arranque 1m: {arranque:+.2f}% | mas 24h: {var24h:+.2f}% contra ❌\n"
            f"Filtro barrou, capital protegido. (bloqueados: {stats['bloqueados']})")
        ultima_saida[simbolo] = time.time()
        return

    capital_livre -= MARGEM
    posicoes[simbolo] = {"lado": lado, "entrada": preco, "topo": 0.0,
                         "parcial_feita": False, "restante": 1.0, "pnl_parcial": 0.0}

    if lado == "LONG":
        cabecalho, tendencia = "🟢 SINAL LONG 🐂", "📈"
        stop = preco * (1 + STOP_PCT / 100)
        alvo = preco * (1 + ALVO_PARCIAL_PCT / 100)
    else:
        cabecalho, tendencia = "🔴 SINAL SHORT 🐻", "📉"
        stop = preco * (1 - STOP_PCT / 100)
        alvo = preco * (1 - ALVO_PARCIAL_PCT / 100)

    enviar_telegram(
        f"{cabecalho} [{hora()}] | {par(simbolo)}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Entrada:       {preco:.6g}\n"
        f"🛑 Stop:          {stop:.6g}  ({STOP_PCT:+.1f}% | risco -${NOTIONAL*abs(STOP_PCT)/100:.2f})\n"
        f"🎯 Alvo parcial:  {alvo:.6g}  ({ALVO_PARCIAL_PCT:+.1f}% | fecha 50%)\n"
        f"⚡ Arranque 1m:   {arranque:+.2f}%\n"
        f"{tendencia} Tendência 24h: {var24h:+.2f}% a favor ✅\n"
        f"💰 Margem: ${MARGEM:.0f} | Alavancagem: {ALAVANCAGEM}x | livre: ${capital_livre:.2f}")

def status():
    while True:
        time.sleep(60)
        with lock:
            abertas = ", ".join(f"{par(s)} {p['lado']}" for s, p in posicoes.items()) \
                      or "nenhuma, só observando 👀"
            print(f"📺 AO VIVO [{hora()}] | capital: ${capital_total():.2f} | "
                  f"livre: ${capital_livre:.2f} | em campo ({len(posicoes)}/{MAX_POSICOES}): {abertas}")
            print(placar_texto() + "\n")

threading.Thread(target=status, daemon=True).start()
enviar_telegram(
    "🤖⚽ Robô em campo na BloFin! Modo paper trading, sem ordem real.\n"
    f"Filtro 24h: 🐂 LONG {LONG_24H_MIN:+.0f}% a {LONG_24H_MAX:+.0f}% | "
    f"🐻 SHORT {SHORT_24H_MIN:+.0f}% a {SHORT_24H_MAX:+.0f}%\n"
    "⏳ Aquecendo 1min pra montar o histórico de arranque...")

primeira = True
while True:
    try:
        r = requests.get("https://openapi.blofin.com/api/v1/market/tickers",
                         timeout=10).json()
        with lock:
            for t in r.get("data", []):
                inst = t["instId"]
                if not inst.endswith("-USDT"):
                    continue
                simbolo = inst.replace("-", "")
                preco = float(t["last"])
                abertura = float(t["open24h"])
                if preco == 0 or abertura == 0:
                    continue
                var24h = (preco / abertura - 1) * 100
                volume = float(t["volCurrency24h"]) * preco
                dados24h[simbolo] = (var24h, volume)

                hist = historico.setdefault(simbolo, deque())
                hist.append((time.time(), preco))
                while hist and time.time() - hist[0][0] > 65:
                    hist.popleft()

                verificar_posicao(simbolo, preco)
                tentar_entrar(simbolo, preco)
        if primeira:
            enviar_telegram(f"✅ [{hora()}] BloFin conectada: {len(dados24h)} pares USDT")
            primeira = False
    except Exception as e:
        print(f"😵 [{hora()}] erro na BloFin: {e}")
    time.sleep(2)
