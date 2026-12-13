let currentUser = null;
let authMode = 'login';
let pending2faChallenge = null;
let pending2faErrBoxId = 'authErr';
let pending2faOnSuccess = null;

function getToken() {
  return localStorage.getItem('vb_token') || '';
}

function authHeaders(extra = {}) {
  const token = getToken();
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra;
}

function renderAuthBar() {
  const bar = document.getElementById('authBar');
  if (!bar) return;
  if (currentUser) {
    bar.innerHTML = `
      <button type="button" class="btn btn-ghost" onclick="openLanding()">Головна</button>
      <a href="/profile" class="user-pill" style="text-decoration:none;cursor:pointer;" title="Відкрити профіль">@${currentUser.username}</a>
      <button type="button" class="btn btn-ghost" onclick="toggleOnlyMine()">${onlyMine ? 'Усі користувачі' : 'Мої піни'}</button>
      <button type="button" class="btn btn-ghost" onclick="logoutUser()">Вийти</button>
    `;
  } else {
    bar.innerHTML = `
      <button type="button" class="btn btn-ghost" onclick="openLanding()">Головна</button>
      <button type="button" class="btn btn-ghost" onclick="openAuthModal('login')">Увійти</button>
      <button type="button" class="btn btn-primary" onclick="openAuthModal('register')">Реєстрація</button>
    `;
  }
  if (typeof syncLandingAuthState === 'function') {
    syncLandingAuthState();
  }
}

function setActiveAuthTab(mode) {
  const loginBtn = document.getElementById('tabLoginBtn');
  const regBtn = document.getElementById('tabRegisterBtn');
  const lLoginBtn = document.getElementById('landingTabLogin');
  const lRegBtn = document.getElementById('landingTabRegister');

  if (loginBtn && regBtn) {
    loginBtn.className = mode === 'login' ? 'btn btn-primary' : 'btn btn-ghost';
    regBtn.className = mode === 'register' ? 'btn btn-primary' : 'btn btn-ghost';
  }
  if (lLoginBtn && lRegBtn) {
    lLoginBtn.className = mode === 'login' ? 'btn btn-primary' : 'btn-ghost';
    lRegBtn.className = mode === 'register' ? 'btn btn-primary' : 'btn-ghost';
  }
}

function togglePasswordVisibility(inputId = 'authPassword') {
  const inp = document.getElementById(inputId);
  if (!inp) return;
  inp.type = inp.type === 'password' ? 'text' : 'password';
}

function generateStrongPassword(inputId = 'authPassword', meterFn = updatePwMeter) {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%';
  const arr = new Uint32Array(12);
  crypto.getRandomValues(arr);
  let res = '';
  for (let i = 0; i < arr.length; i++) {
    res += chars[arr[i] % chars.length];
  }
  const inp = document.getElementById(inputId);
  if (inp) {
    inp.value = res;
    inp.type = 'text';
    meterFn();
  }
}

function renderStrengthMeter(pw, barId, lblId) {
  const bar = document.getElementById(barId);
  const lbl = document.getElementById(lblId);
  if (!bar || !lbl) return;

  if (!pw.length) {
    lbl.textContent = '';
    bar.style.width = '0%';
    bar.style.background = 'transparent';
    return;
  }

  let points = 0;
  if (pw.length >= 6) points += 1;
  if (pw.length >= 10) points += 1;
  if (/[A-ZА-ЯІЇЄҐ]/.test(pw) && /[a-zа-яіїєґ]/.test(pw)) points += 1;
  if (/\d/.test(pw)) points += 1;
  if (/[^A-Za-zА-Яа-я0-9]/.test(pw)) points += 1;

  if (points <= 2) {
    lbl.textContent = 'Слабкий';
    bar.style.width = '33%';
    bar.style.background = '#fb7185';
  } else if (points <= 3) {
    lbl.textContent = 'Хороший';
    bar.style.width = '66%';
    bar.style.background = '#c084fc';
  } else {
    lbl.textContent = 'Надійний';
    bar.style.width = '100%';
    bar.style.background = '#34d399';
  }
}

function updatePwMeter() {
  const pw = document.getElementById('authPassword')?.value || '';
  renderStrengthMeter(pw, 'pwMeterBar', 'pwMeterLabel');
}

function updateLandingPwMeter() {
  const pw = document.getElementById('landingPassword')?.value || '';
  renderStrengthMeter(pw, 'landingPwBar', 'landingPwLabel');
}

