'use strict';

const $ = id => document.getElementById(id);
const main = document.querySelector('main');
// Keep the existing keys for connection settings, themes and speaker aliases.
const storage = {
  get(key) {
    try { return JSON.parse(localStorage.getItem('transkrip-id:' + key)); }
    catch { return null; }
  },
  set(key, value) {
    try {
      if (value == null) localStorage.removeItem('transkrip-id:' + key);
      else localStorage.setItem('transkrip-id:' + key, JSON.stringify(value));
    } catch { notice('Penyimpanan peramban tidak tersedia. Biarkan halaman ini terbuka.'); }
  }
};
const localHost = location.hostname === 'localhost' ||
  /^(?:127\.\d+|10\.\d+|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+$/.test(location.hostname);
const defaultBase = localHost ? location.protocol + '//' + location.hostname + ':8000'
  : location.protocol === 'file:' ? 'http://127.0.0.1:8000' : '';
let config = storage.get('connection') || { base: defaultBase, key: '' };
let screen, generation = 0, submitting = false, polling = false;
let tracked, job, result, mode, aliases, copiedText, retryUntil, stale, cancelling;
let toastTimer;
const current = id => generation === id;
const activeKey = () => 'active:' + config.base;
const aliasKey = id => 'names:' + config.base + '/' + id;
const route = id => '/jobs/' + encodeURIComponent(id);

function element(tag, text, style) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (style) el.className = style;
  return el;
}

function icon(id) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href', '#' + id);
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}

function notice(text = '') {
  $('notice').textContent = text;
  $('notice').hidden = !text;
  if (text) main.scrollTop = 0;
}

function toast(text) {
  clearTimeout(toastTimer);
  $('toast').textContent = text;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 2000);
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]').content = theme === 'light' ? '#F2F2F7' : '#0A0A0A';
  $('connection').elements.theme.value = theme;
}
setTheme(storage.get('theme') === 'light' ? 'light' : 'dark');
$('themes').onchange = event => {
  setTheme(event.target.value);
  storage.set('theme', event.target.value);
};

// Reserve the measured chrome height as content flows behind the translucent bars.
const chromeSize = new ResizeObserver(entries => {
  for (const {target} of entries) {
    const key = target.id || target.localName;
    document.body.style.setProperty('--' + key, target.offsetHeight + 'px');
  }
});
chromeSize.observe(document.querySelector('header'));
chromeSize.observe(document.querySelector('footer'));
chromeSize.observe($('resultTools'));
main.addEventListener('scroll', () => {
  document.querySelector('header').classList.toggle('scrolled', main.scrollTop > 0);
});

function show(name) {
  if (screen === 'result') {
    toggleSearch(false);
    $('content').replaceChildren();
    result = aliases = copiedText = null;
  }
  generation++;
  screen = name;
  polling = false;
  notice();
  $('sheet').close();
  for (const section of main.querySelectorAll('section')) section.hidden = section.id !== name;
  $('home').setAttribute('aria-current', name === 'history' ? 'false' : 'page');
  $('recent').setAttribute('aria-current', name === 'history' ? 'page' : 'false');
  $('actions').hidden = name === 'history';
  $('startBar').hidden = name !== 'upload';
  $('resultBar').hidden = name !== 'result';
  $('actions').classList.toggle('resultActions', name === 'result');
  $('cancel').hidden = name !== 'tracking';
  main.scrollTop = 0;
  return generation;
}

function sheet(id, title) {
  for (const child of ['connection', 'rename', 'downloads', 'confirm']) $(child).hidden = child !== id;
  $('sheetTitle').textContent = title;
  $('sheetError').hidden = true;
  $('sheet').showModal();
}
$('dismiss').onclick = () => $('sheet').close();

function ask(title, question, action, yes) {
  $('question').textContent = question;
  $('accept').textContent = action;
  $('confirm').onsubmit = event => {
    event.preventDefault();
    $('sheet').close();
    yes();
  };
  sheet('confirm', title);
}

let checking, lastContact = 0, wakeTimedOut = false;
function connection(text, style) {
  if (style === 'ok') {
    lastContact = Date.now();
    wakeTimedOut = false;
  }
  $('health').textContent = text;
  $('health').className = 'state ' + style;
}

