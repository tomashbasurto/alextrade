"""AlexTrade Señales: revisa mercados, gestiona operaciones, envía alertas y genera signals.json.

Uso:  python motor/run.py            (ejecución normal; corre cada hora)
      python motor/run.py --resumen  (fuerza el resumen diario)
      python motor/run.py --manana   (fuerza el aviso de la mañana)

El resumen y el aviso de la mañana se envían solos una vez al día, en la primera ejecución
que cae dentro de su horario. Así no se pierden aunque GitHub salte o atrase una ejecución.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import alertas as A  # noqa: E402
import config as C  # noqa: E402
import datos  # noqa: E402
import estrategia as E  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F_ESTADO = os.path.join(RAIZ, "data", "estado.json")
F_SALIDA = os.path.join(RAIZ, "web", "data", "signals.json")
NY = ZoneInfo("America/New_York")
EC = ZoneInfo("America/Guayaquil")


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


def neto(sig, tipo, precio=None):
    """Resultado % neto de comisiones (ida y vuelta) si toca cada nivel, desde 'precio' o la entrada."""
    c = C.COSTO_LADO.get(tipo, 0.001)
    e = precio or sig["entrada"]
    s = 1 if sig["lado"] == "compra" else -1
    f = lambda x: s * (x / e - 1) * 100 - 2 * c * 100  # noqa: E731
    return {"costo": c * 100, "tp1": f(sig["tp1"]), "tp2": f(sig["tp2"]), "stop": f(sig["stop"])}


def tamano(sig, tipo):
    """Monto sugerido para arriesgar ~1 % del capital real (privado), con mínimo de orden."""
    n = neto(sig, tipo)
    perdida_pct = abs(n["stop"]) / 100
    riesgo = C.CAPITAL * C.RIESGO_POR_OPERACION
    monto = riesgo / perdida_pct if perdida_pct else C.MIN_ORDEN
    monto = max(C.MIN_ORDEN, min(monto, C.CAPITAL * 0.5))
    monto = min(monto, C.CAPITAL)
    return {"monto": monto, "perdida": monto * perdida_pct}


def puntaje(sig, bt, n):
    pf = bt.get("factor_beneficio") or 0
    return sig["confianza"] * 0.5 + min(pf, 3) * 15 + n["tp2"] * 2


def horario_bolsa(ahora_utc):
    """Apertura y cierre de la bolsa de EE. UU. (9:30–16:00 Nueva York) en hora de Ecuador.
    En invierno de EE. UU. es 9:30–16:00 en Ecuador; con su horario de verano, 8:30–15:00."""
    ny = ahora_utc.astimezone(NY)
    abre = ny.replace(hour=9, minute=30, second=0, microsecond=0).astimezone(EC)
    cierra = ny.replace(hour=16, minute=0, second=0, microsecond=0).astimezone(EC)
    return abre, cierra


def bolsa_abierta(ahora_utc):
    abre, cierra = horario_bolsa(ahora_utc)
    return abre.weekday() < 5 and abre <= ahora_utc.astimezone(EC) < cierra


def hhmm(d):
    return f"{d.hour}:{d.minute:02d}"


def toca_aviso(estado, clave, dia):
    """True si el aviso 'clave' todavía no se envió para 'dia'."""
    return estado.get("avisos", {}).get(clave) != str(dia)


def marcar_aviso(estado, clave, dia):
    estado.setdefault("avisos", {})[clave] = str(dia)


def registrar(estado, tipo, ticker, nombre, texto, ahora):
    estado["alertas"].insert(0, {"fecha": ahora, "tipo": tipo, "ticker": ticker,
                                 "nombre": nombre, "texto": texto})
    estado["alertas"] = estado["alertas"][:100]


def main():
    ahora_dt = datetime.now(timezone.utc)
    if os.getenv("HOY_PRUEBA"):  # solo para pruebas
        ahora_dt = datetime.fromisoformat(os.getenv("HOY_PRUEBA")).replace(tzinfo=timezone.utc)
    ahora = ahora_dt.strftime("%Y-%m-%d %H:%M UTC")
    hoy = ahora_dt.date()
    estado = cargar()
    ec = ahora_dt.astimezone(EC)
    abre, cierra = horario_bolsa(ahora_dt)
    # Resumen: desde las 19:00 de Ecuador (vela diaria cerrada) hasta las 6:00, una vez por día.
    dia_resumen = (ec - timedelta(hours=19)).date()
    resumen = "--resumen" in sys.argv or (
        (ec.hour >= 19 or ec.hour < 6) and toca_aviso(estado, "resumen", dia_resumen))
    # Aviso de la mañana: días de bolsa, desde 1 h antes de la apertura hasta 3 h después.
    manana = "--manana" in sys.argv or (
        abre.weekday() < 5 and abre - timedelta(hours=1) <= ec < abre + timedelta(hours=3)
        and toca_aviso(estado, "manana", ec.date()))
    salida = []
    nuevas, bts = [], {}
    for p_ in estado["abiertas"].values():
        p_.pop("tamano", None)   # los montos no se guardan en el repositorio público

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
        bt = E.backtest(cerr, corto, costo=C.COSTO_LADO.get(tipo, C.COMISION))
        bts[ticker] = bt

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
            n = neto(sig, tipo)
            nuevas.append({"ticker": ticker, "nombre": nombre, "tipo": tipo, "sig": sig, "bt": bt,
                           "neto": n, "puntaje": puntaje(sig, bt, n)})
            estado["ultima_senal"][ticker] = ult
            pos = E.nueva_posicion(sig, ult)
            pos["ultima_vela"] = ult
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

    # ---- enviar entradas nuevas: la mejor primero, con estrella si hay varias ----
    buenas = [x for x in nuevas if (x["bt"].get("factor_beneficio") or 0) >= 1]
    mejor = max(buenas, key=lambda x: x["puntaje"])["ticker"] if len(nuevas) > 1 and buenas else None
    for x in sorted(nuevas, key=lambda x: -x["puntaje"]):
        cerrada = hhmm(abre) if x["tipo"] == "accion" and not bolsa_abierta(ahora_dt) else False
        privado, publico = A.msg_entrada(x["nombre"], x["ticker"], x["sig"], tamano(x["sig"], x["tipo"]),
                                         x["bt"], x["neto"], x["ticker"] == mejor, cerrada)
        A.enviar(privado)
        registrar(estado, "entrada", x["ticker"], x["nombre"], publico, ahora)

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
                "atr_stop": C.ATR_STOP, "atr_tp1": C.ATR_TP1, "atr_tp2": C.ATR_TP2,
                "costo_lado": C.COSTO_LADO},
             "activos": salida, "abiertas": abiertas, "historial": hist[:100],
             "estadisticas": stats, "alertas": estado["alertas"][:40]}, F_SALIDA)

    if manana:
        validas = []
        for a in abiertas:
            p = estado["abiertas"][a["ticker"]]
            bt = bts.get(a["ticker"], {})
            pf = bt.get("factor_beneficio") or 0
            pr = a.get("precio")
            if not pr or p["tp1_ok"] or pf < 1:
                continue
            dias = (hoy - datetime.fromisoformat(p["fecha"]).date()).days
            s_ = 1 if p["lado"] == "compra" else -1
            subio = s_ * (pr / p["entrada"] - 1) * 100
            al_stop = s_ * (pr - p["stop"]) / pr * 100
            if dias > 7 or subio > 1.5 or al_stop < 1.5:
                continue
            tipo = p.get("tipo") or C.ACTIVOS.get(a["ticker"], ("", "accion"))[1]
            n = neto(p, tipo, pr)
            validas.append((puntaje(p, bt, n), a, p, n, tipo))
        validas.sort(key=lambda v: -v[0])
        if validas:
            lineas = [f"☀️ <b>Señales que todavía valen hoy</b> (bolsa abierta {hhmm(abre)}–{hhmm(cierra)}, hora de Ecuador)"]
            for k, (_, a, p, n, tipo) in enumerate(validas):
                tam = tamano(p, tipo)
                lineas.append(f"{'⭐ ' if k == 0 else '• '}<b>{a['nombre']}</b> ({a['ticker']}): ahora {A.fmt(a['precio'])} "
                              f"(señal {A.fmt(p['entrada'])}) · stop {A.fmt(p['stop'])} · obj. 1 {A.fmt(p['tp1'])}\n"
                              f"   Neto: obj. 1 {n['tp1']:+.1f}% · stop {n['stop']:+.1f}% · monto ${tam['monto']:.0f}")
            lineas.append("⭐ = la mejor según confianza, historial y ganancia neta.")
        else:
            lineas = ["☀️ Hoy no hay señales abiertas que convenga tomar. Espera la próxima alerta."]
        A.enviar("\n".join(lineas), "Senales de hoy")
        marcar_aviso(estado, "manana", ec.date())

    if resumen:
        lineas = [f"📊 <b>Resumen AlexTrade</b> · {dia_resumen}"]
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
        marcar_aviso(estado, "resumen", dia_resumen)
    if manana or resumen:
        guardar(estado, F_ESTADO)
    if A.FALLIDOS:
        print("::error::Telegram no aceptó: " + ", ".join(A.FALLIDOS))
        salida_gh = os.getenv("GITHUB_OUTPUT")
        if salida_gh:
            with open(salida_gh, "a", encoding="utf-8") as f:
                f.write(f"fallos={len(A.FALLIDOS)}\n")
    print("Listo:", ahora)


if __name__ == "__main__":
    main()
