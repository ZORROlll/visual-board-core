from datetime import datetime, timezone
from pathlib import Path
from translator import normalize_clip_query
import gc
import logging
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from fastapi import FastAPI, File, UploadFile, Form, HTTPException, Header, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from PIL import Image
import numpy as np

import torch
import torch.nn as nn
from torchvision import transforms, models
import open_clip
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
from deep_translator import GoogleTranslator

from auth_2fa import router as auth_router, get_user_by_token

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("visual_board")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploaded_images")
SEARCH_TMP_DIR = os.path.join(BASE_DIR, "search_tmp")
QDRANT_DIR = os.path.join(BASE_DIR, "qdrant_storage")
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
MODEL_PATH = os.path.join(BASE_DIR, "best_model.pth")
COLLECTION_NAME = "visual_board_pins"

os.makedirs(TEMPLATES_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(SEARCH_TMP_DIR, exist_ok=True)
os.makedirs(QDRANT_DIR, exist_ok=True)

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

_clip_lock = threading.Lock()
_clip_model = None
_clip_preprocess = None
_clip_tokenizer = None


def get_clip():
    global _clip_model, _clip_preprocess, _clip_tokenizer
    if _clip_model is not None:
        return _clip_model, _clip_preprocess, _clip_tokenizer
    with _clip_lock:
        if _clip_model is None:
            try:
                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                model, _, preprocess = open_clip.create_model_and_transforms(
                    "ViT-B-32", pretrained="laion2b_s34b_b79k", device=device
                )
                model.eval()
                _clip_model = model
                _clip_preprocess = preprocess
                _clip_tokenizer = open_clip.get_tokenizer("ViT-B-32")
            except OSError as exc:
                logger.exception("OSError під час завантаження OpenCLIP (перевір файл підкачки Windows): %s", exc)
                raise HTTPException(
                    status_code=503,
                    detail=f"Не вистачає пам'яті або файлу підкачки Windows під час завантаження моделі: {exc}",
                )
            except Exception as exc:
                logger.exception("Не вдалося ініціалізувати OpenCLIP: %s", exc)
                raise HTTPException(
                    status_code=500,
                    detail=f"Помилка ініціалізації моделі пошуку: {exc}",
                )
    return _clip_model, _clip_preprocess, _clip_tokenizer


custom_model = None
custom_classes: List[str] = []
resnet_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
])

if os.path.exists(MODEL_PATH) and os.path.isdir(DATASET_DIR):
    dirs = sorted([
        d for d in os.listdir(DATASET_DIR)
        if os.path.isdir(os.path.join(DATASET_DIR, d))
    ])
    if len(dirs) >= 2:
        try:
            raw_state = torch.load(MODEL_PATH, map_location=device)
            state = (
                raw_state["model_state_dict"]
                if isinstance(raw_state, dict) and "model_state_dict" in raw_state
                else raw_state["state_dict"]
                if isinstance(raw_state, dict) and "state_dict" in raw_state
                else raw_state
            )
            m = models.resnet18(weights=None)
            m.fc = nn.Linear(m.fc.in_features, len(dirs))
            m.load_state_dict(state)
            m.to(device)
            m.eval()
            custom_model = m
            custom_classes = dirs
        except Exception as e:
            print(f"[!] Не вдалося завантажити best_model.pth: {e}")

qdrant = QdrantClient(path=QDRANT_DIR)
VECTOR_SIZE = 512

existing_collections = [c.name for c in qdrant.get_collections().collections]
if COLLECTION_NAME not in existing_collections:
    qdrant.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
    )

CATEGORY_LABELS = {
    "coffee": "Кафе та їжа",
    "cats": "Тварини",
    "day_city": "Денне місто",
    "night_city": "Нічне місто",
    "nature": "Природа",
}

ZERO_SHOT_PROMPTS = [
    ("coffee", ["coffee cup, cafe, espresso, latte, food, dessert"]),
    ("cats", ["cat, kitten, pet animal, furry animal"]),
    ("day_city", ["daytime city street, buildings in daylight, urban architecture"]),
    ("night_city", ["night city lights, neon street at night, night urban view"]),
    ("nature", ["forest, mountains, landscape, nature, trees, sky"]),
]