async function request(path, { method = 'GET', body, controller = new AbortController() } = {}) {
  const server = config;
  if (!server.base) throw new Error('Isi alamat API di pengaturan.');
  const probe = path === '/health';
  // A tab left open through Render's idle window may need a fresh check.
  if (!probe && lastContact && Date.now() - lastContact >= 15 * 60 * 1000) checkConnection();
  if (!probe && checking && !(await checking.ready)) {
    throw new Error('Server belum terhubung. Periksa alamat API dan jaringan.');
  }
  const timeout = body ? null : setTimeout(() => controller.abort(), probe ? 6000 : 15000);
  const headers = {};
  if (server.key && !probe) headers['X-API-Key'] = server.key;
  try {
    const response = await fetch(server.base + path, {
      method, body, headers, signal: controller.signal, redirect: 'error', cache: 'no-store', credentials: 'omit'
    });
    if (!response.ok) {
      const messages = {
        400: 'Periksa format dan isi rekaman.', 401: 'Periksa kunci API di pengaturan koneksi.',
        403: 'Akses ditolak. Periksa kunci API.', 404: 'Tugas tidak ditemukan.',
        409: 'Status tugas berubah atau hasil belum tersedia.', 413: 'Ukuran maksimum 2 GB.',
        422: 'Periksa file dan pengaturan transkrip.'
      };
      const error = new Error(messages[response.status] || 'Server bermasalah. Coba lagi nanti.');
      error.status = response.status;
      throw error;
    }
    const value = response.status === 204 ? null : await response.json();
    if (server === config && !probe && !checking) connection('OK', 'ok');
    return value;
  } catch (error) {
    if (server === config && !probe && !checking) {
      if ([401, 403].includes(error.status)) connection('Kunci salah', 'failed');
      else if (!error.status || error.status >= 500) connection('Luring', 'failed');
    }
    if (error.status) throw error;
    throw new Error('Server tidak terhubung. Periksa alamat API dan jaringan.');
  } finally { clearTimeout(timeout); }
}

// Share one bounded wake-up across initial load, resumed jobs and manual refreshes.
// Job requests wait for health, so a cold start cannot replay a POST.
function checkConnection() {
  if (checking) return;
  wakeTimedOut = false;
  if (!config.base) return connection('Atur API', 'busy');

  const started = Date.now();
  const check = {};
  checking = check;
  check.ready = new Promise(resolve => { check.resolve = resolve; });

  function tickWake() {
    $('wakeTime').textContent = Math.floor((Date.now() - started) / 1000) + ' dtk';
  }
  function showWake() {
    if (check.clock) return;
    connection('Bangun...', 'busy');
    tickWake();
    $('wake').hidden = false;
    check.clock = setInterval(tickWake, 1000);
  }
  function finish(ready) {
    clearTimeout(check.delay);
    clearTimeout(check.deadline);
    clearTimeout(check.retry);
    clearInterval(check.clock);
    check.controller.abort();
    $('wake').hidden = true;
    checking = null;
    check.resolve(ready);
  }
  async function probe() {
    check.controller = new AbortController();
    try {
      const health = await request('/health', { controller: check.controller });
      if (checking !== check) return;
      if (health?.status === 'ok') {
        finish(true);
        connection('OK', 'ok');
        // Health is public. A protected request still needs to surface bad credentials.
        request('/jobs?limit=1').catch(() => {});
        return;
      }
    } catch {
      if (checking !== check) return;
    }
    showWake();
    check.retry = setTimeout(probe, 3000);
  }

  check.cancel = () => finish(false);
  check.delay = setTimeout(showWake, 2500);
  check.deadline = setTimeout(() => {
    wakeTimedOut = true;
    finish(false);
    connection('Luring', 'failed');
  }, 90000);
  probe();
}

