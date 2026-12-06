import os, time, requests, ccxt
from datetime import datetime

TOKEN = os.getenv("9140143575:AAEdKz-ezIRXaFUj1JCy-MMesYpRgafhiMU")
CHAT_ID = os.getenv("8641210829")

def send(msg):
    try:
        requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
    except: pass

def sma(prices, n):
    return sum(prices[-n:])/n

def main():
    ex = ccxt.binance({'enableRateLimit': True})
    send("✅ Bot LIGADO - ROMPIMENTO FORTE 10x - LONG + SHORT")
    markets = ex.load_markets()
    symbols = [s for s in markets if s.endswith('/USDT:USDT')][:350]
    ja_enviado = {}

    while True:
        try:
            for sym in symbols:
                try:
                    ohlcv = ex.fetch_ohlcv(sym, '5m', limit=100)
                    closes = [c[4] for c in ohlcv]
                    vols = [c[5] for c in ohlcv]
                    price = closes[-1]
                    ma21 = sma(closes, 21)
                    ma50 = sma(closes, 50)
                    diff_medias = abs(ma21 - ma50) / ma50 * 100
                    max_20 = max(closes[-21:-1])
                    min_20 = min(closes[-21:-1])
                    range_acum = (max_20 - min_20) / min_20 * 100
                    avg_vol = sum(vols[-20:-1])/19
                    vol_mult = vols[-1]/avg_vol if avg_vol>0 else 0
                    agora = time.time()
                    if sym in ja_enviado and agora - ja_enviado[sym] < 3*3600:
                        continue

                    if diff_medias < 3.0 and range_acum < 10 and price > max_20 and vol_mult >= 2.0:
                        ja_enviado[sym] = agora
                        send(f"🚨 ROMPIMENTO FORTE AGORA - LONG\n{sym}\n\n🔥 ROMPEU AGORA! Vol {vol_mult:.1f}x\nEntrar AGORA: {price:.4f}\n⚡ Alavancagem: 10x\nStop: {price*0.97:.4f} (-3% = -30% com 10x)\nAlvo 1: {price*1.08:.4f} (+8% = +80% com 10x)\nAlvo 2: {price*1.20:.4f} (+20% = +200% com 10x)\nAlvo 3: {price*1.50:.4f} (+50% = +500% com 10x)\nHora: {datetime.now().strftime('%H:%M:%S')}")

                    if diff_medias < 3.0 and range_acum < 10 and price < min_20 and vol_mult >= 2.0:
                        ja_enviado[sym] = agora
                        send(f"🚨 ROMPIMENTO FORTE AGORA - SHORT\n{sym}\n\n🔻 ROMPEU PRA BAIXO AGORA! Vol {vol_mult:.1f}x\nEntrar SHORT AGORA: {price:.4f}\n⚡ Alavancagem: 10x\nStop: {price*1.03:.4f} (+3% = -30% com 10x)\nAlvo 1: {price*0.92:.4f} (-8% = +80% com 10x)\nAlvo 2: {price*0.80:.4f} (-20% = +200% com 10x)\nAlvo 3: {price*0.50:.4f} (-50% = +500% com 10x)\nHora: {datetime.now().strftime('%H:%M:%S')}")
                    time.sleep(0.1)
                except: continue
            print(f"Varredura {datetime.now().strftime('%H:%M:%S')}", flush=True)
            time.sleep(20)
        except Exception as e:
            print(f"Erro: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    main()
