# Shchilno Google Indexing API (GitHub Actions)

Автоматична подача URL зі списку `urls_shchilno.txt` на індексацію через Google Indexing API за розкладом у GitHub Actions або вручну.

## Структура проєкту

```text
.
├── .github/
│   └── workflows/
│       └── shchilno-index.yml   # Workflow для GitHub Actions (cron + ручний запуск)
├── gsc_indexer.py               # Основний Python-скрипт
├── urls_shchilno.txt            # Список URL для індексації (по одному на рядок)
├── requirements.txt             # Python-залежності
├── .gitignore                   # Захист від випадкового коміту *.json ключів та логів
└── README.md
```

## Налаштування на GitHub

1. Завантажте всі файли з архіву в корінь репозиторію (зберігаючи приховану папку `.github/workflows/` та файл `.gitignore`).
2. Відкрийте репозиторій на GitHub → **Settings** → **Secrets and variables** → **Actions**.
3. Натисніть **New repository secret**:
   - **Name:** `GSC_CREDENTIALS_JSON`
   - **Secret:** вставте весь вміст вашого JSON-файлу сервісного акаунта (`parabolic-braid-231120-cca33ad54355.json`).
4. Перейдіть у вкладку **Actions** → **Shchilno Google Indexing API** → **Run workflow**, щоб перевірити перший запуск вручну.

## Локальний запуск

Покладіть файл `parabolic-braid-231120-cca33ad54355.json` поруч із `gsc_indexer.py` (він уже доданий у `.gitignore`, тож випадково в Git не потрапить) і виконайте:

```bash
pip install -r requirements.txt
python gsc_indexer.py
```
