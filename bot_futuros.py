# BOT PACIENTE - PERFIL DEXSCREENER - COMPLETO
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
        print("Telegram sem token/chat nas variaveis")
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
        print(f"Telegram enviado: {msg[:50]}")
    except Exception as e:
        print(f"Erro Telegram: {e}")

app = Flask(__name__)

@app.route('/')
def home():
    return "BOT PACIENTE RODANDO - PERFIL DEXSCREENER"

# ===== CONFIG =====
ENTRADA_USD   = 5.0
FDV_MIN       = 10000
FDV_MAX       = 500000
LIQ_MIN       = 3000
TAKE_PROFIT   = 60
STOP_LOSS     = -30
TEMPO_MAX_MIN = 90
MAX_POSICOES  = 10
INTERVALO     = 60

HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

posicoes = {}
vistos = {}
wins = losses = 0
lucro_total = 0.0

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

    print(f"{nome} {mint} {idade:.0f}min FDV ${fdv:,.0f} liq ${liq:,.0f} "
          f"vol1h ${vol1h:,.0f} {compras}x{vendas} 1h {var1h:+.0f}%")

    if liq < LIQ_MIN or fdv < FDV_MIN or fdv > FDV_MAX or preco <= 0:
        return
    if len(posicoes) >= MAX_POSICOES:
        return

    posicoes[mint] = {
        "nome": nome, "entrada": preco, "t": time.time(),
        "idade": idade, "fdv": fdv, "liq": liq,
        "vol1h": vol1h, "compras": compras, "vendas": vendas,
        "var1h": var1h,
    }
    enviar_telegram(f">>> ENTROU {nome}\n{mint}\n"
                    f"{idade:.0f}min FDV ${fdv:,.0f} liq ${liq:,.0f}\n"
                    f"vol1h ${vol1h:,.0f} {compras}x{vendas} 1h {var1h:+.0f}%\n"
                    f"entrada ${ENTRADA_USD:.0f} a ${preco:.8f}")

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
        print(f"posicao {pos['nome']} {mint} {var:+.1f}% ({idade_pos:.0f}min)")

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
            enviar_telegram(f"<<< SAIU {pos['nome']} {motivo} {var:+.1f}%\n{mint}\n"
                            f"lucro ${lucro:+.2f} | {wins}W x {losses}L | total ${lucro_total:+.2f}\n"
                            f"entrada tinha: {pos['idade']:.0f}min FDV ${pos['fdv']:,.0f} "
                            f"liq ${pos['liq']:,.0f} vol1h ${pos['vol1h']:,.0f} "
                            f"{pos['compras']}x{pos['vendas']} 1h {pos['var1h']:+.0f}%")
            del posicoes[mint]
            vistos[mint] = time.time() + 3600

def loop_bot():
    print("BOT PACIENTE INICIADO - PERFIL DEXSCREENER")
    enviar_telegram("BOT PACIENTE LIGADO ✅ - perfil DexScreener - coleta")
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
            print(f"Erro geral: {e}")
        time.sleep(INTERVALO)

threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    print(f"Flask rodando na porta {port}")
    app.run(host="0.0.0.0", port=port)
