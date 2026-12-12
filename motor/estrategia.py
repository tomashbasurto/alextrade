"""Indicadores, señales y backtest de la estrategia de seguimiento de tendencia."""
import numpy as np
import pandas as pd

import config as C


# ---------------- Indicadores ----------------
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)


def atr_adx(df, n=14):
    h, l, c = df["High"], df["Low"], df["Close"]
    pc = c.shift()
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean()
    up, dn = h.diff(), -l.diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi = 100 * pdm.ewm(alpha=1 / n, adjust=False).mean() / atr
    mdi = 100 * mdm.ewm(alpha=1 / n, adjust=False).mean() / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    adx = dx.ewm(alpha=1 / n, adjust=False).mean().fillna(0)
    return atr, adx, pdi.fillna(0), mdi.fillna(0)


def calcular(df):
    df = df.copy()
    c = df["Close"]
    df["ema20"] = ema(c, C.EMA_RAPIDA)
    df["ema50"] = ema(c, C.EMA_MEDIA)
    df["ema200"] = ema(c, C.EMA_LENTA)
    macd = ema(c, 12) - ema(c, 26)
    df["macd"] = macd
    df["macd_sig"] = ema(macd, 9)
    df["rsi"] = rsi(c)
    df["atr"], df["adx"], df["pdi"], df["mdi"] = atr_adx(df)
    vol = df["Volume"] if "Volume" in df else pd.Series(0, index=df.index)
    df["vol_rel"] = (vol / vol.rolling(20).mean()).replace([np.inf, -np.inf], np.nan).fillna(1)
    return df


# ---------------- Señal de entrada en una vela cerrada ----------------
def senal(df, i, permitir_corto=False):
    """Devuelve dict con la señal en la vela i (cerrada) o None."""
    if i < C.EMA_LENTA + 5:
        return None
    r, p = df.iloc[i], df.iloc[i - 1]
    for lado in ("compra", "venta"):
        if lado == "venta" and not permitir_corto:
            continue
        s = 1 if lado == "compra" else -1
        tendencia = (
            s * (r.Close - r.ema200) > 0
            and s * (r.ema20 - r.ema50) > 0
            and r.adx >= C.ADX_MIN
            and s * (r.pdi - r.mdi) > 0
        )
        if not tendencia:
            continue
        motivos = []
        if s * (r.macd - r.macd_sig) > 0 and s * (p.macd - p.macd_sig) <= 0:
            motivos.append("cruce MACD")
        if s * (p.ema20 - p.ema50) <= 0:
            motivos.append("cruce EMA20/EMA50")
        toca = r.Low <= r.ema20 if s == 1 else r.High >= r.ema20
        if toca and s * (r.Close - r.ema20) > 0 and s * (r.Close - r.Open) > 0:
            motivos.append("rebote en EMA20")
        if not motivos:
            continue
        conf = confianza(df, i, s)
        if conf < C.CONFIANZA_MIN:
            continue
        entrada = float(r.Close)
        a = float(r.atr)
        return {
            "lado": lado,
            "entrada": entrada,
            "stop": entrada - s * C.ATR_STOP * a,
            "tp1": entrada + s * C.ATR_TP1 * a,
            "tp2": entrada + s * C.ATR_TP2 * a,
            "atr": a,
            "confianza": conf,
            "motivo": " + ".join(motivos),
        }
    return None


def confianza(df, i, s):
    r = df.iloc[i]
    pts = 40
    pts += min(20, max(0, r.adx - C.ADX_MIN))           # fuerza de la tendencia
    if r.vol_rel > 1.2:
        pts += 10                                        # volumen sobre el promedio
    rs = r.rsi if s == 1 else 100 - r.rsi
    if 50 <= rs <= 70:
        pts += 15
    elif rs > 75:
        pts -= 15                                        # demasiado extendido
    if s * (r.macd - r.macd_sig) > 0:
        pts += 10
    if s * (r.ema50 - df.ema50.iloc[i - 5]) > 0:
        pts += 5                                         # EMA50 con pendiente a favor
    return int(max(0, min(100, round(pts))))


