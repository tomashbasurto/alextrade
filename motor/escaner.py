"""Escáner: prueba la estrategia en muchos activos y publica un ranking (web/data/escaner.json).

Criterio para "pasa": al menos 15 operaciones, factor de beneficio total >= 1,3
y factor >= 1,0 en cada mitad del periodo (para descartar resultados de pura suerte).
Cada activo se mide con su costo real por lado (config.COSTO_LADO).
"""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
import alertas as A  # noqa: E402
import config as C  # noqa: E402
import datos  # noqa: E402
import estrategia as E  # noqa: E402

ACCIONES = """AAPL MSFT NVDA AMZN GOOGL META AVGO TSLA BRK-B LLY JPM V UNH XOM MA JNJ PG HD COST ABBV
MRK CVX ORCL KO PEP BAC ADBE CRM WMT NFLX AMD TMO MCD CSCO ACN LIN ABT DHR WFC DIS INTU TXN QCOM
CAT VZ PM AMGN IBM GE NOW ISRG UNP SPGI HON BA AMAT GS RTX LOW NEE PFE BKNG BLK SYK T PLD MDT LMT
DE ADP SBUX GILD MMC CB ADI VRTX LRCX TJX MU PANW C MO SCHW CI ZTS BMY PGR KLAC SO REGN DUK SNPS
CDNS ETN PLTR UBER ANET CRWD COIN MSTR""".split()
ETFS = "SPY QQQ DIA IWM GLD SLV USO XLE XLF XLK XLV SMH".split()
CRIPTO = """BTC ETH SOL BNB XRP ADA DOGE TRX AVAX LINK DOT LTC BCH XLM HBAR ATOM ETC NEAR AAVE
FIL ICP ARB INJ""".split()
ANIOS = 8


def pf_de(ops):
    g = sum(o["pct"] for o in ops if o["pct"] > 0)
    p = -sum(o["pct"] for o in ops if o["pct"] <= 0)
    return round(g / p, 2) if p else (99.0 if g else None)


def main():
    universo = [(t, "accion") for t in ACCIONES] + [(t, "etf") for t in ETFS] + [(f"{c}-USD", "cripto") for c in CRIPTO]
    filas = []
    for t, tipo in universo:
        print("→", t)
        stooq = None if tipo == "cripto" else t.lower().replace("-", ".") + ".us"
        df = datos.velas(t, stooq, ANIOS)
        if df is None:
            continue
        df = E.calcular(df)
        costo = C.COSTO_LADO.get("cripto" if tipo == "cripto" else "accion", C.COMISION)
        bt = E.backtest(df, False, todas=True, costo=costo)
        n = bt.get("operaciones", 0)
        if not n:
            filas.append({"ticker": t, "tipo": tipo, "operaciones": 0, "pasa": False})
            continue
        ops = bt["ultimas"]
        mitad = str(df.index[E.C.EMA_LENTA + 5 + (len(df) - E.C.EMA_LENTA - 5) // 2].date())
        pf1 = pf_de([o for o in ops if o["fecha"] < mitad])
        pf2 = pf_de([o for o in ops if o["fecha"] >= mitad])
        pf = bt["factor_beneficio"]
        pasa = bool(n >= 15 and pf is not None and pf >= 1.3 and (pf1 or 0) >= 1 and (pf2 or 0) >= 1)
        filas.append({"ticker": t, "tipo": tipo, "operaciones": n, "acierto": bt["acierto"],
                      "factor": pf, "factor_1": pf1, "factor_2": pf2,
                      "retorno": bt["retorno_estrategia"], "comprar_mantener": bt["retorno_comprar_mantener"],
                      "max_caida": bt["max_drawdown"], "desde": bt["desde"], "pasa": pasa,
                      "en_app": t in C.ACTIVOS})
    filas.sort(key=lambda f: (f["pasa"], f.get("factor") or 0), reverse=True)
    salida = {"generado": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "anios": ANIOS,
              "criterio": "≥15 operaciones, factor ≥1,3 y ≥1,0 en cada mitad del periodo, con tu costo real (acciones %s %%, cripto %s %% por lado)" % (
                  f"{C.COSTO_LADO['accion'] * 100:.1f}".replace(".", ","), f"{C.COSTO_LADO['cripto'] * 100:.1f}".replace(".", ",")),
              "probados": len(filas), "pasan": sum(f["pasa"] for f in filas), "activos": filas}
    ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "data", "escaner.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    buenos = [f for f in filas if f["pasa"]]
    lineas = [f"🔎 <b>Escáner AlexTrade</b>: {len(buenos)} de {len(filas)} activos pasan el filtro ({ANIOS} años)"]
    for f in buenos[:15]:
        lineas.append(f"• {f['ticker']}: factor {f['factor']} · {f['acierto']}% acierto · {f['operaciones']} oper.")
    A.enviar("\n".join(lineas), "Escaner AlexTrade")


if __name__ == "__main__":
    main()