$('settings').onclick = () => {
  $('base').value = config.base;
  $('key').value = config.key;
  sheet('connection', 'Pengaturan');
};
// Never forward a saved token to a newly entered server.
$('base').oninput = () => {
  if ($('base').value !== config.base && $('key').value === config.key) $('key').value = '';
};
$('connection').onsubmit = event => {
  event.preventDefault();
  if (/^(AIza|GEMINI_API_KEY|GOOGLE_API_KEY)/i.test($('key').value.trim())) {
    $('sheetError').textContent = 'Gunakan token server Notula. Kunci Gemini hanya untuk server.';
    $('sheetError').hidden = false;
    return;
  }
  const previousServer = config;
  try {
    const url = $('base').value ? new URL($('base').value) : null;
    if (!url) config = { base: '', key: '' };
    else {
      if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) throw new Error();
      config = { base: url.href.replace(/\/+$/, ''), key: $('key').value.trim() };
    }
  } catch {
    $('sheetError').textContent = 'Gunakan alamat HTTP atau HTTPS tanpa sandi atau parameter.';
    $('sheetError').hidden = false;
    return;
  }
  checking?.cancel();
  storage.set('connection', config);
  $('key').value = '';
  connection('Memeriksa', 'busy');
  checkConnection();
  if (!config.base) show('upload');
  else if (previousServer.base === config.base && previousServer.key === config.key) $('sheet').close();
  else if (screen === 'history') historyScreen();
  else resume();
};

function selectedFile() {
  const file = $('file').files[0];
  return file && file.name.lastIndexOf('.') > 0 && file.size > 0 && file.size <= 2e9 && $('file').accept.split(',').includes(
    '.' + file.name.split('.').pop().toLowerCase()) ? file : null;
}
$('file').onchange = () => {
  const file = selectedFile();
  const unit = !file || file.size < 1000 ? 0 : file.size < 1e6 ? 1 : file.size < 1e9 ? 2 : 3;
  const size = file && file.size / 1000 ** unit;
  $('filename').textContent = file ? file.name : 'Pilih file audio';
  $('filesize').textContent = file
    ? size.toLocaleString('id-ID', {maximumFractionDigits: 2}) + [' bita', ' KB', ' MB', ' GB'][unit] + ' · Ganti file'
    : 'MP4, M4A, AAC, MP3, dan lainnya · Maks. 2 GB';
  $('start').disabled = !file;
  notice(!file && $('file').files.length ? 'Pilih file audio yang didukung, tidak kosong, dan maksimal 2 GB.' : '');
};

function busy(value) {
  submitting = value;
  for (const control of document.querySelectorAll('#uploadForm input, #settings, nav button')) control.disabled = value;
  $('start').disabled = value || !selectedFile();
  $('start').replaceChildren(...(value ? [element('span', null, 'spinner'), 'Mengunggah…'] : ['Mulai Transkrip', icon('arrow')]));
  $('privacy').textContent = value ? 'Tetap di halaman ini sampai unggahan selesai.' : 'Audio dikirim ke Google untuk ditranskrip.';
}

$('uploadForm').onsubmit = async event => {
  event.preventDefault();
  const file = selectedFile();
  if (submitting || !file) return;
  if (!config.base) return $('settings').click();
  if (wakeTimedOut) checkConnection();
  const body = new FormData();
  body.append('file', file);
  for (const key of ['diarize', 'timestamps', 'background']) body.append(key, $(key).checked);
  for (const key of ['terms', 'languages']) if ($(key).value.trim()) body.append(key, $(key).value.trim());
  notice();
  busy(true);
  try {
    const data = await request('/jobs', {method: 'POST', body});
    if (!data.job_id) throw new Error('Server tidak mengirim ID tugas.');
    const task = {id: data.job_id, filename: file.name, diarize: $('diarize').checked};
    $('file').value = '';
    $('file').onchange();
    track(task);
  } catch (error) { notice(error.message + (error.status ? '' : ' Periksa Riwayat sebelum mengunggah ulang.')); }
  finally { busy(false); }
};

const steps = ['Validasi file & kamus', 'Cek durasi dan potong audio', 'Unggah dan proses di Gemini',
  'Transkripsi audio', 'Simpan hasil dan bersihkan file'];

function clock(seconds) {
  const total = Math.max(0, Math.floor(seconds));
  return [Math.floor(total / 3600), Math.floor(total / 60) % 60, total % 60]
    .slice(total >= 3600 ? 0 : 1).map(v => String(v).padStart(2, '0')).join(':');
}

