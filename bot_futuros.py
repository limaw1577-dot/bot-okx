import telebot
import requests
import time
import threading

TOKEN = "8462114582:AAEoB8wQ9sPj4Qm3kM5WkONvYwSjA9L1vH4M"
CHAT_ID = -1003263191952

bot = telebot.TeleBot(TOKEN)

def get_futures():
    try:
        url = "https://www.okx.com/api/v5/market/tickers?instType=SWAP"
        r = requests.get(url, timeout=15)
        data = r.json()
        if data.get("code") != "0":
            print("Erro OKX:", data)
            return []
        return data.get("data", [])
    except Exception as e:
        print("Erro get_futures:", e)
        return []

def enviar_sinal():
    dados = get_futures()
    if not dados:
        print("Sem dados da OKX, pulando varredura...")
        return

    pares = []
    for d in dados:
        try:
            if not d.get("instId", "").endswith("-USDT-SWAP"):
                continue
            var = float(d.get("chgUtc24h", 0) or 0)
            preco = float(d.get("last", 0) or 0)
            vol = float(d.get("vol24h", 0) or 0)
            pares.append((d["instId"], var, preco, vol))
        except:
            continue

    if not pares:
        print("Nenhum par válido")
        return

    pares.sort(key=lambda x: abs(x[1]), reverse=True)
    top = pares[:3]

    msg = "🔥 *SINAIS - TOP MOVIMENTAÇÃO*\n\n"
    for nome, var, preco, vol in top:
        emoji = "🟢" if var >= 0 else "🔴"
        msg += f"{emoji} *{nome}*\nPreço: `{preco}`\nVariação 24h: `{var:.2f}%`\nVol: `{vol:,.0f}`\n\n"
    msg += "⚠️ Não é recomendação financeira."

    try:
        bot.send_message(CHAT_ID, msg, parse_mode="Markdown")
        print("Sinal enviado!")
    except Exception as e:
        print("Erro ao enviar sinal:", e)

@bot.message_handler(commands=['start'])
def start(m):
    bot.reply_to(m, "🤖 Bot ligado! Use /status para ver se estou online.")

@bot.message_handler(commands=['status'])
def status(m):
    bot.reply_to(m, "✅ Bot ONLINE e rodando no Render!")

@bot.message_handler(commands=['analise'])
def analise(m):
    bot.reply_to(m, "📊 Analisando... use /top para ver os maiores movimentos.")

@bot.message_handler(commands=['top'])
def top_cmd(m):
    dados = get_futures()
    if not dados:
        bot.reply_to(m, "⚠️ Sem dados da OKX agora, tenta de novo em 1 min.")
        return
    pares = []
    for d in dados:
        try:
            if not d.get("instId", "").endswith("-USDT-SWAP"):
                continue
            var = float(d.get("chgUtc24h", 0) or 0)
            pares.append((d["instId"], var))
        except:
            continue
    pares.sort(key=lambda x: abs(x[1]), reverse=True)
    msg = "🏆 *TOP 5 MOVIMENTOS*\n\n"
    for nome, var in pares[:5]:
        msg += f"{'🟢' if var >= 0 else '🔴'} {nome}: {var:.2f}%\n"
    bot.reply_to(m, msg, parse_mode="Markdown")

@bot.message_handler(commands=['pares'])
def pares_cmd(m):
    bot.reply_to(m, "📋 Pares monitorados: Todos os futuros USDT da OKX")

@bot.message_handler(commands=['pnl'])
def pnl_cmd(m):
    bot.reply_to(m, "💰 PnL: Função de simulação ainda não ativada.")

def loop_varredura():
    n = 1
    while True:
        print(f"Varredura {n}...")
        try:
            enviar_sinal()
        except Exception as e:
            print("Erro varredura:", e)
        n += 1
        time.sleep(900) # 15 minutos

if __name__ == "__main__":
    print("Bot iniciado...")
    # Varredura roda em paralelo, sem travar o /status
    t = threading.Thread(target=loop_varredura, daemon=True)
    t.start()
    while True:
        try:
            print("Bot ligado - aguardando comandos...")
            bot.polling(none_stop=True, timeout=60)
        except Exception as e:
            print("Erro polling:", e)
            time.sleep(10)
