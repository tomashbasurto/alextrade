"""AlexTrade Señales: revisa mercados, gestiona operaciones, envía alertas y genera signals.json.

Uso:  python motor/run.py            (ejecución normal)
      python motor/run.py --resumen  (además envía resumen diario por Telegram)
"""
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import alertas as A  # noqa: E402
import config as C  # noqa: E402
import datos  # noqa: E402
import estrategia as E  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F_ESTADO = os.path.join(RAIZ, "data", "estado.json")
F_SALIDA = os.path.join(RAIZ, "web", "data", "signals.json")


def cargar():
    if os.path.exists(F_ESTADO):
        with open(F_ESTADO, encoding="utf-8") as f:
            return json.load(f)
    return {"abiertas": {}, "historial": [], "alertas": [], "ultima_senal": {}}


def guardar(obj, ruta):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=float)


def r2(x, nd=None):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    x = float(x)
    if nd is None:
        nd = 2 if abs(x) >= 10 else 4 if abs(x) >= 1 else 6
    return round(x, nd)


def tamano(sig):
    riesgo = C.CAPITAL * C.RIESGO_POR_OPERACION
    dist = abs(sig["entrada"] - sig["stop"])
    u = riesgo / dist if dist else 0
    return {"unidades": u, "valor": u * sig["entrada"], "riesgo": riesgo}


def registrar(estado, tipo, ticker, nombre, texto, ahora):
    estado["alertas"].insert(0, {"fecha": ahora, "tipo": tipo, "ticker": ticker,
                                 "nombre": nombre, "texto": texto})
    estado["alertas"] = estado["alertas"][:100]


