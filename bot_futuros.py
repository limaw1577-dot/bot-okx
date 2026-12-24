import time, requests
from datetime import datetime, timezone

# ===== CONFIG =====
ENTRADA_USD   = 5.0
IDADE_MIN_MIN = 10      # não entra em recém-nascida
IDADE_MAX_MIN = 90      # nem em velha demais
FDV_MIN       = 15000
FDV_MAX       = 400000
LIQ_MIN       = 8000
VOL1H_MIN     = 5000
COMPRAS_MIN   = 30
VAR1H_MIN     = -10     # não pega caindo forte
VAR1H_MAX     = 120     # nem já explodida
TAKE_PROFIT   = 60      # %
STOP_LOSS     = -30     # %
TEMPO_MAX_MIN = 90
MAX_POSICOES  = 3
INTERVALO     = 60

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0"})

posicoes = {}   # mint -> dict
vistos = {}     # mint -> timestamp última análise
wins = losses = 0
lucro_total = 0.0

def get(url):
    try:
        r = S.get(url, timeout=15)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print("erro http:", e)
    return None

def perfis():
    d = get("https://api.dexscreener.com/token-profiles/latest/v1")
    if not d:
        return []
    return [x["tokenAddress"] for x in d
            if x.get("chainId") == "solana" and x.get("tokenAddress")]

def melhor_par(mint):
    d = get(f"https://api.dexscreener.com/latest/dex/tokens/{mint}")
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
    liq = num((p.get("liquidity") or {}).get("usd"))
    vol1h = num((p.get("volume") or {}).get("h1"))
    tx = (p.get("txns") or {}).get("h1") or {}
    compras, vendas = int(tx.get("buys") or 0), int(tx.get("sells") or 0)
    var1h = num((p.get("priceChange") or {}).get("h1"))
    preco = num(p.get("priceUsd"))

    print(f"{nome} {idade:.0f}min FDV ${fdv:,.0f} liq ${liq:,.0f} "
          f"vol1h ${vol1h:,.0f} {compras}x{vendas} 1h {var1h:+.0f}%")

    if not (IDADE_MIN_MIN <= idade <= IDADE_MAX_MIN):
        return
    if not (FDV_MIN <= fdv <= FDV_MAX):
        return
    if liq < LIQ_MIN or vol1h < VOL1H_MIN:
        return
    if compras < COMPRAS_MIN or compras <= vendas:
        return
    if not (VAR1H_MIN <= var1h <= VAR1H_MAX):
        return
    if preco <= 0 or len(posicoes) >= MAX_POSICOES:
        return

    posicoes[mint] = {"nome": nome, "entrada": preco, "t": time.time()}
    print(f">>> ENTROU {nome} a ${preco:.8f} com ${ENTRADA_USD:.0f}")

def checar_posicoes():
    global wins, losses, lucro_total
    for mint in list(posicoes):
        pos = posicoes[mint]
        p = melhor_par(mint)
        if not p:
            continue
        preco = num(p.get("priceUsd"))
        if preco <= 0:
            continue
        var = (preco / pos["entrada"] - 1) * 100
        idade_pos = (time.time() - pos["t"]) / 60
        print(f"posicao {pos['nome']} {var:+.1f}% ({idade_pos:.0f}min)")

        motivo = None
        if var >= TAKE_PROFIT:
            motivo = "TAKE"
        elif var <= STOP_LOSS:
            motivo = "STOP"
        elif idade_pos >= TEMPO_MAX_MIN:
            motivo = "TEMPO"

        if motivo:
            lucro = ENTRADA_USD * var / 100
            lucro_total += lucro
            if var > 0:
                wins += 1
            else:
                losses += 1
            print(f"<<< SAIU {pos['nome']} {motivo} {var:+.1f}% "
                  f"lucro ${lucro:+.2f} | {wins}W x {losses}L | total ${lucro_total:+.2f}")
            del posicoes[mint]
            vistos[mint] = time.time() + 3600  # cooldown 1h

print("bot paciente de perfil ligado")
while True:
    try:
        checar_posicoes()
        agora = time.time()
        candidatos = [m for m in perfis()
                      if m not in posicoes and vistos.get(m, 0) < agora - 300]
        print(f"perfis novos pra analisar: {len(candidatos)} | posicoes: {len(posicoes)}")
        for mint in candidatos[:25]:
            vistos[mint] = agora
            analisar(mint)
            time.sleep(1)
    except Exception as e:
        print("erro no loop:", e)
    time.sleep(INTERVALO)
