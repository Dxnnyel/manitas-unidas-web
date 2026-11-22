// Plataforma Manitas Unidas – interacciones del panel
const app = document.querySelector(".app");
const abrir = document.getElementById("abrirMenu");
const velo = document.getElementById("velo");

function alternarMenu(abiertoForzado) {
  const abierto = abiertoForzado ?? !app.classList.contains("menu-abierto");
  app.classList.toggle("menu-abierto", abierto);
  abrir?.setAttribute("aria-expanded", abierto);
}
abrir?.addEventListener("click", () => alternarMenu());
velo?.addEventListener("click", () => alternarMenu(false));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") alternarMenu(false); });

// Cerrar el menú de usuario al hacer clic fuera
document.addEventListener("click", (e) => {
  document.querySelectorAll("details.usuario[open]").forEach((d) => { if (!d.contains(e.target)) d.removeAttribute("open"); });
});

// Vista previa de la foto de perfil antes de guardar
const inputFoto = document.querySelector('.perfil-foto input[type="file"]');
inputFoto?.addEventListener("change", () => {
  const archivo = inputFoto.files[0];
  if (!archivo) return;
  const img = document.createElement("img");
  img.className = "avatar avatar--xl avatar--foto";
  img.src = URL.createObjectURL(archivo);
  const actual = document.querySelector(".perfil-foto .avatar");
  actual.replaceWith(img);
});

// Ocultar mensajes después de unos segundos
setTimeout(() => document.querySelectorAll(".mensajes .alerta").forEach((a) => {
  a.style.transition = "opacity .5s"; a.style.opacity = "0"; setTimeout(() => a.remove(), 500);
}), 6000);

// Vista previa de imágenes en los formularios de emprendimiento y producto
document.querySelectorAll("input[type=file][data-vista]").forEach((input) => {
  input.addEventListener("change", () => {
    const archivo = input.files[0];
    const caja = document.getElementById(input.dataset.vista);
    if (!archivo || !caja) return;
    caja.innerHTML = "";
    const img = document.createElement("img");
    img.src = URL.createObjectURL(archivo);
    caja.appendChild(img);
  });
});

// =========================================================
// Conexión en tiempo real (chat y, después, videollamadas)
// window.FMU.on("mensaje", fn) permite a cada pantalla escuchar eventos.
// =========================================================
window.FMU = (() => {
  const oyentes = {};
  let ws = null, intentos = 0, abierta = false;
  const cola = [];
  const emitir = (tipo, datos) => (oyentes[tipo] || []).forEach((fn) => fn(datos));

  function conectar() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    try { ws = new WebSocket(`${proto}://${location.host}/ws/app/`); } catch (e) { return; }
    ws.onopen = () => { abierta = true; intentos = 0; emitir("conexion", true); while (cola.length) ws.send(cola.shift()); };
    ws.onmessage = (e) => { try { const d = JSON.parse(e.data); emitir(d.tipo, d); } catch (_) {} };
    ws.onclose = () => {
      abierta = false; emitir("conexion", false);
      const espera = Math.min(30000, 1000 * 2 ** intentos++);
      setTimeout(conectar, espera);
    };
  }
  if ("WebSocket" in window) conectar();

  return {
    on(tipo, fn) { (oyentes[tipo] = oyentes[tipo] || []).push(fn); },
    enviar(datos) {
      const txt = JSON.stringify(datos);
      if (abierta) { ws.send(txt); return true; }
      return false;
    },
    get conectado() { return abierta; },
  };
})();

// Avisos emergentes (toasts) reutilizables
window.FMU.aviso = function (titulo, texto, enlace, icono = "message-circle") {
  const caja = document.getElementById("avisos");
  if (!caja) return;
  const a = document.createElement(enlace ? "a" : "div");
  a.className = "aviso";
  if (enlace) a.href = enlace;
  const ic = document.createElement("span"); ic.className = "aviso__icono"; ic.innerHTML = window.FMU_ICONO(icono);
  const cuerpo = document.createElement("div");
  const b = document.createElement("b"); b.textContent = titulo;
  const p = document.createElement("p"); p.textContent = texto;
  cuerpo.append(b, p); a.append(ic, cuerpo); caja.appendChild(a);
  setTimeout(() => { a.classList.add("aviso--salir"); setTimeout(() => a.remove(), 400); }, 6000);
};

