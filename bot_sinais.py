from iqoptionapi.stable_api import IQ_Option
import pandas as pd
from ta.trend import EMAIndicator, MACD
from ta.momentum import RSIIndicator
from ta.volatility import BollingerBands
from datetime import datetime
import pytz
import time
import requests

# ---------------- CONFIGURAÇÕES ----------------
EMAIL = "alissondelatore@icloud.com"
SENHA = "@Delatore048"

TELEGRAM_TOKEN = "8979912480:AAEF4-Ih1o_dxw4WyhEv0O0Kb6Ja1jq_aD4"
TELEGRAM_CHAT_ID = 8594794040

ativo = "BTCUSD"
tempo_vela = 60
tempo_expiracao = 180
atualizar_segundos = 2
limite_velas = 120
fuso_brasil = pytz.timezone("America/Sao_Paulo")

PERIODO_EMA9 = 9
PERIODO_EMA21 = 21
PERIODO_RSI = 14
PERIODO_MACD_RAPIDO = 12
PERIODO_MACD_LENTO = 26
PERIODO_MACD_SINAL = 9
PERIODO_BANDAS = 20
DESVIO_BANDAS = 2

ultimo_sinal = ""
operacao_ativa = None
# ------------------------------------------------

def enviar_telegram(mensagem):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, {"chat_id": TELEGRAM_CHAT_ID, "text": mensagem, "parse_mode": "Markdown"}, timeout=10)
    except Exception as e:
        print(f"Erro Telegram: {e}")

print("🔄 Conectando à IQ Option...")
iq = IQ_Option(EMAIL, SENHA)
status, motivo = iq.connect()

if not status:
    print(f"❌ Falha: {motivo}")
    exit()
else:
    print("✅ Conectado! Bot iniciado na nuvem.")
    enviar_telegram("✅ *Bot ativado 24h* 🚀\n📊 Velas 1min | ⏳ Expira 3min\n🔁 Rodando sem precisar do PC ligado!")

def pegar_dados():
    try:
        velas = iq.get_candles(ativo, tempo_vela, limite_velas, time.time())
        df = pd.DataFrame(velas)
        df.columns = ["tempo", "abertura", "maxima", "minima", "fechamento", "volume"]
        df["tempo"] = pd.to_datetime(df["tempo"], unit="s", utc=True).dt.tz_convert(fuso_brasil)
        return df
    except Exception as e:
        print(f"Erro ao pegar dados: {e}")
        return None

def calcular_indicadores(df):
    if df is None or len(df) < 50:
        return None
    fechamento = df["fechamento"].astype(float)
    df["ema9"] = EMAIndicator(close=fechamento, window=PERIODO_EMA9).ema_indicator()
    df["ema21"] = EMAIndicator(close=fechamento, window=PERIODO_EMA21).ema_indicator()
    df["rsi"] = RSIIndicator(close=fechamento, window=PERIODO_RSI).rsi()
    macd = MACD(close=fechamento, window_fast=PERIODO_MACD_RAPIDO, window_slow=PERIODO_MACD_LENTO, window_sign=PERIODO_MACD_SINAL)
    df["macd"], df["macd_sinal"], df["macd_hist"] = macd.macd(), macd.macd_signal(), macd.macd_diff()
    bandas = BollingerBands(close=fechamento, window=PERIODO_BANDAS, window_dev=DESVIO_BANDAS)
    df["bb_sup"], df["bb_inf"] = bandas.bollinger_hband(), bandas.bollinger_lband()
    return df.dropna().reset_index(drop=True)