function tick() {
  if (screen !== 'tracking' || !job || stale || document.hidden) return;
  const p = job.progress || {};
  const sinceUpdate = Math.max(0, (Date.now() - Date.parse(job.updated_at)) / 1000) || 0;
  if (p.elapsed_seconds != null) $('elapsed').textContent = 'Berjalan ' + clock(p.elapsed_seconds + sinceUpdate);
  if ($('retryTime')) {
    const left = Math.ceil((retryUntil - Date.now()) / 1000);
    $('retryTime').textContent = left > 0 ? 'Coba lagi dalam ' + left + ' detik' : 'Menunggu kabar dari server…';
  }
}

function drawProgress() {
  const p = job.progress || {};
  const retrying = p.stage === 'retry' || /UNAVAILABLE|high demand/i.test(p.message || '');
  const step = p.step || (retrying ? 4 : 0);
  if (step === 2 || p.chunk_total > 1) tracked.diarize = true;

  $('chunk').textContent = p.chunk_total > 1 ? 'Bagian ' + p.chunk_index + ' dari ' + p.chunk_total :
    job.status === 'queued' ? 'Dalam antrean' : 'Sedang diproses';
  $('steps').replaceChildren();
  steps.forEach((title, i) => {
    const n = i + 1;
    if (n === 2 && !tracked.diarize) return;
    const item = element('li', title, n < step ? 'done' : n === step ? 'current' : 'pending');
    const mark = element('span', null, 'mark');
    if (n < step) mark.append(icon('check'));
    else mark.textContent = $('steps').childElementCount + 1;
    item.prepend(mark);
    if (n === step) {
      item.setAttribute('aria-current', 'step');
      if (retrying) {
        const attempt = p.retry_attempt ? ' · Percobaan ' + p.retry_attempt + '/' + (p.retry_limit || 3) : '';
        const retry = element('div', null, 'retry');
        const timer = element('small');
        timer.id = 'retryTime';
        retry.append((/koneksi/i.test(p.message) ? 'Koneksi terputus' : 'Server sibuk') + attempt, timer);
        item.append(retry);
        const updated = Date.parse(job.updated_at);
        retryUntil = Math.min(Date.now(), updated || Date.now()) + (Number(p.retry_wait) || 0) * 1000;
      }
    }
    $('steps').append(item);
  });
  $('trackStatus').textContent = cancelling ? 'Menunggu proses berhenti…' : p.stage === 'warning' ? p.message : '';
  tick();
}

function track(task) {
  show('tracking');
  tracked = task;
  if (wakeTimedOut) checkConnection();
  if (tracked.diarize) storage.set('diarize:' + config.base + '/' + task.id, true);
  else tracked.diarize = storage.get('diarize:' + config.base + '/' + task.id);
  job = null;
  stale = cancelling = false;
  storage.set(activeKey(), task);
  $('trackName').textContent = task.filename;
  $('steps').replaceChildren();
  $('chunk').textContent = 'Memuat status…';
  $('elapsed').textContent = $('trackStatus').textContent = '';
  $('cancel').disabled = false;
  poll();
}

function forget(id) {
  if (storage.get(activeKey())?.id === id) storage.set(activeKey(), null);
  storage.set('diarize:' + config.base + '/' + id, null);
}

async function poll() {
  if (screen !== 'tracking' || polling || document.hidden || wakeTimedOut) return;
  polling = true;
  const view = generation;
  try {
    const data = await request(route(tracked.id));
    if (!current(view)) return;
    job = data;
    stale = false;
    notice();
    if (data.status === 'completed') {
      const payload = await completedResult({...data, job_id: tracked.id});
      if (current(view)) openResult(tracked.id, payload);
    } else if (['failed', 'cancelled'].includes(data.status)) {
      forget(tracked.id);
      await historyScreen();
    } else drawProgress();
  } catch (error) {
    if (!current(view)) return;
    stale = true;
    if (error.status === 404) {
      forget(tracked.id);
      show('upload');
    } else {
      if ($('retryTime')) $('retryTime').textContent = 'Hitung mundur dijeda.';
      $('trackStatus').textContent = 'Status terakhir. Mencoba menyambung kembali…';
    }
    notice(error.message);
  } finally { if (current(view)) polling = false; }
}

$('cancel').onclick = () => ask('Batalkan transkrip?', tracked.filename, 'Batalkan transkrip', async () => {
  const view = generation;
  $('cancel').disabled = cancelling = true;
  $('trackStatus').textContent = 'Menunggu proses berhenti…';
  try {
    await request(route(tracked.id) + '/cancel', {method: 'POST'});
    if (current(view)) poll();
  } catch (error) {
    if (current(view)) {
      $('cancel').disabled = cancelling = false;
      notice(error.message);
    }
  }
});

