const LANDING_QUOTES = [
  '«Коли образ знаходить споріднений кадр без зайвих слів.»',
  '«Векторна геометрія пам’яті, кольору та нічного світла.»',
  '«Твоя колекція сцен — жива карта візуальних асоціацій.»',
];



let landingQuoteIdx = 0;
let landingTimer = null;

function cycleLandingQuote() {
  const el = document.getElementById('landingQuote');
  if (!el) return;
  landingQuoteIdx = (landingQuoteIdx + 1) % LANDING_QUOTES.length;
  el.textContent = LANDING_QUOTES[landingQuoteIdx];
}

function enterWorkspace() {
  const page = document.getElementById('landingPage');
  const ws = document.getElementById('workspacePage');
  if (page) page.classList.add('hidden');
  if (ws) ws.classList.add('active');
  if (landingTimer) {
    clearInterval(landingTimer);
    landingTimer = null;
  }
}

function openLanding() {
  const page = document.getElementById('landingPage');
  const ws = document.getElementById('workspacePage');
  if (ws) ws.classList.remove('active');
  if (page) page.classList.remove('hidden');
  syncLandingAuthState();
  if (!landingTimer) {
    landingTimer = setInterval(cycleLandingQuote, 4200);
  }
}

function syncLandingAuthState() {
  const guestBox = document.getElementById('landingGuestAuth');
  const signedBox = document.getElementById('landingSignedAuth');
  const userLabel = document.getElementById('landingSignedUser');
  if (!guestBox || !signedBox) return;

  if (typeof currentUser !== 'undefined' && currentUser) {
    guestBox.style.display = 'none';
    signedBox.classList.add('active');
    if (userLabel) userLabel.textContent = `Ви увійшли як @${currentUser.username}`;
  } else {
    guestBox.style.display = 'flex';
    signedBox.classList.remove('active');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const el = document.getElementById('landingQuote');
  if (el) el.textContent = LANDING_QUOTES[0];
  landingTimer = setInterval(cycleLandingQuote, 4200);
  syncLandingAuthState();
});