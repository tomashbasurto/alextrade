{
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = x => x == null ? "–" : Math.abs(x) >= 1000 ? x.toLocaleString("es-EC",{maximumFractionDigits:0})
  : Math.abs(x) >= 10 ? x.toLocaleString("es-EC",{minimumFractionDigits:2,maximumFractionDigits:2})
  : x.toLocaleString("es-EC",{minimumFractionDigits:Math.abs(x) >= 1 ? 3 : 5,maximumFractionDigits:Math.abs(x) >= 1 ? 3 : 5});
const pc = (x, d = 1) => x == null ? "–" : (x > 0 ? "+" : "") + x.toFixed(d).replace(".", ",") + " %";
const dec = x => x == null ? "–" : String(x).replace(".", ",");
const cls = x => x > 0 ? "up" : x < 0 ? "down" : "mute";
const TIPOS = {todos:"Todos", cripto:"Cripto", accion:"Acciones", materia:"Oro y petróleo"};
const ESTADO = {en_operacion:["En operación","up"], vigilando:["Vigilando","warn"], fuera:["Fuera","mute"]};
const EVT = {entrada:"Entrada", tp1:"Objetivo 1", tp2:"Objetivo 2", stop_sube:"Sube el stop", stop:"Stop", break_even:"Salida en entrada", tendencia_rota:"Tendencia rota"};
let ESC = null;
async function cargarEscaner() {
  if (window.DATOS_INCRUSTADOS) return;
  const local = location.hostname.endsWith("github.io");
  const url = (local ? "data/escaner.json" : window.ALEXTRADE_DATOS.replace("signals.json", "escaner.json")) + "?t=" + Date.now();
  try { ESC = await (await fetch(url, {cache: "no-store"})).json(); if (vista === "backtest" && !detalle) pintar(); } catch (e) {}
}
// ---- Mis operaciones: se guardan SOLO en este teléfono (localStorage), nunca se publican ----
let MIAS = [], formMia = null;
try { MIAS = JSON.parse(localStorage.getItem("at_mias") || "[]"); } catch (e) { MIAS = []; }
const guardarMias = () => { try { localStorage.setItem("at_mias", JSON.stringify(MIAS)); } catch (e) {} };
const num = v => { const x = parseFloat(String(v || "").replace(",", ".")); return isNaN(x) ? null : x; };
let D = null, vista = "senales", filtro = "todos", detalle = null;
try { vista = localStorage.getItem("at_vista") || vista; filtro = localStorage.getItem("at_filtro") || filtro; } catch (e) {}

async function cargar() {
  if (window.DATOS_INCRUSTADOS) { D = window.DATOS_INCRUSTADOS; }
  else {
    const local = location.protocol.startsWith("http") && location.hostname.endsWith("github.io");
    const url = (local ? "data/signals.json" : window.ALEXTRADE_DATOS) + "?t=" + Date.now();
    try {
      const r = await fetch(url, {cache: "no-store"});
      D = await r.json();
      try { localStorage.setItem("at_cache", JSON.stringify(D)); } catch (e) {}
    } catch (e) {
      try { D = JSON.parse(localStorage.getItem("at_cache")); } catch (e2) {}
      if (!D) { $("#app").innerHTML = '<p class="empty">No se pudieron cargar las señales. Revisa tu conexión.</p>'; return; }
    }
  }
  $("#gen").textContent = "Actualizado " + utcAEc(D.generado);
  $("#demo").hidden = !D.demo;
  if (!formMia) pintar();
}

function utcAEc(s) {
  if (!s) return "";
  const d = new Date(s.replace(" UTC", "Z").replace(" ", "T"));
  if (isNaN(d)) return s;
  return d.toLocaleString("es-EC", {timeZone: "America/Guayaquil", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit"});
}

function ir(v) {
  vista = v; detalle = null;
  try { localStorage.setItem("at_vista", v); } catch (e) {}
  pintar(); scrollTo(0, 0);
}

function pintar() {
  document.querySelectorAll(".tabs button").forEach(b => b.dataset.v === vista ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  if (!D) return;
  const v = detalle ? vDetalle(detalle) : {senales: vSenales, mercados: vMercados, historial: vHistorial, backtest: vBacktest}[vista]();
  $("#app").innerHTML = v;
  if (detalle) dibujar();
}

function nivel(lbl, val, ref) {
  const d = ref ? (val / ref - 1) * 100 : null;
  return `<div><span>${lbl}</span><b>${fmt(val)}</b>${d != null ? `<span class="${cls(d)}">${pc(d)}</span>` : ""}</div>`;
}

function tarjetaAbierta(a) {
  const s = a.lado === "compra" ? 1 : -1;
  const bt = (D.activos.find(x => x.ticker === a.ticker) || {}).backtest || {};
  const debil = bt.operaciones && bt.factor_beneficio != null && bt.factor_beneficio < 1;
  const rango = Math.abs(a.tp2 - a.stop) || 1;
  const prog = Math.max(0, Math.min(100, s * (a.precio - a.stop) / rango * 100));
  return `<div class="card mk" data-t="${esc(a.ticker)}" tabindex="0" role="button">
   <div class="row"><span class="tk">${esc(a.nombre)}</span><span class="pill ${a.lado === "compra" ? "up" : "down"}">${a.lado === "compra" ? "Compra" : "Venta"}</span>${a.tp1_ok ? '<span class="pill up">Objetivo 1 ✓</span>' : ""}${debil ? '<span class="pill warn">⚠️ Historial negativo: solo seguimiento</span>' : ""}</div>
   <div class="num big ${cls(a.flotante)}">${pc(a.flotante)}</div>
   <div class="sub">Desde ${esc(a.fecha)} · ${esc(a.motivo)} · confianza ${esc(a.confianza)}/100</div>
   <div class="sub num">Precio ${fmt(a.precio)}</div>
   <div style="grid-column:1/-1"><div class="lv">${nivel("Entrada", a.entrada)}${nivel(a.tp1_ok ? "Stop (en entrada)" : "Stop", a.stop, a.entrada)}${nivel("Objetivo 1", a.tp1, a.entrada)}${nivel("Objetivo 2", a.tp2, a.entrada)}</div>
   <div class="bar" title="Avance del stop al objetivo 2"><i style="width:${prog.toFixed(0)}%"></i></div>
   ${a.tamano ? `<div class="sub" style="margin-top:6px">Tamaño sugerido: ${esc(a.tamano.unidades)} unid. ≈ $${fmt(a.tamano.valor)} · riesgo $${fmt(a.tamano.riesgo)}</div>` : ""}</div></div>`;
}

function precioDe(t) { const a = D.activos.find(x => x.ticker === t); return a ? a.precio : null; }

function vMias() {
  const ab = MIAS.filter(m => !m.venta), ce = MIAS.filter(m => m.venta);
  let h = `<h2>Mis operaciones</h2><p class="sub">Tus compras reales. Se guardan solo en este teléfono: nadie más las ve.</p>`;
  h += ab.map(m => {
    const pr = precioDe(m.ticker), valor = pr ? m.cantidad * pr : null, res = valor != null ? valor - m.invertido : null;
    return `<div class="card"><div class="row"><span class="tk">${esc(m.nombre)}</span><span class="pill up">Comprada</span><span class="sp"></span><span class="sub">${esc(m.fecha)}</span></div>
    <div class="num big ${cls(res)}">${res != null ? (res >= 0 ? "+" : "−") + "$" + Math.abs(res).toFixed(2).replace(".", ",") : "–"} <span style="font-size:18px">${res != null ? pc(res / m.invertido * 100) : ""}</span></div>
    <div class="sub">Invertiste $${fmt(m.invertido)} · hoy vale ${valor != null ? "$" + fmt(valor) : "–"} · precio ${fmt(pr)}</div>
    <div class="lv">${nivel("Compra", m.precio)}${nivel("Stop", m.stop, m.precio)}${nivel("Objetivo 1", m.obj1, m.precio)}${nivel("Objetivo 2", m.obj2, m.precio)}</div>
    <div class="row" style="margin-top:10px"><input id="pv-${m.id}" inputmode="decimal" placeholder="Precio de venta" style="flex:1;min-height:44px;font:inherit;font-size:16px;padding:0 10px;border-radius:9px;border:1px solid var(--line);background:var(--bg);color:var(--ink)">
    <button class="back" data-vender="${m.id}">Registrar venta</button><button class="back" style="color:var(--mute)" data-borrar="${m.id}">Borrar</button></div></div>`;
  }).join("");
  if (ce.length) {
    const tot = ce.reduce((a, m) => a + m.resultado, 0);
    h += `<div class="card"><div class="row"><b>Cerradas</b><span class="sp"></span><span class="num ${cls(tot)}">Total ${tot >= 0 ? "+" : "−"}$${Math.abs(tot).toFixed(2).replace(".", ",")}</span></div>
    ${ce.map(m => `<div class="row" style="padding:6px 0"><span>${esc(m.nombre)}</span><span class="sp sub">${esc(m.fecha)} → ${esc(m.fechaVenta)}</span><span class="num ${cls(m.resultado)}">${m.resultado >= 0 ? "+" : "−"}$${Math.abs(m.resultado).toFixed(2).replace(".", ",")}</span><button class="back" style="color:var(--mute);padding:0 6px" data-borrar="${m.id}" aria-label="Borrar">✕</button></div>`).join("")}</div>`;
  }
  if (formMia) {
    const opts = D.activos.filter(a => !a.error).map(a => `<option value="${esc(a.ticker)}" ${a.ticker === formMia.ticker ? "selected" : ""}>${esc(a.nombre)} (${esc(a.ticker)})</option>`).join("");
    const campo = (id, lbl, val) => `<label style="display:grid;gap:4px;font-size:13px;color:var(--mute)">${lbl}<input id="${id}" inputmode="decimal" value="${val ?? ""}" style="min-height:44px;font:inherit;font-size:16px;padding:0 10px;border-radius:9px;border:1px solid var(--line);background:var(--bg);color:var(--ink)"></label>`;
    h += `<div class="card"><b>Agregar compra</b>
     <label style="display:grid;gap:4px;font-size:13px;color:var(--mute);margin-top:8px">Activo<select id="f-t" style="min-height:44px;font:inherit;font-size:16px;border-radius:9px;border:1px solid var(--line);background:var(--bg);color:var(--ink)">${opts}</select></label>
     <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:8px">
     ${campo("f-c", "Cantidad comprada", "")}${campo("f-p", "Precio de compra", formMia.precio)}${campo("f-i", "Total invertido ($)", "")}${campo("f-s", "Stop", formMia.stop)}${campo("f-o1", "Objetivo 1", formMia.obj1)}${campo("f-o2", "Objetivo 2", formMia.obj2)}</div>
     <p class="sub">Stop y objetivos se llenan con la señal de AlexTrade si existe.</p><div id="f-err" class="down sub"></div>
     <div class="row"><button class="back" data-guardar>Guardar</button><button class="back" style="color:var(--mute)" data-cancelar>Cancelar</button></div></div>`;
  } else h += `<button class="back" data-nueva>+ Agregar compra</button>`;
  return h;
}

function prefill(t) {
  const sig = (D.abiertas || []).find(x => x.ticker === t);
  return {ticker: t, precio: sig ? sig.entrada : precioDe(t), stop: sig ? sig.stop : "", obj1: sig ? sig.tp1 : "", obj2: sig ? sig.tp2 : ""};
}

function vSenales() {
  const ab = D.abiertas || [];
  const vig = D.activos.filter(a => a.estado === "vigilando");
  const al = (D.alertas || []).slice(0, 15);
  return `${vMias()}<h2>Señales abiertas</h2>
   ${ab.length ? ab.map(tarjetaAbierta).join("") : '<div class="card empty">Sin operaciones abiertas. Te llegará una alerta cuando aparezca una entrada.</div>'}
   ${vig.length ? `<h2>Vigilando</h2><div class="card">${vig.map(a => `<div class="row mk" data-t="${esc(a.ticker)}" tabindex="0" role="button" style="padding:6px 0"><span class="tk">${esc(a.nombre)}</span><span class="sp sub">${esc(a.nota)}</span><span class="num ${cls(a.cambio)}">${pc(a.cambio)}</span></div>`).join("")}</div>` : ""}
   <h2>Últimas alertas</h2>
   ${al.length ? al.map(a => `<div class="card"><div class="row"><span class="pill ${a.tipo === "stop" ? "down" : a.tipo === "entrada" || a.tipo.startsWith("tp") ? "up" : "warn"}">${esc(EVT[a.tipo] || a.tipo)}</span><span class="sp"></span><span class="sub">${esc(utcAEc(a.fecha))}</span></div>
   <div class="alert" style="margin-top:6px">${esc(a.texto.replace(/<[^>]+>/g, ""))}</div></div>`).join("") : '<div class="card empty">Aún no hay alertas.</div>'}`;
}

function vMercados() {
  const lista = D.activos.filter(a => filtro === "todos" || a.tipo === filtro);
  return `<h2>Mercados</h2><div class="chips">${Object.entries(TIPOS).map(([k, v]) => `<button data-f="${k}" aria-pressed="${k === filtro}">${v}</button>`).join("")}</div>
   <div style="margin-top:10px">${lista.map(a => a.error ? `<div class="card sub">${esc(a.nombre)}: sin datos en esta actualización</div>` : `
   <div class="card mk" data-t="${esc(a.ticker)}" tabindex="0" role="button">
    <div><span class="tk">${esc(a.nombre)}</span> <span class="sub">${esc(a.ticker)}</span></div>
    <div class="num"><b>${fmt(a.precio)}</b></div>
    <div class="row"><span class="pill ${ESTADO[a.estado][1]}">${ESTADO[a.estado][0]}</span><span class="sub">Tendencia ${esc(a.tendencia)} · ADX ${dec(a.adx)}</span></div>
    <div class="num ${cls(a.cambio)}">${pc(a.cambio, 2)}</div></div>`).join("")}</div>`;
}

function vHistorial() {
  const h = D.historial || [], e = D.estadisticas || {};
  return `<h2>Resultados de las alertas</h2>
   <div class="stats"><div class="card"><div class="big">${e.cerradas ?? 0}</div><div class="sub">cerradas</div></div>
   <div class="card"><div class="big">${e.acierto != null ? dec(e.acierto) + "%" : "–"}</div><div class="sub">acierto</div></div>
   <div class="card"><div class="big ${cls(e.suma_pct)}">${e.suma_pct != null ? pc(e.suma_pct, 0) : "–"}</div><div class="sub">suma de resultados</div></div></div>
   <div class="card" style="margin-top:10px">${h.length ? `<div class="scroll"><table><thead><tr><th>Activo</th><th>Lado</th><th>Entrada</th><th>Salida</th><th class="num">Resultado</th></tr></thead><tbody>
   ${h.map(x => `<tr><td>${esc(x.nombre)}</td><td>${x.lado === "compra" ? "Compra" : "Venta"}</td><td>${esc(x.fecha)}</td><td>${esc(x.salida)}</td><td class="num ${cls(x.resultado)}">${pc(x.resultado)}</td></tr>`).join("")}</tbody></table></div>` : '<p class="empty">Aún no hay operaciones cerradas.</p>'}</div>
   <p class="sub">Resultado por operación completa (50 % se cierra en el objetivo 1). No incluye comisiones.</p>`;
}

function costos() {
  const c = (D.config || {}).costo_lado;
  if (!c) return "";
  const p = x => (x * 100).toFixed(1).replace(".", ",") + " %";
  return ` y tu costo real por lado (acciones ${p(c.accion)}, cripto ${p(c.cripto)})`;
}

function vBacktest() {
  const l = D.activos.filter(a => a.backtest && a.backtest.operaciones).sort((a, b) => (b.backtest.factor_beneficio || 0) - (a.backtest.factor_beneficio || 0));
  return `<h2>Backtest: la estrategia en datos históricos</h2>
   <p class="sub">Desde ${esc(l[0]?.backtest.desde || "")} hasta hoy, con la misma regla de las alertas${costos()}. Factor sobre 1,0 = ganó más de lo que perdió. Caída = la peor racha de pérdidas. Resultados pasados no garantizan los futuros.</p>
   <div class="card"><div class="scroll"><table><thead><tr><th>Activo</th><th class="num">Oper.</th><th class="num">Acierto</th><th class="num">Factor</th><th class="num">Caída</th></tr></thead><tbody>
   ${l.map(a => { const b = a.backtest; return `<tr class="mk" data-t="${esc(a.ticker)}" style="display:table-row"><td>${esc(a.nombre)}</td><td class="num">${b.operaciones}</td><td class="num">${dec(b.acierto)}%</td><td class="num ${b.factor_beneficio >= 1 ? "up" : "down"}">${dec(b.factor_beneficio)}</td><td class="num">${dec(b.max_drawdown)}%</td></tr>`; }).join("")}
   </tbody></table></div></div>${vEscaner()}`;
}

function vEscaner() {
  if (!ESC || !ESC.activos) return "";
  const l = ESC.activos.filter(a => a.operaciones).slice(0, 30);
  const tipo = {accion: "Acción", etf: "ETF", cripto: "Cripto"};
  return `<h2>Escáner: ${ESC.pasan} de ${ESC.probados} pasan el filtro</h2>
   <p class="sub">${esc(ESC.anios)} años de datos. Filtro: ${esc(ESC.criterio)}. "En app" = ya recibes sus alertas. Actualizado ${esc(utcAEc(ESC.generado))}.</p>
   <div class="card"><div class="scroll"><table><thead><tr><th>Activo</th><th class="opc">Tipo</th><th class="num">Oper.</th><th class="num">Acierto</th><th class="num">Factor</th><th class="num opc">1ª / 2ª mitad</th><th>Filtro</th></tr></thead><tbody>
   ${l.map(a => `<tr><td>${esc(a.ticker)}${a.en_app ? ' <span class="pill mute">en app</span>' : ""}</td><td class="opc">${tipo[a.tipo] || ""}</td><td class="num">${a.operaciones}</td><td class="num">${dec(a.acierto)}%</td><td class="num ${a.factor >= 1 ? "up" : "down"}">${dec(a.factor)}</td><td class="num opc">${dec(a.factor_1)} / ${dec(a.factor_2)}</td><td>${a.pasa ? '<span class="pill up">Pasa</span>' : '<span class="pill mute">No</span>'}</td></tr>`).join("")}
   </tbody></table></div></div>`;
}

function vDetalle(t) {
  const a = D.activos.find(x => x.ticker === t); if (!a) return "";
  const ab = (D.abiertas || []).find(x => x.ticker === t), b = a.backtest || {};
  return `<button class="back" data-back>‹ Volver</button>
   <div class="row"><h2 style="margin:4px 0">${esc(a.nombre)}</h2><span class="sub">${esc(a.ticker)}</span><span class="sp"></span><span class="pill ${ESTADO[a.estado][1]}">${ESTADO[a.estado][0]}</span></div>
   <div class="row"><span class="big num">${fmt(a.precio)}</span><span class="num ${cls(a.cambio)}">${pc(a.cambio, 2)} hoy</span></div>
   <div class="sub">${esc(a.nota)} · RSI ${dec(a.rsi)} · ADX ${dec(a.adx)}</div>
   <div class="card" style="margin-top:10px"><div class="fig" id="fig"><svg></svg></div>
   <div class="legend"><span><i style="background:#ffd36b"></i>EMA20</span><span><i style="background:#5fb4ff"></i>EMA50</span><span><i style="background:#c08cff"></i>EMA200</span>${ab ? '<span><i style="background:var(--down)"></i>Stop</span><span><i style="background:var(--up)"></i>Objetivos</span>' : ""}</div></div>
   ${ab ? tarjetaAbierta(ab) : ""}
   ${b.operaciones ? `<h2>Backtest</h2><div class="stats"><div class="card"><div class="big">${dec(b.acierto)}%</div><div class="sub">acierto (${b.operaciones} oper.)</div></div>
   <div class="card"><div class="big ${b.factor_beneficio >= 1 ? "up" : "down"}">${dec(b.factor_beneficio)}</div><div class="sub">factor de beneficio</div></div>
   <div class="card"><div class="big">${dec(b.max_drawdown)}%</div><div class="sub">máxima caída</div></div></div>
   <p class="sub">Promedio ${dec(b.r_promedio)} R por operación. Desde ${esc(b.desde)}. Datos: ${esc(a.fuente)}.</p>` : ""}`;
}

function dibujar() {
  const a = D.activos.find(x => x.ticker === detalle), s = $("#fig svg"); if (!a || !s) return;
  const ab = (D.abiertas || []).find(x => x.ticker === detalle);
  const draw = () => {
    const W = s.clientWidth, H = s.clientHeight; if (!W) return;
    const n = Math.max(30, Math.min(a.velas.length, Math.floor(W / 6))), v = a.velas.slice(-n);
    let lo = Infinity, hi = -Infinity;
    v.forEach(c => { lo = Math.min(lo, c[3]); hi = Math.max(hi, c[2]); });
    if (ab) [ab.stop, ab.tp1, ab.tp2].forEach(x => { lo = Math.min(lo, x); hi = Math.max(hi, x); });
    const pad = (hi - lo) * .06; lo -= pad; hi += pad;
    const R = 58, cw = (W - R) / v.length, y = p => H - 18 - (p - lo) / (hi - lo) * (H - 28);
    let o = "";
    for (let k = 0; k <= 4; k++) { const p = lo + (hi - lo) * k / 4; o += `<line x1="0" x2="${W - R}" y1="${y(p)}" y2="${y(p)}" stroke="var(--line)"/><text x="${W - R + 6}" y="${y(p) + 4}" font-size="11" fill="var(--mute)">${esc(fmt(p))}</text>`; }
    v.forEach((c, i) => {
      const x = i * cw + cw / 2, up = c[4] >= c[1], col = up ? "var(--up)" : "var(--down)";
      o += `<line x1="${x}" x2="${x}" y1="${y(c[2])}" y2="${y(c[3])}" stroke="${col}"/><rect x="${x - cw * .35}" width="${Math.max(1, cw * .7)}" y="${y(Math.max(c[1], c[4]))}" height="${Math.max(1, Math.abs(y(c[1]) - y(c[4])))}" fill="${col}"/>`;
    });
    [[5, "#ffd36b"], [6, "#5fb4ff"], [7, "#c08cff"]].forEach(([j, col]) => {
      o += `<polyline fill="none" stroke="${col}" stroke-width="1.6" points="${v.map((c, i) => c[j] == null ? "" : `${(i * cw + cw / 2).toFixed(1)},${y(c[j]).toFixed(1)}`).join(" ")}"/>`;
    });
    if (ab) [...(ab.tp1_ok ? [] : [[ab.entrada, "var(--mute)", "Entrada"]]), [ab.stop, "var(--down)", ab.tp1_ok ? "Stop = entrada" : "Stop"], [ab.tp1, "var(--up)", "Obj. 1"], [ab.tp2, "var(--up)", "Obj. 2"]].forEach(([p, col, t]) => {
      o += `<line x1="0" x2="${W - R}" y1="${y(p)}" y2="${y(p)}" stroke="${col}" stroke-dasharray="5 4" stroke-width="1.4"/><text x="4" y="${y(p) - 4}" font-size="11" fill="${col}">${t}</text>`;
    });
    o += `<text x="0" y="${H - 2}" font-size="11" fill="var(--mute)">${esc(v[0][0])}</text><text x="${W - R}" y="${H - 2}" font-size="11" fill="var(--mute)" text-anchor="end">${esc(v[v.length - 1][0])}</text>`;
    s.innerHTML = o;
  };
  draw();
  if (window._ro) window._ro.disconnect();
  window._ro = new ResizeObserver(draw); window._ro.observe(s);
}

document.addEventListener("change", e => {
  if (e.target.id === "f-t") { formMia = prefill(e.target.value); pintar(); }
});
document.addEventListener("click", e => {
  if (e.target.closest("[data-nueva]")) { formMia = prefill(((D.abiertas || [])[0] || D.activos[0]).ticker); return pintar(); }
  if (e.target.closest("[data-cancelar]")) { formMia = null; return pintar(); }
  if (e.target.closest("[data-guardar]")) {
    const t = $("#f-t").value, c = num($("#f-c").value), p = num($("#f-p").value), inv = num($("#f-i").value);
    if (!c || !p) { $("#f-err").textContent = "Escribe la cantidad y el precio de compra."; return; }
    const a = D.activos.find(x => x.ticker === t) || {};
    MIAS.unshift({id: Date.now(), ticker: t, nombre: a.nombre || t, fecha: new Date().toISOString().slice(0, 10), cantidad: c, precio: p,
      invertido: inv || c * p, stop: num($("#f-s").value), obj1: num($("#f-o1").value), obj2: num($("#f-o2").value)});
    guardarMias(); formMia = null; return pintar();
  }
  const v = e.target.closest("[data-vender]");
  if (v) {
    const m = MIAS.find(x => String(x.id) === v.dataset.vender), pv = num($("#pv-" + v.dataset.vender).value);
    if (!m || !pv) return;
    m.venta = pv; m.fechaVenta = new Date().toISOString().slice(0, 10); m.resultado = m.cantidad * pv - m.invertido;
    guardarMias(); return pintar();
  }
  const b = e.target.closest("[data-borrar]");
  if (b) {
    if (b.dataset.seguro !== "1") { b.dataset.seguro = "1"; b.textContent = "¿Seguro? Toca otra vez"; return; }
    MIAS = MIAS.filter(x => String(x.id) !== b.dataset.borrar); guardarMias(); return pintar();
  }
  const tab = e.target.closest(".tabs button"); if (tab) return ir(tab.dataset.v);
  const f = e.target.closest("[data-f]"); if (f) { filtro = f.dataset.f; try { localStorage.setItem("at_filtro", filtro); } catch (x) {} return pintar(); }
  if (e.target.closest("[data-back]")) { detalle = null; pintar(); return; }
  const m = e.target.closest("[data-t]"); if (m) { detalle = m.dataset.t; pintar(); scrollTo(0, 0); }
});
document.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.matches("[data-t]")) e.target.click(); });
cargar();
cargarEscaner();
setInterval(() => { if (!window.DATOS_INCRUSTADOS) cargar(); }, 15 * 60 * 1000);
}