// Speaker identifiers can be reused by different people in the next audio chunk.
function speakerKey(chunk, speaker) {
  return (chunk || 1) + ':' + (speaker ?? '?');
}
function displayName(key) {
  return aliases[key] || ('SPK ' + result.names.get(key));
}
function prepareTurns(payload) {
  const names = new Map();
  const starts = [];
  let previous;
  for (const word of payload.words || []) {
    const key = speakerKey(word.chunk, word.speaker);
    if (key !== previous) starts.push({ key, ms: word.start_ms });
    previous = key;
  }
  const turns = (payload.segments || []).map((segment, index) => {
    const key = speakerKey(segment.chunk, segment.speaker);
    if (!names.has(key)) names.set(key, names.size + 1);
    const ms = starts[index]?.key === key ? starts[index].ms : null;
    return { ...segment, key, ms };
  });
  return { names, turns };
}

function openResult(id, payload) {
  const historyScroll = screen === 'history' ? main.scrollTop : tracked?.historyScroll;
  show('result');
  $('closeResult').onclick = () => {
    if (historyScroll != null) historyScreen(historyScroll);
    else show('upload');
  };
  forget(id);
  result = { id, payload, ...prepareTurns(payload) };
  aliases = storage.get(aliasKey(id)) || {};
  $('resultName').textContent = payload.metadata.filename;
  const tabs = [];
  if (result.turns.length) tabs.push('Dialog');
  tabs.push('Teks');
  if (payload.srt) tabs.push('SRT');
  $('tabs').replaceChildren();
  for (const tab of tabs) {
    const button = element('button', tab);
    button.onclick = () => { main.scrollTop = 0; renderTab(tab); };
    $('tabs').append(button);
  }
  renderTab(tabs[0]);
}

function rename(turn) {
  $('alias').value = aliases[turn.key] || '';
  $('alias').placeholder = 'SPK ' + result.names.get(turn.key);
  $('rename').onsubmit = event => {
    event.preventDefault();
    const name = $('alias').value.trim();
    if (name) aliases[turn.key] = name;
    else delete aliases[turn.key];
    storage.set(aliasKey(result.id), aliases);
    $('sheet').close();
    const position = main.scrollTop;
    renderTab(mode);
    if (!matches.length) main.scrollTop = position;
  };
  sheet('rename', 'Ubah nama SPK ' + result.names.get(turn.key));
  $('alias').focus();
}

function localSubtitles(payload) {
  // SRT cues start on word boundaries. Match their actual time to a chunk.
  if (!Object.keys(aliases).length) return payload.srt;
  const chunks = new Map(payload.words.map(word => [word.start_ms, word.chunk]));
  return payload.srt.replace(/^(\d+):(\d+):(\d+),(\d+) --> [^\n]+\n\[spk:([^\]]+)\]/gm,
    (cue, h, m, s, ms, speaker) => {
      const start = ((Number(h) * 60 + Number(m)) * 60 + Number(s)) * 1000 + Number(ms);
      if (!chunks.has(start)) return cue;
      const alias = aliases[speakerKey(chunks.get(start), speaker)];
      return alias ? cue.slice(0, cue.lastIndexOf('[')) + '[' + alias + ']' : cue;
    });
}

function localLabels(text) {
  let chunk = 1;
  return text.replace(/^\[Bagian (\d+)\]|^\[spk:([^\]]+)\]/gm, (label, section, speaker) => {
    if (section) chunk = Number(section);
    const alias = aliases[speakerKey(chunk, speaker)];
    return speaker && alias ? '[' + alias + ']' : label;
  });
}

// Search operates only on the rendered tab. The copy buffer and downloads stay independent.
let searchTimer, matches = [], matchIndex = -1;
const query = $('query');

function resetMarks() {
  clearTimeout(searchTimer);
  searchTimer = null;
  const parents = new Set(matches.map(mark => mark.parentNode));
  for (const node of parents) node.textContent = node.textContent;
  matches = [];
  matchIndex = -1;
}

