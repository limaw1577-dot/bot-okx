import os
import time
import requests
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

TOKEN = os.environ.get("TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

bot = telebot.TeleBot(TOKEN)

# Anti-spam: só manda 1 sinal a cada 10 minutos
ultimo_sinal = 0
INTERVALO = 600

def buscar_moedas():
    try:
        url = "https://api.binance.com/api/v3/ticker/24hr"
        r = requests.get(url, timeout=10)
        dados = r.json()
        lista = []
        for m in dados:
            s = m['symbol']
            if s.endswith("USDT") and "UP" not in s and "DOWN" not in s:
                variacao = float(m['priceChangePercent'])
                lista.append((s, variacao, float(m['lastPrice'])))
        lista.sort(key=lambda x: abs(x[1]), reverse=True)
        return lista[:5]
    except Exception as e:
        print("Erro Binance:", e)
        return []

def enviar_sinal():
    global ultimo_sinal
    agora = time.time()
    if agora - ultimo_sinal < INTERVALO:
        return
    ultimo_sinal = agora

    moedas = buscar_moedas()
    if not moedas:
        return

    msg = "🚀 *SINAL FUTUROS - BINANCE*\n\n"
    for simbolo, var, preco in moedas:
        direcao = "🟢 LONG" if var > 0 else "🔴 SHORT"
        msg += f"{direcao} *{simbolo}*\nPreço: `{preco}`\nVariação 24h: `{var:.2f}%`\n\n"

    msg += "⚠️ Gestão de risco: use stop loss\n⏰ Próximo sinal em 10 min"

    try:
        bot.send_message(CHAT_ID, msg, parse_mode="Markdown")
        print("Sinal enviado")
    except Exception as e:
        print("Erro Telegram:", e)

@bot.message_handler(commands=['start'])
def start(message):
    bot.reply_to(message, "🤖 Bot online! Vou mandar sinal a cada 10 min.")

@bot.message_handler(commands=['sinal'])
def sinal_agora(message):
    global ultimo_sinal
    ultimo_sinal = 0
    enviar_sinal()
    bot.reply_to(message, "✅ Sinal enviado!")

@bot.message_handler(commands=['status'])
def status(message):
    bot.reply_to(message, "✅ Bot rodando normal!")

print("Bot iniciado...")
while True:
    try:
        enviar_sinal()
        bot.polling(none_stop=True, timeout=30)
    except Exception as e:
        print("Erro, reiniciando em 10s:", e)
        time.sleep(10)
