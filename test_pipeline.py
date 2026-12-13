import os
import torch
import open_clip
from PIL import Image
import numpy as np
from sklearn.cluster import KMeans

# 1. Налаштування пристрою та завантаження моделі
device = "cuda" if torch.cuda.is_available() else "cpu"
model, _, preprocess = open_clip.create_model_and_transforms('ViT-B-32', pretrained='laion2b_s34b_b79k')
tokenizer = open_clip.get_tokenizer('ViT-B-32')
model.to(device)
model.eval()

# 2. Функція вилучення вектора зображення
def get_image_embedding(image_path: str) -> np.ndarray:
    image = preprocess(Image.open(image_path)).unsqueeze(0).to(device)
    with torch.no_grad():
        features = model.encode_image(image)
        features /= features.norm(dim=-1, keepdim=True)
    return features.cpu().numpy()[0]

# 3. Функція вилучення вектора з тексту
def get_text_embedding(text_query: str) -> np.ndarray:
    tokens = tokenizer([text_query]).to(device)
    with torch.no_grad():
        features = model.encode_text(tokens)
        features /= features.norm(dim=-1, keepdim=True)
    return features.cpu().numpy()[0]

# 4. Обробка зображень з папки
photos_dir = "./test_images"
valid_extensions = ('.png', '.jpg', '.jpeg', '.webp')
filenames = [f for f in os.listdir(photos_dir) if f.lower().endswith(valid_extensions)]

image_vectors = []
for name in filenames:
    path = os.path.join(photos_dir, name)
    image_vectors.append(get_image_embedding(path))

image_vectors = np.array(image_vectors)

# 5. Текстовий пошук (Text-to-Image)
query = "neon lights in a dark city"
text_vector = get_text_embedding(query)

scores = np.dot(image_vectors, text_vector)
sorted_indices = np.argsort(scores)[::-1]

print("=" * 55)
print(f"Пошук за описом: \"{query}\"")
print("=" * 55)
for idx in sorted_indices[:3]:
    print(f"-> {filenames[idx]} | Схожість: {scores[idx] * 100:.2f}%")

# 6. Автоматичне створення дощок (Кластеризація на 3 групи)
num_clusters = 3
kmeans = KMeans(n_clusters=num_clusters, random_state=42, n_init='auto')
cluster_labels = kmeans.fit_predict(image_vectors)

print("\n" + "=" * 55)
print("Автоматичні розумні дошки (Кластери):")
print("=" * 55)
for cluster_id in range(num_clusters):
    items = [filenames[i] for i in range(len(filenames)) if cluster_labels[i] == cluster_id]
    print(f"Дошка #{cluster_id + 1}: {', '.join(items)}")
print("=" * 55)