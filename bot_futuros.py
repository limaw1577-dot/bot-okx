# BOT PACIENTE - BANCA $30 - 6x $5 - ESTILO SNIPER
import time
import os
import requests
import threading
from flask import Flask

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

def enviar_telegram(msg):
    print(msg)
    if not TELEGRAM_TOKEN or not CHAT_ID:
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
    except Exception as e:
        print(f"Erro Telegram: {e}")

app = Flask(__name__)

@app.route('/')
def home():
    return "BOT PACIENTE RODANDO"

# ===== CONFIG =====
BANCA         = 30.0
ENTRADA       = 5.0
MAX_GEMAS     = 6
FDV_MIN       = 15000
FDV_MAX       = 800000
STOP_LOSS     = -25
TRAVA_LIGA    = 30
TRAVA_ATRAS   = 20     # persegue topo 20% atras
TEMPO_MAX_MIN = 180
INTERVALO     = 60
RESUMO_CADA   = 300

HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
LINHA = "━━━━━━━━━━━━━━"

posicoes = {}
vistos = {}
wins = losses = 0
fechado = 0.0
ultimo_resumo = 0

def get_json(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print(f"Erro http: {e}")
    return None

def perfis():
    d = get_json("https://api.dexscreener.com/token-profiles/latest/v1")
    if not d:
        return []
    return [x["tokenAddress"] for x in d
            if x.get("chainId") == "solana" and x.get("tokenAddress")]

def melhor_par(mint):
    d = get_json(f"https://api.dexscreener.com/latest/dex/tokens/{mint}")
    if not d or not d.get("pairs"):
        return None
    pares = [p for p in d["pairs"] if p.get("chainId") == "solana"]
    if not pares:
        return None
    return max(pares, key=lambda p: (p.get("liquidity") or {}).get("usd") or 0)

def num(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0

def livre():
    return BANCA + fechado - len(posicoes) * ENTRADA

def acerto_txt():
    total = wins + losses
    if total == 0:
        return "--"
    return f"{wins / total * 100:.0f}%"

def rodape():
    return (f"🎯 Gemas: {len(posicoes)}/{MAX_GEMAS}\n"
            f"💰 Livre: ${livre():.1f}\n"
            f"⚽ {wins}W x {losses}L PnL ${fechado:+.1f} | Acerto {acerto_txt()}")

def analisar(mint):
    p = melhor_par(mint)
    if not p:
        return
    criado = p.get("pairCreatedAt")
    if not criado:
        return
    idade = (time.time() * 1000 - criado) / 60000
    nome = (p.get("baseToken") or {}).get("symbol", "?")
    fdv = num(p.get("fdv"))
    tx = (p.get("txns") or {}).get("h1") or {}
    compras, vendas = int(tx.get("buys") or 0), int(tx.get("sells") or 0)
    var1h = num((p.get("priceChange") or {}).get("h1"))
    preco = num(p.get("priceUsd"))

    print(f"{nome} {idade:.0f}min FDV ${fdv:,.0f} {compras}x{vendas} 1h {var1h:+.0f}%")

    if not (FDV_MIN <= fdv <= FDV_MAX):
        return
    if var1h <= 0 or compras <= vendas:
        return
    if preco <= 0 or len(posicoes) >= MAX_GEMAS or livre() < ENTRADA:
        return

    posicoes[mint] = {"nome": nome, "entrada": preco, "t": time.time(),
                      "topo": 0.0, "var": 0.0}
    enviar_telegram(
        f"🎯 PACIENTE ENTROU - {nome}/SOL\n"
        f"{LINHA}\n"
        f"🧪 Teste, sem dinheiro\n"
        f"👶 Idade: {idade:.0f}min\n"
        f"💰 Market cap entrada: ${fdv:,.0f} | Margem ${ENTRADA:.1f}\n"
        f"🚀 Sem teto: +{TRAVA_LIGA}% trava, persegue topo {TRAVA_ATRAS}% atras\n"
        f"🔴 Stop {STOP_LOSS}%\n"
        f"📄 CA: {mint}\n"
        f"🟢 COMPRAR: https://jup.ag/swap/SOL-{mint}\n"
        f"🔗 Pump: https://pump.fun/coin/{mint}\n"
        f"\n{rodape()}"
    )

def checar_posicoes():
    global wins, losses, fechado
    for mint in list(posicoes):
        pos = posicoes[mint]
        p = melhor_par(mint)
        if not p:
            continue
        preco = num(p.get("priceUsd"))
        if preco <= 0:
            continue
        var = (preco / pos["entrada"] - 1) * 100
        pos["var"] = var
        if var > pos["topo"]:
            pos["topo"] = var
        idade_pos = (time.time() - pos["t"]) / 60

        motivo = None
        if var <= STOP_LOSS:
            motivo = "Stop"
        elif pos["topo"] >= TRAVA_LIGA and var <= pos["topo"] * (1 - TRAVA_ATRAS / 100):
            motivo = "Trava"
        elif idade_pos >= TEMPO_MAX_MIN:
            motivo = "Tempo"

        if motivo:
            lucro = ENTRADA * var / 100
            fechado += lucro
            if var > 0:
                wins += 1
            else:
                losses += 1
            del posicoes[mint]
            vistos[mint] = time.time() + 3600
            enviar_telegram(
                f"🎯 PACIENTE SAIU - {pos['nome']}/SOL\n"
                f"{LINHA}\n"
                f"🧪 Teste, sem dinheiro\n"
                f"{'✅ GANHO' if lucro >= 0 else '❌ PERDA'} ${lucro:+.2f} ({var:+.0f}%) | {motivo}\n"
                f"🎯 Acerto {acerto_txt()} ({wins}W x {losses}L)\n"
                f"📄 CA: {mint}\n"
                f"🔴 VENDER: https://jup.ag/swap/{mint}-SOL\n"
                f"\n{rodape()}"
            )

def placar():
    if not posicoes and wins + losses == 0:
        return
    linhas = [f"🎯 PLACAR PACIENTE", LINHA]
    aberto = 0.0
    for pos in posicoes.values():
        lucro = ENTRADA * pos["var"] / 100
        aberto += lucro
        linhas.append(f"{pos['nome']} {pos['var']:+.0f}% (${lucro:+.2
