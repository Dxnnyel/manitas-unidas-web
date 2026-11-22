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