function ensure2faLoginBox(anchorEl, boxId, inputId) {
  let box = document.getElementById(boxId);
  if (box) return box;
  if (!anchorEl || !anchorEl.parentNode) return null;

  box = document.createElement('div');
  box.id = boxId;
  box.style.marginTop = '12px';
  box.style.padding = '12px';
  box.style.borderRadius = '12px';
  box.style.border = '1px solid rgba(168, 85, 247, 0.45)';
  box.style.background = 'rgba(28, 21, 43, 0.85)';
  box.innerHTML = `
    <div style="font-size:13px;font-weight:600;color:#c084fc;margin-bottom:8px;">
      Двофакторна автентифікація (2FA)
    </div>
    <div style="display:flex;gap:8px;align-items:center;">
      <input
        id="${inputId}"
        type="text"
        inputmode="numeric"
        maxlength="6"
        placeholder="6-значний код (000000)"
        style="flex:1;padding:10px 12px;border-radius:10px;border:1px solid rgba(139,92,246,0.4);background:#0f0b18;color:#fff;letter-spacing:3px;font-weight:600;"
      />
      <button type="button" class="btn btn-primary" onclick="submit2faChallenge()">Підтвердити</button>
    </div>
  `;
  anchorEl.parentNode.insertBefore(box, anchorEl.nextSibling);
  return box;
}

function show2faPrompt(challengeToken, errBoxId, onSuccess) {
  pending2faChallenge = challengeToken;
  pending2faErrBoxId = errBoxId;
  pending2faOnSuccess = onSuccess || null;

  const isLanding = errBoxId === 'landingAuthErr';
  const anchor = isLanding
    ? document.getElementById('landingSubmitBtn')
    : document.getElementById('authSubmitBtn');
  const boxId = isLanding ? 'landing2faBox' : 'modal2faBox';
  const inputId = isLanding ? 'landingTotpCode' : 'modalTotpCode';

  const box = ensure2faLoginBox(anchor, boxId, inputId);
  if (box) {
    box.style.display = 'block';
    const inp = document.getElementById(inputId);
    if (inp) {
      inp.value = '';
      inp.focus();
    }
  }
}

function hide2faPrompts() {
  pending2faChallenge = null;
  pending2faOnSuccess = null;
  ['modal2faBox', 'landing2faBox'].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.style.display = 'none';
  });
}

async function completeLoginSession(data, onSuccess) {
  hide2faPrompts();
  localStorage.setItem('vb_token', data.token);
  currentUser = { username: data.username, totp_enabled: Boolean(data.totp_enabled) };
  closeAuthModal();
  renderAuthBar();
  if (typeof refreshBoards === 'function') await refreshBoards();
  if (typeof loadPins === 'function') await loadPins(activeCategory);
  if (typeof onSuccess === 'function') onSuccess();
  return true;
}

async function submit2faChallenge() {
  const errBox = document.getElementById(pending2faErrBoxId);
  if (errBox) errBox.textContent = '';

  const isLanding = pending2faErrBoxId === 'landingAuthErr';
  const inputId = isLanding ? 'landingTotpCode' : 'modalTotpCode';
  const code = (document.getElementById(inputId)?.value || '').trim();

  if (!pending2faChallenge) {
    if (errBox) errBox.textContent = 'Спочатку введіть логін і пароль';
    return;
  }
  if (!/^\d{6}$/.test(code)) {
    if (errBox) errBox.textContent = 'Введіть коректний 6-значний код із додатка';
    return;
  }

  const res = await fetch('/api/auth/2fa/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ challenge_token: pending2faChallenge, code }),
  });
  const data = await res.json();
  if (!res.ok) {
    if (errBox) errBox.textContent = data.detail || 'Невірний код 2FA';
    return;
  }

  await completeLoginSession(data, pending2faOnSuccess);
}

function switchLandingAuthMode(mode) {
  authMode = mode;
  hide2faPrompts();
  setActiveAuthTab(mode);
  const submitBtn = document.getElementById('landingSubmitBtn');
  const genBtn = document.getElementById('landingGenPwBtn');
  const errEl = document.getElementById('landingAuthErr');
  if (submitBtn) submitBtn.textContent = mode === 'register' ? 'Зареєструватись' : 'Увійти';
  if (genBtn) genBtn.style.display = mode === 'register' ? 'inline-flex' : 'none';
  if (errEl) errEl.textContent = '';
}

