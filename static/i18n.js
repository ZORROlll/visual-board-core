const I18N_DICT = {
  uk: {
    nav_home: "Головна",
    nav_my_pins: "Мої піни",
    nav_logout: "Вийти",
    search_placeholder: "Введіть запит (наприклад: кава, нічне місто, коти, космос)...",
    btn_search_text: "Знайти текстом",
    btn_search_img: "За картинкою",
    btn_choose_files: "Обрати зображення",
    no_files: "Файли не обрано",
    files_selected: "Обрано файлів:",
    board_opt: "Дошка (опц.)",
    location_opt: "Локація (опц.)",
    event_opt: "Подія (опц.)",
    route_opt: "Маршрут (опц.)",
    threads_2: "2 потоки",
    threads_4: "4 потоки",
    threads_8: "8 потоків",
    btn_upload_batch: "Завантажити пачку",
    tab_dynamic_boards: "Динамічні дошки",
    tab_analytics: "Аналітика",
    tab_duplicates: "Дублікати",
    tab_benchmark: "Бенчмарк потоків",
    all_boards: "Усі дошки",
    cat_all: "Усі піни",
    cat_food: "Кафе та їжа",
    cat_animals: "Тварини",
    cat_day_city: "Денне місто",
    cat_night_city: "Нічне місто",
    cat_nature: "Природа",
    empty_state: "За вашим запитом зображень не знайдено",
    upload_success: "Пачку успішно оброблено за"
  },
  en: {
    nav_home: "Home",
    nav_my_pins: "My Pins",
    nav_logout: "Log out",
    search_placeholder: "Enter query (e.g., coffee, night city, cats, space)...",
    btn_search_text: "Search by text",
    btn_search_img: "By image",
    btn_choose_files: "Choose images",
    no_files: "No files chosen",
    files_selected: "Files selected:",
    board_opt: "Board (opt.)",
    location_opt: "Location (opt.)",
    event_opt: "Event (opt.)",
    route_opt: "Route (opt.)",
    threads_2: "2 threads",
    threads_4: "4 threads",
    threads_8: "8 threads",
    btn_upload_batch: "Upload batch",
    tab_dynamic_boards: "Dynamic boards",
    tab_analytics: "Analytics",
    tab_duplicates: "Duplicates",
    tab_benchmark: "Thread benchmark",
    all_boards: "All boards",
    cat_all: "All pins",
    cat_food: "Cafe & Food",
    cat_animals: "Animals",
    cat_day_city: "Day City",
    cat_night_city: "Night City",
    cat_nature: "Nature",
    empty_state: "No images found for your query",
    upload_success: "Batch processed in"
  }
};

window.currentLang = localStorage.getItem("vb_lang") || "uk";

window.t = function (key) {
  const dict = I18N_DICT[window.currentLang] || I18N_DICT.uk;
  return dict[key] || key;
};

window.setLanguage = function (lang) {
  window.currentLang = lang === "en" ? "en" : "uk";
  localStorage.setItem("vb_lang", window.currentLang);
  document.documentElement.lang = window.currentLang;

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    el.textContent = window.t(key);
  });

  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.getAttribute("data-i18n-placeholder");
    el.placeholder = window.t(key);
  });

  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.lang === window.currentLang);
  });

  if (typeof window.rerenderCards === "function") {
    window.rerenderCards();
  }
};

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.addEventListener("click", () => window.setLanguage(btn.dataset.lang));
  });
  window.setLanguage(window.currentLang);
});
