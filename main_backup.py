import os
import shutil
import uuid
from typing import List
import numpy as np
from PIL import Image
import torch
import open_clip
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
from deep_translator import GoogleTranslator

app = FastAPI(title="Visual Board API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "./uploaded_images"
SEARCH_TMP_DIR = "./search_tmp"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(SEARCH_TMP_DIR, exist_ok=True)

app.mount("/images", StaticFiles(directory=UPLOAD_DIR), name="images")

# 1. Сховище Qdrant
qdrant = QdrantClient(path="./qdrant_storage")
COLLECTION_NAME = "visual_pins"

if not qdrant.collection_exists(COLLECTION_NAME):
    qdrant.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=512, distance=Distance.COSINE),
    )

# 2. Модель OpenCLIP
device = "cuda" if torch.cuda.is_available() else "cpu"
model, _, preprocess = open_clip.create_model_and_transforms('ViT-B-32', pretrained='laion2b_s34b_b79k')
tokenizer = open_clip.get_tokenizer('ViT-B-32')
model.to(device)
model.eval()

# Промпти для класифікації
SCENE_PROMPTS = {
    "☕ Кафе та їжа": "a photo of coffee cup, food, cafe, dessert",
    "🐾 Тварини": "a photo of a cat, dog, cute animal",
    "🏙️ Денне місто": "daylight city street, buildings, urban daylight view",
    "🌃 Нічне місто": "night street with neon lights, dark city street",
    "🌿 Природа": "nature scenery, landscape, forest, green park"
}

category_names = list(SCENE_PROMPTS.keys())
category_tokens = tokenizer(list(SCENE_PROMPTS.values())).to(device)

with torch.no_grad():
    category_weights = model.encode_text(category_tokens)
    category_weights /= category_weights.norm(dim=-1, keepdim=True)

# Отримання вектору зображення
def extract_image_embedding(image_path: str) -> list[float]:
    image = preprocess(Image.open(image_path)).unsqueeze(0).to(device)
    with torch.no_grad():
        feat = model.encode_image(image)
        feat /= feat.norm(dim=-1, keepdim=True)
    return feat.cpu().numpy()[0].tolist()

# Визначення категорії
def classify_scene(vector_list: list[float]) -> str:
    v = torch.tensor(vector_list).unsqueeze(0).to(device)
    sims = torch.matmul(v, category_weights.T).squeeze(0)
    best_idx = torch.argmax(sims).item()
    return category_names[best_idx]

# Отримання вектору з тексту з автоперекладом на англійську
def extract_text_embedding(text: str) -> list[float]:
    try:
        # Перекладаємо на англійську для 100% точності розуміння моделлю
        translated = GoogleTranslator(source='auto', target='en').translate(text)
    except Exception:
        translated = text
        
    tokens = tokenizer([translated]).to(device)
    with torch.no_grad():
        feat = model.encode_text(tokens)
        feat /= feat.norm(dim=-1, keepdim=True)
    return feat.cpu().numpy()[0].tolist()


