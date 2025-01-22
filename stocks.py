import yfinance as yf
import pandas as pd
import numpy as np

def obtener_datos_ticker(tickers, periodo="1y"):
    """
    Obtiene datos avanzados de uno o varios tickers, calcula indicadores técnicos y organiza la información.

    Args:
        tickers (str or list): Símbolo(s) de los tickers (por ejemplo, "AAPL" o ["AAPL", "MSFT"]).
        periodo (str): Periodo para los datos históricos (por ejemplo, "1y", "6mo").

    Returns:
        dict: Un diccionario con información detallada de cada ticker.
    """
    if isinstance(tickers, str):
        tickers = [tickers]  # Convertir un solo ticker en lista

    resultados = {}

    for ticker_simbolo in tickers:
        print(f"Procesando {ticker_simbolo}...")
        try:
            # Crear objeto de Ticker
            ticker = yf.Ticker(ticker_simbolo)

            # Información General
            info = ticker.info or {}
            informacion_general = {
                "Nombre Corto": info.get("shortName", "No disponible"),
                "Sector": info.get("sector", "No disponible"),
                "Industria": info.get("industry", "No disponible"),
                "País": info.get("country", "No disponible"),
                "Capitalización de Mercado": info.get("marketCap"),
                "Beta": info.get("beta"),
                "Precio Actual": info.get("currentPrice"),
                "Relación P/E": info.get("forwardPE"),
                "Dividendo Rendimiento (%)": info.get("dividendYield"),
            }

            # Datos históricos
            data = ticker.history(period=periodo)
            if data.empty or not isinstance(data, pd.DataFrame):
                resultados[ticker_simbolo] = {"error": f"No se encontraron datos históricos para el ticker {ticker_simbolo}."}
                continue

            # Indicadores Técnicos Avanzados
            data['SMA_50'] = data['Close'].rolling(window=50).mean()
            data['EMA_20'] = data['Close'].ewm(span=20, adjust=False).mean()
            data['EMA_50'] = data['Close'].ewm(span=50, adjust=False).mean()
            data['EMA_100'] = data['Close'].ewm(span=100, adjust=False).mean()
            data['RSI'] = calcular_rsi(data['Close'])
            data['MACD'], data['Signal_Line'] = calcular_macd(data['Close'])
            data['ROC'] = data['Close'].pct_change(periods=12) * 100
            data['%K'], data['%D'] = calcular_stochastic(data['Close'], data['Low'], data['High'])
            data['BB_Middle'] = data['Close'].rolling(window=20).mean()
            data['BB_Upper'] = data['BB_Middle'] + (2 * data['Close'].rolling(window=20).std())
            data['BB_Lower'] = data['BB_Middle'] - (2 * data['Close'].rolling(window=20).std())
            data['ATR'] = calcular_atr(data['High'], data['Low'], data['Close'])
            data['ADL'] = calcular_adl(data['High'], data['Low'], data['Close'], data['Volume'])

            # Filtrar últimos 10 registros
            data_filtrada = data.tail(10)

            # Serializar datos históricos para la salida
            precios_historicos = data_filtrada.reset_index().to_dict(orient="records")

            # Otros Datos
            dividendos = ticker.dividends.tail(10).to_dict() if not ticker.dividends.empty else {}
            splits = ticker.splits.tail(10).to_dict() if not ticker.splits.empty else {}
            opciones = ticker.options or []
            recomendaciones = (
                ticker.recommendations.tail().to_dict() if ticker.recommendations is not None else "No disponible"
            )
            calendario = ticker.calendar if isinstance(ticker.calendar, dict) else ticker.calendar.to_dict()

            # Consolidar información
            resultados[ticker_simbolo] = {
                "Informacion General": informacion_general,
                "Precios Históricos": precios_historicos,
                "Indicadores Técnicos": {
                    "SMA_50": list(data_filtrada['SMA_50']),
                    "EMA_20": list(data_filtrada['EMA_20']),
                    "EMA_50": list(data_filtrada['EMA_50']),
                    "EMA_100": list(data_filtrada['EMA_100']),
                    "RSI": list(data_filtrada['RSI']),
                    "MACD": list(data_filtrada['MACD']),
                    "Signal_Line": list(data_filtrada['Signal_Line']),
                    "ROC": list(data_filtrada['ROC']),
                    "%K": list(data_filtrada['%K']),
                    "%D": list(data_filtrada['%D']),
                    "BB_Middle": list(data_filtrada['BB_Middle']),
                    "BB_Upper": list(data_filtrada['BB_Upper']),
                    "BB_Lower": list(data_filtrada['BB_Lower']),
                    "ATR": list(data_filtrada['ATR']),
                    "ADL": list(data_filtrada['ADL']),
                },
                "Dividendos": dividendos,
                "Splits de Acciones": splits,
                "Opciones Disponibles": opciones,
                "Recomendaciones de Analistas": recomendaciones,
                "Calendario Financiero": calendario,
            }
        except Exception as e:
            resultados[ticker_simbolo] = {"error": str(e)}

    return resultados



# Funciones auxiliares para indicadores técnicos
def calcular_rsi(series, window=14):
    delta = series.diff()
    gain = np.where(delta > 0, delta, 0)
    loss = np.where(delta < 0, -delta, 0)
    avg_gain = pd.Series(gain).rolling(window=window).mean()
    avg_loss = pd.Series(loss).rolling(window=window).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def calcular_macd(series, short_window=12, long_window=26, signal_window=9):
    short_ema = series.ewm(span=short_window, adjust=False).mean()
    long_ema = series.ewm(span=long_window, adjust=False).mean()
    macd = short_ema - long_ema
    signal_line = macd.ewm(span=signal_window, adjust=False).mean()
    return macd, signal_line

def calcular_stochastic(close, low, high, window=14):
    low_min = low.rolling(window=window).min()
    high_max = high.rolling(window=window).max()
    k = (close - low_min) / (high_max - low_min) * 100
    d = k.rolling(window=3).mean()
    return k, d

def calcular_atr(high, low, close, window=14):
    high_low = high - low
    high_close = np.abs(high - close.shift(1))
    low_close = np.abs(low - close.shift(1))
    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return true_range.rolling(window=window).mean()

def calcular_adl(high, low, close, volume):
    clv = ((close - low) - (high - close)) / (high - low)
    return (clv * volume).cumsum()
