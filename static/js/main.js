'use strict';

// ============================================================
// TrafikAI – Frontend Logic
// ============================================================

const $ = (sel) => document.querySelector(sel);

// DOM refs
const videoEl      = $('#video-stream');
const noStream     = $('#no-stream');
const badgeModel   = $('#badge-model');
const badgeCam     = $('#badge-camera');
const badgeFps     = $('#badge-fps');
const btnStart     = $('#btn-start');
const btnStop      = $('#btn-stop');
const confSlider   = $('#conf-slider');
const confLabel    = $('#conf-label');
const modelList    = $('#model-list');
const classList    = $('#class-list');
const detList      = $('#detection-list');
const uploadArea   = $('#upload-area');
const fileInput    = $('#model-file');
const progressWrap = $('#upload-progress');
const progressBar  = $('#upload-bar');
const uploadLabel  = $('#upload-label');

// State
let cameraActive = false;
let modelLoaded  = false;
let statusInterval = null;
let detectionInterval = null;

// ---- Toast notifications ---- //
function toast(msg, type = 'info', duration = 3500) {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = msg;
  $('#toast-container').appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    setTimeout(() => el.remove(), 350);
  }, duration);
}

// ---- API helper ---- //
async function api(url, method = 'GET', body = null) {
  const opts = { method, headers: {} };
  if (body) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  return res.json();
}

// ---- Model upload ---- //
fileInput.addEventListener('change', () => {
  if (fileInput.files.length > 0) uploadModel(fileInput.files[0]);
});

uploadArea.addEventListener('click', () => fileInput.click());

uploadArea.addEventListener('dragover', (e) => {
  e.preventDefault();
  uploadArea.classList.add('drag-over');
});
uploadArea.addEventListener('dragleave', () => uploadArea.classList.remove('drag-over'));
uploadArea.addEventListener('drop', (e) => {
  e.preventDefault();
  uploadArea.classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file) uploadModel(file);
});

async function uploadModel(file) {
  if (!file.name.endsWith('.pt')) {
    toast('Sadece .pt uzantılı dosyalar kabul edilir!', 'error');
    return;
  }

  progressWrap.classList.remove('hidden');
  progressBar.style.width = '0%';
  uploadLabel.textContent = 'Yükleniyor...';

  // Simüle progress (gerçek upload sırasında)
  let progress = 0;
  const ticker = setInterval(() => {
    progress = Math.min(progress + 5, 85);
    progressBar.style.width = progress + '%';
  }, 120);

  const formData = new FormData();
  formData.append('model', file);

  try {
    const res = await fetch('/api/model/upload', { method: 'POST', body: formData });
    const data = await res.json();

    clearInterval(ticker);
    progressBar.style.width = '100%';
    uploadLabel.textContent = data.success ? 'Tamamlandı!' : 'Hata!';

    setTimeout(() => progressWrap.classList.add('hidden'), 1200);

    if (data.success) {
      toast(data.message, 'success');
      setModelLoaded(true, data.class_names);
      refreshModelList();
    } else {
      toast(data.error || 'Yükleme başarısız', 'error');
    }
  } catch (err) {
    clearInterval(ticker);
    progressWrap.classList.add('hidden');
    toast('Sunucu bağlantı hatası', 'error');
  }
}

// ---- Model list ---- //
async function refreshModelList() {
  const data = await api('/api/model/list');
  const models = data.models || [];

  if (models.length === 0) {
    modelList.innerHTML = '<span class="muted">Henüz model yok</span>';
    return;
  }

  modelList.innerHTML = '';
  models.forEach((m) => {
    const div = document.createElement('div');
    div.className = 'model-item';
    div.innerHTML = `
      <span class="model-name">${m}</span>
      <button class="load-btn" data-name="${m}">Yükle</button>
    `;
    div.querySelector('.load-btn').addEventListener('click', () => loadModel(m, div));
    modelList.appendChild(div);
  });
}

async function loadModel(filename, itemEl) {
  const data = await api('/api/model/load', 'POST', { filename });
  if (data.success) {
    toast(data.message, 'success');
    setModelLoaded(true, data.class_names);
    document.querySelectorAll('.model-item').forEach(el => el.classList.remove('selected'));
    if (itemEl) itemEl.classList.add('selected');
  } else {
    toast(data.error || 'Model yüklenemedi', 'error');
  }
}

// ---- Camera controls ---- //
btnStart.addEventListener('click', async () => {
  const idx = parseInt($('#camera-index').value, 10);
  const data = await api('/api/camera/start', 'POST', { camera_index: idx });
  if (data.success) {
    toast('Kamera başlatıldı', 'success');
    startStream();
  } else {
    toast(data.error || 'Kamera açılamadı', 'error');
  }
});