// Contador global de mensajes no leídos + aviso cuando no estás en esa conversación
(() => {
  const yo = JSON.parse(document.getElementById("usuarioId")?.textContent || "null");
  const contador = document.getElementById("contadorChat");
  window.FMU.on("mensaje", (d) => {
    const m = d.mensaje;
    if (d.propio || m.autor_id === yo) return;
    const chat = document.getElementById("chat");
    const viendo = chat && Number(chat.dataset.conv) === m.conversacion && document.visibilityState === "visible";
    if (viendo) return;
    if (contador) {
      contador.textContent = Number(contador.textContent || 0) + 1;
      contador.classList.remove("oculto-vacio");
    }
    if (!chat) window.FMU.aviso(d.titulo ? `${m.autor} · ${d.titulo}` : m.autor, m.texto.slice(0, 90), `/panel/chat/${m.conversacion}/`);
  });
})();

// =========================================================
// Videollamadas: avisos en cualquier página del panel
// =========================================================
(() => {
  const cfg = document.getElementById("fmuConfig");
  if (!cfg) return;
  const esEquipo = cfg.dataset.equipo === "1";
  const csrf = cfg.querySelector("[name=csrfmiddlewaretoken]").value;
  const contador = document.getElementById("contadorVideo");
  const caja = document.getElementById("avisos");

  function sonar() {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      [0, 0.25].forEach((t) => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.frequency.value = 880; o.connect(g); g.connect(ctx.destination);
        g.gain.setValueAtTime(0.0001, ctx.currentTime + t);
        g.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + 0.2);
        o.start(ctx.currentTime + t); o.stop(ctx.currentTime + t + 0.22);
      });
    } catch (_) {}
  }

  window.FMU.aceptarVideo = async function (id, boton) {
    if (boton) { boton.disabled = true; boton.textContent = "Conectando…"; }
    const fd = new FormData(); fd.append("csrfmiddlewaretoken", csrf);
    const r = await fetch(cfg.dataset.urlAceptar.replace("/0/", `/${id}/`), { method: "POST", body: fd, headers: { "x-requested-with": "fetch" } });
    const d = await r.json();
    if (r.ok) { location.href = d.url; return; }
    window.FMU.aviso("No se pudo atender", d.error, null, "triangle-alert");
    document.querySelector(`.llamada[data-id="${id}"]`)?.remove();
    if (boton) { boton.disabled = false; boton.textContent = "Atender"; }
  };

  function tarjetaLlamada(d) {
    if (!caja || document.querySelector(`.llamada[data-id="${d.id}"]`)) return;
    const t = document.createElement("div");
    t.className = "llamada"; t.dataset.id = d.id; t.setAttribute("role", "alert");
    const ic = document.createElement("span"); ic.className = "llamada__icono"; ic.innerHTML = d.icono;  // SVG generado por el servidor
    const tx = document.createElement("div");
    const b = document.createElement("b"); b.textContent = `${d.emprendedor} pide ayuda`;
    const p = document.createElement("p"); p.textContent = d.motivo + (d.emprendimiento ? ` · ${d.emprendimiento}` : "");
    tx.append(b, p);
    if (d.descripcion) { const q = document.createElement("small"); q.textContent = `“${d.descripcion.slice(0, 110)}”`; tx.appendChild(q); }
    const acc = document.createElement("div"); acc.className = "llamada__acciones";
    const si = document.createElement("button"); si.className = "boton boton--naranja boton--chico"; si.textContent = "Atender";
    si.addEventListener("click", () => window.FMU.aceptarVideo(d.id, si));
    const no = document.createElement("button"); no.className = "boton boton--borde boton--chico"; no.textContent = "Ahora no";
    no.addEventListener("click", () => t.remove());
    acc.append(si, no); tx.appendChild(acc);
    t.append(ic, tx); caja.prepend(t);
  }

  const ajustarContador = (delta) => {
    if (!contador) return;
    const n = Math.max(0, Number(contador.textContent || 0) + delta);
    contador.textContent = n; contador.classList.toggle("oculto-vacio", n === 0);
  };

  if (esEquipo) {
    window.FMU.on("video_nueva", ({ datos }) => {
      ajustarContador(1);
      if (cfg.dataset.disponible === "1" && !document.getElementById("bandejaVideo")) { tarjetaLlamada(datos); sonar(); }
      if (cfg.dataset.disponible !== "1" && !document.getElementById("bandejaVideo")) {
        window.FMU.aviso(`${datos.emprendedor} pide ayuda`, "Activa «Disponible» para recibir llamadas.", cfg.dataset.urlVideo, "video");
      }
    });
    window.FMU.on("video_actualizada", ({ datos }) => {
      if (datos.estado !== "pendiente") {
        const t = document.querySelector(`.llamada[data-id="${datos.id}"]`);
        if (t) t.remove();
        ajustarContador(-1);
      }
    });
  } else {
    window.FMU.on("video_aceptada", ({ datos }) => {
      if (document.getElementById("esperaVideo")) return; // la sala de espera lo maneja
      sonar();
      window.FMU.aviso(`${datos.atendida_por} aceptó tu llamada`, "Toca aquí para unirte ahora.", `/panel/videollamadas/${datos.id}/sala/`, "video");
    });
  }
})();

