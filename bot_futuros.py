import requests
import time
import os
from datetime import datetime

# --- CONFIGURAÇÃO - PEGA DO RENDER ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

def enviar_telegram(mensagem):
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": CHAT_ID, "text": mensagem}, timeout=10)
    except Exception as e:
        print(f"Erro Telegram: {e}", flush=True)

def get_moedas():
    # Pega todas as moedas de futuros USDT da Binance
    url = "https://fapi.binance.com/fapi/v1/ticker/24hr"
    resp = requests.get(url, timeout=15)
    dados = resp.json()
    moedas = []
    for d in dados:
        symbol = d['symbol']
        if symbol.endswith("USDT"):
            # Filtra só moedas com volume bom
            if float(d['quoteVolume']) > 5000000:
                moedas.append(symbol)
    return moedas[:250]

def analisar_moeda(symbol):
    # Pega últimos 50 candles de 15min
    url = f"https://fapi.binance.com/fapi/v1/klines?symbol={symbol}&interval=15m&limit=50"
    resp = requests.get(url, timeout=10)
    klines = resp.json()
    if len(klines) < 50:
        return None

    # Preços de fechamento e volumes
    fechamentos = [float(k[4]) for k in klines]
    volumes = [float(k[5]) for k in klines]

    # Últimas 20 velas = consolidação
    consolidacao = fechamentos[-21:-1]
    preco_atual = fechamentos[-1]
    vela_atual_volume = volumes[-1]
    media_volume = sum(volumes[-21:-1]) / 20

    max_consol = max(consolidacao)
    min_consol = min(consolidacao)

    # 1. Range da consolidação tem que ser pequeno < 10%
    range_pct = (max_consol - min_consol) / min_consol * 100
    if range_pct > 10:
        return None

    # 2. Preço tem que estar perto do topo ou fundo < 3%
    dist_topo = abs(preco_atual - max_consol) / max_consol * 100
    dist_fundo = abs(preco_atual - min_consol) / min_consol * 100

    # 3. Volume tem que ser 2x maior que a média
    if vela_atual_volume < media_volume * 2:
        return None

    # ROMPIMENTO PRA CIMA - LONG
    if preco_atual > max_consol and dist_topo < 3:
        return ("LONG", preco_atual, range_pct, vela_atual_volume / media_volume)

    # ROMPIMENTO PRA BAIXO - SHORT
    if preco_atual < min_consol and dist_fundo < 3:
        return ("SHORT", preco_atual, range_pct, vela_atual_volume / media_volume)

    return None

# --- INICIO DO BOT ---
print("Bot iniciado!", flush=True)
enviar_telegram("✅ Bot LIGADO - ROMPIMENTO FORTE 10x - LONG + SHORT")

contador = 0
while True:
    contador += 1
    agora = datetime.now().strftime("%H:%M:%S")
    print(f"🔍 Varredura {contador} - {agora} - analisando moedas...", flush=True)

    try:
        moedas = get_moedas()
        print(f"   Encontradas {len(moedas)} moedas para analisar", flush=True)
        achou = 0

        for symbol in moedas:
            try:
                resultado = analisar_moeda(symbol)
                if resultado:
                    lado, preco, range_pct, vol_x = resultado
                    achou += 1
                    emoji = "🟢" if lado == "LONG" else "🔴"
                    msg = f"🚨 ROMPIMENTO FORTE AGORA - {lado} {emoji}\n\nMoeda: {symbol}\nPreço: {preco}\nRange consolidação: {range_pct:.2f}%\nVolume: {vol_x:.1f}x a média\n\nEstratégia 10x - Gerencie o risco!"
                    print(f"   🚨 SINAL: {symbol} {lado} - {preco}", flush=True)
                    enviar_telegram(msg)
            except Exception as e:
                continue

        print(f"✅ Varredura {contador} finalizada - {achou} sinais encontrados", flush=True)

    except Exception as e:
        print(f"❌ Erro na varredura {contador}: {e}", flush=True)

    time.sleep(60)
