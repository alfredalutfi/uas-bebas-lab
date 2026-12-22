'use strict';

const $ = selector => document.querySelector(selector);
const form = $('#app-form');
const verifyForm = $('#verify-form');
const dialog = $('#detail');
const state = { status: '', q: '', editing: null, current: null, listRequest: 0 };

// Semua teks pengguna masuk lewat textContent, bukan innerHTML (mencegah XSS).
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, method = 'GET', body) {
  let response;
  try {
    response = await fetch(path, {
      method,
      cache: 'no-store',
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error('Server tidak dapat dihubungi. Periksa koneksi lalu coba lagi.');
  }
  const handledBy = response.headers.get('X-Handled-By');
  if (handledBy) $('#replica').textContent = handledBy;
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(payload.error || `Permintaan gagal (HTTP ${response.status})`);
    error.fields = payload.fields;
    throw error;
  }
  return { ...payload, handledBy };
}

let toastTimer;
function toast(message, bad = false) {
  const box = $('#toast');
  box.textContent = message;
  box.classList.toggle('bad', bad);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.textContent = ''; }, 5000);
}

function showErrors(target, fields = {}) {
  target.querySelectorAll('.error').forEach(node => {
    const message = fields[node.dataset.for] || '';
    node.textContent = message;
    target.elements[node.dataset.for].setAttribute('aria-invalid', String(Boolean(message)));
  });
  target.querySelector('[aria-invalid="true"]')?.focus();
}

function formatDate(iso, options = { dateStyle: 'medium', timeStyle: 'short' }) {
  return new Intl.DateTimeFormat('id-ID', options).format(new Date(iso));
}

async function withBusy(buttons, task) {
  buttons.forEach(button => { button.disabled = true; });
  try { await task(); } finally { buttons.forEach(button => { button.disabled = false; }); }
}

// ---------- daftar ----------

async function loadList() {
  const ticket = ++state.listRequest;
  const query = new URLSearchParams();
  if (state.status) query.set('status', state.status);
  if (state.q) query.set('q', state.q);
  try {
    const { data, ringkasan } = await api('/applications?' + query);
    if (ticket !== state.listRequest) return; // jawaban lama yang datang terlambat
    renderList(data, ringkasan);
  } catch (error) {
    toast(error.message, true);
  }
}

function renderList(items, counts) {
  $('#rows').replaceChildren(...items.map(item => {
    const button = el('button', 'row');
    button.type = 'button';
    const heading = el('span', 'heading');
    heading.append(el('strong', '', item.nama), el('span', 'nim', item.nim));
    const date = el('span', 'date', formatDate(item.created_at, { dateStyle: 'medium' }));
    button.append(heading, el('span', 'judul', item.judul_ta), date, el('span', 'status ' + item.status, item.status));
    button.addEventListener('click', () => openDetail(item.id));
    const li = el('li');
    li.append(button);
    return li;
  }));
  const empty = $('#empty');
  empty.hidden = items.length > 0;
  empty.textContent = state.q || state.status
    ? 'Tidak ada pengajuan yang cocok dengan saringan ini.'
    : 'Belum ada pengajuan. Isi formulir untuk membuat yang pertama.';
  const total = Object.values(counts).reduce((sum, n) => sum + n, 0);
  document.querySelectorAll('#filters button').forEach(button => {
    button.querySelector('b').textContent = button.dataset.status ? counts[button.dataset.status] : total;
  });
}

$('#filters').addEventListener('click', event => {
  const button = event.target.closest('button');
  if (!button) return;
  state.status = button.dataset.status;
  $('#folder').dataset.status = state.status; // warna map mengikuti tab yang dipilih
  document.querySelectorAll('#filters button').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
  loadList();
});

let searchTimer;
$('#search').addEventListener('input', event => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { state.q = event.target.value.trim(); loadList(); }, 250);
});

// ---------- formulir pengajuan ----------

function setEditing(item) {
  state.editing = item ? item.id : null;
  form.reset();
  showErrors(form);
  if (item) ['nama', 'nim', 'judul_ta'].forEach(key => { form.elements[key].value = item[key]; });
  $('#form-title').textContent = item ? 'Ubah pengajuan' : 'Ajukan surat';
  $('#submit').textContent = item ? 'Simpan perubahan' : 'Kirim pengajuan';
  $('#cancel-edit').hidden = !item;
}

form.addEventListener('submit', event => {
  event.preventDefault();
  withBusy([$('#submit')], async () => {
    try {
      const body = Object.fromEntries(new FormData(form));
      const editing = state.editing;
      await api(editing ? `/applications/${editing}` : '/applications', editing ? 'PUT' : 'POST', body);
      setEditing(null);
      toast(editing ? 'Perubahan disimpan' : 'Pengajuan terkirim, menunggu verifikasi laboran');
      await loadList();
    } catch (error) {
      showErrors(form, error.fields);
      toast(error.message, true);
    }
  });
});
$('#cancel-edit').addEventListener('click', () => setEditing(null));

