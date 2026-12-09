// extras.js: bar chart for grouped answers + Hindi/English UI toggle.
(function () {
  const $ = id => document.getElementById(id);
  const STR = {
    en: { sub: 'Ask in Hindi, English or Hinglish. The answer appears on the map.', ph: 'e.g. Main road se 500 m door hospitals dikhao', go: 'Show on map', near: '📍 Use my location', heat: '🔥 Heatmap', res: 'Results (tap to zoom)', dl: 'Download:', sql: 'Generated SQL', hist: 'Recent questions', by: 'Built by ', chart: 'Chart' },
    hi: { sub: 'हिंदी, अंग्रेज़ी या Hinglish में पूछिए। जवाब नक्शे पर दिखेगा।', ph: 'जैसे: मुख्य सड़क से 500 m दूर अस्पताल दिखाओ', go: 'नक्शे पर दिखाओ', near: '📍 मेरी लोकेशन', heat: '🔥 हीटमैप', res: 'नतीजे (ज़ूम के लिए टैप करें)', dl: 'डाउनलोड:', sql: 'बनी हुई SQL', hist: 'हाल के सवाल', by: 'निर्माता: ', chart: 'चार्ट' }
  };
  const EX = {
    en: ['Show all hospitals', 'Schools within 1 km of a hospital', 'Kitne ATM hain?', 'Count of each amenity type', 'Pharmacies within 300 m of a hospital', 'Hospitals more than 500 m away from any primary road'],
    hi: ['सभी अस्पताल दिखाओ', 'कितने स्कूल हैं?', 'बस स्टेशन कहाँ हैं', 'अस्पताल के 1 km के अंदर स्कूल दिखाओ', 'सबसे ज्यादा कौन सा amenity type है और कितने हैं?', 'वो स्कूल दिखाओ जो किसी अस्पताल से 2 km से ज़्यादा दूर हों']
  };
  const AM = { hospital: 'अस्पताल', clinic: 'क्लिनिक', pharmacy: 'दवाखाना', school: 'स्कूल', college: 'कॉलेज', university: 'विश्वविद्यालय', bank: 'बैंक', atm: 'ATM', restaurant: 'रेस्टोरेंट', fuel: 'पेट्रोल पंप', police: 'पुलिस थाना', bus_station: 'बस स्टेशन', place_of_worship: 'पूजा स्थल', marketplace: 'बाज़ार' };
  const MSG = [
    [/^Writing the query and running it…$/, 'क्वेरी बनाकर चला रहे हैं…'],
    [/^Started a fresh conversation\.$/, 'नई बातचीत शुरू हुई।'],
    [/^This browser cannot share location\.$/, 'यह ब्राउज़र लोकेशन नहीं दे सकता।'],
    [/^Finding your location…$/, 'आपकी लोकेशन ढूँढ रहे हैं…'],
    [/^Location on\..*$/, 'लोकेशन चालू है। पूछिए: “मेरे पास का सबसे नज़दीकी अस्पताल”।'],
    [/^Location permission was denied\.$/, 'लोकेशन की अनुमति नहीं मिली।'],
    [/^Could not hear you.*$/, 'आवाज़ सुनाई नहीं दी। माइक की अनुमति जाँचें।'],
    [/^Could not answer: (.*)$/, 'जवाब नहीं मिल सका: $1'],
    [/^(\d+) results? in (\d+) ms$/, '$1 नतीजे, $2 ms'],
    [/^Network error: (.*)$/, 'नेटवर्क की दिक्कत: $1']
  ];

  let L = 'en';
  try { L = localStorage.getItem('lang') || ((navigator.language || '').startsWith('hi') ? 'hi' : 'en'); } catch (e) {}

  const css = document.createElement('style');
  css.textContent = '#chartbox{margin:2px 0}.bar{display:grid;grid-template-columns:104px 1fr auto;gap:8px;align-items:center;font-size:13px;padding:3px 0}' +
    '.bar span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.track{background:var(--soft);border-radius:6px;height:14px;overflow:hidden}' +
    '.fill{height:100%;width:0;border-radius:6px;background:var(--c,var(--accent));transition:width .6s ease}.bar b{font-variant-numeric:tabular-nums}' +
    '@media (prefers-reduced-motion:reduce){.fill{transition:none}}';
  document.head.appendChild(css);

  const box = document.createElement('div');
  box.id = 'chartbox'; box.className = 'hidden';
  $('statbox').insertAdjacentElement('afterend', box);

  const lab = v => (L === 'hi' && AM[v]) || String(v).replace(/_/g, ' ');

  function drawChart(d) {
    box.classList.add('hidden');
    if (!d || d.geojson.features.length || d.rows.length < 2) return;
    const keys = Object.keys(d.rows[0]);
    const numKey = keys.find(k => typeof d.rows[0][k] === 'number');
    const labKey = keys.find(k => typeof d.rows[0][k] === 'string');
    if (!numKey || !labKey) return;
    const rows = d.rows.filter(r => typeof r[numKey] === 'number').sort((a, b) => b[numKey] - a[numKey]).slice(0, 15);
    const max = Math.max(...rows.map(r => r[numKey])) || 1;
    const h = document.createElement('h3'); h.textContent = STR[L].chart;
    const bars = rows.map(r => {
      const row = document.createElement('div'); row.className = 'bar';
      const name = document.createElement('span'); name.textContent = lab(r[labKey]); name.title = name.textContent;
      const track = document.createElement('div'); track.className = 'track';
      const fill = document.createElement('div'); fill.className = 'fill';
      fill.style.setProperty('--c', COLORS[r[labKey]] || '#1f6f54');
      track.appendChild(fill);
      const val = document.createElement('b'); val.textContent = r[numKey].toLocaleString('en-IN');
      row.append(name, track, val);
      requestAnimationFrame(() => requestAnimationFrame(() => { fill.style.width = Math.max(2, (r[numKey] / max) * 100) + '%'; }));
      return row;
    });
    box.replaceChildren(h, ...bars);
    box.classList.remove('hidden');
  }

  function tr(s) {
    if (L === 'en') return s;
    for (const [re, rep] of MSG) if (re.test(s)) return s.replace(re, rep);
    return s;
  }

  function apply() {
    const s = STR[L];
    document.documentElement.lang = L;
    document.querySelector('.sub').textContent = s.sub;
    $('q').placeholder = s.ph;
    $('go').textContent = s.go;
    $('near').textContent = s.near;
    $('heat').textContent = s.heat;
    document.querySelector('#resbox h3').textContent = s.res;
    $('dlbox').firstChild.textContent = s.dl + ' ';
    document.querySelector('#sqlbox h3').textContent = s.sql;
    document.querySelector('#histbox h3').textContent = s.hist;
    document.querySelector('.by').firstChild.textContent = s.by;
    $('lang').value = L === 'hi' ? 'hi-IN' : 'en-IN';
    $('langbtn').textContent = L === 'hi' ? 'English' : 'हिन्दी';
    $('chips').replaceChildren(...EX[L].map(t => {
      const b = document.createElement('button'); b.className = 'chip'; b.textContent = t;
      b.onclick = () => { $('q').value = t; ask(); };
      return b;
    }));
    showCtx();
  }

  // language toggle button, placed first in the option chips
  const btn = document.createElement('button');
  btn.id = 'langbtn'; btn.className = 'chip'; btn.setAttribute('aria-label', 'Switch language');
  btn.onclick = () => {
    L = L === 'hi' ? 'en' : 'hi';
    try { localStorage.setItem('lang', L); } catch (e) {}
    apply(); drawChart(last);
  };
  document.querySelector('.chips').prepend(btn);

  // hook into the existing app functions (this file loads after the main script)
  const _legend = legend;
  legend = function (f) { _legend(f); drawChart(last); };
  const _progress = progress;
  progress = function (on) { if (on) box.classList.add('hidden'); _progress(on); };
  const _status = setStatus;
  setStatus = function (t, err) { _status(tr(t), err); };
  const _ctx = showCtx;
  showCtx = function () {
    _ctx();
    if (L === 'hi' && chat.length) $('ctx').textContent = 'पिछले ' + chat.length + ' सवाल से जुड़ा ✕';
  };

  apply();
})();
