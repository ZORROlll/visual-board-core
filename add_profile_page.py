from pathlib import Path

# 1. Створюємо сторінку профілю templates/profile.html
Path("templates/profile.html").write_text(
    """<!DOCTYPE html>
<html lang="uk">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Visual Board — Профіль користувача</title>
<link rel="icon" href="data:," />
<link rel="stylesheet" href="/static/styles.css?v=13" />
<link rel="stylesheet" href="/static/auth.css" />
<style>
  .profile-wrap {
    max-width: 1200px;
    margin: 36px auto 64px;
    padding: 0 20px;
  }
  .profile-card {
    background: rgba(20, 14, 38, 0.78);
    border: 1px solid rgba(168, 85, 247, 0.35);
    border-radius: 22px;
    padding: 28px 32px;
    box-shadow: 0 16px 40px rgba(0, 0, 0, 0.45);
    backdrop-filter: blur(14px);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
    margin-bottom: 28px;
  }
  .profile-identity {
    display: flex;
    align-items: center;
    gap: 18px;
  }
  .profile-avatar {
    width: 68px;
    height: 68px;
    border-radius: 50%;
    background: linear-gradient(135deg, #9333ea, #06b6d4);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.7rem;
    font-weight: 700;
    color: #fff;
    box-shadow: 0 0 24px rgba(147, 51, 234, 0.45);
  }
  .profile-handle {
    font-size: 1.5rem;
    font-weight: 700;
    color: #f3e8ff;
    margin: 0 0 6px;
  }
  .profile-sub {
    color: #a79ec2;
    font-size: 0.92rem;
    margin: 0;
  }
  .profile-stats {
    display: flex;
    gap: 14px;
    flex-wrap: wrap;
  }
  .p-stat-box {
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(168, 85, 247, 0.25);
    border-radius: 14px;
    padding: 12px 18px;
    min-width: 110px;
    text-align: center;
  }
  .p-stat-num {
    display: block;
    font-size: 1.35rem;
    font-weight: 700;
    color: #d8b4fe;
  }
  .p-stat-lbl {
    font-size: 0.78rem;
    color: #9ca3af;
  }
  .profile-actions {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
  }
</style>
</head>
<body>
  <div id="langSwitchBar" class="lang-switch-bar" role="group" aria-label="Language switch">
    <button type="button" class="lang-btn active" data-lang="uk" onclick="window.setLanguage && window.setLanguage('uk')">UA</button>
    <button type="button" class="lang-btn" data-lang="en" onclick="window.setLanguage && window.setLanguage('en')">EN</button>
  </div>

  <div class="profile-wrap">
    <div class="profile-card">
      <div class="profile-identity">
        <div id="profileAvatar" class="profile-avatar">Z</div>
        <div>
          <h1 id="profileHandle" class="profile-handle">@user</h1>
          <p id="profileStatus" class="profile-sub">Активний акаунт у Visual Board</p>
        </div>
      </div>

      <div class="profile-stats">
        <div class="p-stat-box">
          <span id="statPinsCount" class="p-stat-num">0</span>
          <span class="p-stat-lbl">Пінів</span>
        </div>
        <div class="p-stat-box">
          <span id="statBoardsCount" class="p-stat-num">0</span>
          <span class="p-stat-lbl">Дошок</span>
        </div>
      </div>

      <div class="profile-actions">
        <a href="/" class="btn btn-primary" style="text-decoration:none;">← До дошки</a>
        <button type="button" class="btn btn-ghost" onclick="logoutToHome()">Вийти</button>
      </div>
    </div>

    <h2 style="color:#e9d5ff;font-size:1.15rem;margin-bottom:16px;">Збережені зображення профілю</h2>
    <div id="profileGrid" class="masonry"></div>
  </div>

  <script src="/static/i18n.js?v=2"></script>
  <script src="/static/profile.js?v=1"></script>
</body>
</html>
""",
    encoding="utf-8",
)

# 2. Створюємо логіку сторінки профілю static/profile.js
Path("static/profile.js").write_text(
    """async function logoutToHome() {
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

  const handleEl = document.getElementById("profileHandle");
  const avatarEl = document.getElementById("profileAvatar");
  const statusEl = document.getElementById("profileStatus");

  if (handleEl) handleEl.textContent = `@${username}`;
  if (avatarEl) avatarEl.textContent = (username[0] || "U").toUpperCase();
  if (statusEl) {
    statusEl.textContent = token
      ? "Авторизований профіль • Visual Board Vector Space"
      : "Гостьовий режим • увійдіть на головній для керування акаунтом";
  }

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

    const grid = document.getElementById("profileGrid");
    const listToShow = userItems.length ? userItems : items;
    if (grid) {
      grid.innerHTML = listToShow
        .map((p) => {
          const src = p.image_url || p.url || (p.filename ? `/uploads/${p.filename}` : "");
          const title = p.category || p.board || p.filename || "Pin";
          return `
            <div class="pin-card">
              ${src ? `<img src="${src}" alt="${title}" loading="lazy" />` : ""}
              <div class="pin-overlay">
                <span class="pin-badge">${title}</span>
              </div>
            </div>
          `;
        })
        .join("");
    }
  } catch (err) {
    console.warn("Profile load warning:", err);
  }
}

document.addEventListener("DOMContentLoaded", initProfilePage);
""",
    encoding="utf-8",
)

# 3. Додаємо маршрут /profile у main.py
main_path = Path("main.py")
main_code = main_path.read_text(encoding="utf-8", errors="replace")

route_snippet = """

@app.get("/profile", response_class=HTMLResponse)
def profile_page():
    return FileResponse("templates/profile.html")
"""

if "@app.get(\"/profile\"" not in main_code:
    anchor = '@app.get("/", response_class=HTMLResponse)'
    if anchor in main_code:
        main_code = main_code.replace(route_snippet.strip() + "\n\n" + anchor, anchor)
        # Вставляємо одразу після функції під "/"
        idx = main_code.find(anchor)
        next_def = main_code.find("\n@app.", idx + 1)
        if next_def != -1:
            main_code = main_code[:next_def] + "\n" + route_snippet + main_code[next_def:]
        else:
            main_code += route_snippet
    else:
        main_code += route_snippet
    main_path.write_text(main_code, encoding="utf-8")

# 4. Робимо пілюлю користувача (@zorro / .user-pill) клікабельною -> перехід на /profile
auth_path = Path("static/auth.js")
auth_code = auth_path.read_text(encoding="utf-8", errors="replace")
old_pill = '<span class="user-pill">@${currentUser.username}</span>'
new_pill = '<a href="/profile" class="user-pill" style="text-decoration:none;cursor:pointer;" title="Відкрити профіль">@${currentUser.username}</a>'
if old_pill in auth_code:
    auth_code = auth_code.replace(old_pill, new_pill, 1)
    auth_path.write_text(auth_code, encoding="utf-8")

print("OK: створено сторінку профілю /profile та прив'язано клік по @user")
