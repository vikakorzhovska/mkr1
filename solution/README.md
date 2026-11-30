# Що приготувати? — інструкція запуску

AI-помічник: вводиш продукти, які є вдома, і отримуєш 3 страви. Кожен інгредієнт позначений: «твій продукт», «базовий» або «треба купити». Валідатор перевіряє, чи AI не вигадав продуктів.

## Встановлення

```bash
cd mkr1/solution
pip install -r requirements.txt
```

Отримай безкоштовний ключ на https://aistudio.google.com/apikey і задай його:

```bash
# Linux / macOS
export GEMINI_API_KEY="твій_ключ"
# Windows (PowerShell)
$env:GEMINI_API_KEY="твій_ключ"
```

## Запуск

```bash
python cook.py            # підбір страв з AI
python cook.py --manual   # замір «до»: таймер, поки вирішуєш сама без AI
python stats.py           # статистика + графік у ../evidence/
```

Модель можна змінити: `GEMINI_MODEL=gemini-2.5-flash python cook.py` (за замовчуванням `gemini-flash-latest`).

## Файли

| Файл | Що робить |
|---|---|
| `cook.py` | CLI: введення продуктів → запит до Gemini (JSON-схема) → валідація → вибір → лог |
| `validator.py` | Перевіряє, що продукти з позначкою «твій» справді є у списку, а страва «можна зараз» не потребує покупок |
| `stats.py` | Рахує метрики з `logs/history.jsonl`, будує графік |
| `logs/history.jsonl` | Історія всіх запусків (докази використання) |