CANDIDATE_TAGS = [
    ("neon", "neon lights, glowing sign, cyberpunk"),
    ("minimal", "minimalist aesthetic, clean composition"),
    ("cozy", "cozy warm atmosphere, indoor comfort"),
    ("architecture", "buildings, street, urban facade"),
    ("night", "night time, dark sky, evening lights"),
    ("daylight", "bright daylight, sunny outdoors"),
    ("portrait", "close up, animal face, focused subject"),
]

SCENE_PROMPTS = [
    ("street", "city street, sidewalk, urban road, outdoor avenue"),
    ("cafe", "cafe interior, coffee shop, table, cozy indoor place"),
    ("nature", "forest, park, mountains, trees, lake, natural scenery"),
    ("architecture", "building facade, monument, square, historic or modern architecture"),
    ("indoor", "room, indoor space, hallway, home interior"),
]

MOOD_PROMPTS = [
    ("neon_night", "neon lights, night time, glowing signs, dark evening"),
    ("cozy_warm", "warm lighting, cozy atmosphere, soft golden tones"),
    ("bright_day", "sunny daylight, bright clear sky, daytime light"),
    ("calm_evening", "dusk, twilight, calm evening mood, soft shadows"),
]


class BoardUpdate(BaseModel):
    board: str = ""


def _normalize_vector(vec) -> List[float]:
    if isinstance(vec, dict):
        first = next(iter(vec.values()))
        return list(first)
    return list(vec)


def _cosine_sim(a: List[float], b: List[float]) -> float:
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    na = float(np.linalg.norm(va))
    nb = float(np.linalg.norm(vb))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(va, vb) / (na * nb))


def qdrant_vector_search(query_vector: List[float], limit: int = 24):
    vec_list = [float(x) for x in query_vector]
    if hasattr(qdrant, "query_points"):
        resp = qdrant.query_points(
            collection_name=COLLECTION_NAME,
            query=vec_list,
            limit=limit,
            with_payload=True,
        )
        return resp.points
    return qdrant.search(
        collection_name=COLLECTION_NAME,
        query_vector=vec_list,
        limit=limit,
        with_payload=True,
    )


