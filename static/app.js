let activeCategory = 'all';
let activeBoard = 'all';
let onlyMine = false;
let allItems = [];
let benchRows = [];

function hideSimilarRow() {
  const row = document.getElementById('similarRow');
  if (row) {
    row.style.display = 'none';
    row.innerHTML = '';
  }
}

function updateFileLabel(input) {
  const label = document.getElementById('fileLabelText');
  if (!input.files || !input.files.length) {
    label.textContent = 'Файли не обрано';
    return;
  }
  label.textContent =
    input.files.length === 1 ? input.files[0].name : `Обрано файлів: ${input.files.length}`;
}

function buildCardHtml(item, showScore = false) {
  const scoreHtml =
    showScore && item.score !== undefined
      ? `<span class="card-hover-score">${Math.round(item.score * 100)}%</span>`
      : '';

  const catLabel = item.category_label || item.category || 'Пін';
  const safeId = String(item.id || '').replace(/'/g, "\\'");

  return `
    <div class="card" onclick="openModal('${safeId}')">
      <div class="card-top-always">
        <span class="tag">${catLabel}</span>
      </div>
      <img src="${item.url}" alt="${item.original_name || item.filename || ''}" loading="lazy" />
      <div class="card-overlay">
        ${scoreHtml}
        <div class="card-actions" onclick="event.stopPropagation()">
          <button class="mini-btn" onclick="findSimilar('${safeId}')">Схожі</button>
          <button class="mini-btn" onclick="deletePin('${safeId}')">Видалити</button>
        </div>
      </div>
    </div>
  `;
}

function renderItems(items, showScore = false) {
  hideSimilarRow();
  const grid = document.getElementById('grid');

  if (!items.length) {
    grid.innerHTML =
      '<div class="empty-state">Нічого не знайдено. Завантажте зображення або змініть запит.</div>';
    return;
  }

  const list = showScore
    ? [...items].sort((a, b) => (b.score ?? b.confidence ?? 0) - (a.score ?? a.confidence ?? 0))
    : items;

  grid.innerHTML = list.map(item => buildCardHtml(item, showScore)).join('');
}

function renderSimilarInRow(items, anchorId) {
  const row = document.getElementById('similarRow');
  if (!row) return;

  const sorted = [...items].sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
  const anchor = sorted.find(x => x.id === anchorId);
  const rest = sorted.filter(x => x.id !== anchorId);
  const rowItems = anchor ? [anchor, ...rest] : sorted;

  if (!rowItems.length) {
    row.style.display = 'none';
    row.innerHTML = '';
    return;
  }

  row.innerHTML = rowItems.map(item => buildCardHtml(item, true)).join('');
  row.style.display = 'flex';
  row.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

async function refreshBoards() {
  const sel = document.getElementById('boardFilterSelect');
  if (!sel) return;
  const res = await fetch('/api/boards');
  const data = await res.json();
  const boards = data.boards || [];
  const prev = activeBoard;
  sel.innerHTML =
    '<option value="all">Усі дошки</option>' +
    boards.map(b => `<option value="${b}">${b}</option>`).join('');
  if (boards.includes(prev)) {
    sel.value = prev;
  } else {
    activeBoard = 'all';
    sel.value = 'all';
  }
}

async function onBoardChange(sel) {
  activeBoard = sel.value;
  await loadPins(activeCategory);
}

async function toggleOnlyMine() {
  onlyMine = !onlyMine;
  if (typeof renderAuthBar === 'function') {
    renderAuthBar();
  }
  await loadPins(activeCategory);
}

async function loadPins(category = 'all') {
  activeCategory = category;
  const params = new URLSearchParams();
  if (category && category !== 'all') params.set('category', category);
  if (activeBoard && activeBoard !== 'all') params.set('board', activeBoard);
  if (onlyMine && typeof currentUser !== 'undefined' && currentUser?.username) {
    params.set('owner', currentUser.username);
  }

  const url = '/api/pins' + (params.toString() ? `?${params.toString()}` : '');
  const res = await fetch(url);
  const data = await res.json();
  allItems = data.items || [];
  renderItems(allItems, false);
}

async function filterCategory(category, btnEl) {
  document.querySelectorAll('#filtersBar .chip').forEach(c => c.classList.remove('active'));
  if (btnEl) btnEl.classList.add('active');
  await loadPins(category);
}

async function searchByText() {
  const q = document.getElementById('textQuery').value.trim();
  if (!q) {
    await loadPins(activeCategory);
    return;
  }
  const res = await fetch(`/api/search/text?q=${encodeURIComponent(q)}`);
  const data = await res.json();
  allItems = data.items || [];
  document.getElementById('statsText').textContent = `Запит: «${q}» → ${data.translated || q}`;
  renderItems(allItems, true);
}

async function searchByImage(input) {
  if (!input.files || !input.files.length) return;
  const fd = new FormData();
  fd.append('file', input.files[0]);
  const res = await fetch('/api/search/image', { method: 'POST', body: fd });
  const data = await res.json();
  allItems = data.items || [];
  document.getElementById('statsText').textContent = `Пошук за фото: ${input.files[0].name}`;
  renderItems(allItems, true);
  input.value = '';
}

async function findSimilar(pinId) {
  const res = await fetch(`/api/similar/${encodeURIComponent(pinId)}`);
  const data = await res.json();
  const simItems = data.items || [];

  for (const it of simItems) {
    if (!allItems.some(x => x.id === it.id)) {
      allItems.push(it);
    }
  }

  renderSimilarInRow(simItems, pinId);
}

async function deletePin(pinId) {
  await fetch(`/api/pins/${encodeURIComponent(pinId)}`, { method: 'DELETE' });
  closeModalDirect();
  await refreshBoards();
  await loadPins(activeCategory);
}

function renderBenchTable() {
  const panel = document.getElementById('benchPanel');
  const tbody = document.getElementById('benchBody');
  if (!panel || !tbody || !benchRows.length) return;

  panel.classList.add('open');
  const baseRow = benchRows.find(r => Number(r.workers) === 1) || benchRows[0];
  const baseTime = Math.max(0.001, Number(baseRow.elapsed_sec) || 0.001);

  tbody.innerHTML = benchRows
    .map(r => {
      const t = Math.max(0.001, Number(r.elapsed_sec) || 0.001);
      const speed = (r.count / t).toFixed(2) + ' фото/с';
      const speedup = (baseTime / t).toFixed(2) + 'x';
      return `
        <tr>
          <td>${r.workers}</td>
          <td>${r.count}</td>
          <td>${t} с</td>
          <td>${speed}</td>
          <td>${speedup}</td>
        </tr>
      `;
    })
    .join('');
}

async function uploadBatch() {
  const input = document.getElementById('batchFiles');
  if (!input.files || !input.files.length) return;
  const workers = document.getElementById('workersSelect').value;
  const board = document.getElementById('batchBoardInput')?.value.trim() || '';
  const location = document.getElementById('batchLocationInput')?.value.trim() || '';
  const eventName = document.getElementById('batchEventInput')?.value.trim() || '';
  const route = document.getElementById('batchRouteInput')?.value.trim() || '';

  const fd = new FormData();
  for (const f of input.files) {
    fd.append('files', f);
  }
  fd.append('workers', workers);
  fd.append('board', board);
  fd.append('location', location);
  fd.append('event', eventName);
  fd.append('route', route);

  document.getElementById('statsText').textContent = `Паралельна обробка (${workers} потоків)...`;
  const headers = typeof authHeaders === 'function' ? authHeaders() : {};
  const geoLat = (document.getElementById("geoLatInput")?.value || "").trim();
  const geoLon = (document.getElementById("geoLonInput")?.value || "").trim();
  const geoName = (document.getElementById("geoPlaceNameInput")?.value || "").trim();
  if (geoLat) fd.append("lat", geoLat);
  if (geoLon) fd.append("lon", geoLon);
  if (geoName) fd.append("location_name", geoName);
  const bioVal = (document.getElementById("batchBioInput")?.value || "").trim();
  const timeVal = (document.getElementById("batchTimeInput")?.value || "").trim();
  if (bioVal) fd.append("bio", bioVal);
  if (timeVal) fd.append("captured_at", timeVal);


  const res = await fetch('/api/upload-batch', {
    method: 'POST',
    headers,
    body: fd,
  });
  const data = await res.json();

  document.getElementById('statsText').textContent =
    `Оброблено ${data.count} фото за ${data.elapsed_sec} с (потоки: ${data.workers})`;

  benchRows.push({
    workers: data.workers,
    count: data.count,
    elapsed_sec: data.elapsed_sec,
  });
  renderBenchTable();

  input.value = '';
  updateFileLabel(input);
  await refreshBoards();
  await loadPins(activeCategory);
}

async function toggleAnalytics() {
  const panel = document.getElementById('analyticsPanel');
  const willOpen = !panel.classList.contains('open');
  panel.classList.toggle('open', willOpen);
  if (!willOpen) return;

  const res = await fetch('/api/analytics');
  const data = await res.json();
  const grid = document.getElementById('kpiGrid');
  const catEntries = Object.entries(data.by_category || {});

  grid.innerHTML = `
    <div class="kpi-card">
      <div class="kpi-val">${data.total_pins ?? 0}</div>
      <div class="kpi-lbl">Всього пінів у Qdrant</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">${data.avg_confidence ?? 0}%</div>
      <div class="kpi-lbl">Середня впевненість</div>
    </div>
    ${catEntries
      .map(
        ([k, v]) => `
      <div class="kpi-card">
        <div class="kpi-val">${v}</div>
        <div class="kpi-lbl">${k}</div>
      </div>
    `
      )
      .join('')}
  `;
}

async function findDuplicates() {
  const panel = document.getElementById('dupPanel');
  panel.classList.add('open');
  const box = document.getElementById('dupList');
  box.innerHTML = '<div class="empty-state">Пошук візуальних дублікатів...</div>';

  const res = await fetch('/api/duplicates');
  const data = await res.json();
  const pairs = data.pairs || [];

  if (!pairs.length) {
    box.innerHTML = '<div class="empty-state">Дублікатів з порогом ≥ 92% не знайдено.</div>';
    return;
  }

  box.innerHTML = pairs
    .map(
      p => `
    <div class="dup-pair">
      <div style="display:flex;align-items:center;gap:10px;">
        <img src="${p.a.url}" alt="" />
        <img src="${p.b.url}" alt="" />
        <span>Схожість: <strong>${Math.round(p.similarity * 100)}%</strong></span>
      </div>
      <button class="btn btn-ghost" onclick="deletePin('${p.b.id}')">Видалити копію</button>
    </div>
  `
    )
    .join('');
}

async function toggleDynamicBoards() {
  const panel = document.getElementById('dynamicBoardsPanel');
  if (!panel) return;
  const willOpen = !panel.classList.contains('open');
  panel.classList.toggle('open', willOpen);
  if (!willOpen) return;

  const box = document.getElementById('dynamicBoardsList');
  box.innerHTML = '<div class="empty-state">Формування динамічних дошок...</div>';

  const res = await fetch('/api/dynamic-boards');
  const data = await res.json();
  const boards = data.boards || [];

  if (!boards.length) {
    box.innerHTML =
      '<div class="empty-state">Завантаж фото з локацією/подією/маршрутом або додай більше зображень для візуальних кластерів.</div>';
    return;
  }

  box.innerHTML = boards
    .map(b => {
      const badge =
        b.avg_similarity !== undefined
          ? `схожість ~${b.avg_similarity}% • ${b.count} фото`
          : `${b.count} фото`;
      const bItems = b.items || [];
      for (const it of bItems) {
        if (!allItems.some(x => x.id === it.id)) {
          allItems.push(it);
        }
      }
      const thumbs = bItems
        .slice(0, 6)
        .map(
          it =>
            `<img src="${it.url}" alt="${b.title}" onclick="openModal('${String(it.id || '').replace(/'/g, "\\'")}')" />`
        )
        .join('');
      return `
        <div class="dyn-board-card">
          <div class="dyn-board-head">
            <div class="dyn-board-title">${b.title}</div>
            <div class="dyn-board-meta">${badge}</div>
          </div>
          <div class="dyn-board-thumbs">${thumbs}</div>
        </div>
      `;
    })
    .join('');
}

function openModal(pinId) {
  const item = allItems.find(x => x.id === pinId);
  if (!item) return;

  const extraParts = [];
  if (item.location) extraParts.push(`Локація: ${item.location}`);
  if (item.event) extraParts.push(`Подія: ${item.event}`);
  if (item.route) {
    const stepTxt = item.route_step ? ` (крок #${item.route_step})` : '';
    extraParts.push(`Маршрут: ${item.route}${stepTxt}`);
  }
  if (item.scene) extraParts.push(`Сцена: ${item.scene}`);
  if (item.mood) extraParts.push(`Атмосфера: ${item.mood}`);
  if (item.board) extraParts.push(`Дошка: ${item.board}`);
  if (item.owner) extraParts.push(`Автор: @${item.owner}`);

  const extraStr = extraParts.length ? ` • ${extraParts.join(' • ')}` : '';
  document.getElementById('modalImg').src = item.url;
  document.getElementById('modalMeta').textContent =
    `${item.category_label || item.category} • ${item.confidence ?? 90}%${extraStr}`;
  document.getElementById('modalBoardInput').value = item.board || '';

  document.getElementById('modalPalette').innerHTML = (item.palette || [])
    .map(
      hex => `
    <span class="color-pill" onclick="navigator.clipboard?.writeText('${hex}')">
      <span class="color-dot" style="background:${hex}"></span>${hex}
    </span>
  `
    )
    .join('');

  document.getElementById('modalTags').innerHTML = (item.tags || [])
    .map(t => `<span class="ai-tag">#${t}</span>`)
    .join('');

  document.getElementById('modalSaveBoardBtn').onclick = () => savePinBoard(pinId);
  document.getElementById('modalSimBtn').onclick = () => {
    closeModalDirect();
    findSimilar(pinId);
  };
  document.getElementById('modalDelBtn').onclick = () => deletePin(pinId);
  document.getElementById('pinModal').classList.add('open');
}

async function savePinBoard(pinId) {
  const boardVal = document.getElementById('modalBoardInput').value.trim();
  await fetch(`/api/pins/${encodeURIComponent(pinId)}/board`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ board: boardVal }),
  });
  await refreshBoards();
  await loadPins(activeCategory);
  openModal(pinId);
}

function closeModalDirect() {
  document.getElementById('pinModal').classList.remove('open');
}

function closeModal(ev) {
  if (ev.target && ev.target.id === 'pinModal') {
    closeModalDirect();
  }
}

document.addEventListener('DOMContentLoaded', async () => {
  const textInput = document.getElementById('textQuery');
  if (textInput) {
    textInput.addEventListener('keydown', e => {
      if (e.key === 'Enter') searchByText();
    });
  }
  await refreshBoards();
  await loadPins('all');
});

document.addEventListener("click", function(e) {
  const card = e.target.closest(".pin-card, .masonry-item, [data-pin-id]");
  if (!card) return;
  if (e.target.closest("button, a, select, input")) return;
  const pinId = card.dataset.pinId || card.getAttribute("data-id") || "";
  const list = window.currentPins || window.pins || window.allPins || [];
  const found = Array.isArray(list) ? list.find((x) => String(x.id) === String(pinId)) : null;
  if (found) {
    window.openPhotoStoryModal(found);
  }
});
