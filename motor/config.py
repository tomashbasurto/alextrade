"""Configuración de AlexTrade Señales. Edita aquí activos y parámetros."""

# ---------------- Activos ----------------
# ticker de Yahoo Finance -> (nombre visible, tipo, símbolo Stooq de respaldo)
ACTIVOS = {
    # Cripto
    "BTC-USD": ("Bitcoin", "cripto", None),
    "ETH-USD": ("Ethereum", "cripto", None),
    "SOL-USD": ("Solana", "cripto", None),
    "BNB-USD": ("BNB", "cripto", None),
    "XRP-USD": ("XRP", "cripto", None),
    # Acciones / índices
    "AAPL": ("Apple", "accion", "aapl.us"),
    "MSFT": ("Microsoft", "accion", "msft.us"),
    "NVDA": ("Nvidia", "accion", "nvda.us"),
    "TSLA": ("Tesla", "accion", "tsla.us"),
    "AMZN": ("Amazon", "accion", "amzn.us"),
    "GOOGL": ("Google", "accion", "googl.us"),
    "META": ("Meta", "accion", "meta.us"),
    "SPY": ("S&P 500 (SPY)", "accion", "spy.us"),
    "QQQ": ("Nasdaq 100 (QQQ)", "accion", "qqq.us"),
    "GLD": ("Oro ETF (GLD)", "accion", "gld.us"),
    "USO": ("Petróleo ETF (USO)", "accion", "uso.us"),
    # Materias primas (futuros)
    "GC=F": ("Oro", "materia", "gc.f"),
    "CL=F": ("Petróleo WTI", "materia", "cl.f"),
    "BZ=F": ("Petróleo Brent", "materia", "cb.f"),
}

# ---------------- Activos elegidos por el escáner ----------------
# Cada mes motor/escaner.py prueba ~130 activos; los que pasan el filtro se suman aquí solos.
NOMBRES = {"WMT": "Walmart", "RTX": "RTX", "ANET": "Arista Networks", "CAT": "Caterpillar", "SMH": "Semiconductores (SMH)",
    "REGN": "Regeneron", "AVGO": "Broadcom", "SBUX": "Starbucks", "PM": "Philip Morris", "T": "AT&T", "GE": "GE Aerospace",
    "BLK": "BlackRock", "PLTR": "Palantir", "KLAC": "KLA", "PANW": "Palo Alto Networks", "COST": "Costco",
    "NEAR-USD": "NEAR", "SLV": "Plata ETF (SLV)", "ISRG": "Intuitive Surgical", "ZTS": "Zoetis", "SPGI": "S&P Global",
    "GS": "Goldman Sachs", "LINK-USD": "Chainlink", "LIN": "Linde", "CRWD": "CrowdStrike", "BCH-USD": "Bitcoin Cash",
    "MA": "Mastercard", "XLK": "Tecnología (XLK)", "CRM": "Salesforce", "KO": "Coca-Cola", "LOW": "Lowe's",
    "JPM": "JPMorgan", "V": "Visa", "LLY": "Eli Lilly", "UNH": "UnitedHealth", "XOM": "Exxon Mobil", "HD": "Home Depot",
    "NFLX": "Netflix", "AMD": "AMD", "ORCL": "Oracle", "MU": "Micron", "LMT": "Lockheed Martin", "DIA": "Dow Jones (DIA)",
    "ADA-USD": "Cardano", "DOGE-USD": "Dogecoin", "AVAX-USD": "Avalanche", "LTC-USD": "Litecoin", "DOT-USD": "Polkadot"}


def _cargar_escaner():
    import json
    import os
    ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "data", "escaner.json")
    try:
        with open(ruta, encoding="utf-8") as f:
            filas = json.load(f).get("activos", [])
    except (OSError, ValueError):
        return
    for a in filas:
        t = a.get("ticker")
        if not a.get("pasa") or t in ACTIVOS:
            continue
        tipo = "cripto" if a.get("tipo") == "cripto" else "accion"
        stooq = None if tipo == "cripto" else t.lower().replace("-", ".") + ".us"
        ACTIVOS[t] = (NOMBRES.get(t, t.replace("-USD", "")), tipo, stooq)


_cargar_escaner()

# Ventas en corto: por defecto solo compras (long). Pon True para recibir también
# señales de venta en corto en oro y petróleo (en cripto/acciones requiere broker que lo permita).
PERMITIR_CORTOS = {"cripto": False, "accion": False, "materia": True}

# ---------------- Estrategia (seguir tendencia, swing en velas diarias) ----------------
EMA_RAPIDA = 20
EMA_MEDIA = 50
EMA_LENTA = 200
ADX_MIN = 20          # fuerza mínima de tendencia
ATR_STOP = 2.0        # stop loss = entrada - 2 ATR
ATR_TP1 = 2.0         # objetivo 1 (+2 ATR): sube el stop a la entrada (break-even)
ATR_TP2 = 4.0         # objetivo 2 de referencia (+4 ATR); con stop que sube no se cierra ahí
TRAILING_ATR = 2.5    # tras el objetivo 1, el stop sube a 2,5 ATR bajo el máximo (ganó en las pruebas)
CONFIANZA_MIN = 55    # no alerta entradas con puntaje menor

# ---------------- Gestión de riesgo ----------------
import os as _os
# Capital real: se lee del secreto privado CAPITAL_USD de GitHub (no se publica). Sin él, 1000 de referencia.
CAPITAL = float(_os.getenv("CAPITAL_USD") or 1000)
# Costo aproximado por lado (compra o venta). Acciones en Binance con montos chicos: ~1,4 % visto en la práctica.
# Se usa en las alertas, en el backtest de cada activo y en el escáner, para que los resultados sean los reales.
COSTO_LADO = {"accion": 0.014, "cripto": 0.001, "materia": 0.001}
MIN_ORDEN = 5.0       # orden mínima en Binance (USD)
RIESGO_POR_OPERACION = 0.01   # 1 % del capital arriesgado por operación

# ---------------- Backtest ----------------
ANIOS_BACKTEST = 8   # igual que el escáner
COMISION = 0.001      # costo por defecto si un mercado no aparece en COSTO_LADO
