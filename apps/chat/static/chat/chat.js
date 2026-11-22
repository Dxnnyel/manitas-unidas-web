// Pantalla de chat – Fundación Manitas Unidas
(() => {
  const chat = document.getElementById("chat");
  if (!chat) return;
  const yo = JSON.parse(document.getElementById("usuarioId").textContent);
  const convId = Number(chat.dataset.conv);
  const puedeModerar = chat.dataset.moderar === "1";
  const lista = document.getElementById("listaMensajes");
  const zona = document.getElementById("mensajes");
  const form = document.getElementById("formMensaje");
  const texto = document.getElementById("texto");
  const btnMas = document.getElementById("cargarMas");
  const csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  const escribiendo = document.getElementById("escribiendo");
  const conexion = document.getElementById("conexion");
  let ultimoId = 0, primerId = null, ultimoDia = null, ultimoAutor = null, sondeo = null;

  // En celular: el botón ← muestra la lista de conversaciones
  document.getElementById("volverLista")?.addEventListener("click", (e) => { e.preventDefault(); chat.classList.add("chat--ver-lista"); });

  // ---------- Pintar mensajes (siempre como texto, nunca HTML) ----------
  const diaBonito = (iso) => {
    const d = new Date(iso + "T12:00:00"), hoy = new Date(), ayer = new Date(Date.now() - 864e5);
    if (d.toDateString() === hoy.toDateString()) return "Hoy";
    if (d.toDateString() === ayer.toDateString()) return "Ayer";
    return d.toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long" });
  };

  function avatar(m) {
    if (m.foto) { const i = document.createElement("img"); i.src = m.foto; i.alt = ""; i.className = "avatar avatar--foto"; return i; }
    const s = document.createElement("span"); s.className = "avatar avatar--" + (m.es_equipo ? "verde" : "naranja"); s.textContent = m.iniciales; return s;
  }

  function nodoMensaje(m) {
    const propio = m.autor_id === yo;
    const fila = document.createElement("div");
    fila.className = "msj-fila" + (propio ? " msj-fila--yo" : "");
    fila.dataset.id = m.id;
    if (!propio) fila.appendChild(avatar(m));
    const burbuja = document.createElement("div");
    burbuja.className = "burbuja" + (m.eliminado ? " burbuja--eliminada" : "");
    if (!propio && chat.dataset.tipo !== "directa") {
      const n = document.createElement("b"); n.className = "burbuja__autor"; n.textContent = m.autor;
      if (m.es_equipo) { const t = document.createElement("small"); t.className = "insignia"; t.textContent = m.rol; n.append(" ", t); }
      burbuja.appendChild(n);
    }
    const p = document.createElement("p");
    if (m.eliminado) { p.className = "burbuja__retirado"; p.innerHTML = window.FMU_ICONO(m.moderado ? "shield" : "ban"); p.append(m.moderado ? " Mensaje retirado por el equipo de la fundación" : " Mensaje eliminado"); }
    else p.textContent = m.texto;
    burbuja.appendChild(p);
    const pie = document.createElement("span"); pie.className = "burbuja__hora"; pie.textContent = m.hora;
    burbuja.appendChild(pie);
    if (!m.eliminado && (propio || puedeModerar)) {
      const x = document.createElement("button");
      x.type = "button"; x.className = "burbuja__borrar"; x.title = propio ? "Eliminar mi mensaje" : "Retirar mensaje (moderación)";
      x.setAttribute("aria-label", x.title); x.innerHTML = window.FMU_ICONO("trash-2");
      x.addEventListener("click", () => pedirEliminar(m.id, x));
      burbuja.appendChild(x);
    }
    fila.appendChild(burbuja);
    return fila;
  }

  function separador(dia) {
    const s = document.createElement("div"); s.className = "msj-dia"; s.innerHTML = "<span></span>";
    s.firstChild.textContent = diaBonito(dia); return s;
  }

  function agregar(m, alFinal = true) {
    if (lista.querySelector(`[data-id="${m.id}"]`)) return;
    document.getElementById("chatVacio")?.remove();
    if (alFinal) {
      if (m.dia !== ultimoDia) { lista.appendChild(separador(m.dia)); ultimoDia = m.dia; ultimoAutor = null; }
      const n = nodoMensaje(m);
      if (ultimoAutor === m.autor_id) n.classList.add("msj-fila--seguido");
      lista.appendChild(n);
      ultimoAutor = m.autor_id;
      ultimoId = Math.max(ultimoId, m.id);
      if (primerId === null) primerId = m.id;
    }
  }

  function pintarTodo(mensajes) {
    lista.innerHTML = ""; ultimoDia = null; ultimoAutor = null;
    mensajes.forEach((m) => agregar(m));
  }

  const alFondo = (suave) => zona.scrollTo({ top: zona.scrollHeight, behavior: suave ? "smooth" : "auto" });
  const cercaDelFondo = () => zona.scrollHeight - zona.scrollTop - zona.clientHeight < 140;

  let todos = JSON.parse(document.getElementById("mensajesIniciales").textContent);
  pintarTodo(todos);
  primerId = todos.length ? todos[0].id : null;
  alFondo(false);

  // ---------- Mensajes anteriores ----------
  btnMas?.addEventListener("click", async () => {
    btnMas.disabled = true;
    const r = await fetch(`${chat.dataset.urlMensajes}?antes=${primerId}`);
    const d = await r.json();
    const alto = zona.scrollHeight;
    todos = d.mensajes.concat(todos);
    pintarTodo(todos);
    primerId = todos.length ? todos[0].id : primerId;
    zona.scrollTop = zona.scrollHeight - alto;
    btnMas.hidden = !d.hay_mas; btnMas.disabled = false;
  });

  // ---------- Enviar ----------
  async function enviarHttp(t) {
    const fd = new FormData(); fd.append("texto", t); fd.append("csrfmiddlewaretoken", csrf);
    const r = await fetch(chat.dataset.urlEnviar, { method: "POST", body: fd, headers: { "x-requested-with": "fetch" } });
    const d = await r.json();
    if (!r.ok) { window.FMU.aviso("No se envió", d.error, null, "triangle-alert"); return; }
    recibir({ mensaje: d.mensaje, propio: true });
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const t = texto.value.trim();
    if (!t) return;
    texto.value = ""; ajustar();
    if (!window.FMU.enviar({ accion: "enviar", conversacion: convId, texto: t })) enviarHttp(t);
    texto.focus();
  });
  texto.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
  });
  function ajustar() { texto.style.height = "auto"; texto.style.height = Math.min(texto.scrollHeight, 140) + "px"; }
  let ultimoAvisoEscribiendo = 0;
  texto.addEventListener("input", () => {
    ajustar();
    if (Date.now() - ultimoAvisoEscribiendo > 2500) { window.FMU.enviar({ accion: "escribiendo", conversacion: convId }); ultimoAvisoEscribiendo = Date.now(); }
  });

  // ---------- Eliminar ----------
  async function pedirEliminar(id, boton) {
    if (boton.dataset.confirmar !== "1") {
      boton.dataset.confirmar = "1"; boton.textContent = "¿Eliminar?"; boton.classList.add("burbuja__borrar--confirmar");
      setTimeout(() => { boton.dataset.confirmar = ""; boton.innerHTML = window.FMU_ICONO("trash-2"); boton.classList.remove("burbuja__borrar--confirmar"); }, 3500);
      return;
    }
    if (!window.FMU.enviar({ accion: "eliminar", mensaje: id })) {
      const fd = new FormData(); fd.append("csrfmiddlewaretoken", csrf);
      const r = await fetch(chat.dataset.urlEliminar.replace("/0/", `/${id}/`), { method: "POST", body: fd });
      if (r.ok) actualizarEliminado((await r.json()).mensaje);
    }
  }
  function actualizarEliminado(m) {
    const i = todos.findIndex((x) => x.id === m.id);
    if (i >= 0) todos[i] = m;
    const viejo = lista.querySelector(`[data-id="${m.id}"]`);
    if (viejo) { const nuevo = nodoMensaje(m); nuevo.className = viejo.className; viejo.replaceWith(nuevo); }
  }

  // ---------- Recibir en tiempo real ----------
  function actualizarLista(m, propio) {
    const item = document.querySelector(`#listaConv [data-conv="${m.conversacion}"]`);
    if (!item) { recargarLista(); return; }
    const u = item.querySelector("[data-ultimo]");
    u.textContent = (propio ? "Tú: " : (chat.dataset.tipo !== "directa" || m.conversacion !== convId ? m.autor.split(" ")[0] + ": " : "")) + m.texto.slice(0, 42);
    item.querySelector("[data-hora]").textContent = m.hora;
    if (m.conversacion !== convId && !propio) {
      const c = item.querySelector("[data-contador]");
      c.textContent = Number(c.textContent || 0) + 1; c.classList.remove("oculto-vacio"); item.classList.add("conv--nueva");
    }
    item.parentElement.prepend(item);
  }

  // Contador en el botón «← Chats» (celular): mensajes nuevos en otras conversaciones
  function sumarAlVolver() {
    const volver = document.getElementById("volverLista");
    if (!volver) return;
    let b = document.getElementById("volverCont");
    if (!b) { b = document.createElement("b"); b.className = "chat__volver-cont"; b.id = "volverCont"; b.textContent = "0"; volver.appendChild(b); }
    b.textContent = Number(b.textContent || 0) + 1;
  }

  function recibir(d) {
    const m = d.mensaje;
    actualizarLista(m, d.propio || m.autor_id === yo);
    if (m.conversacion !== convId && m.autor_id !== yo) sumarAlVolver();
    if (m.conversacion !== convId) return;
    const bajar = cercaDelFondo() || m.autor_id === yo;
    todos.push(m); agregar(m);
    escribiendo.hidden = true;
    if (bajar) alFondo(true);
    if (m.autor_id !== yo && document.visibilityState === "visible") window.FMU.enviar({ accion: "leido", conversacion: convId });
  }

  window.FMU.on("mensaje", recibir);
  window.FMU.on("eliminado", (d) => { if (d.mensaje.conversacion === convId) actualizarEliminado(d.mensaje); });
  window.FMU.on("error", (d) => window.FMU.aviso("No se pudo enviar", d.mensaje, null, "triangle-alert"));
  let tEscribiendo;
  window.FMU.on("escribiendo", (d) => {
    if (d.conversacion !== convId) return;
    escribiendo.textContent = `${d.nombre} está escribiendo…`; escribiendo.hidden = false;
    clearTimeout(tEscribiendo); tEscribiendo = setTimeout(() => (escribiendo.hidden = true), 3500);
  });
  window.FMU.on("nueva_conversacion", recargarLista);

  // Estado de conexión + respaldo por sondeo si no hay WebSocket
  function estadoConexion(ok) {
    conexion.classList.toggle("chat__conexion--ok", ok);
    conexion.querySelector("em").textContent = ok ? "En vivo" : "Reconectando…";
    clearInterval(sondeo);
    if (!ok) sondeo = setInterval(sondear, 5000);
  }
  window.FMU.on("conexion", estadoConexion);
  setTimeout(() => { if (!window.FMU.conectado) estadoConexion(false); }, 3000);
  async function sondear() {
    try {
      const r = await fetch(`${chat.dataset.urlMensajes}?despues=${ultimoId}`);
      (await r.json()).mensajes.forEach((m) => recibir({ mensaje: m, propio: m.autor_id === yo }));
    } catch (_) {}
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") window.FMU.enviar({ accion: "leido", conversacion: convId });
  });

  // ---------- Lista de conversaciones ----------
  async function recargarLista() {
    const r = await fetch(chat.dataset.urlLista);
    document.getElementById("listaConv").innerHTML = await r.text();
  }
  document.getElementById("filtroConv").addEventListener("input", (e) => {
    const t = e.target.value.toLowerCase();
    document.querySelectorAll("#listaConv .conv").forEach((c) => (c.hidden = !c.dataset.titulo.includes(t)));
  });

  // ---------- Nuevo mensaje (buscar persona) ----------
  const modal = document.getElementById("modalNuevo");
  const buscar = document.getElementById("buscarPersona");
  const res = document.getElementById("resultadosPersonas");
  async function buscarPersonas() {
    const r = await fetch(`${chat.dataset.urlPersonas}?q=${encodeURIComponent(buscar.value)}`);
    const d = await r.json();
    res.innerHTML = "";
    if (!d.personas.length) { const li = document.createElement("li"); li.className = "personas__vacio"; li.textContent = "No encontramos a nadie con ese nombre."; res.appendChild(li); }
    d.personas.forEach((p) => {
      const li = document.createElement("li");
      const a = document.createElement("a"); a.href = chat.dataset.urlCon.replace("/0/", `/${p.id}/`);
      a.appendChild(avatar({ foto: p.foto, es_equipo: p.es_equipo, iniciales: p.iniciales }));
      const t = document.createElement("div"); const b = document.createElement("b"); b.textContent = p.nombre;
      const s = document.createElement("small"); s.textContent = p.emprendimiento ? `${p.rol} · ${p.emprendimiento}` : p.rol;
      t.append(b, s); a.appendChild(t);
      if (p.disponible) { const v = document.createElement("span"); v.className = "chip chip--inscrita"; v.textContent = "● disponible"; a.appendChild(v); }
      li.appendChild(a); res.appendChild(li);
    });
  }
  let tBuscar;
  buscar.addEventListener("input", () => { clearTimeout(tBuscar); tBuscar = setTimeout(buscarPersonas, 250); });
  document.getElementById("btnNuevo").addEventListener("click", () => { modal.showModal(); buscar.value = ""; buscarPersonas(); buscar.focus(); });
  modal.addEventListener("click", (e) => { if (e.target === modal) modal.close(); });
})();
