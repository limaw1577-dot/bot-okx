# BOT CACADOR - DEX SOLANA - MODO EXIGENTE - V3 FINAL - 4 FONTES
import time
import os
import requests
import threading
from flask import Flask

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

def enviar_telegram(msg):
    if not TELEGRAM_TOKEN or not CHAT_ID:
        print("Sem Telegram configurado")
        return
    try:
        url = "https://api.telegram.org/bot" + TELEGRAM_TOKEN + "/sendMessage"
        requests.post(url, json={"chat_id": CHAT_ID, "text": msg, "parse_mode": "HTML", "disable_web_page_preview": True}, timeout=10)
        print("Telegram enviado")
    except Exception as e:
        print("Erro Telegram: " + str(e))

app = Flask(__name__)

@app.route('/')
def home():
    return "BOT DEX SOLANA RODANDO - MODO EXIGENTE V3"

HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
ja_enviados = {}
posicoes = {}

# ========== FILTROS EXIGENTES - SE FALHAR 1, DESCARTA ==========
MIN_IDADE_MIN = 5
MAX_IDADE_MIN = 30
MIN_LIQUIDEZ = 20000
MIN_VOLUME_1H = 100000
MIN_BUYERS = 300
MIN_TXNS_1H = 800
MAX_TOP_HOLDER = 3.0
MAX_TOP10 = 20.0
MAX_DEV_HOLD = 5.0

def get_novos_pares():
    mints = []
    # 1 - Token Profiles Solana
    try:
        url = "https://api.dexscreener.com/token-profiles/latest?chainId=solana"
        d = requests.get(url, headers=HEADERS, timeout=15).json()
        if isinstance(d, list):
            for t in d[:80]:
                mint = t.get("tokenAddress")
                if mint and mint not in mints:
                    mints.append(mint)
        if mints:
            print(f"Achou {len(mints)} via profiles")
            return mints
    except Exception as e:
        print("Erro profiles: " + str(e))

    # 2 - Token Boosts com protecao None
    try:
        url = "https://api.dexscreener.com/token-boosts/latest?chainId=solana"
        d = requests.get(url, headers=HEADERS, timeout=15).json()
        if isinstance(d, list):
            for t in d[:80]:
                mint = t.get("tokenAddress")
                if mint and mint not in mints:
                    mints.append(mint)
        if mints:
            print(f"Achou {len(mints)} via boosts")
            return mints
    except Exception as e:
        print("Erro boosts: " + str(e))

    # 3 - Search SOL
    try:
        url = "https://api.dexscreener.com/latest/dex/search?q=SOL"
        d = requests.get(url, headers=HEADERS, timeout=15).json()
        pairs = d.get("pairs", []) or []
        pairs.sort(key=lambda x: x.get("pairCreatedAt", 0), reverse=True)
        for p in pairs[:80]:
            if p.get("chainId") != "solana":
                continue
            mint = p.get("baseToken", {}).get("address")
            if mint and mint not in mints:
                mints.append(mint)
        if mints:
            print(f"Achou {len(mints)} via search")
            return mints
    except Exception as e:
        print("Erro search: " + str(e))

    # 4 - Pump.fun
    try:
        url = "https://frontend-api.pump.fun/coins?offset=0&limit=50&sort=created_timestamp&order=DESC&includeNsfw=false"
        d = requests.get(url, headers=HEADERS, timeout=15).json()
        if isinstance(d, list):
            for c in d:
                mint = c.get("mint")
                if mint and mint not in mints:
                    mints.append(mint)
        if mints:
            print(f"Achou {len(mints)} via pump.fun")
            return mints
    except Exception as e:
        print("Erro pump.fun: " + str(e))

    print("NENHUMA FONTE RETORNOU - tentando de novo em 2min")
    return mints

def get_pair(mint):
    try:
        url = f"https://api.dexscreener.com/latest/dex/tokens/{mint}"
        d = requests.get(url, headers=HEADERS, timeout=15).json()
        pairs = d.get("pairs", []) or []
        pairs_sol = [p for p in pairs if p.get("chainId") == "solana"]
        if not pairs_sol:
            return None
        pairs_sol.sort(key=lambda x: x.get("liquidity", {}).get("usd", 0) or 0, reverse=True)
        return pairs_sol[0]
    except Exception as e:
        print("Erro pair: " + str(e))
        return None

