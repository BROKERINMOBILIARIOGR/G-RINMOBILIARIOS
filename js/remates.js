(() => {
  const list = document.getElementById('lista-remates');
  const status = document.getElementById('estado-remates');
  const search = document.getElementById('buscar-remate');
  const empty = document.getElementById('sin-resultados-remates');
  let records = [];
  let entity = 'Todas';
  const norm = value => String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const esc = value => String(value || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const safeUrl = value => { try { const u = new URL(value, location.href); return ['https:','http:'].includes(u.protocol) ? u.href : ''; } catch { return ''; } };
  const dianPublicationUrl = number => `https://www.dian.gov.co/Transaccional/Remate-virtual-de-bienes/Paginas/Remates-disponibles.aspx#:~:text=${encodeURIComponent(number || '')}`;
  function render() {
    const needle = norm(search.value.trim());
    const results = records.filter(r => (entity === 'Todas' || r.entidad === entity) &&
      norm([r.entidad,r.numero,r.radicado,r.titulo,r.resumen,r.departamento,r.municipio,r.despacho,r.fechaRemate,...(r.documentos || []).map(d=>d.nombre)].join(' ')).includes(needle));
    list.innerHTML = results.map(r => {
      const dian = r.entidad === 'DIAN';
      const ref = dian ? (r.numero ? `Número de remate: ${esc(r.numero)}` : '') : (r.radicado ? `Radicado / expediente: ${esc(r.radicado)}` : 'Radicado: consultar aviso oficial');
      const location = [r.municipio,r.departamento].filter(Boolean).map(esc).join(', ');
      const meta = [ref, location && `Ubicación: ${location}`, r.fechaRemate && `Fecha: ${esc(r.fechaRemate)}`, r.despacho && `Despacho: ${esc(r.despacho)}`].filter(Boolean);
      const docs = (r.documentos || []).filter(d => safeUrl(d.url)).map(d => `<a class="remate-link" href="${esc(safeUrl(d.url))}" target="_blank" rel="noopener">${esc(d.nombre || 'Aviso o anexo oficial')}</a>`).join('');
      const image = dian && (r.documentos || []).find(d => /\.(?:jpg|jpeg|png)(?:\?|$)/i.test(d.url || ''));
      const detail = safeUrl(r.detalle || r.fuente);
      if (!r.fechaRemate && !dian && r.vigencia) meta.push(`Estado: ${esc(r.vigencia)}`);
      const actions = dian
        ? `<a class="remate-link primary" href="${esc(dianPublicationUrl(r.numero))}" target="_blank" rel="noopener">Ver publicación DIAN · ${esc(r.numero)}</a>${image && safeUrl(image.url) ? `<a class="remate-link" href="${esc(safeUrl(image.url))}" target="_blank" rel="noopener">Ver fotografía del bien</a>` : ''}<a class="remate-link" href="https://rematesvirtuales.dian.gov.co/sistema-virtualizacion-remates/home" target="_blank" rel="noopener">Abrir plataforma DIAN</a>`
        : `${docs}<a class="remate-link primary" href="${esc(detail || r.fuente)}" target="_blank" rel="noopener">Ver publicación oficial</a>`;
      const dianNote = dian ? `<p class="remate-nota-dian">El listado público de DIAN solo muestra esta referencia y la fotografía. La plataforma de participación no encontró este número al consultarlo; confirma los datos y la vigencia directamente con DIAN.</p>` : '';
      return `<article class="remate-card"><div class="remate-top"><span class="remate-badge ${dian?'dian':''}">${esc(r.entidad)}</span><span class="remates-fecha">${r.fechaPublicacion ? `Publicado: ${esc(r.fechaPublicacion)}` : esc(r.vigencia || '')}</span></div><h3>${esc(r.titulo)}</h3>${r.resumen ? `<p>${esc(r.resumen)}</p>` : ''}<div class="remate-meta">${meta.map(x=>`<div>${x}</div>`).join('')}</div>${dianNote}<div class="remate-docs">${actions}</div></article>`;
    }).join('');
    empty.hidden = results.length > 0;
    status.textContent = `${results.length} publicación${results.length === 1 ? '' : 'es'} en el índice${window.rematesActualizado ? ` · Actualizado ${new Date(window.rematesActualizado).toLocaleString('es-CO')}` : ''}.`;
  }
  document.querySelectorAll('.filtro-remate').forEach(button => button.addEventListener('click', () => {
    entity = button.dataset.entidad;
    document.querySelectorAll('.filtro-remate').forEach(b => { const active = b === button; b.classList.toggle('activo', active); b.setAttribute('aria-pressed', String(active)); });
    render();
  }));
  search.addEventListener('input', render);
  fetch('data/remates.json', {cache:'no-store'}).then(r => { if (!r.ok) throw new Error('No disponible'); return r.json(); }).then(data => {
    records = Array.isArray(data.registros) ? data.registros : [];
    window.rematesActualizado = data.actualizado || '';
    if (!records.length) throw new Error('Sin registros');
    render();
  }).catch(() => { status.textContent = 'No fue posible cargar el índice ahora. Consulta directamente los portales oficiales enlazados abajo.'; });
})();