function jumpToMatch(delta) {
  const total = matches.length;
  $('previous').disabled = $('next').disabled = !total;
  if (!total) {
    $('count').textContent = query.value ? '0/0' : '';
    return;
  }
  matches[matchIndex]?.removeAttribute('aria-current');
  matchIndex = (matchIndex + delta + total) % total;
  const active = matches[matchIndex];
  active.setAttribute('aria-current', 'true');
  $('count').textContent = (matchIndex + 1) + '/' + total;

  // Keep the match between the pinned controls and the download bar.
  const bottom = main.clientHeight - document.querySelector('footer').offsetHeight - 8;
  const top = Math.min($('resultTools').getBoundingClientRect().bottom + 8, bottom - 100);
  const rect = active.getBoundingClientRect();
  if (rect.top < top || rect.bottom > bottom) {
    main.scrollTop += rect.top - top - Math.max(0, (bottom - top - rect.height) / 2);
  }
}

function searchTab() {
  resetMarks();
  $('clearQuery').hidden = !query.value;
  if (query.value) {
    const pattern = new RegExp(query.value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'giu');
    const targets = mode === 'Dialog'
      ? $('content').querySelectorAll('.turn p, .speaker bdi') : [$('content')];
    for (const node of targets) {
      const text = node.textContent;
      let end = 0;
      const fragment = document.createDocumentFragment();
      for (const hit of text.matchAll(pattern)) {
        const mark = element('mark', hit[0]);
        fragment.append(text.slice(end, hit.index), mark);
        matches.push(mark);
        end = hit.index + hit[0].length;
      }
      if (end) node.replaceChildren(fragment, text.slice(end));
    }
  }
  jumpToMatch(1);
}

function toggleSearch(open) {
  $('searchToggle').setAttribute('aria-expanded', String(open));
  $('searchBox').hidden = !open;
  query.value = '';
  searchTab();
  if (open) query.focus({preventScroll: true});
}

$('searchToggle').onclick = () => toggleSearch($('searchBox').hidden);
$('clearQuery').onclick = () => {
  query.value = '';
  searchTab();
  query.focus({preventScroll: true});
};
$('previous').onclick = () => jumpToMatch(-1);
$('next').onclick = () => jumpToMatch(1);
query.oninput = () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(searchTab, 120);
};
query.onkeydown = event => {
  if (event.isComposing) return;
  if (event.key === 'Escape') {
    event.preventDefault();
    toggleSearch(false);
    $('searchToggle').focus();
  } else if (event.key === 'Enter') {
    event.preventDefault();
    if (searchTimer) searchTab();
    else jumpToMatch(event.shiftKey ? -1 : 1);
  }
};

function renderTab(tab) {
  resetMarks();
  mode = tab;
  for (const button of $('tabs').children) button.setAttribute('aria-pressed', button.textContent === tab);
  const content = $('content');
  content.replaceChildren();
  content.className = tab === 'SRT' ? 'srt' : '';
  const {payload, turns, names} = result;
  if (tab !== 'Dialog') {
    copiedText = tab === 'SRT' ? localSubtitles(payload) : localLabels(payload.text);
    content.textContent = copiedText;
    searchTab();
    return;
  }
  const lines = [];
  const fragment = document.createDocumentFragment();
  if (payload.metadata.chunk_count > 1) {
    const note = 'Label pembicara bisa berubah di setiap bagian.';
    fragment.append(element('small', note));
    lines.push(note);
  }
  let chunk;
  for (const turn of turns) {
    if (turn.chunk !== chunk && payload.metadata.chunk_count > 1) {
      chunk = turn.chunk;
      lines.push('Bagian ' + chunk);
      fragment.append(element('h2', 'Bagian ' + chunk));
    }
    const row = element('div', null, 'turn');
    const head = element('div', null, 'row');
    const speaker = element('button', null, 'speaker' + (names.get(turn.key) % 2 ? '' : ' alt'));
    const name = displayName(turn.key);
    const label = element('span');
    label.append(element('bdi', name), icon('edit'));
    speaker.setAttribute('aria-label', 'Ubah nama ' + name);
    speaker.onclick = () => rename(turn);
    speaker.append(label);
    head.append(speaker);
    const stamp = turn.ms == null ? '' : clock(turn.ms / 1000);
    if (stamp) head.append(element('time', stamp));
    row.append(head, element('p', turn.text));
    fragment.append(row);
    lines.push([name, stamp].filter(Boolean).join('  ') + '\n' + turn.text);
  }
  copiedText = lines.join('\n\n');
  content.append(fragment);
  searchTab();
}

