// Talleres – asistencia en vivo
(() => {
  // Lista de asistencia (detalle del taller, equipo)
  const caja = document.getElementById("asistencia");
  if (caja) {
    const csrf = caja.querySelector("[name=csrfmiddlewaretoken]").value;
    const total = document.getElementById("totalAsistencia");
    const tallerId = Number(caja.dataset.taller);
    caja.querySelectorAll(".lista-asistencia li").forEach((li) => {
      const chk = li.querySelector("input[type=checkbox]");
      chk.addEventListener("change", async () => {
        const fd = new FormData(); fd.append("csrfmiddlewaretoken", csrf); fd.append("asistio", chk.checked ? "1" : "0");
        const r = await fetch(caja.dataset.url.replace("/0/", `/${li.dataset.ins}/`), { method: "POST", body: fd });
        if (!r.ok) { chk.checked = !chk.checked; return; }
        const d = await r.json();
        li.classList.toggle("presente", d.asistio);
        li.querySelector("[data-hora]").innerHTML = d.asistio ? window.FMU_ICONO("pen-line") + " ahora" : "";
        total.textContent = d.total;
      });
    });
    window.FMU?.on("taller_asistencia", ({ datos }) => {
      if (datos.taller !== tallerId) return;
      const li = caja.querySelector(`[data-ins="${datos.inscripcion}"]`);
      if (li) { li.classList.add("presente"); li.querySelector("input").checked = true; li.querySelector("[data-hora]").innerHTML = window.FMU_ICONO("qr-code") + " " + String(datos.hora).replace(/[<>&]/g, ""); }
      total.textContent = caja.querySelectorAll(".lista-asistencia li.presente").length;
    });
  }

  // Pantalla QR: llegadas en vivo
  const pantalla = document.getElementById("pantallaQR");
  if (pantalla) {
    const id = Number(pantalla.dataset.taller);
    const contador = document.getElementById("contadorQR");
    const lista = document.getElementById("llegadas");
    window.FMU?.on("taller_asistencia", ({ datos }) => {
      if (datos.taller !== id) return;
      contador.textContent = Number(contador.textContent) + 1;
      const li = document.createElement("li"); li.className = "nueva"; li.textContent = `✓ ${datos.usuario}`;
      lista.prepend(li);
      while (lista.children.length > 6) lista.lastChild.remove();
    });
  }
})();

