"""Descarga de velas diarias reales: Yahoo Finance, con respaldo en Stooq y Kraken."""
import io
import time

import pandas as pd
import requests

KRAKEN = {"BTC-USD": "XBTUSD", "ETH-USD": "ETHUSD", "SOL-USD": "SOLUSD", "XRP-USD": "XRPUSD"}
COLS = ["Open", "High", "Low", "Close", "Volume"]


def _yahoo(ticker, anios):
    import yfinance as yf
    df = yf.download(ticker, period=f"{anios}y", interval="1d", progress=False,
                     auto_adjust=True, threads=False)
    if df is None or df.empty:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df[COLS]


def _stooq(sym):
    url = f"https://stooq.com/q/d/l/?s={sym}&i=d"
    t = requests.get(url, timeout=30).text
    df = pd.read_csv(io.StringIO(t))
    if "Date" not in df:
        return None
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date")
    if "Volume" not in df:
        df["Volume"] = 0
    return df[COLS]


def _kraken(pair):
    url = f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=1440"
    j = requests.get(url, timeout=30).json()
    if j.get("error"):
        return None
    filas = next(v for k, v in j["result"].items() if k != "last")
    df = pd.DataFrame(filas, columns=["t", "Open", "High", "Low", "Close", "vwap", "Volume", "n"])
    df.index = pd.to_datetime(df["t"], unit="s")
    return df[COLS].astype(float)


def velas(ticker, stooq=None, anios=5):
    """Devuelve DataFrame diario (índice fecha) o None si ninguna fuente responde."""
    fuentes = [("Yahoo", lambda: _yahoo(ticker, anios))]
    if stooq:
        fuentes.append(("Stooq", lambda: _stooq(stooq)))
    if ticker in KRAKEN:
        fuentes.append(("Kraken", lambda: _kraken(KRAKEN[ticker])))
    for nombre, f in fuentes:
        for intento in range(2):
            try:
                df = f()
                if df is not None and len(df) > 260:
                    df = df.dropna()
                    df.index = pd.to_datetime(df.index).tz_localize(None)
                    df.attrs["fuente"] = nombre
                    return df
            except Exception as e:  # noqa: BLE001
                print(f"  {ticker} {nombre} falló: {e}")
            time.sleep(2)
    return None
