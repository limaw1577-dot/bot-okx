import requests, time, os, threading
from datetime import datetime
from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "ROBO LIGADO", 200

TOKEN = os.environ.get("TOKEN") or os.environ.get("TELEGRAM_TOKEN") or os.environ.get("BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID") or os.environ.get("TELEGRAM_CHAT_ID") or os.environ.get("CHATID") or os.environ.get("TELEGRAM_CHATID")

if TOKEN:
    TOKEN = TOKEN.strip()
if CHAT_ID:
    CHAT_ID = str(CHAT_ID).strip()

CAPITAL_INICIAL = 1000.0
capital = CAPITAL_INICIAL
posicoes = {}

def enviar_msg(msg):
    print(f"TENTANDO ENVIAR TELEGRAM... TOKEN existe? {bool(TOKEN)} CHAT_ID={CHAT_ID}", flush=True)
    if not TOKEN:
        print("ERRO: TOKEN VAZIO", flush=True)
        return
    if not CHAT_ID:
        print("ERRO: CHAT_ID VAZIO", flush=True)
        return
    try:
        url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
        r = requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=15)
        print(f"TELEGRAM RESPOSTA: {r.status_code}", flush=True)
    except Exception as e:
        print(f"Erro telegram: {e}", flush=True)

def busca_moedas():
    try:
        # Busca em várias palavras pra não ficar só em SOL parado
        todas = []
        for termo in ["solana", "BONK", "WIF", "PEPE", "DOGE"]:
            try:
                url = f"https://api.dexscreener.com/latest/dex/search?q={termo}"
                r = requests.get(url, timeout=15)
                dados = r.json().get("pairs", [])
                for p in dados:
                    try:
                        vol = float(p.get("volume", {}).get("h24", 0) or 0)
                        liq = float(p.get("liquidity", {}).get("usd", 0) or 0)
                        var = float(p.get("priceChange", {}).get("h1", 0) or 0)
                        simbolo = p.get("baseToken", {}).get("symbol", "?")
                        preco = float(p.get("priceUsd", 0) or 0)
                        # SEM filtro de variação, só volume e liquidez
                        if vol > 10000 and liq > 5000 and preco > 0:
                            todas.append({"simbolo": simbolo, "preco": preco, "variacao": var, "volume": vol})
                    except:
                        continue
            except:
                continue
        # Tira duplicada e pega as 5 com maior volume
        vistos = {}
        for m in todas:
            if m["simbolo"] not in vistos or m["volume"] > vistos[m["simbolo"]]["volume"]:
                vistos[m["simbolo"]] = m
        lista = sorted(vistos.values(), key=lambda x: x["volume"], reverse=True)[:5]
        print(f"Busca achou {len(todas)} no total, filtradas {len(lista)}", flush=True)
        for m in lista:
            print(f"  - {m['simbolo']} vol ${m['volume']:.0f} var {m['variacao']:.2f}%", flush=True)
        return lista
    except Exception as e:
        print(f"Erro busca: {e}", flush=True)
        return []

def verificar_saida():
    global capital
    for simbolo in list(posicoes.keys()):
        try:
            url = f"https://api.dexscreener.com/latest/dex/search?q={simbolo}"
            r = requests.get(url, timeout=15)
            pairs = r.json().get("pairs", [])
            if not pairs:
                continue
            preco_atual = float(pairs[0].get("priceUsd", 0) or 0)
            entrada = posicoes[simbolo]["entrada"]
            qtd = posicoes[simbolo]["qtd"]
            pnl_pct = ((preco_atual - entrada) / entrada) * 100 if entrada > 0 else 0
            print(f"CHECK {simbolo}: entrada {entrada} agora {preco_atual} pnl {pnl_pct:.2f}%", flush=True)
            if pnl_pct >= 8 or pnl_pct <= -5:
                valor_venda = qtd * preco_atual
                capital += valor_venda
                motivo = "LUCRO +8%" if pnl_pct >= 8 else "STOP -5%"
                enviar_msg(f"📤 VENDA {simbolo}\nMotivo: {motivo}\nPNL: {pnl_pct:.2f}%\nCapital agora: ${capital:.2f}")
                del posicoes[simbolo]
        except Exception as e:
            print(f"Erro saida {simbolo}: {e}", flush=True)

def main():
    global capital
    print("=== BOT INICIANDO ===", flush=True)
    enviar_msg(f"🤖 ROBO DE MENTIRINHA V2 - FOLGADO LIGADO\nCapital inicial: ${capital:.2f}\nAguardando oportunidades...")
    while True:
        try:
            print(f"\n--- Ciclo {datetime.now().strftime('%H:%M:%S')} Capital: ${capital:.2f} Posicoes: {len(posicoes)} ---", flush=True)
            verificar_saida()
            if len(posicoes) < 3 and capital > 20:
                moedas = busca_moedas()
                print(f"Achou {len(moedas)} moedas boas", flush=True)
                for m in moedas:
                    if m["simbolo"] in posicoes:
                        continue
                    if len(posicoes) >= 3:
                        break
                    valor = 50.0
                    if capital < valor:
                        break
                    qtd = valor / m["preco"] if m["preco"] > 0 else 0
                    posicoes[m["simbolo"]] = {"entrada": m["preco"], "qtd": qtd, "valor": valor}
                    capital -= valor
                    enviar_msg(f"📥 COMPRA {m['simbolo']}\nPreço: ${m['preco']:.6f}\nValor: ${valor:.2f}\nVariação 1h: {m['variacao']:.1f}%\nCapital restante: ${capital:.2f}")
                    print(f"COMPROU {m['simbolo']}", flush=True)
                    time.sleep(2)
            else:
                print("Sem compra agora", flush=True)
            time.sleep(60)
        except Exception as e:
            print(f"Erro no loop principal: {e}", flush=True)
            time.sleep(30)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    print(f"Subindo Flask na porta {port}", flush=True)
    t = threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True)
    t.start()
    main()