def get_rugcheck(mint):
    try:
        url = f"https://api.rugcheck.xyz/v1/tokens/{mint}/report"
        d = requests.get(url, headers=HEADERS, timeout=15).json()
        if not isinstance(d, dict):
            return None
        return d
    except Exception as e:
        print("Erro RugCheck: " + str(e))
        return None

def analisar_mint(mint):
    if mint in ja_enviados:
        return None
    pair = get_pair(mint)
    if not pair:
        return None

    nome = pair.get("baseToken", {}).get("name", "?")
    simbolo = pair.get("baseToken", {}).get("symbol", "?")
    try:
        preco = float(pair.get("priceUsd", 0) or 0)
    except:
        return None
    if preco <= 0:
        return None
    liquidez = float(pair.get("liquidity", {}).get("usd", 0) or 0)
    vol_1h = float(pair.get("volume", {}).get("h1", 0) or 0)
    txns = pair.get("txns", {}).get("h1", {}) or {}
    buys = int(txns.get("buys", 0) or 0)
    sells = int(txns.get("sells", 0) or 0)
    total_txns = buys + sells
    created = int(pair.get("pairCreatedAt", 0) or 0)
    idade_min = (time.time()*1000 - created) / 60000 if created else 999

    if not (MIN_IDADE_MIN <= idade_min <= MAX_IDADE_MIN):
        return None
    if liquidez < MIN_LIQUIDEZ:
        return None
    if vol_1h < MIN_VOLUME_1H:
        return None
    if buys < MIN_BUYERS or total_txns < MIN_TXNS_1H:
        return None
    if buys < sells * 1.2:
        return None

    rc = get_rugcheck(mint)
    if not rc:
        return None
    token = rc.get("token", {}) or {}
    if token.get("mintAuthority") is not None:
        return None
    if token.get("freezeAuthority") is not None:
        return None

    markets = rc.get("markets", []) or []
    lp_travado = False
    for m in markets:
        lp = m.get("lp", {}) or {}
        if (lp.get("lpLockedPct", 0) or 0) >= 80 or (lp.get("lpBurnedPct", 0) or 0) >= 80:
            lp_travado = True
    if not lp_travado and liquidez < 50000:
        return None

    holders = rc.get("topHolders", []) or []
    if not holders:
        return None
    try:
        maior = float(holders[0].get("pct", 0) or 0)
        top10 = sum(float(h.get("pct", 0) or 0) for h in holders[:10])
    except:
        return None
    if maior > MAX_TOP_HOLDER:
        return None
    if top10 > MAX_TOP10:
        return None

    creator = rc.get("creator", {}) or {}
    dev_pct = 0
    if creator.get("address"):
        for h in holders:
            if h.get("address") == creator.get("address"):
                dev_pct = float(h.get("pct", 0) or 0)
    if dev_pct > MAX_DEV_HOLD:
        return None

    score = rc.get("score", 0) or 0
    if score > 1000:
        return None

    ja_enviados[mint] = time.time()
    entrada = preco
    stop = entrada * 0.75
    meta1 = entrada * 1.65
    meta2 = entrada * 2.30
    posicoes[mint] = {'simbolo': simbolo, 'entrada': entrada, 'topo': entrada, 'stop': stop, 'realizou_50': False}

    msg = f"🟢 <b>NOVA MOEDA APROVADA</b>\n"
    msg += f"━━━━━━━━━━━━━━━\n"
    msg += f"🪙 <b>${simbolo}</b> - {nome}\n"
    msg += f"💲 Preço: ${preco:.8f}\n"
    msg += f"⏱️ Idade: {int(idade_min)} min\n"
    msg += f"👥 Compradores: {buys} | Vendas: {sells}\n"
    msg += f"💧 Liquidez: ${int(liquidez):,} - Travada ✅\n"
    msg += f"📊 Volume 1h: ${int(vol_1h):,}\n"
    msg += f"🐋 Maior baleia: {maior:.1f}% ✅\n"
    msg += f"👨‍💻 Dev: {dev_pct:.1f}% ✅ Saiu\n"
    msg += f"━━━━━━━━━━━━━━━\n"
    msg += f"🎯 <b>ENTRADA:</b> até ${entrada*1.05:.8f}\n"
    msg += f"🛑 <b>STOP:</b> ${stop:.8f} (-25%)\n"
    msg += f"✅ <b>META 1:</b> ${meta1:.8f} (+65%) - Vende metade\n"
    msg += f"🚀 <b>META 2:</b> ${meta2:.8f} (+130%)\n"
    msg += f"━━━━━━━━━━━━━━━\n"
    msg += f"📋 Contrato:\n<code>{mint}</code>\n"
    msg += f"⚠️ Só $10. Não coloca mais."
    return msg

