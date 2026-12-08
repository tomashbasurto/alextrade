"""Compara variantes de la estrategia en los mismos datos (web/data/experimentos.json).

Variantes: salida por tiempo, stop que sube (trailing), objetivo 1 más cerca, filtro de mercado
(S&P 500 sobre su EMA200), cripto en velas de 4 h, y combinaciones. Acciones se miden con dos
costos: 0,1 % por lado (montos grandes) y 1,4 % por lado (costo real visto con ~$12 en Binance).
"""
import json
import os
import sys
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import config as C  # noqa: E402
import datos  # noqa: E402
import estrategia as E  # noqa: E402

BASE = {"stop": 2.0, "tp1": 2.0, "tp2": 4.0, "trail": None, "max_barras": None, "filtro": False}
VARIANTES = {
    "Actual": {},
    "Salida por tiempo": {"max_barras": 10},
    "Stop que sube": {"trail": 2.5, "tp2": 99},
    "Objetivo 1 más cerca": {"tp1": 1.5},
    "Filtro de mercado": {"filtro": True},
    "Tiempo + filtro": {"max_barras": 10, "filtro": True},
    "Tiempo + stop que sube + filtro": {"max_barras": 10, "trail": 2.5, "tp2": 99, "filtro": True},
}


def simular(df, p, costo, filtro=None, horas_barra=24):
    ops, pos, ini = [], None, C.EMA_LENTA + 5
    for i in range(ini, len(df)):
        r = df.iloc[i]
        if pos:
            pos["barras"] += 1
            riesgo = pos["e"] - pos["stop0"]
            rr = lambda px: (px - pos["e"]) / riesgo  # noqa: E731
            pos["maximo"] = max(pos["maximo"], r.High)
            fin = None
            if r.Low <= pos["stop"]:
                px = r.Open if r.Open < pos["stop"] else pos["stop"]
                pos["r"] += pos["abierta"] * rr(px)
                fin = "stop"
            else:
                if not pos["tp1_ok"] and r.High >= pos["tp1"]:
                    pos["r"] += 0.5 * rr(pos["tp1"])
                    pos["abierta"], pos["tp1_ok"], pos["stop"] = 0.5, True, max(pos["stop"], pos["e"])
                if r.High >= pos["tp2"]:
                    pos["r"] += pos["abierta"] * rr(pos["tp2"])
                    fin = "tp2"
                elif r.Close < r.ema50:
                    pos["r"] += pos["abierta"] * rr(r.Close)
                    fin = "tendencia"
                elif p["max_barras"] and not pos["tp1_ok"] and pos["barras"] >= p["max_barras"]:
                    pos["r"] += pos["abierta"] * rr(r.Close)
                    fin = "tiempo"
                elif p["trail"] and pos["tp1_ok"]:
                    pos["stop"] = max(pos["stop"], pos["maximo"] - p["trail"] * pos["atr"])
            if fin:
                pct = pos["r"] * riesgo / pos["e"] * 100 - 2 * costo * 100
                ops.append({"pct": pct, "dias": pos["barras"] * horas_barra / 24, "fin": fin})
                pos = None
            continue
        if filtro is not None and not filtro.get(df.index[i].normalize(), True):
            continue
        sig = E.senal(df, i, False)
        if sig:
            e, a = sig["entrada"], sig["atr"]
            pos = {"e": e, "atr": a, "stop": e - p["stop"] * a, "stop0": e - p["stop"] * a,
                   "tp1": e + p["tp1"] * a, "tp2": e + p["tp2"] * a, "tp1_ok": False,
                   "abierta": 1.0, "r": 0.0, "barras": 0, "maximo": r.High}
    return ops


