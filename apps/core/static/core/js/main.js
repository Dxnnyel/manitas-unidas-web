// Fundación Manitas Unidas – interacciones de la página pública
document.documentElement.classList.add("js");

// Barra de navegación con fondo al hacer scroll
const nav = document.getElementById("nav");
if (nav) {
  const alScroll = () => nav.classList.toggle("con-fondo", window.scrollY > 20);
  window.addEventListener("scroll", alScroll, { passive: true });
  alScroll();
}

// Menú móvil
const hamburguesa = document.getElementById("hamburguesa");
if (hamburguesa && nav) {
  hamburguesa.addEventListener("click", () => {
    const abierto = nav.classList.toggle("abierto");
    hamburguesa.setAttribute("aria-expanded", abierto);
  });
  document.querySelectorAll("#menu a").forEach((a) =>
    a.addEventListener("click", () => {
      nav.classList.remove("abierto");
      hamburguesa.setAttribute("aria-expanded", "false");
    })
  );
}

// Aparición de elementos al entrar en pantalla
const elementos = document.querySelectorAll(".revelar");
if ("IntersectionObserver" in window) {
  const obs = new IntersectionObserver(
    (entradas) => entradas.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("visible"); obs.unobserve(e.target); }
    }),
    { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
  );
  elementos.forEach((el) => obs.observe(el));
} else {
  elementos.forEach((el) => el.classList.add("visible"));
}

// Si el formulario tiene errores o mensaje, llevar al usuario hasta allí
if (document.querySelector(".formulario .error, .formulario .alerta")) {
  document.getElementById("unete")?.scrollIntoView({ block: "start" });
}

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