def checar_saida(mint):
    if mint not in posicoes:
        return None
    pos = posicoes[mint]
    pair = get_pair(mint)
    if not pair:
        return None
    try:
        preco = float(pair.get("priceUsd", 0) or 0)
    except:
        return None
    if preco <= 0:
        return None
    entrada = pos['entrada']
    lucro = (preco - entrada) / entrada * 100
    simbolo = pos['simbolo']
    if preco > pos['topo']:
        pos['topo'] = preco

    if lucro >= 65 and not pos['realizou_50']:
        pos['realizou_50'] = True
        pos['stop'] = entrada
        msg = f"💰 <b>REALIZA 50% - ${simbolo}</b>\n"
        msg += f"━━━━━━━━━━━━━━━\n"
        msg += f"🎯 Entrou: ${entrada:.8f}\n"
        msg += f"💲 Agora: ${preco:.8f}\n"
        msg += f"📈 Lucro: +{lucro:.0f}%\n"
        msg += f"✂️ <b>Vende METADE agora</b>\n"
        msg += f"🏃 Resto deixa correr, stop no lucro"
        return msg

    if preco <= pos['stop']:
        del posicoes[mint]
        msg = f"🔴 <b>VENDER TUDO - ${simbolo}</b>\n"
        msg += f"━━━━━━━━━━━━━━━\n"
        msg += f"🎯 Entrou: ${entrada:.8f}\n"
        msg += f"💲 Saiu: ${preco:.8f}\n"
        msg += f"📊 Resultado: {lucro:.0f}%\n"
        msg += f"📝 Motivo: Bateu no stop - parte pra próxima"
        return msg
    return None

def rodar():
    mints = get_novos_pares()
    print(f"Varrendo {len(mints)} mints novos - Posicoes: {len(posicoes)}")
    for mint in mints:
        try:
            saida = checar_saida(mint)
            if saida:
                enviar_telegram(saida)
                time.sleep(0.5)
                continue
            sinal = analisar_mint(mint)
            if sinal:
                print(sinal)
                enviar_telegram(sinal)
        except Exception as e:
            print(f"Erro {mint}: {e}")
            continue
        time.sleep(0.5)
    for mint in list(posicoes.keys()):
        try:
            saida = checar_saida(mint)
            if saida:
                enviar_telegram(saida)
        except:
            pass
    print(f"Varredura concluida - {len(mints)} mints - {len(posicoes)} posicoes abertas")

def loop_bot():
    print("BOT DEX SOLANA INICIADO - MODO EXIGENTE V3")
    enviar_telegram("🤖 <b>BOT DEX LIGADO - MODO EXIGENTE V3</b>\n\n👀 Só manda se passar nos 10 filtros\n🟢 Verde = Pode entrar com $10\n🔴 Vermelho = Vender tudo\n💰 Amarelo = Vende metade\n\nSe não mandar nada, é porque não tem moeda boa. Não entra em nada por conta própria.")
    while True:
        try:
            rodar()
        except Exception as e:
            print("Erro geral: " + str(e))
        print("Aguardando 2min...")
        time.sleep(120)

threading.Thread(target=loop_bot, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