$('copyBtn').onclick = async () => {
  try {
    if (navigator.clipboard) await navigator.clipboard.writeText(copiedText);
    else {
      const field = element('textarea', null, 'sr');
      field.value = copiedText;
      document.body.append(field);
      field.select();
      const ok = document.execCommand('copy');
      field.remove();
      if (!ok) throw new Error();
    }
    toast('Tersalin!');
  } catch { toast('Tidak bisa menyalin. Periksa izin peramban.'); }
};

// Build original downloads from the unedited payload, even when Render is asleep.
$('downloadBtn').onclick = () => {
  const choices = [['txt', 'Transkrip (.txt)'], ['json', 'Data lengkap (.json)']];
  if (result.payload.srt) choices.splice(1, 0, ['srt', 'Subtitel (.srt)']);
  $('downloads').replaceChildren();
  for (const [format, title] of choices) {
    const button = element('button', title);
    button.onclick = () => {
      $('sheet').close();
      const {payload} = result;
      const data = format === 'json' ? JSON.stringify(payload) : format === 'txt' ? payload.text : payload.srt;
      const type = format === 'json' ? 'application/json' : 'text/plain;charset=utf-8';
      const link = element('a');
      link.href = URL.createObjectURL(new Blob([data], {type}));
      link.download = payload.metadata.filename.replace(/\.[^.]+$/, '') +
        (format === 'txt' ? '_verbatim.txt' : '.' + format);
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    };
    $('downloads').append(button);
  }
  sheet('downloads', 'Unduh hasil asli');
};

// Share a single request when a history sync and a tap target the same job.
const pendingResults = new Map();
async function completedResult(item) {
  const base = config.base;
  const id = item.job_id;
  const key = base + '/' + id;
  const saved = await resultCache.get(base, id).catch(() => null);
  if (saved) return saved;
  if (base !== config.base || item.local) throw new Error('Salinan lokal tidak tersedia. Muat ulang riwayat.');
  if (pendingResults.has(key)) return pendingResults.get(key);

  const promise = request(route(id) + '/result').then(async payload => {
    if (pendingResults.get(key) === promise) {
      try { await resultCache.save(base, item, payload); }
      catch { toast('Gagal menyimpan di perangkat. Unduh hasil agar aman.'); }
    }
    return payload;
  }).finally(() => pendingResults.delete(key));
  pendingResults.set(key, promise);
  return promise;
}

