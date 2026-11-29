// Formulario de Validación 1 y 2: filas de fallas, componentes del modelo y cantidad total.
// Cada falla (válvula completa) y cada pieza (raw) lleva su operación, de la línea elegida.
(function () {
  const estado = JSON.parse(document.getElementById('estado').textContent);
  const datos = JSON.parse(document.getElementById('datos').textContent);
  const $ = (id) => document.getElementById(id);
  const tipo = $('tipo'), linea = $('linea'), modelo = $('modelo');
  const cuerpoFallas = $('fallas'), cuerpoComps = $('comps');
  const entero = (v) => /^\d+$/.test(String(v).trim()) ? parseInt(v, 10) : 0;
  const esRaw = () => tipo.value === 'RAW';

  for (const campo of ['tipo', 'linea', 'fecha', 'turno', 'modelo', 'obs']) {
    if (estado[campo]) $(campo).value = estado[campo];
  }

  function opcion(valor, texto, elegido) {
    const o = document.createElement('option');
    o.value = valor; o.textContent = texto; o.selected = String(valor) === String(elegido);
    return o;
  }

  // Operaciones: cada línea tiene las suyas, así que la lista de cada renglón cambia con la línea elegida.
  const operacionesDeLinea = () => (datos.operaciones || {})[linea.value] || [];

  function llenarOperaciones(sel, elegida) {
    const lista = operacionesDeLinea();
    sel.innerHTML = '';
    sel.append(opcion('', !linea.value ? '— Elige la línea —' : lista.length ? '— Operación —'
                                                                            : 'La línea no tiene operaciones', elegida));
    lista.forEach((o) => sel.append(opcion(o.id, o.baja ? `${o.nombre} (ya no está en la lista)` : o.nombre, elegida)));
  }

  function selectOperacion(nombre, elegida, etiqueta) {
    const sel = document.createElement('select');
    sel.name = nombre; sel.className = 'op';
    sel.setAttribute('aria-label', etiqueta);
    llenarOperaciones(sel, elegida);
    return sel;
  }

  // Algunas operaciones traen una nota en la hoja (p. ej. solo aplica para ciertos modelos): se muestra tal cual.
  function notasOperacion() {
    const elegidas = new Set([...document.querySelectorAll('#fallas select.op')]
      .map((s) => s.value).filter(Boolean));
    const notas = operacionesDeLinea().filter((o) => o.nota && elegidas.has(String(o.id)));
    const caja = $('notas-operacion');
    caja.innerHTML = '';
    notas.forEach((o) => {
      const p = document.createElement('p');
      p.textContent = `Nota de la hoja (${o.nombre}): ${o.nota}`;
      caja.append(p);
    });
    caja.hidden = !notas.length;
  }

  function filaFalla(f) {
    f = f || {};
    const tr = document.createElement('tr');
    const sel = document.createElement('select');
    sel.name = 'falla';
    sel.append(opcion('', '— Elige la falla —', f.falla));
    datos.fallas.forEach((x) => sel.append(opcion(x.id, x.nombre, f.falla)));
    const cant = document.createElement('input');
    cant.name = 'falla_cant'; cant.inputMode = 'numeric'; cant.className = 'num'; cant.value = f.cant || '';
    const op = selectOperacion('falla_op', f.op, 'Operación de la falla');
    const est = document.createElement('select');
    est.name = 'falla_est';
    est.append(opcion('', '—', f.est), opcion('SCRAP', 'Scrap', f.est), opcion('RECUPERAR', 'Recuperar', f.est));
    const quitar = document.createElement('button');
    quitar.type = 'button'; quitar.className = 'btn btn-ghost'; quitar.textContent = 'Quitar';
    quitar.onclick = () => { tr.remove(); if (!cuerpoFallas.children.length) filaFalla(); recalcular(); };
    // data-label: en celular cada renglón se vuelve una tarjeta y el encabezado de la tabla se oculta
    [[sel, 'Falla', 'falla'], [op, 'Operación', 'op'], [est, 'Veredicto', 'est'], [cant, 'Piezas', 'cant'],
     [quitar, '', 'quitar']].forEach(([el, etiqueta, clase]) => {
      const td = document.createElement('td'); td.className = clase === 'cant' ? 'num c-cant' : `c-${clase}`;
      if (etiqueta) td.dataset.label = etiqueta;
      td.append(el); tr.append(td);
    });
    cuerpoFallas.append(tr);
    return tr;
  }

  // En válvula completa cada componente sugiere la cantidad total, hasta que alguien la cambie a mano.
  // En raw cada componente lleva su disposición (Scrap o Recuperar), como el veredicto de las fallas.
  function pintarComponentes(guardados) {
    cuerpoComps.innerHTML = '';
    const lista = datos.componentes[modelo.value] || [];
    $('tabla-comp').hidden = !lista.length;
    $('sin-modelo').hidden = !!lista.length || !modelo.value;
    $('sin-modelo').textContent = modelo.value ? 'Este modelo no tiene componentes en el catálogo. Pide al administrador que los cargue.'
                                               : 'Elige un modelo para ver sus componentes.';
    $('sin-modelo').hidden = !!lista.length;
    lista.forEach((c) => {
      const tr = document.createElement('tr');
      const previa = (guardados && guardados[c.id]) || {};
      // La operación va en cada falla; las piezas (raw) solo llevan su disposición y su cantidad
      tr.innerHTML = '<td class="c-nombre"></td><td class="mono c-parte"></td>'
        + '<td class="col-disp c-disp" data-label="Disposición"></td><td class="num c-cant" data-label="Cantidad"></td>';
      const [celNombre, celParte, celDisp, celCant] = tr.children;
      celNombre.textContent = c.nombre;
      if (c.baja) {
        const nota = document.createElement('small');
        nota.className = 'tenue'; nota.textContent = ' (ya no está en el BOM; solo en este folio)';
        celNombre.append(nota);
      }
      celParte.textContent = c.parte;
      const id = document.createElement('input');
      id.type = 'hidden'; id.name = 'comp'; id.value = c.id;
      const cant = document.createElement('input');
      cant.name = 'comp_cant'; cant.inputMode = 'numeric'; cant.className = 'num';
      cant.setAttribute('aria-label', `Cantidad de ${c.nombre} ${c.parte}`);
      if (guardados) cant.value = previa.cant || '';
      else cant.dataset.auto = '1';
      cant.addEventListener('input', () => { delete cant.dataset.auto; });
      celCant.append(id, cant);
      const disp = document.createElement('select');
      disp.name = `disp_${c.id}`; disp.className = 'disp';
      disp.setAttribute('aria-label', `Disposición de ${c.nombre} ${c.parte}`);
      disp.append(opcion('', '—', previa.disp), opcion('SCRAP', 'Scrap', previa.disp),
                  opcion('RECUPERAR', 'Recuperar', previa.disp));
      celDisp.append(disp);
      cuerpoComps.append(tr);
    });
  }

  function recalcular() {
    let scrap = 0, rec = 0;
    cuerpoFallas.querySelectorAll('tr').forEach((tr) => {
      const n = entero(tr.querySelector('[name=falla_cant]').value);
      const e = tr.querySelector('[name=falla_est]').value;
      if (e === 'SCRAP') scrap += n; else if (e === 'RECUPERAR') rec += n;
    });
    const sumaFallas = [...cuerpoFallas.querySelectorAll('[name=falla_cant]')].reduce((s, i) => s + entero(i.value), 0);
    const entradas = [...cuerpoComps.querySelectorAll('[name=comp_cant]')];
    document.querySelectorAll('#tabla-comp .col-disp').forEach((el) => { el.hidden = !esRaw(); });
    $('tabla-comp').classList.toggle('es-raw', esRaw());
    // El plan de retrabajo (fallas) va igual en válvula completa y en raw: una falla capturada lleva su operación
    cuerpoFallas.querySelectorAll('tr').forEach((tr) => {
      tr.querySelector('select.op').required = !!(tr.querySelector('[name=falla]').value
                                                  || tr.querySelector('[name=falla_cant]').value.trim());
    });
    $('resumen-plan').textContent = sumaFallas ? `— ${scrap} a scrap · ${rec} a recuperar` : '';
    if (esRaw()) {
      entradas.forEach((i) => { if (i.dataset.auto) { i.value = ''; } });
      let rScrap = 0, rRec = 0;
      cuerpoComps.querySelectorAll('tr').forEach((tr) => {
        const n = entero(tr.querySelector('[name=comp_cant]').value), d = tr.querySelector('select.disp');
        d.required = n > 0;  // con piezas, la disposición es obligatoria
        if (d.value === 'SCRAP') rScrap += n; else if (d.value === 'RECUPERAR') rRec += n;
      });
      $('total').textContent = entradas.reduce((s, i) => s + entero(i.value), 0);
      $('nota-comp').textContent = '— la cantidad total es la suma de las piezas; elige la disposición de cada una'
        + ` (${rScrap} a scrap · ${rRec} a recuperar)`;
    } else {
      cuerpoComps.querySelectorAll('select.disp').forEach((d) => { d.required = false; });
      entradas.forEach((i) => { if (i.dataset.auto) i.value = sumaFallas || ''; });
      $('total').textContent = sumaFallas;
      $('nota-comp').textContent = '— cada pieza sugiere la cantidad total; cámbiala si es distinta o déjala en 0 si no aplica';
    }
    notasOperacion();
  }

  (estado.fallas && estado.fallas.length ? estado.fallas : [null]).forEach(filaFalla);
  const hayGuardados = estado.comps && Object.keys(estado.comps).length;
  pintarComponentes(hayGuardados ? estado.comps : null);
  recalcular();

  $('agregar-falla').onclick = () => { filaFalla().querySelector('select').focus(); recalcular(); };
  modelo.addEventListener('change', () => { pintarComponentes(null); recalcular(); });
  linea.addEventListener('change', () => {
    document.querySelectorAll('#hoja select.op').forEach((sel) => llenarOperaciones(sel, sel.value));
    recalcular();
  });
  $('hoja').addEventListener('input', recalcular);
  $('hoja').addEventListener('change', recalcular);
  // Enter pasa al siguiente campo en lugar de enviar la hoja a medias
  $('hoja').addEventListener('keydown', (ev) => {
    if (ev.key !== 'Enter' || ev.target.tagName === 'TEXTAREA' || ev.target.tagName === 'BUTTON') return;
    ev.preventDefault();
    const campos = [...$('hoja').querySelectorAll('input:not([type=hidden]):not(:disabled), select:not(:disabled), textarea')];
    const sig = campos[campos.indexOf(ev.target) + 1];
    if (sig) sig.focus();
  });
})();
