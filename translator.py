from typing import Dict

QUERY_UA_TO_EN: Dict[str, str] = {
    "кава": "coffee cup cafe",
    "кафе": "cozy cafe interior coffee",
    "їжа": "food meal dish",
    "нічне місто": "night city lights skyscrapers",
    "денне місто": "daytime city architecture street",
    "місто": "city architecture urban street",
    "коти": "cute cat portrait",
    "кіт": "cat",
    "собака": "dog",
    "тварини": "animals pet",
    "космос": "outer space stars galaxy nebula",
    "природа": "nature landscape mountains forest",
    "гори": "mountains landscape",
    "море": "sea ocean beach",
    "робоче місце": "workspace desk laptop setup",
    "машина": "car sports car street",
}

CATEGORY_LABELS: Dict[str, Dict[str, str]] = {
    "uk": {
        "all": "Усі піни",
        "food": "Кафе та їжа",
        "animals": "Тварини",
        "day_city": "Денне місто",
        "night_city": "Нічне місто",
        "nature": "Природа",
        "space": "Космос",
    },
    "en": {
        "all": "All pins",
        "food": "Cafe & Food",
        "animals": "Animals",
        "day_city": "Day City",
        "night_city": "Night City",
        "nature": "Nature",
        "space": "Space",
    },
}


def normalize_clip_query(query: str) -> str:
    cleaned = query.strip().lower()
    if cleaned in QUERY_UA_TO_EN:
        return QUERY_UA_TO_EN[cleaned]
    return " ".join(QUERY_UA_TO_EN.get(w, w) for w in cleaned.split())


def get_category_label(category_key: str, lang: str = "uk") -> str:
    lang_code = "en" if lang == "en" else "uk"
    return CATEGORY_LABELS[lang_code].get(category_key, category_key)
