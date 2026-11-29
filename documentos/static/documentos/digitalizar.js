/* Digitalizar Documentos.
   - La foto se toma con la cámara normal del celular (no pide permisos ni HTTPS).
   - Aquí mismo se reduce (lado largo 1800 px) y, en modo «escaneado», se pasa a blanco y negro con el
     papel blanco y la tinta oscura. Así cada hoja pesa ~150-250 KB y se manda rápido por WiFi.
   - Se envía todo junto; la plataforma arma un PDF y regresa al inicio. */
(function () {
  "use strict";
  const LADO_MAX = 1800, CALIDAD = 0.72;
  const form = document.getElementById("form-doc");
  const contenedor = document.getElementById("hojas");
  const errores = document.getElementById("errores");
  const boton = document.getElementById("guardar");
  const txtCamara = document.getElementById("txt-camara");
  const MAX_HOJAS = parseInt(form.dataset.maxHojas, 10) || 30;
  const hojas = []; // {base: canvas reducido sin filtro, giro: 0-3, blob, url, nodo}

  const modo = () => form.querySelector("input[name=modo]:checked").value;

  function cargarImagen(archivo) {
    return new Promise((ok, mal) => {
      const img = new Image();
      const url = URL.createObjectURL(archivo);
      img.onload = () => { URL.revokeObjectURL(url); ok(img); };
      img.onerror = () => { URL.revokeObjectURL(url); mal(new Error("No se pudo abrir la foto.")); };
      img.src = url; // el navegador ya la endereza según cómo se tomó (EXIF)
    });
  }

  function reducir(img) {
    const k = Math.min(1, LADO_MAX / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(img.naturalWidth * k);
    c.height = Math.round(img.naturalHeight * k);
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    return c;
  }

  function girar(base, giro) {
    if (!giro) return base;
    const c = document.createElement("canvas");
    const vertical = giro % 2 === 1;
    c.width = vertical ? base.height : base.width;
    c.height = vertical ? base.width : base.height;
    const g = c.getContext("2d");
    g.translate(c.width / 2, c.height / 2);
    g.rotate(giro * Math.PI / 2);
    g.drawImage(base, -base.width / 2, -base.height / 2);
    return c;
  }

  /* Efecto escáner: gris, el fondo (papel) a blanco y la tinta más oscura.
     Los niveles salen de la misma foto: el 2 % más oscuro es negro y el tono del papel es blanco. */
  function escanear(c) {
    const g = c.getContext("2d");
    const datos = g.getImageData(0, 0, c.width, c.height);
    const p = datos.data, n = p.length / 4;
    const gris = new Uint8ClampedArray(n);
    const hist = new Uint32Array(256);
    for (let i = 0, j = 0; j < n; i += 4, j++) {
      const v = (p[i] * 299 + p[i + 1] * 587 + p[i + 2] * 114) / 1000;
      gris[j] = v; hist[gris[j]]++;
    }
    const percentil = (f) => { let a = 0; for (let v = 0; v < 256; v++) { a += hist[v]; if (a >= n * f) return v; } return 255; };
    const negro = percentil(0.02);
    const blanco = Math.max(negro + 40, percentil(0.6) - 8); // la mayor parte de la hoja es papel
    const tabla = new Uint8ClampedArray(256);
    for (let v = 0; v < 256; v++) {
      const t = Math.min(1, Math.max(0, (v - negro) / (blanco - negro)));
      tabla[v] = 255 * Math.pow(t, 1.4); // un poco más de contraste en la tinta
    }
    for (let i = 0, j = 0; j < n; i += 4, j++) { p[i] = p[i + 1] = p[i + 2] = tabla[gris[j]]; }
    g.putImageData(datos, 0, 0);
    return c;
  }

  /* Recorte automático: si la hoja (clara) se ve sobre una mesa más oscura, se queda solo la hoja.
     Se busca en una copia chica: renglones y columnas donde la mayoría es "claro" (umbral de Otsu).
     Si no se distingue bien la hoja, no se recorta nada. */
  function recorte(c) {
    const k = Math.min(1, 400 / Math.max(c.width, c.height));
    const w = Math.max(1, Math.round(c.width * k)), h = Math.max(1, Math.round(c.height * k));
    const chico = document.createElement("canvas");
    chico.width = w; chico.height = h;
    const g = chico.getContext("2d");
    g.drawImage(c, 0, 0, w, h);
    const p = g.getImageData(0, 0, w, h).data, n = w * h;
    const gris = new Uint8Array(n), hist = new Float64Array(256);
    for (let i = 0, j = 0; j < n; i += 4, j++) {
      gris[j] = (p[i] * 299 + p[i + 1] * 587 + p[i + 2] * 114) / 1000; hist[gris[j]]++;
    }
    let suma = 0; for (let v = 0; v < 256; v++) suma += v * hist[v];
    let sumaB = 0, pesoB = 0, mejor = 0, umbral = 128;
    for (let v = 0; v < 256; v++) {
      pesoB += hist[v]; if (!pesoB) continue;
      const pesoF = n - pesoB; if (!pesoF) break;
      sumaB += v * hist[v];
      const dif = sumaB / pesoB - (suma - sumaB) / pesoF;
      const varianza = pesoB * pesoF * dif * dif;
      if (varianza > mejor) { mejor = varianza; umbral = v; }
    }
    const filas = new Uint32Array(h), cols = new Uint32Array(w);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      if (gris[y * w + x] > umbral) { filas[y]++; cols[x]++; }
    }
    const primero = (arr, lim) => arr.findIndex(v => v > lim);
    const ultimo = (arr, lim) => arr.length - 1 - Array.from(arr).reverse().findIndex(v => v > lim);
    const y0 = primero(filas, w * 0.35), y1 = ultimo(filas, w * 0.35);
    const x0 = primero(cols, h * 0.35), x1 = ultimo(cols, h * 0.35);
    if (y0 < 0 || x0 < 0) return null;
    const area = (x1 - x0 + 1) * (y1 - y0 + 1) / n;
    if (area < 0.25 || area > 0.95) return null;
    const m = 0.01 * Math.max(w, h);
    const a = Math.max(0, x0 - m) / k, b = Math.max(0, y0 - m) / k;
    return { x: a, y: b, w: Math.min(c.width, (x1 + 1 + m) / k) - a, h: Math.min(c.height, (y1 + 1 + m) / k) - b };
  }

  function procesar(hoja) {
    const lienzo = document.createElement("canvas");
    const girado = girar(hoja.base, hoja.giro);
    const r = recorte(girado) || { x: 0, y: 0, w: girado.width, h: girado.height };
    lienzo.width = Math.round(r.w); lienzo.height = Math.round(r.h);
    lienzo.getContext("2d").drawImage(girado, r.x, r.y, r.w, r.h, 0, 0, lienzo.width, lienzo.height);
    if (modo() === "escaneado") escanear(lienzo);
    return new Promise((ok, mal) => lienzo.toBlob(b => b ? ok(b) : mal(new Error("No se pudo preparar la foto.")),
                                                  "image/jpeg", CALIDAD));
  }

  async function refrescar(hoja) {
    hoja.nodo.classList.add("procesando");
    hoja.blob = await procesar(hoja);
    if (hoja.url) URL.revokeObjectURL(hoja.url);
    hoja.url = URL.createObjectURL(hoja.blob);
    hoja.nodo.querySelector("img").src = hoja.url;
    hoja.nodo.classList.remove("procesando");
  }

  function numerar() {
    hojas.forEach((h, i) => { h.nodo.querySelector(".doc-n").textContent = "Hoja " + (i + 1); });
    txtCamara.textContent = hojas.length ? "Agregar otra hoja" : "Tomar foto";
  }

  function nodoHoja(hoja) {
    const div = document.createElement("div");
    div.className = "doc-hoja procesando";
    div.innerHTML = '<img alt=""><div class="doc-hoja-pie"><strong class="doc-n"></strong>' +
      '<span><button type="button" class="btn" data-girar title="Girar" aria-label="Girar"><span class="icono icono-girar" aria-hidden="true"></span></button> ' +
      '<button type="button" class="btn" data-quitar title="Quitar esta hoja" aria-label="Quitar esta hoja"><span class="icono icono-quitar" aria-hidden="true"></span></button></span></div>';
    div.querySelector("[data-girar]").onclick = () => { hoja.giro = (hoja.giro + 1) % 4; refrescar(hoja); };
    div.querySelector("[data-quitar]").onclick = () => {
      hojas.splice(hojas.indexOf(hoja), 1);
      if (hoja.url) URL.revokeObjectURL(hoja.url);
      div.remove(); numerar();
    };
    return div;
  }

  async function agregar(archivos) {
    ocultarErrores();
    for (const archivo of archivos) {
      if (hojas.length >= MAX_HOJAS) { mostrarErrores(["El máximo es " + MAX_HOJAS + " hojas por documento."]); break; }
      if (!archivo.type.startsWith("image/")) { mostrarErrores(["Eso no es una foto."]); continue; }
      const hoja = { giro: 0 };
      hoja.nodo = nodoHoja(hoja);
      contenedor.appendChild(hoja.nodo);
      hojas.push(hoja); numerar();
      try {
        hoja.base = reducir(await cargarImagen(archivo));
        await refrescar(hoja);
      } catch (e) {
        hojas.splice(hojas.indexOf(hoja), 1); hoja.nodo.remove(); numerar();
        mostrarErrores([e.message]);
      }
    }
  }

  ["camara", "galeria"].forEach(id => {
    const input = document.getElementById(id);
    input.addEventListener("change", async () => { await agregar(Array.from(input.files)); input.value = ""; });
  });
  form.querySelectorAll("input[name=modo]").forEach(r => r.addEventListener("change", () => hojas.forEach(refrescar)));

  function mostrarErrores(lista) {
    errores.innerHTML = "<ul>" + lista.map(t => "<li></li>").join("") + "</ul>";
    errores.querySelectorAll("li").forEach((li, i) => { li.textContent = lista[i]; });
    errores.hidden = false;
    errores.scrollIntoView({ behavior: "smooth", block: "center" });
  }
  function ocultarErrores() { errores.hidden = true; }

  function revisar() {
    const faltan = [];
    form.querySelectorAll(".doc-campos select, .doc-campos input").forEach(c => {
      const vacio = !c.value;
      c.classList.toggle("invalido", vacio);
      if (vacio) faltan.push("Falta: " + form.querySelector("label[for=" + c.id + "]").textContent);
    });
    if (!hojas.length) faltan.push("Falta tomar la foto del documento.");
    if (hojas.some(h => !h.blob)) faltan.push("Espera a que terminen de prepararse las fotos.");
    return faltan;
  }
  form.querySelectorAll(".doc-campos select, .doc-campos input").forEach(c =>
    c.addEventListener("change", () => c.classList.toggle("invalido", !c.value)));

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const faltan = revisar();
    if (faltan.length) { mostrarErrores(faltan); return; }
    ocultarErrores();
    const datos = new FormData(form);
    datos.delete("modo");
    hojas.forEach((h, i) => datos.append("hojas", h.blob, "hoja" + (i + 1) + ".jpg"));
    boton.disabled = true; boton.textContent = "Guardando…";
    try {
      const r = await fetch(form.action, { method: "POST", body: datos, credentials: "same-origin",
                                           headers: { "X-Requested-With": "fetch" } });
      let resp = {};
      try { resp = await r.json(); } catch (e) { /* p. ej. la sesión se cerró */ }
      if (r.ok && resp.ok) { window.location.href = resp.siguiente; return; }
      if (r.status === 403 || r.redirected) {
        mostrarErrores(["Tu sesión se cerró. Abre otra pestaña, entra de nuevo y regresa a guardar (no cierres esta)."]);
      } else {
        mostrarErrores(resp.errores || ["No se pudo guardar. Intenta otra vez."]);
      }
    } catch (e) {
      mostrarErrores(["No hay conexión con la plataforma. Revisa el WiFi e intenta otra vez; las fotos siguen aquí."]);
    }
    boton.disabled = false; boton.textContent = "Guardar documento";
  });
})();