const statuses = {completed: 'Selesai', processing: 'Proses', queued: 'Antrean', failed: 'Gagal', cancelled: 'Batal'};
const dateFormat = new Intl.DateTimeFormat('id-ID', {day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'});

function historyRow(item, view) {
  const id = item.job_id;
  const row = element('div', null, 'job');
  const active = ['queued', 'processing'].includes(item.status);
  const open = element(active || item.status === 'completed' ? 'button' : 'div', item.filename, 'open');
  const info = element('span', null, 'row');
  info.append(element('time', dateFormat.format(new Date(item.created_at))),
    element('span', statuses[item.status], 'state ' + item.status));
  if (item.local) info.append(element('span', 'Lokal', 'local'));
  open.append(info);
  if (item.error) {
    const summary = String(item.error).replace(/https?:\/\/\S+|AIza[\w-]+|(?:authorization|bearer|x-api-key|api_key)\b.*/gi,
      '[disamarkan]').slice(0, 180);
    open.append(element('span', summary, 'historyError'));
  }
  open.onclick = async () => {
    if (active) {
      track({ id, filename: item.filename, historyScroll: main.scrollTop });
    } else if (item.status === 'completed') {
      open.disabled = true;
      try {
        const payload = await completedResult(item);
        if (current(view)) openResult(id, payload);
      } catch (error) { if (current(view)) notice(error.message); }
      finally { open.disabled = false; }
    }
  };
  row.append(open);
  if (!active) {
    const remove = element('button', null, 'remove');
    remove.setAttribute('aria-label', 'Hapus ' + item.filename);
    remove.append(icon('trash'));
    remove.onclick = () => {
      const base = config.base;
      const target = item.local ? 'perangkat ini saja' : 'server dan perangkat ini';
      ask('Hapus dari riwayat?', item.filename + ' akan dihapus dari ' + target + '.', 'Hapus', async () => {
        try {
          if (!item.local) {
            try { await request(route(id), {method: 'DELETE'}); }
            catch (error) { if (error.status !== 404) throw error; }
          }
          pendingResults.delete(base + '/' + id);
          try { await resultCache.remove(base, id); }
          catch {
            if (item.local) throw new Error('Gagal menghapus salinan lokal.');
            toast('Terhapus dari server. Periksa salinan di perangkat.');
          }
          if (current(view)) {
            forget(id);
            storage.set(aliasKey(id), null);
            historyScreen();
          }
        } catch (error) { if (current(view)) notice(error.message); }
      });
    };
    row.append(remove);
  }
  return row;
}

function renderHistory(items, view, scroll) {
  const rows = items.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  $('jobs').replaceChildren(...rows.map(item => historyRow(item, view)));
  main.scrollTop = scroll;
  if (!items.length) {
    const button = element('button', 'Pilih audio', 'primary');
    button.onclick = () => show('upload');
    $('jobs').append(element('p', 'Belum ada rekaman.'), button);
  }
}

async function historyScreen(scroll = 0) {
  const view = show('history');
  const base = config.base;
  $('jobs').textContent = 'Memuat riwayat…';
  const cached = await resultCache.list(base).catch(() => null);
  const local = cached || [];
  if (!current(view)) return;
  const merged = new Map(local.map(row => [row.job_id, {...row, local: true}]));
  if (local.length) renderHistory([...merged.values()], view, scroll);

  try {
    const remote = await request('/jobs?limit=20');
    if (!current(view)) return;
    for (const row of remote) merged.set(row.job_id, row);
    const items = [...merged.values()];
    renderHistory(items, view, local.length ? main.scrollTop : scroll);

    if (!cached) return;
    // Collect missed completions one at a time while the history stays open.
    const saved = new Set(local.map(row => row.job_id));
    const latest = items.filter(row => row.status === 'completed').sort(resultCache.newest);
    for (const item of latest.slice(0, resultCache.limit)) {
      if (!current(view)) return;
      if (!saved.has(item.job_id)) {
        try { await completedResult(item); }
        catch (error) { if (error.status !== 404) break; }
      }
    }
    // Newer completions can evict local-only entries while this view is open.
    if (local.length && latest.length > resultCache.limit && current(view)) {
      const retained = new Set((await resultCache.list(base)).map(row => row.job_id));
      if (current(view)) renderHistory(items.filter(row => !row.local || retained.has(row.job_id)), view, main.scrollTop);
    }
  } catch (error) {
    if (current(view) && !local.length) {
      $('jobs').replaceChildren();
      notice(error.message);
    }
  }
}

function resume() {
  const saved = storage.get(activeKey());
  if (saved?.id) track(saved);
  else show('upload');
}
$('home').onclick = () => { if (screen === 'history') resume(); else show('upload'); };
$('recent').onclick = $('refresh').onclick = () => historyScreen();
for (const button of document.querySelectorAll('.new')) button.onclick = () => show('upload');

function reconnect() {
  if (document.hidden) return;
  checkConnection();
  if (screen === 'history' && !$('sheet').open) historyScreen();
  else poll();
}
document.addEventListener('visibilitychange', reconnect);
window.addEventListener('online', reconnect);
window.addEventListener('offline', () => {
  stale = true;
  checkConnection();
  if (screen === 'tracking') {
    if ($('retryTime')) $('retryTime').textContent = 'Hitung mundur dijeda.';
    $('trackStatus').textContent = 'Status terakhir. Koneksi terputus.';
  }
});
setInterval(tick, 1000);
setInterval(poll, 3000);
// Avoid keeping an idle cloud instance awake. Recheck on return or a settings change.
setInterval(() => {
  if (!document.hidden && localHost && config.base === defaultBase && $('health').classList.contains('ok')) checkConnection();
}, 30000);
checkConnection();
resume();
if ('serviceWorker' in navigator && location.protocol !== 'file:') {
  navigator.serviceWorker.register('./sw.js').catch(() => toast('Mode luring tidak tersedia.'));
}
