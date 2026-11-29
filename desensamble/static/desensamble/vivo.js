// Revisión automática: cada N segundos vuelve a pedir esta misma página y reemplaza solo las partes
// marcadas con data-vivo. No toca buscadores ni formularios, así que no se pierde lo que alguien escribe.
(function () {
  const raiz = document.querySelector('[data-auto]');
  if (!raiz) return;
  const cada = (parseInt(raiz.dataset.auto, 10) || 15) * 1000;
  const tituloBase = document.title.replace(/^\(\d+\)\s*/, '');
  const indicador = document.getElementById('en-vivo');
  const folios = () => new Set([...document.querySelectorAll('[data-folio]')].map((e) => e.dataset.folio));
  let conocidos = folios();

  function ponerTitulo() {
    const c = document.querySelector('[data-pendientes]');
    const n = c ? parseInt(c.dataset.pendientes, 10) : 0;
    document.title = (n ? `(${n}) ` : '') + tituloBase;
  }

  function estado(bien) {
    if (!indicador) return;
    indicador.classList.toggle('sin-conexion', !bien);
    indicador.textContent = bien ? 'Se actualiza sola' : 'Sin conexión, reintentando…';
  }

  async function revisar() {
    let r;
    try {
      r = await fetch(location.href, { cache: 'no-store', headers: { 'X-Requested-With': 'revision' } });
    } catch (e) {
      estado(false);
      return;
    }
    if (r.redirected) { location.reload(); return; }  // la sesión se cerró: que se vea la pantalla de entrada
    if (!r.ok) { estado(false); return; }
    const nueva = new DOMParser().parseFromString(await r.text(), 'text/html');
    document.querySelectorAll('[data-vivo]').forEach((viejo) => {
      const reemplazo = nueva.querySelector(`[data-vivo="${viejo.dataset.vivo}"]`);
      if (reemplazo && reemplazo.innerHTML !== viejo.innerHTML) viejo.replaceWith(document.importNode(reemplazo, true));
    });
    const ahora = folios();
    ahora.forEach((f) => {
      if (!conocidos.has(f)) document.querySelectorAll(`[data-folio="${f}"]`).forEach((e) => e.classList.add('recien'));
    });
    conocidos = ahora;
    ponerTitulo();
    estado(true);
  }

  ponerTitulo();
  setInterval(revisar, cada);
})();
