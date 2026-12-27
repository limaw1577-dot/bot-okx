import time
from datetime import datetime
from dataclasses import dataclass, field

# ================= CONFIG DO TESTE =================
MOVEL_ATIVA   = 0.0025   # arma em +0,25% a favor
MOVEL_PISO    = 0.0012   # pior resultado depois de armar: +0,12%
MOVEL_DIST    = 0.0013   # distancia do piso pro maximo a favor
MAX_POSICOES  = 2        # segunda posicao so a favor do contexto
CONF_MINIMA   = 4        # confianca minima /5
RANGE_MINIMO  = 25       # % minimo do range do dia ja andado
TAXA          = 0.60     # taxa ida+volta por trade
VALOR_TRADE   = 500.0
INTERVALO     = 5        # segundos entre ticks
MODO_PAPEL    = True     # False = ordem real (plugar executar_ordem)

# ================= PERIODOS (so estatistica) =================
def periodo_atual():
    h = datetime.now().hour
    if h < 6:  return "MADRUGADA"
    if h < 12: return "MANHA"
    if h < 18: return "TARDE"
    return "NOITE"

stats = {p: {"w": 0, "l": 0, "resultado": 0.0}
         for p in ["MADRUGADA", "MANHA", "TARDE", "NOITE"]}

# ================= TRADE =================
@dataclass
class Trade:
    simbolo: str
    direcao: str          # COMPRA ou VENDA
    entrada: float
    alvo_pct: float       # ex: 0.0045 = +0,45%
    stop_pct: float       # ex: 0.0030 = -0,30% (sem teto, so medindo)
    periodo: str
    max_favor: float = 0.0
    max_contra: float = 0.0
    movel_ativo: bool = False
    piso: float = 0.0

    def variacao(self, preco):
        if self.direcao == "COMPRA":
            return (preco - self.entrada) / self.entrada
        return (self.entrada - preco) / self.entrada

posicoes = []

# ================= PLUGAR AQUI =================
def obter_preco(simbolo):
    raise NotImplementedError("plugar preco da exchange")

def contexto_btc():
    # retornar "ALTA", "BAIXA" ou "NEUTRO"
    raise NotImplementedError("plugar contexto do BTC")

def gerar_sinais():
    # retornar lista de dicts:
    # {"simbolo":"LTC","direcao":"VENDA","alvo_pct":0.0052,
    #  "stop_pct":0.0029,"confianca":4,"range_pct":61,"adr_pct":54}
    return []

def executar_ordem(simbolo, direcao, acao):
    if MODO_PAPEL:
        print(f"[PAPEL] {acao} {direcao} {simbolo}")
        return
    raise NotImplementedError("plugar ordem real")

def enviar(msg):
    print(msg)  # plugar Telegram aqui

# ================= REGRAS =================
def pode_operar(contexto, direcao):
    if contexto == "NEUTRO":
        return False
    if contexto == "ALTA" and direcao != "COMPRA":
        return False
    if contexto == "BAIXA" and direcao != "VENDA":
        return False
    return True

def tentar_abrir(sinal, contexto):
    if len(posicoes) >= MAX_POSICOES:
        return
    if any(p.simbolo == sinal["simbolo"] for p in posicoes):
        return
    if not pode_operar(contexto, sinal["direcao"]):
        return
    if sinal["confianca"] < CONF_MINIMA:
        return
    if sinal["range_pct"] < RANGE_MINIMO:
        return
    # segunda posicao: so se a primeira tambem esta a favor
    if posicoes and not pode_operar(contexto, posicoes[0].direcao):
        return

    preco = obter_preco(sinal["simbolo"])
    trade = Trade(
        simbolo=sinal["simbolo"],
        direcao=sinal["direcao"],
        entrada=preco,
        alvo_pct=sinal["alvo_pct"],
        stop_pct=sinal["stop_pct"],
        periodo=periodo_atual(),
    )
    executar_ordem(trade.simbolo, trade.direcao, "ABRIR")
    posicoes.append(trade)
    enviar(
        f"{trade.direcao} {trade.simbolo} | {trade.periodo}\n"
        f"Contexto: {contexto} | Conf: {sinal['confianca']}/5\n"
        f"Alvo: +{trade.alvo_pct*100:.2f}% | "
        f"Stop: -{trade.stop_pct*100:.2f}%"
    )

def fechar(trade, preco, motivo):
    var = trade.variacao(preco)
    resultado = VALOR_TRADE * var - TAXA
    s = stats[trade.periodo]
    s["w" if resultado > 0 else "l"] += 1
    s["resultado"] += resultado
    executar_ordem(trade.simbolo, trade.direcao, "FECHAR")
    posicoes.remove(trade)
    enviar(
        f"FECHOU {trade.simbolo} ({motivo}) | {trade.periodo}\n"
        f"Resultado: ${resultado:+.2f} ({var*100:+.2f}%)\n"
        f"Max favor: {trade.max_favor*100:+.2f}% | "
        f"Max contra: {trade.max_contra*100:+.2f}%\n"
        f"{trade.periodo}: {s['w']}W x {s['l']}L, "
        f"${s['resultado']:+.2f}"
    )

def acompanhar(trade):
    preco = obter_preco(trade.simbolo)
    var = trade.variacao(preco)
    trade.max_favor  = max(trade.max_favor, var)
    trade.max_contra = min(trade.max_contra, var)

    # arma o movel
    if not trade.movel_ativo and var >= MOVEL_ATIVA:
        trade.movel_ativo = True
        trade.piso = MOVEL_PISO
        enviar(f"MOVEL ATIVO {trade.simbolo}: "
               f"pior resultado {trade.piso*100:+.2f}%")

    # sobe o piso acompanhando
    if trade.movel_ativo:
        trade.piso = max(trade.piso, trade.max_favor - MOVEL_DIST)

    if var >= trade.alvo_pct:
        fechar(trade, preco, "ALVO")
    elif trade.movel_ativo and var <= trade.piso:
        fechar(trade, preco, "MOVEL")
    elif var <= -trade.stop_pct:
        fechar(trade, preco, "STOP")

def resumo_periodos():
    linhas = ["RESUMO POR PERIODO"]
    for p, s in stats.items():
        linhas.append(f"{p}: {s['w']}W x {s['l']}L, "
                      f"${s['resultado']:+.2f}")
    return "\n".join(linhas)

# ================= LOOP 24H (sem trava) =================
def main():
    enviar("Bot ligado 24h. NEUTRO nao opera. Movel em +0,25%.")
    ultimo_periodo = periodo_atual()
    while True:
        try:
            # virou o periodo: manda resumo, NAO para de operar
            atual = periodo_atual()
            if atual != ultimo_periodo:
                enviar(resumo_periodos())
                ultimo_periodo = atual

            contexto = contexto_btc()
            for sinal in gerar_sinais():
                tentar_abrir(sinal, contexto)
            for trade in list(posicoes):
                acompanhar(trade)
        except Exception as e:
            enviar(f"Erro no loop: {e}")
        time.sleep(INTERVALO)

if __name__ == "__main__":
    main()