btnStop.addEventListener('click', async () => {
  const data = await api('/api/camera/stop', 'POST');
  if (data.success) {
    toast('Kamera durduruldu', 'warning');
    stopStream();
  }
});

function startStream() {
  cameraActive = true;
  // cache-bust ekliyoruz ki tarayıcı stream'i tazelesin
  videoEl.src = '/video_feed?' + Date.now();
  noStream.style.display = 'none';
  videoEl.style.display  = 'block';
  btnStart.disabled = true;
  btnStop.disabled  = false;
  setCameraBadge(true);
  startDetectionPoll();
}

function stopStream() {
  cameraActive = false;
  videoEl.src = '';
  videoEl.style.display  = 'none';
  noStream.style.display = 'flex';
  btnStart.disabled = false;
  btnStop.disabled  = true;
  setCameraBadge(false);
  stopDetectionPoll();
  detList.innerHTML = '<span class="muted">Henüz tespit yok</span>';
}

// ---- Confidence slider ---- //
confSlider.addEventListener('input', () => {
  const val = confSlider.value / 100;
  confLabel.textContent = val.toFixed(2);
  api('/api/settings/confidence', 'POST', { confidence: val });
});

// ---- Status polling ---- //
async function pollStatus() {
  try {
    const s = await api('/api/status');
    badgeFps.textContent = `FPS: ${s.fps ?? '--'}`;
    badgeFps.className   = 'badge' + (s.camera_active ? ' active' : '');
  } catch (_) {}
}

function startStatusPoll() {
  stopStatusPoll();
  statusInterval = setInterval(pollStatus, 1000);
}
function stopStatusPoll() {
  if (statusInterval) { clearInterval(statusInterval); statusInterval = null; }
}

// ---- Detection polling ---- //
async function pollDetections() {
  if (!cameraActive) return;
  try {
    const data = await api('/api/detections');
    renderDetections(data.detections || []);
  } catch (_) {}
}

function startDetectionPoll() {
  stopDetectionPoll();
  detectionInterval = setInterval(pollDetections, 500);
}
function stopDetectionPoll() {
  if (detectionInterval) { clearInterval(detectionInterval); detectionInterval = null; }
}

function renderDetections(dets) {
  if (dets.length === 0) {
    detList.innerHTML = '<span class="muted">Sahada levha yok</span>';
    return;
  }
  detList.innerHTML = '';
  dets.forEach((d, i) => {
    const chip = document.createElement('div');
    chip.className = 'det-chip';
    const color = classColor(d.class_id);
    chip.innerHTML = `
      <span class="det-dot" style="background:${color}"></span>
      <span class="det-name">${d.class_name}</span>
      <span class="det-conf">${(d.confidence * 100).toFixed(0)}%</span>
    `;
    detList.appendChild(chip);
  });
}

// ---- Helpers ---- //
function classColor(id) {
  const hue = (id * 67 + 120) % 360;
  return `hsl(${hue}, 70%, 55%)`;
}

function setModelLoaded(ok, classNames = []) {
  modelLoaded = ok;
  if (ok) {
    badgeModel.textContent = 'Model: Hazır';
    badgeModel.className   = 'badge active';
  } else {
    badgeModel.textContent = 'Model: Yüklenmedi';
    badgeModel.className   = 'badge';
  }
  renderClassList(classNames);
}

function setCameraBadge(active) {
  badgeCam.textContent = active ? 'Kamera: Aktif' : 'Kamera: Kapalı';
  badgeCam.className   = 'badge' + (active ? ' active' : '');
}

function renderClassList(names) {
  if (!names || names.length === 0) {
    classList.innerHTML = '<span class="muted">Sınıf bilgisi yok</span>';
    return;
  }
  classList.innerHTML = '';
  names.forEach((n) => {
    const tag = document.createElement('span');
    tag.className = 'class-tag';
    tag.textContent = n;
    classList.appendChild(tag);
  });
}

// ---- Init ---- //
(async function init() {
  await refreshModelList();
  startStatusPoll();

  // Mevcut durum
  try {
    const s = await api('/api/status');
    if (s.model_loaded) setModelLoaded(true, s.class_names);
    if (s.camera_active) startStream();

    // slider'ı mevcut değere ayarla
    confSlider.value   = Math.round(s.confidence * 100);
    confLabel.textContent = s.confidence.toFixed(2);
  } catch (_) {}
})();