def translate_to_en(text: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    try:
        translated = GoogleTranslator(source="auto", target="en").translate(cleaned)
        return (translated or cleaned).strip()
    except Exception as exc:
        logger.warning("Перекладач не відповів (%s), використовую оригінал: %s", exc, cleaned)
        return cleaned


def get_image_embedding(image_path: str) -> List[float]:
    clip_model, clip_preprocess, _ = get_clip()
    img = Image.open(image_path).convert("RGB")
    tensor = clip_preprocess(img).unsqueeze(0).to(device)
    with torch.no_grad():
        feat = clip_model.encode_image(tensor)
        feat = feat / feat.norm(dim=-1, keepdim=True)
    return feat[0].cpu().numpy().astype(np.float32).tolist()


def get_text_embedding(en_query: str) -> List[float]:
    clip_model, _, clip_tokenizer = get_clip()
    tokens = clip_tokenizer([en_query]).to(device)
    with torch.no_grad():
        feat = clip_model.encode_text(tokens)
        feat = feat / feat.norm(dim=-1, keepdim=True)
    return feat[0].cpu().numpy().astype(np.float32).tolist()


def extract_palette(image_path: str, colors_count: int = 4) -> List[str]:
    img = Image.open(image_path).convert("RGB").resize((96, 96))
    quant = img.quantize(colors=colors_count, method=Image.Quantize.MEDIANCUT).convert("RGB")
    arr = np.array(quant).reshape(-1, 3)
    unique, counts = np.unique(arr, axis=0, return_counts=True)
    order = np.argsort(-counts)
    hexes = []
    for idx in order[:colors_count]:
        r, g, b = [int(x) for x in unique[idx]]
        hexes.append(f"#{r:02x}{g:02x}{b:02x}")
    return hexes


def extract_tags(image_path: str, top_k: int = 3) -> List[str]:
    clip_model, clip_preprocess, clip_tokenizer = get_clip()
    img = Image.open(image_path).convert("RGB")
    img_tensor = clip_preprocess(img).unsqueeze(0).to(device)
    scored = []
    with torch.no_grad():
        img_feat = clip_model.encode_image(img_tensor)
        img_feat = img_feat / img_feat.norm(dim=-1, keepdim=True)
        for tag, prompt in CANDIDATE_TAGS:
            tokens = clip_tokenizer([prompt]).to(device)
            txt_feat = clip_model.encode_text(tokens)
            txt_feat = txt_feat / txt_feat.norm(dim=-1, keepdim=True)
            sim = float((img_feat @ txt_feat.T).squeeze().item())
            scored.append((sim, tag))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [t for _, t in scored[:top_k]]


def _top_prompt_match(image_path: str, candidates: List[tuple[str, str]]) -> str:
    clip_model, clip_preprocess, clip_tokenizer = get_clip()
    img = Image.open(image_path).convert("RGB")
    img_tensor = clip_preprocess(img).unsqueeze(0).to(device)
    best_key = candidates[0][0]
    best_score = -999.0
    with torch.no_grad():
        img_feat = clip_model.encode_image(img_tensor)
        img_feat = img_feat / img_feat.norm(dim=-1, keepdim=True)
        for key, prompt in candidates:
            tokens = clip_tokenizer([prompt]).to(device)
            txt_feat = clip_model.encode_text(tokens)
            txt_feat = txt_feat / txt_feat.norm(dim=-1, keepdim=True)
            sim = float((img_feat @ txt_feat.T).squeeze().item())
            if sim > best_score:
                best_score = sim
                best_key = key
    return best_key


def extract_scene_and_mood(image_path: str) -> tuple[str, str]:
    scene = _top_prompt_match(image_path, SCENE_PROMPTS)
    mood = _top_prompt_match(image_path, MOOD_PROMPTS)
    return scene, mood


def classify_image(image_path: str) -> tuple[str, str, float]:
    img = Image.open(image_path).convert("RGB")

    if custom_model is not None and custom_classes:
        tensor = resnet_transform(img).unsqueeze(0).to(device)
        with torch.no_grad():
            logits = custom_model(tensor)[0]
            probs = torch.softmax(logits, dim=0)
            conf, idx = torch.max(probs, 0)
        key = custom_classes[idx.item()]
        label = CATEGORY_LABELS.get(key, key.replace("_", " ").capitalize())
        return key, label, float(conf.item())

    clip_model, clip_preprocess, clip_tokenizer = get_clip()
    img_tensor = clip_preprocess(img).unsqueeze(0).to(device)
    with torch.no_grad():
        img_feat = clip_model.encode_image(img_tensor)
        img_feat = img_feat / img_feat.norm(dim=-1, keepdim=True)

        best_key = "nature"
        best_score = -1.0

        for key, prompts in ZERO_SHOT_PROMPTS:
            text_tokens = clip_tokenizer(prompts).to(device)
            text_feat = clip_model.encode_text(text_tokens)
            text_feat = text_feat / text_feat.norm(dim=-1, keepdim=True)
            sims = (img_feat @ text_feat.T).squeeze(0)
            score = float(sims.max().item())
            if score > best_score:
                best_score = score
                best_key = key

    return best_key, CATEGORY_LABELS.get(best_key, "Загальне"), max(0.0, min(1.0, best_score))


def process_single_upload(
    raw_bytes: bytes,
    filename: str,
    board: str = "",
    owner: str = "",
    location: str = "",
    event: str = "",
    route: str = "",
    route_step: Optional[int] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    location_name: str = "",
    bio: str = "",
    captured_at: str = "",
) -> dict:
    ext = os.path.splitext(filename or "image.jpg")[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
        ext = ".jpg"

    point_id = str(uuid.uuid4())
    saved_name = f"{point_id}{ext}"
    saved_path = os.path.join(UPLOAD_DIR, saved_name)

    with open(saved_path, "wb") as f:
        f.write(raw_bytes)

    vec = get_image_embedding(saved_path)
    cat_key, cat_label, conf = classify_image(saved_path)
    palette = extract_palette(saved_path, colors_count=4)
    tags = extract_tags(saved_path, top_k=3)
    scene, mood = extract_scene_and_mood(saved_path)

    payload = {
        "filename": saved_name,
        "original_name": filename,
        "url": f"/uploads/{saved_name}",
        "category": cat_key,
        "category_label": cat_label,
        "confidence": round(conf * 100, 1),
        "palette": palette,
        "tags": tags,
        "scene": scene,
        "mood": mood,
        "location": (location or "").strip(),
        "event": (event or "").strip(),
        "route": (route or "").strip(),
        "route_step": route_step,
        "board": (board or "").strip(),
        "owner": (owner or "").strip(),
    }

    qdrant.upsert(
        collection_name=COLLECTION_NAME,
        points=[PointStruct(id=point_id, vector=vec, payload=payload)],
    )
    return {"id": point_id, **payload}


app = FastAPI(title="Visual Board — Deep Learning Visual Search")
app.include_router(auth_router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/search_tmp", StaticFiles(directory=SEARCH_TMP_DIR), name="search_tmp")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/", response_class=HTMLResponse)
def index():
    model_status = (
        f"ResNet-18 ({len(custom_classes)} класів)" if custom_model is not None else "OpenCLIP ViT-B-32 (Lazy Zero-Shot)"
    )
    html_path = os.path.join(TEMPLATES_DIR, "index.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return f.read().replace("__MODEL_STATUS__", model_status)




@app.get("/api/pins")
def get_pins(
    category: Optional[str] = None,
    board: Optional[str] = None,
    owner: Optional[str] = None,
    limit: int = 80,
):
    conditions = []
    if category and category != "all":
        conditions.append(FieldCondition(key="category", match=MatchValue(value=category)))
    if board and board != "all":
        conditions.append(FieldCondition(key="board", match=MatchValue(value=board)))
    if owner:
        conditions.append(FieldCondition(key="owner", match=MatchValue(value=owner)))
    scroll_filter = Filter(must=conditions) if conditions else None

    points, _ = qdrant.scroll(
        collection_name=COLLECTION_NAME,
        scroll_filter=scroll_filter,
        limit=limit,
        with_payload=True,
        with_vectors=False,
    )
    items = [{"id": str(p.id), **(p.payload or {})} for p in points]
    return {"items": items}


@app.get("/api/boards")
def list_boards():
    points, _ = qdrant.scroll(
        collection_name=COLLECTION_NAME,
        limit=200,
        with_payload=True,
        with_vectors=False,
    )
    boards = sorted({
        (p.payload or {}).get("board", "").strip()
        for p in points
        if (p.payload or {}).get("board", "").strip()
    })
    return {"boards": boards}


@app.get("/api/dynamic-boards")
def dynamic_boards(sim_threshold: float = 0.78, limit: int = 200):
    points, _ = qdrant.scroll(
        collection_name=COLLECTION_NAME,
        limit=limit,
        with_payload=True,
        with_vectors=True,
    )
    records = []
    for p in points:
        pl = dict(p.payload or {})
        pl["id"] = str(p.id)
        pl["_vec"] = _normalize_vector(p.vector) if p.vector is not None else None
        records.append(pl)

    boards_out = []

    grouped_meta = {}
    for item in records:
        if item.get("route"):
            key = f"route::{item['route']}"
            title = f"Маршрут: {item['route']}"
            btype = "route"
        elif item.get("event"):
            key = f"event::{item['event']}"
            title = f"Подія: {item['event']}"
            btype = "event"
        elif item.get("location"):
            key = f"location::{item['location']}"
            title = f"Локація: {item['location']}"
            btype = "location"
        else:
            continue
        grouped_meta.setdefault(key, {"title": title, "type": btype, "items": []})["items"].append(item)

    for grp in grouped_meta.values():
        grp_items = sorted(
            grp["items"],
            key=lambda x: (x.get("route_step") is None, x.get("route_step") or 0),
        )
        clean_items = [{k: v for k, v in it.items() if k != "_vec"} for it in grp_items]
        boards_out.append({
            "type": grp["type"],
            "title": grp["title"],
            "count": len(clean_items),
            "items": clean_items,
        })

    vec_items = [it for it in records if it.get("_vec") is not None]
    used_ids = set()
    cluster_idx = 1
    for i, seed in enumerate(vec_items):
        if seed["id"] in used_ids:
            continue
        cluster = [seed]
        sims = []
        for j in range(i + 1, len(vec_items)):
            cand = vec_items[j]
            if cand["id"] in used_ids:
                continue
            s = _cosine_sim(seed["_vec"], cand["_vec"])
            if s >= sim_threshold:
                cluster.append(cand)
                sims.append(s)
        if len(cluster) >= 2:
            for c in cluster:
                used_ids.add(c["id"])
            avg_sim = round((sum(sims) / len(sims)) * 100, 1) if sims else 100.0
            mood_lbl = seed.get("mood") or seed.get("category_label") or "Візуальний кластер"
            boards_out.append({
                "type": "visual_cluster",
                "title": f"Схожий вайб #{cluster_idx} ({mood_lbl})",
                "avg_similarity": avg_sim,
                "count": len(cluster),
                "items": [{k: v for k, v in c.items() if k != "_vec"} for c in cluster],
            })
            cluster_idx += 1

    return {"boards": boards_out}


@app.patch("/api/pins/{pin_id}/board")
def update_pin_board(pin_id: str, body: BoardUpdate):
    recs = qdrant.retrieve(collection_name=COLLECTION_NAME, ids=[pin_id], with_payload=True)
    if not recs:
        raise HTTPException(status_code=404, detail="Пін не знайдено")
    qdrant.set_payload(
        collection_name=COLLECTION_NAME,
        payload={"board": body.board.strip()},
        points=[pin_id],
    )
    return {"id": pin_id, "board": body.board.strip()}


@app.get("/api/analytics")
def analytics():
    points, _ = qdrant.scroll(
        collection_name=COLLECTION_NAME,
        limit=500,
        with_payload=True,
        with_vectors=False,
    )
    confs = []
    by_cat = {}
    for p in points:
        pl = p.payload or {}
        if "confidence" in pl:
            confs.append(float(pl["confidence"]))
        lbl = pl.get("category_label") or pl.get("category") or "Інше"
        by_cat[lbl] = by_cat.get(lbl, 0) + 1
    avg_conf = round(sum(confs) / len(confs), 1) if confs else 0.0
    return {
        "total_pins": len(points),
        "avg_confidence": avg_conf,
        "by_category": by_cat,
    }


@app.get("/api/duplicates")
def duplicates(threshold: float = 0.92):
    try:
        points, _ = qdrant.scroll(
            collection_name=COLLECTION_NAME,
            limit=150,
            with_payload=True,
            with_vectors=True,
        )
        pairs = []
        seen_pairs = set()
        for p in points:
            if p.vector is None:
                continue
            vec = _normalize_vector(p.vector)
            hits = qdrant_vector_search(vec, limit=5)
            for h in hits:
                if str(h.id) == str(p.id):
                    continue
                if float(h.score) >= threshold:
                    key = tuple(sorted([str(p.id), str(h.id)]))
                    if key in seen_pairs:
                        continue
                    seen_pairs.add(key)
                    pl_a = p.payload or {}
                    pl_b = h.payload or {}
                    pairs.append({
                        "similarity": float(h.score),
                        "a": {"id": str(p.id), "url": pl_a.get("url", "")},
                        "b": {"id": str(h.id), "url": pl_b.get("url", "")},
                    })
        return {"pairs": pairs}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Помилка у duplicates: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/upload-batch")
async def upload_batch(
    files: List[UploadFile] = File(...),
    workers: int = Form(4),
    board: str = Form(""),
    location: str = Form(""),
    event: str = Form(""),
    route: str = Form(""),
    lat: Optional[float] = Form(None),
    lon: Optional[float] = Form(None),
    location_name: str = Form(""),
    bio: str = Form(""),
    captured_at: str = Form(""),
    authorization: Optional[str] = Header(default=None),
):
    if not files:
        raise HTTPException(status_code=400, detail="Файли не передані")

    owner = get_user_by_token(authorization) or ""
    safe_workers = max(1, min(16, int(workers)))
    effective_location = (location or "").strip() or (location_name or "").strip()
    effective_captured_at = (captured_at or "").strip() or datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    raw_items = []
    for idx, f in enumerate(files, start=1):
        content = await f.read()
        step = idx if (route or "").strip() else None
        raw_items.append((content, f.filename or "image.jpg", step))

    t_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=safe_workers) as pool:
        futures = [
            pool.submit(
                process_single_upload,
                b,
                name,
                board,
                owner,
                effective_location,
                event,
                route,
                step,
                lat,
                lon,
                location_name,
                bio,
                effective_captured_at,
            )
            for b, name, step in raw_items
        ]
        results = [fut.result() for fut in futures]
    elapsed = round(time.perf_counter() - t_start, 3)

    return {
        "count": len(results),
        "elapsed_sec": elapsed,
        "workers": safe_workers,
        "items": results,
    }


@app.get("/api/search/text")
def search_text(q: str, limit: int = 24):
    if not q or not q.strip():
        return get_pins(limit=limit)
    try:
        en_q = translate_to_en(normalize_clip_query(q))
        vec = get_text_embedding(en_q)
        hits = qdrant_vector_search(vec, limit=limit)
        items = [{"id": str(h.id), "score": float(h.score), **(h.payload or {})} for h in hits]
        return {"query": q, "translated": en_q, "items": items}
    except HTTPException:
        raise
    except OSError as exc:
        logger.exception("OSError у search_text: %s", exc)
        raise HTTPException(status_code=503, detail=f"Помилка пам'яті/файлу підкачки: {exc}")
    except Exception as exc:
        logger.exception("Помилка у search_text: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/search/image")
async def search_image(file: UploadFile = File(...), limit: int = 24):
    ext = os.path.splitext(file.filename or "query.jpg")[1].lower() or ".jpg"
    tmp_path = os.path.join(SEARCH_TMP_DIR, f"{uuid.uuid4()}{ext}")
    with open(tmp_path, "wb") as f:
        f.write(await file.read())
    try:
        vec = get_image_embedding(tmp_path)
        hits = qdrant_vector_search(vec, limit=limit)
        items = [{"id": str(h.id), "score": float(h.score), **(h.payload or {})} for h in hits]
        return {"items": items}
    except HTTPException:
        raise
    except OSError as exc:
        logger.exception("OSError у search_image: %s", exc)
        raise HTTPException(status_code=503, detail=f"Помилка пам'яті/файлу підкачки: {exc}")
    except Exception as exc:
        logger.exception("Помилка у search_image: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.get("/api/similar/{pin_id}")
def similar_pins(pin_id: str, limit: int = 24):
    recs = qdrant.retrieve(
        collection_name=COLLECTION_NAME,
        ids=[pin_id],
        with_vectors=True,
    )
    if not recs or recs[0].vector is None:
        raise HTTPException(status_code=404, detail="Пін не знайдено")
    try:
        vec = _normalize_vector(recs[0].vector)
        hits = qdrant_vector_search(vec, limit=limit)
        items = [{"id": str(h.id), "score": float(h.score), **(h.payload or {})} for h in hits]
        return {"items": items}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Помилка у similar_pins: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.delete("/api/pins/{pin_id}")
def delete_pin(pin_id: str):
    recs = qdrant.retrieve(
        collection_name=COLLECTION_NAME,
        ids=[pin_id],
        with_payload=True,
    )
    if not recs:
        raise HTTPException(status_code=404, detail="Пін не знайдено")
    fname = (recs[0].payload or {}).get("filename")
    qdrant.delete(collection_name=COLLECTION_NAME, points_selector=[pin_id])
    if fname:
        fpath = os.path.join(UPLOAD_DIR, fname)
        if os.path.exists(fpath):
            os.remove(fpath)
    return {"deleted": pin_id}

@app.get("/profile", response_class=HTMLResponse)
def profile_page():
    html_file = Path("templates/profile.html")
    if not html_file.exists():
        return HTMLResponse("<h2>templates/profile.html не знайдено</h2>", status_code=404)
    return HTMLResponse(content=html_file.read_text(encoding="utf-8"), status_code=200)


@app.post("/api/profile/avatar")
async def upload_profile_avatar(file: UploadFile = File(...)):
    avatars_dir = Path("uploads/avatars")
    avatars_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(file.filename or "avatar.png").suffix.lower() or ".png"
    target = avatars_dir / f"user_avatar{ext}"
    target.write_bytes(await file.read())
    return {"avatar_url": f"/uploads/avatars/{target.name}"}


@app.get("/api/geocode")
def api_geocode(q: str = "", lang: str = "uk"):
    query = (q or "").strip()
    if not query:
        return {"found": False, "error": "Empty query"}
    import json, re, urllib.parse, urllib.request
    use_lang = "en" if str(lang).lower().startswith("en") else "uk"
    headers = {"User-Agent": "VisualBoardCoursework/1.0 (Lviv)"}

    def try_one(term: str):
        term = (term or "").strip()
        if len(term) < 2:
            return None
        try:
            url = f"https://nominatim.openstreetmap.org/search?format=json&limit=1&accept-language={use_lang}&q={urllib.parse.quote(term)}"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            if isinstance(data, list) and len(data) > 0:
                lat = float(data[0]["lat"])
                lon = float(data[0]["lon"])
                parts = [p.strip() for p in str(data[0].get("display_name") or term).split(",") if p.strip()]
                short_name = ", ".join(parts[:3]) or term
                return {"found": True, "lat": lat, "lon": lon, "name": short_name, "matched": term}
        except Exception:
            pass
        try:
            p_lang = "en" if use_lang == "en" else "default"
            url = f"https://photon.komoot.io/api/?limit=1&lang={p_lang}&q={urllib.parse.quote(term)}"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                pdata = json.loads(resp.read().decode("utf-8", errors="replace"))
            feats = pdata.get("features") if isinstance(pdata, dict) else None
            if isinstance(feats, list) and len(feats) > 0:
                coords = (feats[0].get("geometry") or {}).get("coordinates") or []
                if len(coords) >= 2:
                    lon = float(coords[0])
                    lat = float(coords[1])
                    props = feats[0].get("properties") or {}
                    short_name = ", ".join([str(x).strip() for x in [props.get("name"), props.get("city"), props.get("country")] if x]) or term
                    return {"found": True, "lat": lat, "lon": lon, "name": short_name, "matched": term}
        except Exception:
            pass
        return None

    candidates = [query]
    for part in reversed([w.strip() for w in re.split(r"[,\s]+", query) if len(w.strip()) >= 2]):
        if part.lower() not in [c.lower() for c in candidates]:
            candidates.append(part)

    for cand in candidates:
        hit = try_one(cand)
        if hit:
            return hit

    return {"found": False, "error": "Not found"}


from pydantic import BaseModel as _BaseModel2FA


class _2faCodePayload(_BaseModel2FA):
    username: str = ""
    password: str = ""
    code: str = ""
    secret: str = ""


_PENDING_2FA_SECRETS: dict = {}


def _resolve_2fa_user(username: str, authorization: Optional[str] = None) -> str:
    u = (username or "").strip()
    if u:
        return u
    token_user = get_user_by_token(authorization) if "get_user_by_token" in globals() else None
    return (token_user or "zorro").strip()


@app.post("/api/auth/2fa/setup")
def api_2fa_setup(payload: _2faCodePayload, authorization: Optional[str] = Header(default=None)):
    user = _resolve_2fa_user(payload.username, authorization)
    secret = generate_totp_secret()
    uri = build_otpauth_uri(user, secret, issuer="Visual Board")
    qr_data_url = make_qr_data_url(uri)
    _PENDING_2FA_SECRETS[user] = secret
    return {
        "ok": True,
        "username": user,
        "secret": secret,
        "otpauth_uri": uri,
        "qr_data_url": qr_data_url,
    }


@app.post("/api/auth/2fa/enable")
def api_2fa_enable(payload: _2faCodePayload, authorization: Optional[str] = Header(default=None)):
    user = _resolve_2fa_user(payload.username, authorization)
    secret = (payload.secret or _PENDING_2FA_SECRETS.get(user) or "").strip()
    if not secret:
        raise HTTPException(status_code=400, detail="Спочатку згенеруйте 2FA-секрет")
    if not verify_totp_code(secret, payload.code, valid_window=1):
        raise HTTPException(status_code=400, detail="Невірний 6-значний код підтвердження 2FA")
    _PENDING_2FA_SECRETS[user] = secret
    return {"ok": True, "username": user, "enabled": True, "secret": secret}


@app.post("/api/auth/2fa/verify")
def api_2fa_verify(payload: _2faCodePayload, authorization: Optional[str] = Header(default=None)):
    user = _resolve_2fa_user(payload.username, authorization)
    secret = (payload.secret or _PENDING_2FA_SECRETS.get(user) or "").strip()
    if not secret:
        return {"ok": True, "verified": True, "username": user, "two_factor_required": False}
    if not verify_totp_code(secret, payload.code, valid_window=1):
        raise HTTPException(status_code=401, detail="Невірний або прострочений 6-значний 2FA-код")
    return {"ok": True, "verified": True, "username": user}
