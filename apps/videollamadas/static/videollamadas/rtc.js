// Videollamada propia con WebRTC (navegador a navegador, dentro de la plataforma).
// La señalización (ofertas, respuestas y candidatos ICE) viaja por el WebSocket de la app:
//   FMU.enviar({accion: "rtc", sol, datos})  →  el servidor la pasa solo al otro participante  →  evento "rtc".
// El mentor (inicia = true) siempre crea la oferta; cada vez que alguien entra o se reconecta, se
// renegocia una conexión nueva ("gen") para que recargar la página nunca deje la llamada colgada.
(() => {
  const nodoDatos = document.getElementById("datosSala");
  const raiz = document.getElementById("rtc");
  if (!nodoDatos || !raiz) return;
  const D = JSON.parse(nodoDatos.textContent);
  if (D.proveedor !== "propio") return;

  const $ = (id) => document.getElementById(id);
  const vRemoto = $("videoRemoto"), vLocal = $("videoLocal");
  const aviso = $("rtcAviso"), estado = $("rtcEstado"), detalle = $("rtcDetalle"), btnSonido = $("rtcSonido");
  const btnMic = $("btnMic"), btnCam = $("btnCam"), btnPantalla = $("btnPantalla"), btnGirar = $("btnGirar"), btnColgar = $("btnColgar");

  let local = null;          // MediaStream de cámara/micrófono
  let pantalla = null;       // MediaStream al compartir pantalla
  let pc = null, gen = 0;    // conexión actual y su número de generación
  let pendientes = [];       // candidatos ICE que llegan antes de la descripción remota
  let otroPresente = false, terminada = false, reintentos = 0, temporizadorFallo = null;
  let camaraFrontal = true;

  const mostrar = (texto, sub = "") => { aviso.hidden = false; estado.textContent = texto; detalle.textContent = sub; };
  const ocultarAviso = () => { aviso.hidden = true; };
  const enviar = (datos) => window.FMU?.enviar({ accion: "rtc", sol: D.sol, datos });

  // ---------- Medios locales ----------
  async function encenderMedios() {
    const video = { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" };
    try {
      local = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true }, video });
    } catch (e) {
      try {
        local = await navigator.mediaDevices.getUserMedia({ audio: true });  // sin cámara: al menos audio
        btnCam.setAttribute("aria-pressed", "false"); btnCam.disabled = true;
      } catch (e2) {
        mostrar("No pudimos usar tu cámara ni tu micrófono",
          "Revisa los permisos del navegador (el candado junto a la dirección) y recarga la página.");
        return false;
      }
    }
    vLocal.srcObject = local;
    if (navigator.mediaDevices.enumerateDevices) {
      const disp = await navigator.mediaDevices.enumerateDevices();
      btnGirar.hidden = disp.filter((d) => d.kind === "videoinput").length < 2;
    }
    if (!navigator.mediaDevices.getDisplayMedia || /Android|iPhone|iPad/i.test(navigator.userAgent)) btnPantalla.hidden = true;
    return true;
  }

  // ---------- Conexión ----------
  function nuevaConexion(g) {
    if (pc) { pc.ontrack = pc.onicecandidate = pc.onconnectionstatechange = null; pc.close(); }
    gen = g; pendientes = [];
    pc = new RTCPeerConnection({ iceServers: D.ice });
    const pistaVideo = pantalla ? pantalla.getVideoTracks()[0] : local.getVideoTracks()[0];
    local.getAudioTracks().forEach((t) => pc.addTrack(t, local));
    if (pistaVideo) pc.addTrack(pistaVideo, local);
    pc.ontrack = (e) => {
      if (vRemoto.srcObject !== e.streams[0]) {
        vRemoto.srcObject = e.streams[0];
        // Si el navegador bloquea el audio automático, mostramos el video en silencio y un botón para activarlo
        vRemoto.play().catch(() => { vRemoto.muted = true; vRemoto.play().catch(() => {}); btnSonido.hidden = false; });
      }
    };
    pc.onicecandidate = (e) => { if (e.candidate) enviar({ tipo: "ice", gen, c: e.candidate.toJSON() }); };
    pc.onconnectionstatechange = () => {
      const s = pc.connectionState;
      clearTimeout(temporizadorFallo);
      if (s === "connected") { reintentos = 0; ocultarAviso(); enviarEstado(); medirCalidad(); }
      else if (s === "disconnected") temporizadorFallo = setTimeout(() => reconectar("Se perdió la conexión, reconectando…"), 4000);
      else if (s === "failed") reconectar("No se pudo conectar, intentando de nuevo…");
    };
    return pc;
  }

  async function ofrecer() {
    if (!D.inicia || terminada || !local) return;
    const p = nuevaConexion(gen + 1);
    const oferta = await p.createOffer();
    await p.setLocalDescription(oferta);
    enviar({ tipo: "oferta", gen, sdp: p.localDescription.toJSON() });
  }

  function reconectar(texto) {
    if (terminada) return;
    mostrar(texto, reintentos >= 3 ? "Si no conecta, prueben otra red (por ejemplo wifi en lugar de datos)." : "");
    reintentos++;
    if (D.inicia) ofrecer(); else enviar({ tipo: "hola" });
  }

  async function aplicarCandidatos() {
    for (const c of pendientes) { try { await pc.addIceCandidate(c); } catch (_) {} }
    pendientes = [];
  }

  async function alRecibir({ datos }) {
    if (!datos || datos.sol !== D.sol || datos.de !== D.otro || terminada) return;
    const s = datos.senal || {};
    switch (s.tipo) {
      case "hola":            // el otro entró o se reconectó
        otroPresente = true;
        if (!s.respuesta) enviar({ tipo: "hola", respuesta: true });
        if (D.inicia) ofrecer(); else mostrar("Conectando con " + D.otro_nombre + "…");
        break;
      case "oferta":          // solo la recibe el emprendedor
        if (D.inicia || !local) return;
        nuevaConexion(s.gen);
        await pc.setRemoteDescription(s.sdp);
        await aplicarCandidatos();
        await pc.setLocalDescription(await pc.createAnswer());
        enviar({ tipo: "respuesta", gen: s.gen, sdp: pc.localDescription.toJSON() });
        break;
      case "respuesta":
        if (!D.inicia || !pc || s.gen !== gen || pc.signalingState !== "have-local-offer") return;
        await pc.setRemoteDescription(s.sdp);
        await aplicarCandidatos();
        break;
      case "ice":
        if (!pc || s.gen !== gen) return;
        if (pc.remoteDescription) { try { await pc.addIceCandidate(s.c); } catch (_) {} }
        else pendientes.push(s.c);
        break;
      case "estado":
        raiz.classList.toggle("rtc--sin-camara-remota", s.cam === false);
        raiz.classList.toggle("rtc--sin-mic-remoto", s.mic === false);
        break;
      case "adios":
        mostrar(D.otro_nombre + " salió de la llamada", "Puedes esperar a que vuelva o finalizarla.");
        break;
    }
  }

  // ---------- Controles ----------
  const encendido = (btn) => btn.getAttribute("aria-pressed") === "true";
  function enviarEstado() {
    enviar({ tipo: "estado", mic: encendido(btnMic), cam: encendido(btnCam) && !btnCam.disabled });
  }
  btnMic.addEventListener("click", () => {
    const on = !encendido(btnMic);
    local?.getAudioTracks().forEach((t) => (t.enabled = on));
    btnMic.setAttribute("aria-pressed", on); btnMic.title = on ? "Silenciar micrófono" : "Activar micrófono";
    enviarEstado();
  });
  btnCam.addEventListener("click", () => {
    const on = !encendido(btnCam);
    local?.getVideoTracks().forEach((t) => (t.enabled = on));
    btnCam.setAttribute("aria-pressed", on); btnCam.title = on ? "Apagar cámara" : "Encender cámara";
    raiz.classList.toggle("rtc--sin-camara-local", !on);
    enviarEstado();
  });
  async function cambiarPistaVideo(pista) {
    const emisor = pc?.getSenders().find((s) => s.track && s.track.kind === "video");
    if (emisor) await emisor.replaceTrack(pista);
  }
  btnPantalla.addEventListener("click", async () => {
    if (pantalla) return detenerPantalla();
    try { pantalla = await navigator.mediaDevices.getDisplayMedia({ video: true }); } catch (_) { return; }
    const pista = pantalla.getVideoTracks()[0];
    pista.onended = detenerPantalla;
    await cambiarPistaVideo(pista);
    vLocal.srcObject = pantalla;
    btnPantalla.setAttribute("aria-pressed", "true"); raiz.classList.add("rtc--pantalla");
  });
  async function detenerPantalla() {
    pantalla?.getTracks().forEach((t) => t.stop()); pantalla = null;
    await cambiarPistaVideo(local.getVideoTracks()[0] || null);
    vLocal.srcObject = local;
    btnPantalla.setAttribute("aria-pressed", "false"); raiz.classList.remove("rtc--pantalla");
  }
  btnGirar.addEventListener("click", async () => {
    camaraFrontal = !camaraFrontal;
    try {
      const nuevo = await navigator.mediaDevices.getUserMedia({ video: { facingMode: camaraFrontal ? "user" : "environment" } });
      const pista = nuevo.getVideoTracks()[0];
      local.getVideoTracks().forEach((t) => { local.removeTrack(t); t.stop(); });
      local.addTrack(pista);
      pista.enabled = encendido(btnCam);
      await cambiarPistaVideo(pista);
      vLocal.srcObject = local;
      raiz.classList.toggle("rtc--trasera", !camaraFrontal);
    } catch (_) { camaraFrontal = !camaraFrontal; }
  });
  btnSonido.addEventListener("click", () => {
    vRemoto.muted = false;
    vRemoto.play().then(() => { btnSonido.hidden = true; }).catch(() => {});
  });
  btnColgar.addEventListener("click", () => document.getElementById("formFinalizar")?.requestSubmit());

  // Indicador de calidad (útil para saber si la red es el problema)
  let midiendo = false;
  function medirCalidad() {
    if (midiendo) return; midiendo = true;
    const etiqueta = $("rtcCalidad");
    setInterval(async () => {
      if (!pc || pc.connectionState !== "connected") { etiqueta.hidden = true; return; }
      const stats = await pc.getStats();
      let rtt = null;
      stats.forEach((r) => { if (r.type === "candidate-pair" && r.state === "succeeded" && r.nominated && r.currentRoundTripTime != null) rtt = r.currentRoundTripTime; });
      if (rtt == null) return;
      const ms = Math.round(rtt * 1000);
      etiqueta.hidden = false;
      etiqueta.textContent = ms < 150 ? "Buena conexión" : ms < 400 ? "Conexión regular" : "Conexión lenta";
      etiqueta.dataset.nivel = ms < 150 ? "buena" : ms < 400 ? "regular" : "lenta";
    }, 4000);
  }

  // ---------- Inicio ----------
  function saludar() {
    if (terminada) return;
    enviar({ tipo: "hola" });
    if (!otroPresente) mostrar("Esperando a " + D.otro_nombre + "…", "La llamada empieza en cuanto entre a esta misma sala.");
  }
  function salir() {
    if (terminada) return;
    terminada = true;
    enviar({ tipo: "adios" });
    pc?.close();
    local?.getTracks().forEach((t) => t.stop());
    pantalla?.getTracks().forEach((t) => t.stop());
  }

  (async () => {
    if (!window.RTCPeerConnection || !navigator.mediaDevices?.getUserMedia) {
      mostrar("Tu navegador no permite videollamadas", "Usa Chrome, Edge, Firefox o Safari actualizados.");
      return;
    }
    if (!(await encenderMedios())) return;
    window.FMU.on("rtc", alRecibir);
    window.FMU.on("conexion", (ok) => { if (ok) saludar(); });  // también al reconectarse el WebSocket
    if (window.FMU.conectado) saludar();
    window.FMU.on("video_finalizada", ({ datos: d }) => { if (d.id === D.sol) salir(); });
    window.addEventListener("pagehide", salir);
    document.getElementById("formFinalizar")?.addEventListener("submit", salir);
  })();
})();
