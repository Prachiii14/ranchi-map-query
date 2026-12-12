// cities.js: city selector. Shows only the cities whose database exists on the server (/cities).
(async function () {
  let cities = [];
  try { cities = await (await fetch('/cities')).json(); } catch (e) {}
  if (cities.length < 2) return;
  const $ = id => document.getElementById(id);
  window.CITY = cities[0].key;

  const sel = document.createElement('select');
  sel.id = 'city'; sel.setAttribute('aria-label', 'City');
  sel.style.cssText = 'padding:8px 10px;border:1px solid var(--line);border-radius:10px;background:#fff;color:var(--ink);font:inherit;font-size:14px;margin-top:8px;max-width:100%';
  cities.forEach(c => { const o = document.createElement('option'); o.value = c.key; o.textContent = c.label; sel.appendChild(o); });
  document.querySelector('.sub').insertAdjacentElement('afterend', sel);

  sel.onchange = () => {
    const c = cities.find(x => x.key === sel.value);
    window.CITY = c.key;
    document.querySelector('h1').textContent = c.label + ' Map Query';
    chat = []; showCtx();
    if (layer) { map.removeLayer(layer); layer = null; }
    if (heatLayer) { map.removeLayer(heatLayer); heatLayer = null; }
    if (circle) { map.removeLayer(circle); circle = null; }
    ['statbox', 'resbox', 'dlbox', 'sqlbox', 'chartbox'].forEach(id => $(id).classList.add('hidden'));
    $('legend').style.display = 'none';
    last = null;
    map.flyTo(c.center, 12, { duration: 1.4 });
    setStatus('');
  };
})();
