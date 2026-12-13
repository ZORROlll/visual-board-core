
let profileGroupMode = "category";
let activeProfileLoc = "all";

function getItemLocationKey(p) {
  const loc = (p.location_name || p.location || "").trim();
  if (loc) return loc;
  if (p.lat !== undefined && p.lon !== undefined && p.lat !== null && p.lon !== "" && p.lon !== null) {
    return `${Number(p.lat).toFixed(3)}, ${Number(p.lon).toFixed(3)}`;
  }
  return "Без локації";
}

window.setProfileGroupMode = function(mode) {
  profileGroupMode = mode === "location" ? "location" : "category";
  activeProfileLoc = "all";
  activeProfileCat = "all";
  document.getElementById("groupByCatBtn")?.classList.toggle("active", profileGroupMode === "category");
  document.getElementById("groupByLocBtn")?.classList.toggle("active", profileGroupMode === "location");
  renderProfileGallery();
};

window.selectProfileLoc = function(loc) {
  activeProfileLoc = loc;
  renderProfileGallery();
};

const CATEGORY_LABELS = {
  all: "Усі",
  coffee: "Кава",
  cats: "Коти",
  day_city: "Денне місто",
  night_city: "Нічне місто",
  nature: "Природа",
};

let allProfileItems = [];
let activeProfileCat = "all";

function renderProfileGallery() {
  const grid = document.getElementById("profileGrid");
  const bar = document.getElementById("profileCategoryBar");
  if (!grid) return;

  if (profileGroupMode === "location") {
    const presentLocs = Array.from(
      new Set(allProfileItems.map((p) => getItemLocationKey(p)))
    ).sort((a, b) => a.localeCompare(b));

    if (bar) {
      const locsList = ["all", ...presentLocs];
      bar.innerHTML = locsList
        .map((loc) => {
          const count = loc === "all"
            ? allProfileItems.length
            : allProfileItems.filter((x) => getItemLocationKey(x) === loc).length;
          const label = loc === "all" ? (CATEGORY_LABELS.all || "Усі") : loc;
          const activeClass = activeProfileLoc === loc ? "active" : "";
          return `<button type="button" class="p-cat-btn ${activeClass}" onclick="window.selectProfileLoc('${loc.replace(/'/g, "\'")}')">${label} (${count})</button>`;
        })
        .join("");
    }

    const filtered = activeProfileLoc === "all"
      ? [...allProfileItems].sort((a, b) =>
          getItemLocationKey(a).localeCompare(getItemLocationKey(b))
        )
      : allProfileItems.filter((p) => getItemLocationKey(p) === activeProfileLoc);

    window._lastRenderedProfileItems = filtered;
    grid.innerHTML = filtered
      .map((p) => {
        const src = p.image_url || p.url || (p.filename ? `/uploads/${p.filename}` : "");
        const locTitle = getItemLocationKey(p);
        return `
          <article class="p-card">
            ${src ? `<img src="${src}" alt="${locTitle}" loading="lazy" />` : ""}
            <div class="p-card-cap">${locTitle}</div>
          </article>
        `;
      })
      .join("");
    return;
  }

  const presentCats = Array.from(
    new Set(allProfileItems.map((p) => (p.category || "other").trim()))
  ).sort((a, b) => a.localeCompare(b));

  if (bar) {
    const catsList = ["all", ...presentCats];
    bar.innerHTML = catsList
      .map((cat) => {
        const count = cat === "all"
          ? allProfileItems.length
          : allProfileItems.filter((x) => (x.category || "other").trim() === cat).length;
        const label = CATEGORY_LABELS[cat] || cat;
        const activeClass = activeProfileCat === cat ? "active" : "";
        return `<button type="button" class="p-cat-btn ${activeClass}" onclick="selectProfileCat('${cat.replace(/'/g, "\'")}')">${label} (${count})</button>`;
      })
      .join("");
  }

  const filtered = activeProfileCat === "all"
    ? [...allProfileItems].sort((a, b) =>
        String(a.category || "").localeCompare(String(b.category || ""))
      )
    : allProfileItems.filter((p) => (p.category || "other").trim() === activeProfileCat);

  window._lastRenderedProfileItems = filtered;
    grid.innerHTML = filtered
    .map((p) => {
      const src = p.image_url || p.url || (p.filename ? `/uploads/${p.filename}` : "");
      const catKey = (p.category || p.board || p.filename || "Зображення").trim();
      const title = CATEGORY_LABELS[catKey] ? `${CATEGORY_LABELS[catKey]} (${catKey})` : catKey;
      return `
        <article class="p-card">
          ${src ? `<img src="${src}" alt="${title}" loading="lazy" />` : ""}
          <div class="p-card-cap">${title}</div>
        </article>
      `;
    })
    .join("");
}