def resumen(ops, anios, n_activos):
    if not ops:
        return {"operaciones": 0}
    g = [o["pct"] for o in ops if o["pct"] > 0]
    p = [-o["pct"] for o in ops if o["pct"] <= 0]
    prom = sum(o["pct"] for o in ops) / len(ops)
    dias = sum(o["dias"] for o in ops) / len(ops)
    return {"operaciones": len(ops), "acierto": round(100 * len(g) / len(ops), 1),
            "factor": round(sum(g) / sum(p), 2) if sum(p) else None,
            "prom_pct": round(prom, 2), "dias_prom": round(dias, 1),
            "pct_por_dia": round(prom / dias, 3) if dias else None,
            "oper_por_mes": round(len(ops) / (anios * 12), 1)}


def velas_4h(ticker):
    import yfinance as yf
    df = yf.download(ticker, period="730d", interval="1h", progress=False, auto_adjust=True, threads=False)
    if df is None or df.empty:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df.resample("4h").agg({"Open": "first", "High": "max", "Low": "min",
                                  "Close": "last", "Volume": "sum"}).dropna()


def main():
    anios = C.ANIOS_BACKTEST
    spy = E.calcular(datos.velas("SPY", "spy.us", anios))
    filtro = {d.normalize(): bool(c > e) for d, c, e in zip(spy.index, spy.Close, spy.ema200)}
    acc = {t: v for t, v in C.ACTIVOS.items() if v[1] == "accion"}
    cri = {t: v for t, v in C.ACTIVOS.items() if v[1] == "cripto"}
    dfs = {}
    for t, (_, _, stooq) in list(acc.items()) + list(cri.items()):
        print("→", t)
        df = datos.velas(t, stooq, anios)
        if df is not None:
            dfs[t] = E.calcular(df)
    filas = []
    for nombre, cambios in VARIANTES.items():
        p = dict(BASE, **cambios)
        for grupo, lista, costos in (("Acciones y ETFs", acc, (("0,1 %", 0.001), ("1,4 % (tu costo real)", 0.014))),
                                     ("Cripto diario", cri, (("0,1 %", 0.001),))):
            if p["filtro"] and grupo != "Acciones y ETFs":
                continue
            for etiqueta, costo in costos:
                ops = []
                for t in lista:
                    if t in dfs:
                        ops += simular(dfs[t], p, costo, filtro if p["filtro"] else None)
                filas.append(dict(variante=nombre, grupo=grupo, costo=etiqueta,
                                  **resumen(ops, anios, len(lista))))
    # cripto en velas de 4 horas (último ~2 años)
    d4 = {}
    for t in cri:
        print("→ 4h", t)
        try:
            df = velas_4h(t)
            if df is not None and len(df) > 400:
                d4[t] = E.calcular(df)
        except Exception as ex:  # noqa: BLE001
            print("  4h falló", t, ex)
    anios4 = 2
    for nombre, cambios in (("Cripto 4 h", {}), ("Cripto 4 h + salida por tiempo", {"max_barras": 30}),
                            ("Cripto 4 h + stop que sube", {"trail": 2.5, "tp2": 99})):
        p = dict(BASE, **cambios)
        ops = []
        for t, df in d4.items():
            ops += simular(df, p, 0.001, None, horas_barra=4)
        filas.append(dict(variante=nombre, grupo="Cripto 4 h", costo="0,1 %", **resumen(ops, anios4, len(d4))))
        # comparación justa: cripto diario en el mismo periodo de ~2 años
    ops = []
    desde = pd.Timestamp.now() - pd.Timedelta(days=730)
    for t in cri:
        if t in dfs:
            df = dfs[t]
            ops += [o for o in simular(df[df.index >= desde - pd.Timedelta(days=300)], dict(BASE), 0.001)]
    filas.append(dict(variante="Cripto diario (mismos 2 años)", grupo="Cripto 4 h", costo="0,1 %",
                      **resumen(ops, anios4, len(cri))))
    salida = {"generado": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "anios": anios, "filas": filas}
    ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "data", "experimentos.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    for fi in filas:
        print(fi)


if __name__ == "__main__":
    main()
