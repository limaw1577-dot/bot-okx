import subprocess, sys
try:
    import websocket
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "websocket-client", "-q"])
    import websocket
import requests, time, os, threading, builtins, functools, json
print = functools.partial(builtins.print, flush=True)
from flask import Flask
app = Flask(__name__)

CAPITAL = 30.0
MARGEM = 5.0
MAX_POS = 6
TOKEN = os.getenv("TOKEN") or os.getenv("TELEGRAM_TOKEN")
CHAT = os.getenv("CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
capital = CAPITAL
pos = {}
stats = {"w": 0, "l": 0, "pnl": 0.0}
trava = threading.Lock()
ws_global = None

@app.route("/")
def home():
    return "SNIPER LIGADO"

def keepalive():
    url = os.getenv("RENDER_EXTERNAL_URL")
    while True:
        time.sleep(300)
        if url:
            try: requests.get(url, timeout=20)
            except: pass

def enviar(msg):
    print(msg)
    if TOKEN and CHAT:
        try:
            requests.post("https://api.telegram.org/bot" + TOKEN + "/sendMessage",
                json={"chat_id": CHAT, "text": msg, "disable_web_page_preview": True}, timeout=15)
        except Exception as e:
            print("telegram erro", e)

def num(x):
    try: return float(x)
    except: return 0.0

def sinal(x):
    return ("+" if x >= 0 else "") + str(round(x, 1))

def placar():
    return ("━━━━━━━━━━━━━━\n🎯 Snipers: " + str(len(pos)) + "/" + str(MAX_POS) +
        "\n💰 Livre: $" + str(round(capital, 2)) +
        "\n⚽ " + str(stats["w"]) + "W x " + str(stats["l"]) + "L PnL $" + str(round(stats["pnl"], 2)))

def abre(d):
    global capital
    mint = d.get("mint", "")
    mcap = num(d.get("marketCapSol"))
    dev = num(d.get("solAmount"))
    nome = (d.get("symbol") or "?") + "/SOL"
    if not mint or mcap <= 0: return
    if dev < 0.1 or dev > 2.0:
        print("IGNORADA", nome, "dev comprou", round(dev, 2), "SOL")
        return
    with trava:
        if mint in pos or len(pos) >= MAX_POS or capital < MARGEM: return
        pos[mint] = {"nome": nome, "entrada": mcap, "topo": mcap,
                     "stop": -30.0, "abriu": time.time(), "travou": False, "dev": dev}
        capital -= MARGEM
    if ws_global:
        try: ws_global.send(json.dumps({"method": "subscribeTokenTrade", "keys": [mint]}))
        except: pass
    t = "🎯 SNIPER ENTROU - " + nome + "\n━━━━━━━━━━━━━━\n🧪 Teste, sem dinheiro\n"
    t += "👶 Nasceu agora na Pump.fun\n"
    t += "👨‍💻 Criador comprou: " + str(round(dev, 2)) + " SOL\n"
    t += "💰 Market cap entrada: " + str(round(mcap, 1)) + " SOL | Margem $" + str(MARGEM) + "\n"
    t += "🚀 Sem teto: +30% trava, persegue topo 20% atras\n🛑 Stop -30% | Sai em 3min se nao andar\n"
    t += "📄 CA: " + mint + "\n"
    t += "🟢 COMPRAR: https://jup.ag/swap/SOL-" + mint + "\n"
    t += "🔗 Pump: https://pump.fun/coin/" + mint + "\n"
    enviar(t + placar())

def fecha(mint, mcap, motivo):
    global capital
    with trava:
        if mint not in pos: return
        p = pos.pop(mint)
    pct = (mcap / p["entrada"] - 1) * 100 if mcap > 0 else -100
    lucro = MARGEM * pct / 100 - MARGEM * 0.01
    capital += MARGEM + lucro
    stats["pnl"] += lucro
    if lucro > 0:
        stats["w"] += 1
        tit = "✅ SNIPER PAGOU - "
    else:
        stats["l"] += 1
        tit = "🛑 SNIPER MORREU - "
    segs = int(time.time() - p["abriu"])
    t = tit + p["nome"] + "\n━━━━━━━━━━━━━━\n"
    t += "💰 MCap entrada: " + str(round(p["entrada"], 1)) + " SOL\n"
    t += "💰 MCap saida: " + str(round(mcap, 1)) + " SOL\n"
    t += "🔝 Topo: " + sinal((p["topo"] / p["entrada"] - 1) * 100) + "%\n"
    t += "📊 Saida: " + sinal(pct) + "% | Ficou " + str(segs) + "s | " + motivo + "\n"
    t += "💵 Lucro: $" + str(round(lucro, 2)) + "\n"
    t += "🔴 VENDER: https://jup.ag/swap/" + mint + "-SOL\n"
    enviar(t + placar())
    if ws_global:
        try: ws_global.send(json.dumps({"method": "unsubscribeTokenTrade", "keys": [mint]}))
        except: pass

def trade(d):
    mint = d.get("mint", "")
    mcap = num(d.get("marketCapSol"))
    if mint not in pos or mcap <= 0: return
    p = pos[mint]
    p["topo"] = max(p["topo"], mcap)
    pct = (mcap / p["entrada"] - 1) * 100
    topo_pct = (p["topo"] / p["entrada"] - 1) * 100
    if topo_pct >= 30:
        trava_pct = max(5.0, topo_pct - 20)
        if trava_pct > p["stop"]:
            p["stop"] = trava_pct
            if not p["travou"]:
                p["travou"] = True
                enviar("🔒 SNIPER TRAVOU - " + p["nome"] + "\nTopo " + sinal(topo_pct) +
                    "% | travado " + sinal(trava_pct) + "%\nDeixa correr, sem teto\n" +
                    "🔴 VENDER: https://jup.ag/swap/" + mint + "-SOL")
    if pct <= p["stop"]:
        fecha(mint, mcap, "stop/perseguidor")

def relogio():
    while True:
        time.sleep(5)
        agora = time.time()
        for mint in list(pos.keys()):
            p = pos.get(mint)
            if p and agora - p["abriu"] > 180:
                fecha(mint, p["topo"] if p["travou"] else p["entrada"] * 0.99, "3min sem andar")

def on_message(ws, msg):
    try:
        d = json.loads(msg)
    except:
        return
    tipo = d.get("txType", "")
    if tipo == "create":
        print("NASCEU", d.get("symbol"), "dev", round(num(d.get("solAmount")), 2), "SOL mcap", round(num(d.get("marketCapSol")), 1))
        abre(d)
    elif tipo in ("buy", "sell"):
        trade(d)

def on_open(ws):
    print("conectado na Pump.fun")
    ws.send(json.dumps({"method": "subscribeNewToken"}))

def ouve():
    global ws_global
    while True:
        try:
            ws_global = websocket.WebSocketApp("wss://pumpportal.fun/api/data",
                on_open=on_open, on_message=on_message)
            ws_global.run_forever(ping_interval=30)
        except Exception as e:
            print("ws erro", e)
        print("reconectando em 5s")
        time.sleep(5)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True).start()
    threading.Thread(target=keepalive, daemon=True).start()
    threading.Thread(target=relogio, daemon=True).start()
    enviar("🎯 MODO SNIPER LIGADO\n━━━━━━━━━━━━━━\n🧪 So mentirinha, sem dinheiro\n" +
        "👶 Entra no nascimento na Pump.fun\n" +
        "👨‍💻 So se criador comprou 0.1 a 2 SOL\n" +
        "🚀 Sem teto: +30% trava, persegue topo 20% atras\n" +
        "🛑 Stop -30% | Sai em 3min se nao andar\n" +
        "💵 Margem $" + str(MARGEM) + " Max " + str(MAX_POS) + "\n" + placar())
    ouve()
