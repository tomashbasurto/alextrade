"""Envío de alertas por Telegram (y ntfy opcional)."""
import os
import re

import requests

TOKEN = os.getenv("TELEGRAM_TOKEN", "")
CHAT = os.getenv("TELEGRAM_CHAT_ID", "")
NTFY = os.getenv("NTFY_TOPIC", "")
FALLIDOS = []   # mensajes que Telegram no aceptó en esta ejecución


def fmt(x):
    if x is None:
        return "-"
    if abs(x) >= 1000:
        return f"{x:,.0f}"
    if abs(x) >= 10:
        return f"{x:,.2f}"
    if abs(x) >= 1:
        return f"{x:,.3f}"
    return f"{x:.5f}"


def pct(a, b):
    return (b / a - 1) * 100


def html_seguro(texto):
    """Escapa los & sueltos (S&P Global, AT&T): Telegram rechaza el mensaje entero si no."""
    return re.sub(r"&(?!(?:amp|lt|gt|quot|#\d+);)", "&amp;", texto)


def plano(texto):
    return re.sub(r"</?(?:b|i)>", "", texto)


def enviar(texto, titulo="AlexTrade"):
    """Envía por Telegram. Si Telegram rechaza el formato, lo reenvía como texto simple.
    Devuelve True si llegó. Los fallos quedan en el registro de GitHub Actions."""
    print("ALERTA:\n" + texto + "\n")
    ok = not (TOKEN and CHAT)
    if TOKEN and CHAT:
        url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
        intentos = [{"text": html_seguro(texto), "parse_mode": "HTML"}, {"text": plano(texto)}]
        for datos in intentos:
            try:
                r = requests.post(url, json={"chat_id": CHAT, "disable_web_page_preview": True, **datos}, timeout=20)
                if r.ok:
                    ok = True
                    break
                print(f"::warning::Telegram rechazó el mensaje ({r.status_code}): {r.text[:200]}")
            except Exception as e:  # noqa: BLE001
                print(f"::warning::Telegram falló: {e}")
    if NTFY:
        try:
            requests.post(f"https://ntfy.sh/{NTFY}", data=plano(texto).encode(),
                          headers={"Title": titulo, "Tags": "chart_with_upwards_trend"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("ntfy falló:", e)
    if not ok:
        FALLIDOS.append(titulo)
    return ok


def msg_entrada(nombre, ticker, sig, tam, bt, neto, estrella=False, bolsa_cerrada=False):
    """Devuelve (texto para Telegram, texto público sin montos).
    bolsa_cerrada: hora de apertura en Ecuador (texto) si la bolsa está cerrada, o False."""
    s = 1 if sig["lado"] == "compra" else -1
    e = sig["entrada"]
    icono = "🟢" if s == 1 else "🔻"
    lado = "COMPRA" if s == 1 else "VENTA EN CORTO"
    pf = bt.get("factor_beneficio")
    t = []
    if bt.get("operaciones") and pf is not None and pf < 1:
        t.append("⚠️ <b>Historial negativo: solo para seguimiento</b>")
    elif estrella:
        t.append("⭐ <b>Mejor señal de esta revisión</b>")
    t += [f"{icono} <b>ENTRADA {lado} · {nombre}</b> ({ticker})",
          f"Precio: <b>{fmt(e)}</b>",
          f"🛑 Stop: {fmt(sig['stop'])} ({pct(e, sig['stop']):+.1f}%)",
          f"🎯 Objetivo 1: {fmt(sig['tp1'])} ({pct(e, sig['tp1']):+.1f}%) → cierra 50% y sube el stop a la entrada",
          "📈 Después del objetivo 1 el stop sube solo detrás del precio: te avisaré para que lo actualices",
          f"Confianza: <b>{sig['confianza']}/100</b> · {sig['motivo']}",
          f"Con comisión (~{neto['costo']:.1f}% por lado): objetivo 1 ≈ {neto['tp1']:+.1f}% · stop ≈ {neto['stop']:+.1f}%"]
    if neto["tp1"] <= 0:
        t.append("⚠️ La comisión se come el objetivo 1: con este costo no conviene")
    t.append(f"💵 Monto sugerido: ${tam['monto']:.0f} (si toca el stop pierdes ~${tam['perdida']:.2f}, comisión incluida)")
    if bt.get("operaciones"):
        t.append(f"Histórico {bt['desde'][:4]}–hoy: {bt['acierto']}% acierto · "
                 f"factor {bt['factor_beneficio']} · {bt['operaciones']} operaciones")
    if bolsa_cerrada:
        t.append(f"⏰ Bolsa cerrada: abre a las {bolsa_cerrada} (hora de Ecuador). Usa orden límite")
    t.append("<i>Señal automática, no es asesoría financiera.</i>")
    privado = "\n".join(t)
    publico = "\n".join(x for x in t if not x.startswith("💵"))
    return privado, publico


TEXTOS = {
    "tp1": ("🎯", "OBJETIVO 1 · {n}", "Cierra el 50 %. Stop movido a la entrada ({e}): esta operación ya no puede perder."),
    "tp2": ("✅", "OBJETIVO 2 · {n}", "Cierra todo. Resultado total: {r}"),
    "stop": ("🔴", "STOP LOSS · {n}", "Cierra la posición. Resultado: {r}"),
    "break_even": ("⚪", "SALIDA POR STOP · {n}", "Tocó el stop después del objetivo 1 (la ganancia ya estaba asegurada). Resultado total: {r}"),
    "stop_sube": ("🔼", "SUBE EL STOP · {n}", "Nuevo stop: {s}. Actualiza tu orden Stop Limit en Binance (cancela la anterior y pon la nueva)."),
    "tendencia_rota": ("🟠", "TENDENCIA ROTA · {n}", "El precio cerró al otro lado de la EMA50. Cierra lo que queda. Resultado total: {r}"),
}


def msg_evento(nombre, ticker, ev, pos, res_pct):
    ic, tit, cuerpo = TEXTOS[ev["tipo"]]
    lado = "compra" if pos["lado"] == "compra" else "venta"
    return (f"{ic} <b>{tit.format(n=nombre)}</b> ({ticker}, {lado})\n"
            f"Precio: <b>{fmt(ev['precio'])}</b> · entrada {fmt(pos['entrada'])}\n"
            + cuerpo.format(e=fmt(pos["entrada"]), r=f"{res_pct:+.1f}%", s=fmt(ev["precio"])))