// Talleres: // Avisos para emprendedores (cualquier página del panel)
(() => {
  window.FMU?.on("taller_cupo", ({ datos }) => window.FMU.aviso("¡Se liberó un cupo!", `Ya estás inscrito(a) en «${datos.titulo}»`, datos.url, "circle-check"));
  window.FMU?.on("taller_cancelado", ({ datos }) => window.FMU.aviso("Taller cancelado", `«${datos.titulo}» fue cancelado.`, datos.url, "calendar"));
  window.FMU?.on("taller_nuevo", ({ datos }) => window.FMU.aviso("Nuevo taller", `${datos.titulo} · ${datos.fecha}`, datos.url, "megaphone"));
})();

// Evita el doble envío de formularios: el botón se desactiva mientras se procesa
if (!window.__fmuGuardaEnvio) {
  window.__fmuGuardaEnvio = true;
  document.addEventListener("submit", (e) => {
    const f = e.target;
    if (e.defaultPrevented || !(f instanceof HTMLFormElement) || f.dataset.sinBloqueo !== undefined) return;
    if ((f.method || "get").toLowerCase() !== "post" || f.target === "_blank") return;  // filtros y descargas no se bloquean
    if (f.dataset.enviando === "1") { e.preventDefault(); return; }
    f.dataset.enviando = "1";
    const b = e.submitter || f.querySelector('button[type="submit"], button:not([type])');
    if (b) {
      b.dataset.textoOriginal = b.innerHTML;
      setTimeout(() => { b.disabled = true; b.classList.add("boton--cargando"); b.textContent = "Enviando…"; }, 0);
    }
    // Si el usuario vuelve atrás (caché del navegador), el formulario queda usable otra vez
    window.addEventListener("pageshow", () => {
      f.dataset.enviando = "";
      if (b && b.dataset.textoOriginal) { b.disabled = false; b.classList.remove("boton--cargando"); b.innerHTML = b.dataset.textoOriginal; }
    }, { once: true });
  });
}


// Sin JavaScript dentro del HTML (lo exige la política de seguridad CSP):
// <select data-auto-enviar> envía su formulario al cambiar; <input data-filtrar-personas> filtra la lista de al lado.
document.addEventListener("change", (e) => { if (e.target.matches?.("[data-auto-enviar]")) e.target.form?.requestSubmit(); });
document.addEventListener("input", (e) => {
  if (!e.target.matches?.("[data-filtrar-personas]")) return;
  const t = e.target.value.toLowerCase();
  e.target.parentElement.querySelectorAll(".check-persona").forEach((l) => (l.hidden = !l.textContent.toLowerCase().includes(t)));
});