# 3. Інтерфейс
@app.get("/", response_class=HTMLResponse)
async def home():
    return """
    <!DOCTYPE html>
    <html lang="uk">
    <head>
        <meta charset="UTF-8">
        <title>Visual Board — AI Image Discovery</title>
        <style>
            * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
            body { background: #f8f9fa; color: #111; padding: 24px; }
            .header { text-align: center; margin-bottom: 24px; }
            .header h1 { font-size: 28px; font-weight: 800; }
            .header p { color: #767676; font-size: 14px; margin-top: 4px; }

            .controls-card {
                max-width: 880px;
                margin: 0 auto 20px;
                background: white;
                padding: 20px;
                border-radius: 20px;
                box-shadow: 0 4px 16px rgba(0,0,0,0.06);
                display: flex;
                flex-direction: column;
                gap: 16px;
            }

            .search-row { display: flex; gap: 10px; align-items: center; }
            input[type="text"] {
                flex: 1;
                padding: 12px 18px;
                border: 1px solid #e0e0e0;
                border-radius: 24px;
                font-size: 15px;
                outline: none;
                background: #efefef;
            }
            input[type="text"]:focus { background: white; border-color: #111; }

            .btn {
                padding: 11px 20px;
                border: none;
                border-radius: 24px;
                font-size: 14px;
                font-weight: 700;
                cursor: pointer;
                transition: transform 0.1s, opacity 0.2s;
            }
            .btn:active { transform: scale(0.97); }
            .btn-red { background: #e60023; color: white; }
            .btn-dark { background: #111; color: white; }
            .btn-gray { background: #efefef; color: #111; }

            .upload-row {
                display: flex;
                align-items: center;
                justify-content: space-between;
                border-top: 1px solid #eee;
                padding-top: 14px;
                font-size: 13px;
                color: #555;
            }

            .categories-bar {
                max-width: 880px;
                margin: 0 auto 24px;
                display: flex;
                gap: 8px;
                overflow-x: auto;
                padding-bottom: 6px;
            }
            .tag-btn {
                padding: 8px 16px;
                background: #e9e9e9;
                border-radius: 18px;
                border: none;
                font-size: 13px;
                font-weight: 600;
                cursor: pointer;
                white-space: nowrap;
            }
            .tag-btn.active, .tag-btn:hover { background: #111; color: white; }

            .grid {
                column-count: 4;
                column-gap: 16px;
                max-width: 1280px;
                margin: 0 auto;
            }
            @media (max-width: 1024px) { .grid { column-count: 3; } }
            @media (max-width: 700px) { .grid { column-count: 2; } }

            .card {
                background: white;
                border-radius: 16px;
                overflow: hidden;
                margin-bottom: 16px;
                break-inside: avoid;
                box-shadow: 0 2px 6px rgba(0,0,0,0.05);
                position: relative;
                transition: transform 0.2s;
            }
            .card:hover { transform: translateY(-4px); }
            .card img { width: 100%; display: block; object-fit: cover; }
            
            .card-badge {
                position: absolute;
                top: 10px;
                left: 10px;
                background: rgba(0,0,0,0.7);
                color: white;
                padding: 4px 10px;
                border-radius: 12px;
                font-size: 11px;
                backdrop-filter: blur(4px);
            }
            .card-score {
                position: absolute;
                top: 10px;
                right: 10px;
                background: #00875a;
                color: white;
                padding: 4px 8px;
                border-radius: 10px;
                font-size: 11px;
                font-weight: 700;
            }

            .card-info { padding: 12px; }
            .twin-btn {
                width: 100%;
                background: #efefef;
                border: none;
                padding: 9px;
                font-size: 12px;
                font-weight: 600;
                border-radius: 10px;
                cursor: pointer;
            }
            .twin-btn:hover { background: #e2e2e2; }

            #searchPreview {
                display: none;
                align-items: center;
                gap: 12px;
                padding: 8px 12px;
                background: #f0f0f2;
                border-radius: 12px;
                font-size: 13px;
            }
            #searchPreview img { width: 44px; height: 44px; border-radius: 8px; object-fit: cover; }
        </style>
    </head>
    <body>
        <div class="header">
            <h1>Visual Board</h1>
            <p>Паралельна класифікація сцен та векторний пошук за візуальним контекстом</p>
        </div>

        <div class="controls-card">
            <div class="search-row">
                <input type="text" id="queryInput" placeholder="Введіть запит (наприклад: кава, нічне місто, рудий кіт)..." onkeydown="if(event.key==='Enter') searchByText()">
                <button class="btn btn-red" onclick="searchByText()">Знайти текстом</button>
                
                <input type="file" id="imageSearchInput" accept="image/*" style="display: none;" onchange="searchByImageUpload()">
                <button class="btn btn-dark" onclick="document.getElementById('imageSearchInput').click()">🖼️ За картинкою</button>
            </div>

            <div id="searchPreview">
                <img id="previewImg" src="">
                <span id="previewText">Пошук за завантаженим зображенням:</span>
                <button class="btn btn-gray" style="padding: 4px 10px; font-size: 11px;" onclick="resetSearch()">Скинути пошук</button>
            </div>

            <div class="upload-row">
                <div>
                    <strong>Додати зображення в базу: </strong>
                    <input type="file" id="batchUploadInput" multiple accept="image/*">
                </div>
                <button class="btn btn-gray" onclick="uploadBatch()">Завантажити пачку</button>
            </div>
            <div id="statusText" style="font-size: 12px; color: #888;"></div>
        </div>

        <div class="categories-bar">
            <button class="tag-btn active" onclick="filterByCategory('all', this)">Всі піни</button>
            <button class="tag-btn" onclick="filterByCategory('☕ Кафе та їжа', this)">☕ Кафе та їжа</button>
            <button class="tag-btn" onclick="filterByCategory('🐾 Тварини', this)">🐾 Тварини</button>
            <button class="tag-btn" onclick="filterByCategory('🏙️ Денне місто', this)">🏙️ Денне місто</button>
            <button class="tag-btn" onclick="filterByCategory('🌃 Нічне місто', this)">🌃 Нічне місто</button>
            <button class="tag-btn" onclick="filterByCategory('🌿 Природа', this)">🌿 Природа</button>
        </div>

        <div class="grid" id="galleryGrid"></div>

        <script>
            let currentFilter = 'all';

            function renderCards(items) {
                const grid = document.getElementById('galleryGrid');
                grid.innerHTML = '';
                if (!items || !items.length) {
                    grid.innerHTML = '<p style="text-align: center; width: 100%; color: #888; grid-column: 1/-1;">Зображень не знайдено.</p>';
                    return;
                }
                items.forEach(item => {
                    const card = document.createElement('div');
                    card.className = 'card';
                    card.innerHTML = `
                        <img src="/images/${item.filename}" alt="${item.category}">
                        <div class="card-badge">${item.category || 'Загальне'}</div>
                        ${item.score ? `<div class="card-score">${(item.score * 100).toFixed(1)}%</div>` : ''}
                        <div class="card-info">
                            <button class="twin-btn" onclick="findTwin('${item.id}')">Знайти схожі в базі</button>
                        </div>
                    `;
                    grid.appendChild(card);
                });
            }

            async function uploadBatch() {
                const input = document.getElementById('batchUploadInput');
                const status = document.getElementById('statusText');
                if (!input.files.length) { alert('Виберіть файли!'); return; }

                const formData = new FormData();
                for (let file of input.files) {
                    formData.append('files', file);
                }
                status.innerText = 'Класифікація та збереження векторів у Qdrant...';
                const res = await fetch('/upload', { method: 'POST', body: formData });
                const data = await res.json();
                status.innerText = `Успішно додано ${data.count} фото!`;
                filterByCategory(currentFilter);
            }

            async function searchByText() {
                const query = document.getElementById('queryInput').value;
                if (!query) { filterByCategory('all'); return; }

                document.getElementById('searchPreview').style.display = 'none';
                const formData = new FormData();
                formData.append('query', query);
                const res = await fetch('/search/text', { method: 'POST', body: formData });
                const data = await res.json();
                renderCards(data.results);
            }

            // Пошук за будь-якою завантаженою картинкою
            async function searchByImageUpload() {
                const input = document.getElementById('imageSearchInput');
                if (!input.files.length) return;

                const file = input.files[0];
                const preview = document.getElementById('searchPreview');
                const previewImg = document.getElementById('previewImg');
                previewImg.src = URL.createObjectURL(file);
                preview.style.display = 'flex';

                const formData = new FormData();
                formData.append('file', file);
                
                const res = await fetch('/search/by-image', { method: 'POST', body: formData });
                const data = await res.json();
                renderCards(data.results);
            }

            async function findTwin(id) {
                const res = await fetch(`/search/similar/${id}`);
                const data = await res.json();
                renderCards(data.results);
            }

            async function filterByCategory(cat, btnElement) {
                currentFilter = cat;
                if (btnElement) {
                    document.querySelectorAll('.tag-btn').forEach(b => b.classList.remove('active'));
                    btnElement.classList.add('active');
                }

                const res = await fetch(`/pins?category=${encodeURIComponent(cat)}`);
                const data = await res.json();
                renderCards(data.pins);
            }

            function resetSearch() {
                document.getElementById('searchPreview').style.display = 'none';
                document.getElementById('imageSearchInput').value = '';
                document.getElementById('queryInput').value = '';
                filterByCategory('all');
            }

            filterByCategory('all');
        </script>
    </body>
    </html>
    """


