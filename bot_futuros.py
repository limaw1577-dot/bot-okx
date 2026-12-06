import ccxt
import time
import os
import pandas as pd
import pandas_ta as ta

SYMBOL = 'BTC/USDT:USDT'
TIMEFRAME = '15m'
LEVERAGE = 5
VALOR_POR_OPERACAO = 20
STOP_LOSS_PCT = 0.01
TAKE_PROFIT_PCT = 0.02

API_KEY = os.getenv('OKX_API_KEY')
API_SECRET = os.getenv('OKX_API_SECRET')
API_PASSWORD = os.getenv('OKX_API_PASSWORD')

exchange = ccxt.okx({
    'apiKey': API_KEY,
    'secret': API_SECRET,
    'password': API_PASSWORD,
    'options': {'defaultType': 'swap'},
})

exchange.set_leverage(LEVERAGE, SYMBOL)

def pegar_sinal():
    candles = exchange.fetch_ohlcv(SYMBOL, TIMEFRAME, limit=100)
    df = pd.DataFrame(candles, columns=['time','open','high','low','close','volume'])
    df['ema9'] = ta.ema(df['close'], length=9)
    df['ema21'] = ta.ema(df['close'], length=21)
    ultima = df.iloc[-1]
    anterior = df.iloc[-2]
    if anterior['ema9'] < anterior['ema21'] and ultima['ema9'] > ultima['ema21']:
        return 'buy'
    if anterior['ema9'] > anterior['ema21'] and ultima['ema9'] < ultima['ema21']:
        return 'sell'
    return None

def executar():
    print("Bot iniciado...")
    while True:
        try:
            sinal = pegar_sinal()
            posicoes = exchange.fetch_positions([SYMBOL])
            tem_posicao = any(float(p['contracts']) > 0 for p in posicoes)
            if sinal and not tem_posicao:
                print(f"Sinal: {sinal}")
                preco = exchange.fetch_ticker(SYMBOL)['last']
                quantidade = VALOR_POR_OPERACAO / preco * LEVERAGE
                ordem = exchange.create_market_order(SYMBOL, sinal, quantidade)
                print(f"Ordem aberta: {ordem['id']}")
                sl = preco * (1 - STOP_LOSS_PCT) if sinal == 'buy' else preco * (1 + STOP_LOSS_PCT)
                tp = preco * (1 + TAKE_PROFIT_PCT) if sinal == 'buy' else preco * (1 - TAKE_PROFIT_PCT)
                lado_saida = 'sell' if sinal == 'buy' else 'buy'
                exchange.create_order(SYMBOL, 'stop', lado_saida, quantidade, None, {'stopPrice': sl})
                exchange.create_order(SYMBOL, 'limit', lado_saida, quantidade, tp)
                print(f"SL: {sl} | TP: {tp}")
            time.sleep(60)
        except Exception as e:
            print(f"Erro: {e}")
            time.sleep(60)

if __name__ == '__main__':
    executar()
