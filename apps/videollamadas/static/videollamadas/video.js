// Videollamadas – sala de espera, bandeja del equipo y sala
(() => {
  // ---------- Sala de espera del emprendedor ----------
  const espera = document.getElementById("esperaVideo");
  if (espera) {
    const id = Number(espera.dataset.id);
    const irASala = () => { location.href = espera.dataset.urlSala; };
    window.FMU.on("video_aceptada", ({ datos }) => {
      if (datos.id !== id) return;
      espera.classList.add("espera--aceptada");
      espera.querySelector("[data-titulo]").textContent = `¡${datos.atendida_por} va a atenderte!`;
      espera.querySelector("[data-texto]").textContent = "Entrando a la videollamada…";
      setTimeout(irASala, 1500);
    });
    // Respaldo si no hay WebSocket: revisar cada 5 segundos
    setInterval(async () => {
      if (window.FMU.conectado) return;
      const d = await (await fetch(espera.dataset.urlEstado)).json();
      if (d.estado === "aceptada") irASala();
      else if (d.estado !== "pendiente") location.reload();
    }, 5000);
    // Contador de tiempo de espera
    const inicio = new Date(espera.dataset.creada);
    const reloj = espera.querySelector("[data-reloj]");
    setInterval(() => {
      const s = Math.max(0, Math.floor((Date.now() - inicio) / 1000));
      reloj.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    }, 1000);
  }

  // ---------- Bandeja del equipo ----------
  const bandeja = document.getElementById("bandejaVideo");
  if (bandeja) {
    const lista = document.getElementById("listaPendientes");
    const vacio = document.getElementById("pendientesVacio");
    const plantilla = document.getElementById("plantillaPendiente");
    const actualizarVacio = () => { vacio.hidden = !!lista.querySelector(".pendiente"); };

    function agregar(d) {
      if (lista.querySelector(`[data-id="${d.id}"]`)) return;
      const n = plantilla.content.firstElementChild.cloneNode(true);
      n.dataset.id = d.id;
      n.querySelector("[data-emoji]").innerHTML = d.icono;  // SVG generado por el servidor
      n.querySelector("[data-nombre]").textContent = d.emprendedor;
      n.querySelector("[data-motivo]").textContent = d.motivo + (d.emprendimiento ? ` · ${d.emprendimiento}` : "");
      const desc = n.querySelector("[data-desc]");
      if (d.descripcion) desc.textContent = `“${d.descripcion}”`; else desc.remove();
      n.querySelector("[data-creada]").dataset.creada = d.creada;
      n.querySelector("button").addEventListener("click", (e) => window.FMU.aceptarVideo(d.id, e.currentTarget));
      n.classList.add("pendiente--nueva");
      lista.appendChild(n);
      actualizarVacio();
    }
    lista.querySelectorAll(".pendiente button").forEach((b) => b.addEventListener("click", () => window.FMU.aceptarVideo(Number(b.closest(".pendiente").dataset.id), b)));
    window.FMU.on("video_nueva", ({ datos }) => agregar(datos));
    window.FMU.on("video_actualizada", ({ datos }) => {
      if (datos.estado === "pendiente") return;
      const n = lista.querySelector(`[data-id="${datos.id}"]`);
      if (n) {
        n.classList.add("pendiente--tomada");
        n.querySelector(".pendiente__estado").textContent = datos.estado === "aceptada" ? `Atendida por ${datos.atendida_por}` : datos.estado_txt;
        setTimeout(() => { n.remove(); actualizarVacio(); }, 2500);
      }
    });
    // "hace X min"
    const hace = () => lista.querySelectorAll("[data-creada]").forEach((el) => {
      const m = Math.floor((Date.now() - new Date(el.dataset.creada)) / 60000);
      el.textContent = m < 1 ? "hace un momento" : `hace ${m} min`;
    });
    hace(); setInterval(hace, 30000);
    setInterval(() => { if (!window.FMU.conectado) location.reload(); }, 20000);
  }

  // ---------- Sala ----------
  const sala = document.getElementById("salaVideo");
  if (sala) {
    const datos = JSON.parse(document.getElementById("datosSala")?.textContent || "null");
    const marco = document.getElementById("marcoVideo");
    const cargando = document.getElementById("cargandoVideo");
    const id = Number(sala.dataset.id);
    const terminar = () => { document.getElementById("formFinalizar")?.requestSubmit(); };

    if (cargando) setTimeout(() => { if (!cargando.hidden) cargando.classList.add("cargando--error"); }, 15000);
    if (datos && datos.proveedor === "jitsi" && datos.modo === "pestana") {
      // La sala se abre en su propia pestaña con el botón de la página (sin límite de 5 minutos)
    } else if (datos && datos.proveedor === "jitsi") {
      const s = document.createElement("script");
      s.src = `https://${datos.dominio}/external_api.js`;
      s.onload = () => {
        const api = new window.JitsiMeetExternalAPI(datos.dominio, {
          roomName: datos.sala, parentNode: marco, width: "100%", height: "100%",
          userInfo: { displayName: datos.nombre }, lang: "es",
          configOverwrite: { prejoinPageEnabled: false, disableDeepLinking: true, startWithVideoMuted: false },
          interfaceConfigOverwrite: { MOBILE_APP_PROMO: false, SHOW_JITSI_WATERMARK: false },
        });
        cargando.hidden = true;
        api.addListener("readyToClose", terminar);
      };
      s.onerror = () => cargando.classList.add("cargando--error");
      document.head.appendChild(s);
    } else if (datos && datos.proveedor === "daily") {
      const f = document.createElement("iframe");
      f.src = datos.url; f.allow = "camera; microphone; fullscreen; display-capture; autoplay";
      f.onload = () => (cargando.hidden = true);
      marco.appendChild(f);
    }

    // Si la otra persona finaliza, avisar y salir
    window.FMU.on("video_finalizada", ({ datos: d }) => {
      if (d.id !== id) return;
      window.FMU.aviso("La llamada terminó", "Gracias por usar la plataforma.", null, "video");
      setTimeout(() => (location.href = sala.dataset.urlSalida), 1800);
    });

    // Notas del mentor: guardado automático
    const notas = document.getElementById("notas");
    if (notas) {
      const estado = document.getElementById("estadoNotas");
      let t;
      notas.addEventListener("input", () => {
        estado.textContent = "Escribiendo…"; clearTimeout(t);
        t = setTimeout(async () => {
          const fd = new FormData(); fd.append("notas", notas.value);
          fd.append("csrfmiddlewaretoken", document.querySelector("#formFinalizar [name=csrfmiddlewaretoken]").value);
          const r = await fetch(sala.dataset.urlNotas, { method: "POST", body: fd });
          estado.textContent = r.ok ? "Guardado ✓" : "No se pudo guardar";
        }, 800);
      });
      document.getElementById("formFinalizar").addEventListener("submit", () => {
        document.getElementById("notasFinal").value = notas.value;
      });
    }
  }

  // ---------- Estrellas de calificación ----------
  document.querySelectorAll(".estrellas").forEach((grupo) => {
    const input = grupo.querySelector("input[type=hidden]");
    const btns = grupo.querySelectorAll("button");
    btns.forEach((b, i) => b.addEventListener("click", () => {
      input.value = i + 1;
      btns.forEach((x, j) => x.classList.toggle("activa", j <= i));
      grupo.closest("form").querySelector("[type=submit]").disabled = false;
    }));
  });
})();