// ---------- detail & verifikasi ----------

function renderDetail(item) {
  state.current = item;
  const pending = item.status === 'Pending';
  $('#detail-name').textContent = item.nama;
  $('#detail-nim').textContent = 'NIM ' + item.nim;
  $('#detail-title').textContent = item.judul_ta;
  dialog.dataset.status = item.status;
  // Status final tampil sebagai cap; Pending cukup label biasa.
  const mark = el('span', (pending ? 'status ' : 'stamp ') + item.status, item.status);
  if (item.nomor_surat) mark.append(el('small', '', item.nomor_surat));
  $('#detail-status').replaceChildren(mark);
  $('#history').replaceChildren(...item.riwayat.map(entry => {
    const li = el('li', '', entry.status_lama ? `${entry.status_lama} → ${entry.status_baru}` : entry.status_baru);
    if (entry.catatan) li.append(': ' + entry.catatan);
    li.append(el('small', '', `${entry.petugas}, ${formatDate(entry.created_at)}`));
    return li;
  }));
  verifyForm.hidden = !pending;
  $('#edit').hidden = !pending;
  $('#print').hidden = item.status !== 'Disetujui';
}

async function openDetail(id) {
  try {
    const { data } = await api(`/applications/${id}`);
    verifyForm.elements.catatan.value = '';
    showErrors(verifyForm);
    renderDetail(data);
    if (!dialog.open) dialog.showModal();
  } catch (error) {
    toast(error.message, true);
    loadList();
  }
}

verifyForm.addEventListener('submit', event => {
  event.preventDefault();
  const body = { ...Object.fromEntries(new FormData(verifyForm)), status: event.submitter?.value || 'Disetujui' };
  withBusy([...verifyForm.querySelectorAll('button')], async () => {
    try {
      const { data } = await api(`/applications/${state.current.id}/status`, 'PUT', body);
      renderDetail(data);
      await loadList();
    } catch (error) {
      showErrors(verifyForm, error.fields);
      if (!error.fields) { dialog.close(); toast(error.message, true); loadList(); }
    }
  });
});

$('#edit').addEventListener('click', () => {
  setEditing(state.current);
  dialog.close();
  form.elements.nama.focus();
});

// Klik pertama meminta konfirmasi, klik kedua menghapus.
const deleteButton = $('#delete');
function resetDelete() { deleteButton.dataset.armed = ''; deleteButton.textContent = 'Hapus pengajuan'; }
deleteButton.addEventListener('click', () => {
  if (!deleteButton.dataset.armed) {
    deleteButton.dataset.armed = '1';
    deleteButton.textContent = 'Klik lagi untuk menghapus';
    return;
  }
  withBusy([deleteButton], async () => {
    const id = state.current.id;
    try {
      await api(`/applications/${id}`, 'DELETE');
      if (state.editing === id) setEditing(null);
      toast('Pengajuan dihapus');
    } catch (error) {
      toast(error.message, true);
    }
    dialog.close();
    await loadList();
  });
});
dialog.addEventListener('close', resetDelete);
dialog.querySelector('[data-close]').addEventListener('click', () => dialog.close());

$('#print').addEventListener('click', () => {
  const item = state.current;
  const approval = item.riwayat.find(entry => entry.status_baru === 'Disetujui');
  const values = {
    nomor: item.nomor_surat, nama: item.nama, nim: item.nim, judul: item.judul_ta,
    petugas: approval.petugas, tanggal: formatDate(approval.created_at, { dateStyle: 'long' }),
  };
  for (const [key, value] of Object.entries(values)) $(`#letter [data-l="${key}"]`).textContent = value;
  dialog.close();
  window.print();
});

// ---------- bukti load balancing ----------

$('#probe').addEventListener('click', event => {
  withBusy([event.target], async () => {
    const hits = new Map();
    const box = $('#distribution');
    const strip = el('span', 'strip');
    const legend = el('span', 'legend');
    const caption = el('span', '', 'Mengirim 10 request...');
    strip.setAttribute('aria-hidden', 'true');
    box.replaceChildren(caption, strip, legend);
    box.hidden = false;
    try {
      // Kotak ke-n diwarnai menurut kontainer yang menjawab request ke-n.
      for (let i = 1; i <= 10; i++) {
        const { handledBy } = await api('/health');
        const id = handledBy || 'tidak diketahui';
        hits.set(id, (hits.get(id) || 0) + 1);
        const order = [...hits.keys()].indexOf(id) % 5;
        strip.append(el('i', 'c' + order, i));
      }
      caption.textContent = `10 request dibagi ke ${hits.size} kontainer:`;
      legend.replaceChildren(...[...hits].map(([id, count], order) => {
        const entry = el('span', 'entry');
        entry.append(el('i', 'c' + (order % 5)), el('code', '', id), ` ${count} request`);
        return entry;
      }));
    } catch (error) {
      box.hidden = true;
      toast(error.message, true);
    }
  });
});

loadList();
