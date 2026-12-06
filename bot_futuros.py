import requests, time, threading, os
from http.server import BaseHTTPRequestHandler, HTTPServer

# --- PORTA FALSA PRO RENDER NÃO RECLAMAR ---
def manter_vivo():
    port = int(os.environ.get("PORT", 10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"OK")
        def log_message(self, *a): pass
    HTTPServer(("0.0.0.0", port), H).serve_forever()
threading.Thread(target=manter_vivo, daemon=True).start()

# --- CONFIG ---
TOKEN = "8417015883:AAGP2j0K5r8eX4V4K0XzQ1Y2Z3A4B5C6D7E8"
CHAT_ID = "7737309290"
# Troque o TOKEN e CHAT_ID acima pelos seus se forem diferentes

def enviar(msg):
    try:
        requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                      json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
    except Exception as e:
        print("Erro Telegram:", e)

enviar("✅ Bot LIGADO - ROMPIMENTO FORTE 10x")
print("Bot ligado")

contador = 0
while True:
    contador += 1
    print(f"🔍 Varredura {contador}...")
    try:
        r = requests.get("https://www.okx.com/api/v5/market/tickers?instType=SWAP", timeout=15)
        dados = r.json().get("data", [])
        if not isinstance(dados, list):
            dados = []

        for tick in dados:
            if not isinstance(tick, dict):
                continue
            try:
                simbolo = tick.get("instId", "")
                if "-USDT-SWAP" not in simbolo:
                    continue
                last = float(tick.get("last", 0) or 0)
                open24 = float(tick.get("open24h", 0) or 0)
                if last == 0 or open24 == 0:
                    continue
                variacao = ((last - open24) / open24) * 100
                if variacao >= 3.0:
                    enviar(f"🚀 ROMPIMENTO FORTE 10x\n{simbolo}\nSubiu {variacao:.2f}% em 24h\nPreço: {last}")
            except:
                continue
    except Exception as e:
        print(f"Erro na varredura {contador}: {e}")

    time.sleep(60)
