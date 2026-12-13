import os
import torch
import torch.nn as nn
import torch.optim as optim
from torchvision import datasets, transforms, models
from torch.utils.data import DataLoader
import matplotlib.pyplot as plt

# 1. Налаштування середовища
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"[+] Пристрій для тренування: {device}")

DATASET_DIR = "./dataset"
NUM_EPOCHS = 5
BATCH_SIZE = 4
LEARNING_RATE = 0.001

# 2. Аугментація та попередня обробка зображень
transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.RandomHorizontalFlip(),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
])

# 3. Завантаження датасету
if not os.path.exists(DATASET_DIR):
    print(f"[!] Створи папку {DATASET_DIR} та розкидай картинки по класах!")
    exit()

dataset = datasets.ImageFolder(root=DATASET_DIR, transform=transform)
dataloader = DataLoader(dataset, batch_size=BATCH_SIZE, shuffle=True)
class_names = dataset.classes
print(f"[+] Виявлені класи ({len(class_names)}): {class_names}")

# 4. Модель для Transfer Learning (ResNet-18)
# Завантажуємо базову модель з готовими вагами
model = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)

# Заморожуємо базові згорткові шари (вони вже вміють розпізнавати форми та текстури)
for param in model.parameters():
    param.requires_grad = False

# Замінюємо останній повнозв'язний шар під нашу кількість класів
num_features = model.fc.in_features
model.fc = nn.Linear(num_features, len(class_names))
model = model.to(device)

# 5. Функція втрат та оптимізатор
criterion = nn.CrossEntropyLoss()
optimizer = optim.Adam(model.fc.parameters(), lr=LEARNING_RATE)

# 6. Цикл тренування (Training Loop)
history_loss = []
history_acc = []

print("\n--- Початок процесу навчання ---")
for epoch in range(NUM_EPOCHS):
    model.train()
    running_loss = 0.0
    correct = 0
    total = 0

    for images, labels in dataloader:
        images, labels = images.to(device), labels.to(device)

        optimizer.zero_grad()
        outputs = model(images)
        loss = criterion(outputs, labels)
        loss.backward()
        optimizer.step()

        running_loss += loss.item() * images.size(0)
        _, preds = torch.max(outputs, 1)
        correct += torch.sum(preds == labels.data).item()
        total += labels.size(0)

    epoch_loss = running_loss / total
    epoch_acc = (correct / total) * 100
    history_loss.append(epoch_loss)
    history_acc.append(epoch_acc)

    print(f"Епоха [{epoch+1}/{NUM_EPOCHS}] | Втрати (Loss): {epoch_loss:.4f} | Точність (Accuracy): {epoch_acc:.2f}%")

# 7. Збереження натренованої моделі
torch.save(model.state_dict(), "best_model.pth")
print("\n[+] Модель успішно натренована та збережена у 'best_model.pth'!")

# 8. Генерація графіків для наукового звіту
plt.figure(figsize=(10, 4))

plt.subplot(1, 2, 1)
plt.plot(range(1, NUM_EPOCHS + 1), history_loss, marker='o', color='red')
plt.title("Динаміка зменшення втрат (Loss)")
plt.xlabel("Епохи")
plt.ylabel("Loss")
plt.grid(True)

plt.subplot(1, 2, 2)
plt.plot(range(1, NUM_EPOCHS + 1), history_acc, marker='o', color='green')
plt.title("Динаміка зростання точності (Accuracy)")
plt.xlabel("Епохи")
plt.ylabel("Accuracy (%)")
plt.grid(True)

plt.tight_layout()
plt.savefig("training_results.png")
print("[+] Графіки метрик збережено у файл 'training_results.png' для курсової!")