function selectProfileCat(cat) {
  activeProfileCat = cat;
  renderProfileGallery();
}

function getProfileKey(username) {
  return `vb_profile_${username || "guest"}`;
}

function loadSavedProfilePrefs(username) {
  try {
    return JSON.parse(localStorage.getItem(getProfileKey(username)) || "{}");
  } catch (_) {
    return {};
  }
}

function saveProfilePrefs(username, prefs) {
  localStorage.setItem(getProfileKey(username), JSON.stringify(prefs));
}

function setProfileAccent(accent) {
  document.body.dataset.themeAccent = accent;
  document.querySelectorAll(".p-swatch").forEach((el) => {
    el.classList.toggle("active", el.dataset.accent === accent);
  });
  const username = window._currentProfileUser || "guest";
  const prefs = loadSavedProfilePrefs(username);
  prefs.accent = accent;
  saveProfilePrefs(username, prefs);
}

function toggleProfileSettings() {
  const box = document.getElementById("profileSettingsBox");
  if (!box) return;
  box.style.display = box.style.display === "none" ? "block" : "none";
}

function renderAvatarView(username, avatarUrl) {
  const block = document.querySelector(".p-user-block");
  if (!block) return;
  const textCol = block.querySelector("div:last-child");
  const letter = (username[0] || "U").toUpperCase();

  let currentEl = document.getElementById("profileAvatar");
  if (avatarUrl) {
    if (!currentEl || currentEl.tagName !== "IMG") {
      if (currentEl) currentEl.remove();
      const img = document.createElement("img");
      img.id = "profileAvatar";
      img.className = "p-avatar";
      img.alt = username;
      block.insertBefore(img, textCol || null);
      currentEl = img;
    }
    currentEl.src = avatarUrl;
  } else {
    if (!currentEl || currentEl.tagName !== "DIV") {
      if (currentEl) currentEl.remove();
      const div = document.createElement("div");
      div.id = "profileAvatar";
      div.className = "p-avatar";
      block.insertBefore(div, textCol || null);
      currentEl = div;
    }
    currentEl.textContent = letter;
  }
}

async function uploadAvatarFile(input) {
  const file = input.files && input.files[0];
  if (!file) return;
  const username = window._currentProfileUser || "guest";
  const token = localStorage.getItem("vb_token") || "";

  const reader = new FileReader();
  reader.onload = () => {
    const dataUrl = String(reader.result || "");
    const prefs = loadSavedProfilePrefs(username);
    prefs.avatarUrl = dataUrl;
    saveProfilePrefs(username, prefs);
    renderAvatarView(username, dataUrl);
  };
  reader.readAsDataURL(file);

  try {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/profile/avatar", {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: fd,
    });
    if (res.ok) {
      const data = await res.json();
      if (data.avatar_url) {
        const prefs = loadSavedProfilePrefs(username);
        prefs.avatarUrl = `${data.avatar_url}?t=${Date.now()}`;
        saveProfilePrefs(username, prefs);
        renderAvatarView(username, prefs.avatarUrl);
      }
    }
  } catch (_) {}
}

function resetAvatar() {
  const username = window._currentProfileUser || "guest";
  const prefs = loadSavedProfilePrefs(username);
  delete prefs.avatarUrl;
  saveProfilePrefs(username, prefs);
  renderAvatarView(username, "");
}

