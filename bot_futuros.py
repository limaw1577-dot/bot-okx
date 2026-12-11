import os
import time
import ccxt
import pandas as pd
import requests
import numpy as np
from datetime import datetime

# ===== CONFIG TELEGRAM =====
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def enviar(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"}, timeout=10)
    except Exception as e:
        print("Erro telegram:", e)

# ===== CONFIG FILTRO FOLGADO =====
ADX_MIN = 15
ADX_MAX = 50
MIN_VOLUME_24H = 500000
COOLDOWN_HORAS = 1
MAX_DIST_EMA20 = 1.15
MAX_DIST_MINIMA_24H = 1.30
RSI_MIN = 30
RSI_MAX = 70

# OKX - NÃO BLOQUEIA O RENDER
exchange = ccxt.okx({'enableRateLimit': True})
ultimo_sinal = {}
sinais_ativos = {}  # moeda -> {'lado': 'LONG'/'SHORT', 'preco': float}

def calcular_adx(df, periodo=14):
    try:
        high = df['high']; low = df['low']; close = df['close']
        plus_dm = high.diff(); minus_dm = low.diff() * -1
        plus_dm[plus_dm < 0] = 0; minus_dm[minus_dm < 0] = 0
        tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
        atr = tr.rolling(periodo).mean()
        plus_di = 100 * (plus_dm.rolling(periodo).mean() / atr)
        minus_di = 100 * (minus_dm.rolling(periodo).mean() / atr)
        dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
        adx = dx.rolling(periodo).mean()
        return adx.iloc[-1], plus_di.iloc[-1], minus_di.iloc[-1]
    except:
        return 0, 0, 0
