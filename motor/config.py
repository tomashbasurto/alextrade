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
ATR_TP2 = 4.0         # objetivo 2 (+4 ATR): cierra la operación
CONFIANZA_MIN = 55    # no alerta entradas con puntaje menor

# ---------------- Gestión de riesgo ----------------
CAPITAL = 1000.0      # capital de referencia en USD (solo para calcular tamaño sugerido)
RIESGO_POR_OPERACION = 0.01   # 1 % del capital arriesgado por operación

# ---------------- Backtest ----------------
ANIOS_BACKTEST = 5
COMISION = 0.001      # 0,1 % por lado