function saveProfileSettings() {
  const username = window._currentProfileUser || "guest";
  const displayName = (document.getElementById("customDisplayName")?.value || "").trim();
  const bio = (document.getElementById("customBioInput")?.value || "").trim();
  const accent = document.body.dataset.themeAccent || "violet";

  const prefs = loadSavedProfilePrefs(username);
  prefs.displayName = displayName;
  prefs.bio = bio;
  prefs.accent = accent;
  saveProfilePrefs(username, prefs);

  applyProfilePrefsToUI(username, prefs);
  const msg = document.getElementById("profileSaveMsg");
  if (msg) {
    msg.textContent = "Збережено";
    setTimeout(() => { msg.textContent = ""; }, 2000);
  }
}

function applyProfilePrefsToUI(username, prefs) {
  const handleEl = document.getElementById("profileHandle");
  const statusEl = document.getElementById("profileStatus");
  if (handleEl) {
    handleEl.textContent = prefs.displayName ? `${prefs.displayName} (@${username})` : `@${username}`;
  }
  if (statusEl) {
    statusEl.textContent = prefs.bio || "Персональний простір • Visual Board";
  }
  if (prefs.accent) {
    document.body.dataset.themeAccent = prefs.accent;
    document.querySelectorAll(".p-swatch").forEach((el) => {
      el.classList.toggle("active", el.dataset.accent === prefs.accent);
    });
  }
  renderAvatarView(username, prefs.avatarUrl || "");
}

async function logoutToHome() {
  const token = localStorage.getItem("vb_token") || "";
  try {
    await fetch("/api/auth/logout", {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
  } catch (_) {}
  localStorage.removeItem("vb_token");
  localStorage.removeItem("vb_user");
  window.location.href = "/";
}

async function initProfilePage() {
  const token = localStorage.getItem("vb_token") || "";
  let username = "guest";

  if (token) {
    try {
      const meRes = await fetch("/api/auth/me", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (meRes.ok) {
        const me = await meRes.json();
        username = me.username || "user";
      }
    } catch (_) {}
  }

  window._currentProfileUser = username;
  const prefs = loadSavedProfilePrefs(username);

  const nameInput = document.getElementById("customDisplayName");
  const bioInput = document.getElementById("customBioInput");
  if (nameInput && prefs.displayName) nameInput.value = prefs.displayName;
  if (bioInput && prefs.bio) bioInput.value = prefs.bio;

  applyProfilePrefsToUI(username, prefs);

  try {
    const [pinsRes, boardsRes] = await Promise.all([
      fetch("/api/pins?limit=60", { headers: token ? { Authorization: `Bearer ${token}` } : {} }),
      fetch("/api/boards", { headers: token ? { Authorization: `Bearer ${token}` } : {} }),
    ]);

    const pinsData = pinsRes.ok ? await pinsRes.json() : [];
    const boardsData = boardsRes.ok ? await boardsRes.json() : [];
    const items = Array.isArray(pinsData) ? pinsData : (pinsData.items || []);
    const boards = Array.isArray(boardsData) ? boardsData : (boardsData.boards || boardsData.items || []);

    const userItems = items.filter((p) => {
      if (!p.owner && !p.username) return true;
      return (p.owner || p.username) === username;
    });

    document.getElementById("statPinsCount").textContent = String(userItems.length || items.length);
    document.getElementById("statBoardsCount").textContent = String(boards.length);

    allProfileItems = userItems.length ? userItems : items;
    activeProfileCat = "all";
    renderProfileGallery();
  } catch (err) {
    console.warn("Profile load warning:", err);
  }
}

document.addEventListener("DOMContentLoaded", initProfilePage);

document.addEventListener("click", function(e) {
  const card = e.target.closest(".p-card");
  if (!card) return;
  const idx = Array.from(document.querySelectorAll("#profileGrid .p-card")).indexOf(card);
  const items = window._lastRenderedProfileItems || allProfileItems || [];
  if (idx >= 0 && items[idx] && typeof window.openPhotoStoryModal === "function") {
    window.openPhotoStoryModal(items[idx]);
  }
});
