# ROBO PAPER TRADING V2 - FOLGADO - SÓ TESTE, SEM DINHEIRO REAL
import requests, time, os
from datetime import datetime

# ========== TRAVAS FOLGADAS - V2 ==========
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

MAX_COMPRA = 10.0        # NÃO MUDA: só $10 por compra
MAX_POR_DIA = 5          # FOLGADO: 5 compras por dia
TAKE_PROFIT = 0.30       # FOLGADO: se subir 30%, vende
STOP_LOSS = -0.20        # FOLGADO: se cair 20%, vende
TEMPO_MAX_MIN = 15       # FOLGADO: se passar 15 min, vende
MIN_VOLUME_1H = 50000    # FOLGADO: volume mínimo $50K
MIN_COMPRADORES = 150    # FOLGADO: 150 compradores
MIN_LIQUIDEZ = 10000     # FOLGADO: liquidez mínima $10K
# ===========================================

compras_hoje = 0
ultimo_dia = datetime.now().day
posicao = None
compradas_hoje = set()

def manda_telegram(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
    except Exception as e:
        print("Erro telegram:", e)

def busca_moedas():
    try:
        url = "https://api.dexscreener.com/latest/dex/search?q=SOL"
        r = requests.get(url, timeout=15).json()
        return r.get("pairs", [])[:50]
    except:
        return []

def passa_filtro(pair):
    try:
        vol = float(pair.get("volume", {}).get("h1", 0))
        liq = float(pair.get("liquidity", {}).get("usd", 0))
        compradores = int(pair.get("txns", {}).get("h1", {}).get("buys", 0))
        mint = pair["baseToken"]["address"]
        idade_min = (time.time() - pair.get("pairCreatedAt", 0)/1000) / 60
        if mint in compradas_hoje: return False
        if vol < MIN_VOLUME_1H: return False
        if liq < MIN_LIQUIDEZ: return False
        if compradores < MIN_COMPRADORES: return False
        if idade_min < 1 or idade_min > 120: return False
        return True
    except:
        return False

def preco_atual(mint):
    try:
        url = f"https://api.dexscreener.com/latest/dex/tokens/{mint}"
        r = requests.get(url, timeout=10).json()
        return float(r["pairs"][0]["priceUsd"])
    except:
        return None

manda_telegram("🤖 ROBÔ DE MENTIRINHA V2 - FOLGADO LIGADO\nSó teste, sem dinheiro real\nTravas: $10 / 5 por dia / +30% / -20% / 15min / Vol $50K / 150 compradores")

while True:
    hoje = datetime.now().day
    if hoje != ultimo_dia:
        compras_hoje = 0
        compradas_hoje = set()
        ultimo_dia = hoje

    if posicao is None:
        if compras_hoje >= MAX_POR_DIA:
            print("Já fez 5 hoje, dormindo...")
            time.sleep(300)
            continue

        for pair in busca_moedas():
            if passa_filtro(pair):
                preco = float(pair["priceUsd"])
                mint = pair["baseToken"]["address"]
                posicao = {
                    "nome": pair["baseToken"]["symbol"],
                    "mint": mint,
                    "preco_entrada": preco,
                    "tempo": time.time(),
                    "valor": MAX_COMPRA
                }
                compradas_hoje.add(mint)
                compras_hoje += 1
                manda_telegram(f"🟢 COMPREI (TESTE) #{compras_hoje}/5\nMoeda: {posicao['nome']}\nPreço: ${preco:.8f}\nValor: ${MAX_COMPRA}\nMeta: +30% vende, -20% vende, 15min vende.")
                break
        time.sleep(60)

    else:
        preco_now = preco_atual(posicao["mint"])
        if preco_now is None:
            time.sleep(30)
            continue

        lucro_pct = (preco_now - posicao["preco_entrada"]) / posicao["preco_entrada"]
        tempo_min = (time.time() - posicao["tempo"]) / 60
        motivo = None

        if lucro_pct >= TAKE_PROFIT: motivo = f"TAKE PROFIT +{lucro_pct*100:.1f}%"
        elif lucro_pct <= STOP_LOSS: motivo = f"STOP LOSS {lucro_pct*100:.1f}%"
        elif tempo_min >= TEMPO_MAX_MIN: motivo = f"TEMPO 15min - lucro {lucro_pct*100:.1f}%"

        if motivo:
            valor_final = MAX_COMPRA * (1 + lucro_pct)
            manda_telegram(f"🔴 VENDI (TESTE)\nMoeda: {posicao['nome']}\nMotivo: {motivo}\nEntrada: ${posicao['preco_entrada']:.8f}\nSaída: ${preco_now:.8f}\nComeçou: ${MAX_COMPRA} -> Terminou: ${valor_final:.2f}\nLucro: ${valor_final - MAX_COMPRA:.2f}")
            posicao = None

        time.sleep(30)