def main():
    resumen = "--resumen" in sys.argv
    ahora_dt = datetime.now(timezone.utc)
    if os.getenv("HOY_PRUEBA"):  # solo para pruebas
        ahora_dt = datetime.fromisoformat(os.getenv("HOY_PRUEBA")).replace(tzinfo=timezone.utc)
    ahora = ahora_dt.strftime("%Y-%m-%d %H:%M UTC")
    hoy = ahora_dt.date()
    estado = cargar()
    salida = []

    lista = dict(C.ACTIVOS)
    for t, p in estado["abiertas"].items():
        if t not in lista:
            lista[t] = (p.get("nombre", t), p.get("tipo", "accion"), p.get("stooq"))
    for ticker, (nombre, tipo, stooq) in lista.items():
        print(f"→ {ticker}")
        df = datos.velas(ticker, stooq, C.ANIOS_BACKTEST)
        if df is None:
            salida.append({"ticker": ticker, "nombre": nombre, "tipo": tipo, "error": "sin datos"})
            continue
        fuente = df.attrs.get("fuente", "")
        df = E.calcular(df)
        cerr = df[df.index.date < hoy]            # solo velas diarias cerradas
        parcial = df[df.index.date >= hoy]
        corto = C.PERMITIR_CORTOS.get(tipo, False)
        bt = E.backtest(cerr, corto)

        # ---- 1) gestionar operación abierta ----
        pos = estado["abiertas"].get(ticker)
        if pos:
            pendientes = cerr[cerr.index.date > datetime.fromisoformat(pos["ultima_vela"]).date()]
            filas = [(f, r, True) for f, r in pendientes.iterrows()]
            filas += [(f, r, False) for f, r in parcial.iterrows()]   # vela de hoy: solo stop/objetivos
            for f, r, cerrada in filas:
                for ev in E.gestionar(pos, r, revisar_tendencia=cerrada):
                    res = E.resultado_pct(pos)
                    txt = A.msg_evento(nombre, ticker, ev, pos, res)
                    A.enviar(txt)
                    registrar(estado, ev["tipo"], ticker, nombre, txt, ahora)
                if cerrada:
                    pos["ultima_vela"] = str(f.date())
                if pos["abierta"] == 0:
                    estado["historial"].insert(0, {
                        "ticker": ticker, "nombre": nombre, "lado": pos["lado"],
                        "fecha": pos["fecha"], "salida": str(f.date()),
                        "entrada": r2(pos["entrada"]), "resultado": round(E.resultado_pct(pos), 2),
                        "r": round(pos["r_acum"], 2)})
                    estado["historial"] = estado["historial"][:200]
                    del estado["abiertas"][ticker]
                    pos = None
                    break

        # ---- 2) buscar nueva entrada en la última vela cerrada ----
        ult = str(cerr.index[-1].date())
        sig = E.senal(cerr, len(cerr) - 1, corto)
        if not pos and sig and estado["ultima_senal"].get(ticker) != ult:
            tam = tamano(sig)
            txt = A.msg_entrada(nombre, ticker, sig, tam, bt)
            A.enviar(txt)
            registrar(estado, "entrada", ticker, nombre, txt, ahora)
            estado["ultima_senal"][ticker] = ult
            pos = E.nueva_posicion(sig, ult)
            pos["ultima_vela"] = ult
            pos["tamano"] = {k: r2(v) for k, v in tam.items()}
            pos["nombre"], pos["tipo"], pos["stooq"] = nombre, tipo, stooq
            estado["abiertas"][ticker] = pos

        # ---- 3) resumen para la app ----
        r = df.iloc[-1]
        rc = cerr.iloc[-1]
        if rc.Close > rc.ema200 and rc.ema20 > rc.ema50:
            tend = "alcista"
        elif rc.Close < rc.ema200 and rc.ema20 < rc.ema50:
            tend = "bajista"
        else:
            tend = "lateral"
        if pos:
            est, nota = "en_operacion", f"Operación de {pos['lado']} abierta desde {pos['fecha']}"
        elif tend == "alcista" and rc.adx >= C.ADX_MIN:
            est, nota = "vigilando", "Tendencia alcista fuerte: esperando gatillo de entrada"
        elif tend == "bajista" and corto and rc.adx >= C.ADX_MIN:
            est, nota = "vigilando", "Tendencia bajista fuerte: esperando gatillo de venta"
        elif tend == "bajista":
            est, nota = "fuera", "Tendencia bajista: no se compra"
        else:
            est, nota = "fuera", "Sin tendencia clara (mercado lateral)"
        v = df.tail(150)
        salida.append({
            "ticker": ticker, "nombre": nombre, "tipo": tipo, "fuente": fuente,
            "precio": r2(r.Close), "cambio": r2((r.Close / df.Close.iloc[-2] - 1) * 100, 2),
            "tendencia": tend, "estado": est, "nota": nota,
            "rsi": r2(rc.rsi, 1), "adx": r2(rc.adx, 1),
            "backtest": bt,
            "velas": [[str(f.date()), r2(x.Open), r2(x.High), r2(x.Low), r2(x.Close),
                       r2(x.ema20), r2(x.ema50), r2(x.ema200)] for f, x in v.iterrows()],
        })

    # abiertas enriquecidas con precio actual
    precios = {a["ticker"]: a.get("precio") for a in salida}
    abiertas = []
    for t, p in estado["abiertas"].items():
        s = 1 if p["lado"] == "compra" else -1
        pr = precios.get(t)
        abiertas.append({"ticker": t, "nombre": lista.get(t, (p.get("nombre", t),))[0], "lado": p["lado"],
                         "fecha": p["fecha"], "entrada": r2(p["entrada"]), "stop": r2(p["stop"]),
                         "tp1": r2(p["tp1"]), "tp2": r2(p["tp2"]), "tp1_ok": p["tp1_ok"],
                         "confianza": p["confianza"], "motivo": p["motivo"], "precio": pr,
                         "tamano": p.get("tamano"),
                         "flotante": r2(s * (pr / p["entrada"] - 1) * 100, 2) if pr else None})

    hist = estado["historial"]
    stats = {}
    if hist:
        g = [h for h in hist if h["resultado"] > 0]
        stats = {"cerradas": len(hist), "acierto": round(100 * len(g) / len(hist), 1),
                 "suma_pct": round(sum(h["resultado"] for h in hist), 1)}

    guardar(estado, F_ESTADO)
    guardar({"generado": ahora, "demo": False, "config": {
                "capital": C.CAPITAL, "riesgo": C.RIESGO_POR_OPERACION,
                "atr_stop": C.ATR_STOP, "atr_tp1": C.ATR_TP1, "atr_tp2": C.ATR_TP2},
             "activos": salida, "abiertas": abiertas, "historial": hist[:100],
             "estadisticas": stats, "alertas": estado["alertas"][:40]}, F_SALIDA)

    if resumen:
        lineas = [f"📊 <b>Resumen AlexTrade</b> · {hoy}"]
        if abiertas:
            lineas.append("<b>Operaciones abiertas:</b>")
            for a in abiertas:
                lineas.append(f"• {a['nombre']} ({a['lado']}): {(a['flotante'] or 0):+.1f}% · stop {A.fmt(a['stop'])}")
        else:
            lineas.append("Sin operaciones abiertas.")
        vig = [a["nombre"] for a in salida if a.get("estado") == "vigilando"]
        if vig:
            lineas.append("👀 En tendencia, esperando entrada: " + ", ".join(vig))
        A.enviar("\n".join(lineas), "Resumen AlexTrade")
    print("Listo:", ahora)


if __name__ == "__main__":
    main()