# ---------------- Gestión de una posición abierta en una vela ----------------
def gestionar(pos, r, revisar_tendencia=True):
    """Actualiza la posición con la vela r. Devuelve lista de eventos.
    pos: dict con lado, entrada, stop, tp1, tp2, tp1_ok, abierta (fracción 1 o 0.5), r_acum."""
    s = 1 if pos["lado"] == "compra" else -1
    riesgo = abs(pos["entrada"] - pos["stop_inicial"])
    eventos = []

    def r_de(precio):
        return s * (precio - pos["entrada"]) / riesgo if riesgo else 0

    bajo, alto = (r.Low, r.High) if s == 1 else (r.High, r.Low)
    # 1) stop (conservador: si en la misma vela tocó stop y objetivo, cuenta el stop)
    if s * (bajo - pos["stop"]) <= 0:
        precio = r.Open if s * (r.Open - pos["stop"]) < 0 else pos["stop"]
        pos["r_acum"] += pos["abierta"] * r_de(precio)
        tipo = "break_even" if pos["tp1_ok"] else "stop"
        eventos.append({"tipo": tipo, "precio": float(precio)})
        pos["abierta"] = 0
        return eventos
    # 2) objetivo 1: cierra la mitad y sube stop a la entrada
    if not pos["tp1_ok"] and s * (alto - pos["tp1"]) >= 0:
        pos["r_acum"] += 0.5 * r_de(pos["tp1"])
        pos["abierta"] = 0.5
        pos["tp1_ok"] = True
        pos["stop"] = pos["entrada"]
        eventos.append({"tipo": "tp1", "precio": float(pos["tp1"])})
    # 3) objetivo 2: cierra el resto (solo si no se usa el stop que sube)
    if not C.TRAILING_ATR and s * (alto - pos["tp2"]) >= 0:
        pos["r_acum"] += pos["abierta"] * r_de(pos["tp2"])
        pos["abierta"] = 0
        eventos.append({"tipo": "tp2", "precio": float(pos["tp2"])})
        return eventos
    # 4) tendencia rota: cierre de vela al otro lado de la EMA50
    if revisar_tendencia and s * (r.Close - r.ema50) < 0:
        pos["r_acum"] += pos["abierta"] * r_de(r.Close)
        pos["abierta"] = 0
        eventos.append({"tipo": "tendencia_rota", "precio": float(r.Close)})
        return eventos
    # 5) stop que sube: después del objetivo 1 sigue al precio a TRAILING_ATR de distancia
    if C.TRAILING_ATR and pos["tp1_ok"]:
        atr = pos.get("atr") or abs(pos["tp1"] - pos["entrada"]) / C.ATR_TP1
        ext = pos.get("extremo", pos["entrada"])
        ext = max(ext, r.High) if s == 1 else min(ext, r.Low)
        pos["extremo"] = float(ext)
        nuevo = ext - s * C.TRAILING_ATR * atr
        if s * (nuevo - pos["stop"]) > 0:
            pos["stop"] = float(nuevo)
            avisado = pos.get("stop_avisado", pos["entrada"])
            if s * (nuevo - avisado) >= 0.5 * atr:
                pos["stop_avisado"] = float(nuevo)
                eventos.append({"tipo": "stop_sube", "precio": float(nuevo)})
    return eventos


def nueva_posicion(sig, fecha):
    return {
        "lado": sig["lado"], "entrada": sig["entrada"], "stop": sig["stop"],
        "stop_inicial": sig["stop"], "tp1": sig["tp1"], "tp2": sig["tp2"],
        "tp1_ok": False, "abierta": 1.0, "r_acum": 0.0, "fecha": fecha,
        "confianza": sig["confianza"], "motivo": sig["motivo"], "atr": sig["atr"],
    }


def resultado_pct(pos):
    """Rentabilidad % aproximada de la operación completa."""
    riesgo_pct = abs(pos["entrada"] - pos["stop_inicial"]) / pos["entrada"]
    return pos["r_acum"] * riesgo_pct * 100


# ---------------- Backtest ----------------
def backtest(df, permitir_corto=False, todas=False, costo=None):
    """costo: comisión por lado (0,014 = 1,4 %). Sin dato usa C.COMISION."""
    costo = C.COMISION if costo is None else costo
    ops, pos = [], None
    capital, pico, max_dd = 1.0, 1.0, 0.0
    for i in range(C.EMA_LENTA + 5, len(df)):
        r = df.iloc[i]
        if pos:
            gestionar(pos, r)
            if pos["abierta"] == 0:
                pct = resultado_pct(pos) - 2 * costo * 100
                capital *= 1 + pct / 100 * 0.25   # 25 % del capital por operación
                pico = max(pico, capital)
                max_dd = max(max_dd, 1 - capital / pico)
                ops.append({"fecha": pos["fecha"], "salida": str(df.index[i].date()),
                            "lado": pos["lado"], "r": round(pos["r_acum"], 2),
                            "pct": round(pct, 2)})
                pos = None
            continue
        sig = senal(df, i, permitir_corto)
        if sig:
            pos = nueva_posicion(sig, str(df.index[i].date()))
    n = len(ops)
    if n == 0:
        return {"operaciones": 0}
    gan = [o for o in ops if o["pct"] > 0]
    sum_g = sum(o["pct"] for o in gan)
    sum_p = -sum(o["pct"] for o in ops if o["pct"] <= 0)
    ini = df.Close.iloc[C.EMA_LENTA + 5]
    return {
        "operaciones": n,
        "acierto": round(100 * len(gan) / n, 1),
        "factor_beneficio": round(sum_g / sum_p, 2) if sum_p else None,
        "r_promedio": round(sum(o["r"] for o in ops) / n, 2),
        "retorno_estrategia": round((capital - 1) * 100, 1),
        "retorno_comprar_mantener": round((df.Close.iloc[-1] / ini - 1) * 100, 1),
        "max_drawdown": round(max_dd * 100, 1),
        "desde": str(df.index[C.EMA_LENTA + 5].date()),
        "costo_lado": round(costo * 100, 2),
        "ultimas": ops if todas else ops[-8:],
    }