function openAuthModal(mode = 'login') {
  authMode = mode;
  hide2faPrompts();
  setActiveAuthTab(mode);
  const errEl = document.getElementById('authErr');
  const userEl = document.getElementById('authUsername');
  const pwEl = document.getElementById('authPassword');
  const genBtn = document.getElementById('genPwBtn');
  const titleEl = document.getElementById('authModalTitle');
  const btnEl = document.getElementById('authSubmitBtn');
  const modalEl = document.getElementById('authModal');

  if (errEl) errEl.textContent = '';
  if (userEl) userEl.value = '';
  if (pwEl) {
    pwEl.value = '';
    pwEl.type = 'password';
  }
  if (genBtn) genBtn.style.display = mode === 'register' ? 'inline-flex' : 'none';
  updatePwMeter();

  if (titleEl) titleEl.textContent = mode === 'register' ? 'Новий акаунт' : 'Вхід до системи';
  if (btnEl) btnEl.textContent = mode === 'register' ? 'Створити' : 'Увійти';
  if (modalEl) modalEl.classList.add('open');
}

function closeAuthModal(e) {
  const modalEl = document.getElementById('authModal');
  if (!e || e.target?.id === 'authModal') {
    hide2faPrompts();
    modalEl?.classList.remove('open');
  }
}

async function performAuth(username, password, errBoxId, onSuccess = null) {
  const errBox = document.getElementById(errBoxId);
  if (errBox) errBox.textContent = '';

  const endpoint = authMode === 'register' ? '/api/auth/register' : '/api/auth/login';
  const res = await fetch(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  const data = await res.json();
  if (!res.ok) {
    if (errBox) errBox.textContent = data.detail || 'Помилка авторизації';
    return false;
  }

  if (data.requires_2fa) {
    show2faPrompt(data.challenge_token, errBoxId, onSuccess);
    if (errBox) errBox.textContent = 'Введіть 6-значний код двофакторної автентифікації';
    return false;
  }

  return await completeLoginSession(data, onSuccess);
}

async function submitAuth() {
  const username = (document.getElementById('authUsername')?.value || '').trim();
  const password = document.getElementById('authPassword')?.value || '';
  await performAuth(username, password, 'authErr');
}

async function submitLandingAuth() {
  const username = (document.getElementById('landingUsername')?.value || '').trim();
  const password = document.getElementById('landingPassword')?.value || '';
  const ok = await performAuth(username, password, 'landingAuthErr', () => {
    if (typeof enterWorkspace === 'function') enterWorkspace();
  });
  if (ok && typeof enterWorkspace === 'function') {
    enterWorkspace();
  }
}

async function start2faSetup() {
  const res = await fetch('/api/auth/2fa/setup', {
    method: 'POST',
    headers: authHeaders(),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'Не вдалося ініціалізувати 2FA');
  return data; // { secret, otpauth_uri }
}

async function confirm2faSetup(code) {
  const res = await fetch('/api/auth/2fa/verify-setup', {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ code }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'Невірний код підтвердження 2FA');
  if (currentUser) currentUser.totp_enabled = true;
  return data;
}

async function checkMe() {
  const token = getToken();
  if (!token) {
    currentUser = null;
    renderAuthBar();
    return;
  }
  const res = await fetch('/api/auth/me', { headers: authHeaders() });
  if (res.ok) {
    currentUser = await res.json();
  } else {
    localStorage.removeItem('vb_token');
    currentUser = null;
  }
  renderAuthBar();
}

async function logoutUser() {
  await fetch('/api/auth/logout', { method: 'POST', headers: authHeaders() });
  localStorage.removeItem('vb_token');
  currentUser = null;
  onlyMine = false;
  renderAuthBar();
  await loadPins(activeCategory);
}

// Гарантований перехід на головну (landingPage) після виходу
(function() {
  const origLogout = window.logoutUser;
  window.logoutUser = async function(...args) {
    try {
      if (typeof origLogout === "function") {
        await origLogout.apply(this, args);
      } else {
        await fetch("/api/auth/logout", { method: "POST" });
      }
    } catch (e) {
      console.warn("Logout request error:", e);
    }
    localStorage.removeItem("vb_token");
    localStorage.removeItem("vb_user");
    const ws = document.getElementById("workspacePage");
    const lp = document.getElementById("landingPage");
    if (ws) ws.style.display = "none";
    if (lp) lp.style.display = "flex";
    window.location.href = "/";
  };
})();