# 4. Завантаження з Zero-Shot класифікацією
@app.post("/upload")
async def upload_images(files: List[UploadFile] = File(...)):
    points = []
    response_items = []
    
    for file in files:
        point_id = str(uuid.uuid4())
        file_ext = os.path.splitext(file.filename)[1]
        unique_filename = f"{point_id}{file_ext}"
        saved_path = os.path.join(UPLOAD_DIR, unique_filename)
        
        with open(saved_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        vector = extract_image_embedding(saved_path)
        category = classify_scene(vector)
        
        points.append(PointStruct(
            id=point_id,
            vector=vector,
            payload={
                "filename": unique_filename,
                "original_name": file.filename,
                "category": category
            }
        ))
        response_items.append({"id": point_id, "filename": unique_filename, "category": category})
        
    if points:
        qdrant.upsert(collection_name=COLLECTION_NAME, points=points)
        
    return {"status": "success", "count": len(points), "items": response_items}


# 5. Отримання пінів з фільтром за категорією
@app.get("/pins")
async def get_pins(category: str = "all", limit: int = 50):
    query_filter = None
    if category != "all":
        query_filter = Filter(
            must=[FieldCondition(key="category", match=MatchValue(value=category))]
        )
        
    records, _ = qdrant.scroll(
        collection_name=COLLECTION_NAME,
        scroll_filter=query_filter,
        limit=limit,
        with_payload=True,
        with_vectors=False
    )
    pins = [
        {
            "id": r.id,
            "filename": r.payload.get("filename"),
            "category": r.payload.get("category", "Загальне")
        }
        for r in records
    ]
    return {"pins": pins}


# 6. Пошук за завантаженим зображенням (Image-to-Image)
@app.post("/search/by-image")
async def search_by_image(file: UploadFile = File(...), limit: int = 12):
    tmp_path = os.path.join(SEARCH_TMP_DIR, f"query_{uuid.uuid4()}_{file.filename}")
    with open(tmp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    query_vector = extract_image_embedding(tmp_path)
    
    if os.path.exists(tmp_path):
        os.remove(tmp_path)
        
    search_result = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=limit
    ).points
    
    results = [
        {
            "id": hit.id,
            "filename": hit.payload.get("filename"),
            "category": hit.payload.get("category"),
            "score": round(hit.score, 4)
        }
        for hit in search_result
    ]
    return {"results": results}


# 7. Пошук за текстом (розуміє і укр, і англ)
@app.post("/search/text")
async def search_by_text(query: str = Form(...), limit: int = 12):
    query_vector = extract_text_embedding(query)
    
    search_result = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=limit
    ).points
    
    results = [
        {
            "id": hit.id,
            "filename": hit.payload.get("filename"),
            "category": hit.payload.get("category"),
            "score": round(hit.score, 4)
        }
        for hit in search_result
    ]
    return {"query": query, "results": results}


# 8. Пошук близнюка за ID існуючого фото
@app.get("/search/similar/{image_id}")
async def search_similar_images(image_id: str, limit: int = 8):
    target_point = qdrant.retrieve(
        collection_name=COLLECTION_NAME,
        ids=[image_id],
        with_vectors=True
    )
    if not target_point:
        return {"error": "Зображення не знайдено"}
        
    target_vector = target_point[0].vector
    
    search_result = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=target_vector,
        limit=limit + 1
    ).points
    
    results = [
        {
            "id": hit.id,
            "filename": hit.payload.get("filename"),
            "category": hit.payload.get("category"),
            "score": round(hit.score, 4)
        }
        for hit in search_result
        if hit.id != image_id
    ]
    return {"target_id": image_id, "results": results[:limit]}