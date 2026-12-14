/* ISO-Guía 29110 — comportamiento del cliente (sin dependencias salvo Chart.js) */
(function () {
  "use strict";

  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

  // --- Confirmaciones para acciones destructivas ---------------------------
  document.addEventListener("submit", (e) => {
    const form = e.target;
    const mensaje = form.dataset.confirmar;
    if (mensaje && !window.confirm(mensaje)) e.preventDefault();
  });

  // --- Avisos emergentes --------------------------------------------------------
  const avisos = document.querySelector(".avisos");
  if (avisos) {
    const cabecera = document.querySelector(".cabecera");
    const ubicar = () => {
      const alto = cabecera ? cabecera.getBoundingClientRect().bottom : 0;
      avisos.style.setProperty("--avisos-arriba", `${Math.max(alto, 0) + 16}px`);
    };
    ubicar();
    window.addEventListener("resize", ubicar);
    avisos.querySelectorAll("[data-aviso]").forEach((aviso) => {
      const cerrar = () => {
        if (aviso.classList.contains("aviso--saliendo")) return;
        aviso.classList.add("aviso--saliendo");
        setTimeout(() => { aviso.remove(); if (!avisos.children.length) avisos.remove(); }, 260);
      };
      aviso.querySelector("[data-cerrar-aviso]")?.addEventListener("click", cerrar);
      const espera = parseInt(aviso.dataset.autocerrar || "0", 10);
      if (!espera) return;
      let restante = espera;
      let inicio = Date.now();
      let reloj = setTimeout(cerrar, restante);
      let pausado = false;
      const pausar = () => {
        if (pausado) return;
        pausado = true;
        clearTimeout(reloj);
        restante = Math.max(restante - (Date.now() - inicio), 1500);
      };
      const seguir = () => {
        if (!pausado || aviso.matches(":hover") || aviso.contains(document.activeElement)) return;
        pausado = false;
        inicio = Date.now();
        reloj = setTimeout(cerrar, restante);
      };
      aviso.addEventListener("mouseenter", pausar);
      aviso.addEventListener("focusin", pausar);
      aviso.addEventListener("mouseleave", seguir);
      aviso.addEventListener("focusout", seguir);
    });
  }

  // Selectores que envían su formulario al cambiar (sin JS en línea por la CSP)
  document.querySelectorAll("select[data-autoenviar]").forEach((s) => {
    s.addEventListener("change", () => s.form && s.form.submit());
  });

  // --- Gráficos (Chart.js) --------------------------------------------------
  function leerJSON(id) {
    const nodo = document.getElementById(id);
    if (!nodo) return null;
    try { return JSON.parse(nodo.textContent); } catch (_) { return null; }
  }

  const COLOR_TEXTO = "#3e4856";
  if (window.Chart) {
    Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
    Chart.defaults.color = COLOR_TEXTO;
  }

  function pct(v) { return (Math.round(v * 10) / 10).toString().replace(".", ",") + " %"; }

  const constructores = {
    "barras-h": (ctx, d) => new Chart(ctx, {
      type: "bar",
      data: { labels: d.etiquetas, datasets: [{ label: "Cumplimiento (%)", data: d.valores, backgroundColor: d.colores, borderRadius: 4 }] },
      options: {
        indexAxis: "y", responsive: true, maintainAspectRatio: false,
        scales: { x: { min: 0, max: 100, ticks: { callback: (v) => v + " %" } } },
        plugins: { legend: { display: false }, tooltip: { callbacks: {
          label: (c) => pct(c.parsed.x) + (d.estados ? " · " + d.estados[c.dataIndex] : ""),
          title: (c) => (d.nombres ? d.nombres[c[0].dataIndex] : c[0].label) } } },
      },
    }),
    "barras": (ctx, d) => new Chart(ctx, {
      type: "bar",
      data: { labels: d.etiquetas, datasets: [{ label: "Cumplimiento (%)", data: d.valores, backgroundColor: d.colores, borderRadius: 4 }] },
      options: {
        responsive: true, maintainAspectRatio: false,
        scales: { y: { min: 0, max: 100, ticks: { callback: (v) => v + " %" } } },
        plugins: { legend: { display: false }, tooltip: { callbacks: {
          label: (c) => pct(c.parsed.y),
          title: (c) => (d.nombres ? c[0].label + " · " + d.nombres[c[0].dataIndex] : c[0].label) } } },
      },
    }),
    "dona": (ctx, d) => new Chart(ctx, {
      type: "doughnut",
      data: { labels: d.etiquetas, datasets: [{ data: d.valores, backgroundColor: d.colores || ["#1e8449", "#b9770e", "#b03a2e", "#6c5b7b", "#c4c9d0"], borderWidth: 2 }] },
      options: { responsive: true, maintainAspectRatio: false, cutout: "58%", plugins: { legend: { position: "right" } } },
    }),
    // M8 SoftQuality: barras de conteo (enteros) y barras apiladas por actividad
    "conteo": (ctx, d) => new Chart(ctx, {
      type: "bar",
      data: { labels: d.etiquetas, datasets: [{ label: d.titulo || "Cantidad", data: d.valores, backgroundColor: d.colores, borderRadius: 4 }] },
      options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        plugins: { legend: { display: false } } },
    }),
    "apiladas": (ctx, d) => new Chart(ctx, {
      type: "bar",
      data: { labels: d.etiquetas, datasets: [
        { label: "Completadas", data: d.completadas, backgroundColor: "#1e8449", borderRadius: 3 },
        { label: "Pendientes", data: d.pendientes, backgroundColor: "#c4c9d0", borderRadius: 3 }] },
      options: { responsive: true, maintainAspectRatio: false,
        scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } } },
        plugins: { tooltip: { callbacks: { title: (c) => c[0].label + " · " + (d.nombres ? d.nombres[c[0].dataIndex] : "") } } } },
    }),
    "linea": (ctx, d) => new Chart(ctx, {
      type: "line",
      data: { labels: d.etiquetas, datasets: [{ label: "Cumplimiento (%)", data: d.valores, borderColor: "#1f5296", backgroundColor: "rgba(31,82,150,.12)", fill: true, tension: .25, pointRadius: 5 }] },
      options: {
        responsive: true, maintainAspectRatio: false,
        scales: { y: { min: 0, max: 100, ticks: { callback: (v) => v + " %" } } },
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => pct(c.parsed.y) } } },
      },
    }),
  };

  document.querySelectorAll("canvas[data-grafico]").forEach((canvas) => {
    const datos = leerJSON(canvas.dataset.fuente);
    const ruta = (canvas.dataset.ruta || "").split(".").filter(Boolean);
    let d = datos;
    for (const k of ruta) d = d ? d[k] : null;
    const crear = constructores[canvas.dataset.grafico];
    if (d && crear && window.Chart) crear(canvas.getContext("2d"), d);
  });

  // --- Lista de verificación: guardado inmediato ----------------------------
  const resumen = document.getElementById("resumen-vivo");

  function actualizarResumen(r) {
    if (!resumen) return;
    const p = document.getElementById("pct-vivo");
    const e = document.getElementById("estado-vivo");
    if (p) p.textContent = r.porcentaje_texto;
    if (e) { e.textContent = r.estado; e.className = "estado estado--" + r.clase_estado; }
    const barra = document.getElementById("barra-viva");
    if (barra) { barra.style.width = (r.porcentaje || 0) + "%"; }
    ["C", "P", "NC", "NA", "sin_evaluar"].forEach((k) => {
      const n = document.getElementById("conteo-" + k);
      if (n) n.textContent = r.conteo[k];
    });
  }

  async function guardar(item, datos) {
    const aviso = item.querySelector(".estado-guardado");
    if (aviso) { aviso.textContent = "Guardando…"; aviso.className = "estado-guardado"; }
    try {
      const resp = await fetch(item.dataset.url, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json" },
        body: JSON.stringify(datos),
        credentials: "same-origin",
      });
      const r = await resp.json();
      if (!resp.ok || !r.ok) throw new Error(r.error || "No se pudo guardar");
      if (aviso) { aviso.textContent = "Guardado ✓"; aviso.className = "estado-guardado estado-guardado--ok"; }
      item.className = item.className.replace(/\bitem--\w+\b/g, "").trim() + (r.valor ? " item--" + r.valor : "");
      const fecha = item.querySelector('input[type="date"]');
      if (fecha && !fecha.value && r.fecha) fecha.value = r.fecha;
      actualizarResumen(r);
    } catch (err) {
      if (aviso) { aviso.textContent = "Error: " + err.message; aviso.className = "estado-guardado estado-guardado--error"; }
    }
  }

  document.querySelectorAll(".item[data-url]").forEach((item) => {
    item.querySelectorAll('input[type="radio"]').forEach((radio) => {
      radio.addEventListener("change", () => guardar(item, { valor: radio.value }));
    });
    item.querySelectorAll("[data-campo]").forEach((campo) => {
      campo.addEventListener("change", () => guardar(item, { [campo.dataset.campo]: campo.value }));
    });
  });

  // Botón "limpiar" valor de un ítem
  document.querySelectorAll("[data-limpiar]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = btn.closest(".item");
      item.querySelectorAll('input[type="radio"]').forEach((r) => { r.checked = false; });
      guardar(item, { valor: "" });
    });
  });

  // Formulario de evidencia: alterna archivo / enlace
  document.querySelectorAll(".evidencia-form").forEach((form) => {
    const tipo = form.querySelector('select[name="tipo"]');
    const archivo = form.querySelector('[data-para="archivo"]');
    const enlace = form.querySelector('[data-para="enlace"]');
    const alternar = () => {
      const esEnlace = tipo.value === "enlace";
      archivo.hidden = esEnlace; enlace.hidden = !esEnlace;
      archivo.querySelector("input").required = !esEnlace;
      enlace.querySelector("input").required = esEnlace;
    };
    if (tipo) { tipo.addEventListener("change", alternar); alternar(); }
  });

  // Filtro rápido de ítems en la lista de verificación
  const filtro = document.getElementById("filtro-items");
  if (filtro) {
    filtro.addEventListener("change", () => {
      const v = filtro.value;
      document.querySelectorAll(".item[data-url], .item[data-item]").forEach((item) => {
        const valor = (item.className.match(/item--(\w+)/) || [])[1] || "";
        item.hidden = v === "todos" ? false : v === "sin" ? valor !== "" : valor !== v;
      });
    });
  }
})();