def verificar_resultado(df):
    global operacao_ativa
    if not operacao_ativa:
        return
    tipo, preco_entrada, hora_entrada = operacao_ativa
    agora = datetime.now(fuso_brasil)
    if (agora - hora_entrada).total_seconds() < tempo_expiracao:
        return
    preco_final = df.iloc[-1]["fechamento"]
    if tipo == "COMPRA":
        res = "🟢✅ WIN" if preco_final > preco_entrada else "🔴❌ LOSS"
    else:
        res = "🟢✅ WIN" if preco_final < preco_entrada else "🔴❌ LOSS"
    msg = f"""📊 *RESULTADO DA OPERAÇÃO* 📊
⏰ Entrada: {hora_entrada.strftime("%H:%M:%S")}
💰 Preço Entrada: {preco_entrada:.2f}
💲 Preço Final: {preco_final:.2f}
{res}"""
    enviar_telegram(msg)
    operacao_ativa = None

def gerar_sinal(df):
    global operacao_ativa
    if len(df) < 2:
        return "AGUARDAR", 0, 0, 0, 0, 0, 0, 0, 0, ""
    atual = df.iloc[-1]
    anterior = df.iloc[-2]
    hora = datetime.now(fuso_brasil).strftime("%H:%M:%S")
    hora_completa = datetime.now(fuso_brasil)

    if (atual["ema9"] > atual["ema21"] and anterior["ema9"] > anterior["ema21"] and
        atual["fechamento"] > atual["ema9"] and anterior["fechamento"] > anterior["ema9"] and
        42 < atual["rsi"] < 68 and
        atual["macd"] > atual["macd_sinal"] and anterior["macd"] > anterior["macd_sinal"] and
        atual["fechamento"] < atual["bb_sup"] * 0.98):
        operacao_ativa = ("COMPRA", atual["fechamento"], hora_completa)
        return "COMPRA", atual["fechamento"], atual["rsi"], atual["macd"], atual["macd_sinal"], atual["ema9"], atual["ema21"], atual["bb_sup"], atual["bb_inf"], hora

    if (atual["ema9"] < atual["ema21"] and anterior["ema9"] < anterior["ema21"] and
        atual["fechamento"] < atual["ema9"] and anterior["fechamento"] < anterior["ema9"] and
        32 < atual["rsi"] < 58 and
        atual["macd"] < atual["macd_sinal"] and anterior["macd"] < anterior["macd_sinal"] and
        atual["fechamento"] > atual["bb_inf"] * 1.02):
        operacao_ativa = ("VENDA", atual["fechamento"], hora_completa)
        return "VENDA", atual["fechamento"], atual["rsi"], atual["macd"], atual["macd_sinal"], atual["ema9"], atual["ema21"], atual["bb_sup"], atual["bb_inf"], hora

    return "AGUARDAR", atual["fechamento"], atual["rsi"], atual["macd"], atual["macd_sinal"], atual["ema9"], atual["ema21"], atual["bb_sup"], atual["bb_inf"], hora

def processar_sinal(tipo, preco, rsi, macd, macd_sinal, ema9, ema21, bb_sup, bb_inf, hora):
    global ultimo_sinal
    if tipo == ultimo_sinal or tipo == "AGUARDAR":
        return
    ultimo_sinal = tipo

    if tipo == "COMPRA":
        msg = f"""🟢 *SINAL DE COMPRA* 🟢
⏰ Horário: {hora}
📊 Vela: 1min | ⏳ Expira: 3min
💹 Ativo: BTCUSD
💰 Preço: {preco:.2f}

✅ Condições confirmadas
📩 Resultado enviado automaticamente em 3min!"""
    else:
        msg = f"""🔴 *SINAL DE VENDA* 🔴
⏰ Horário: {hora}
📊 Vela: 1min | ⏳ Expira: 3min
💹 Ativo: BTCUSD
💰 Preço: {preco:.2f}

✅ Condições confirmadas
📩 Resultado enviado automaticamente em 3min!"""
    enviar_telegram(msg)

def loop_principal():
    while True:
        df = calcular_indicadores(pegar_dados())
        if df is not None:
            verificar_resultado(df)
            processar_sinal(*gerar_sinal(df))
        time.sleep(atualizar_segundos)

if __name__ == "__main__":
    try:
        loop_principal()
    except KeyboardInterrupt:
        enviar_telegram("⚠️ *Bot foi encerrado!*")
        try:
            iq.close_connect()
        except:
            pass