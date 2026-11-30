"""
Що приготувати? — AI-помічник, який пропонує страви з продуктів, що є вдома.

Запуск:
    python cook.py            # режим з AI
    python cook.py --manual   # режим "до": засікає час, поки ти вирішуєш сама без AI
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from validator import DEFAULT_BASICS, validate_recipe

BASE = Path(__file__).parent
LOG_FILE = BASE / "logs" / "history.jsonl"
MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")

PROMPT = """Ти — помічник з домашньої кухні. Користувач має такі продукти:
{products}

Базові продукти, які завжди є вдома: {basics}.
Побажання користувача: {wish}

Запропонуй рівно 3 страви. Правила:
1. Мінімум 2 страви мають бути зі статусом "now" — тільки з продуктів користувача та базових.
2. Можна 1 страву зі статусом "buy", якщо треба докупити 1–2 продукти. Не більше.
3. Для КОЖНОГО інгредієнта вкажи source:
   "user" — є у списку користувача (у user_item напиши точну назву з його списку),
   "basic" — з базових продуктів,
   "missing" — немає, треба купити.
4. Ніколи не позначай продукт як "user", якщо його немає у списку. Це найважливіше правило.
5. Кроки — короткі, до 6 кроків. Час — реалістичний.
Відповідай українською, строго у JSON за схемою."""

SCHEMA = {
    "type": "object",
    "properties": {
        "recipes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "status": {"type": "string", "enum": ["now", "buy"]},
                    "time_minutes": {"type": "integer"},
                    "ingredients": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "amount": {"type": "string"},
                                "source": {"type": "string", "enum": ["user", "basic", "missing"]},
                                "user_item": {"type": "string"},
                            },
                            "required": ["name", "source"],
                        },
                    },
                    "steps": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["title", "status", "time_minutes", "ingredients", "steps"],
            },
        }
    },
    "required": ["recipes"],
}


def candidate_models(client) -> list[str]:
    """Список моделей для спроб: спочатку задана, далі доступні Flash-моделі від новішої до старішої.
    Якщо одна модель перевантажена (503) або недоступна (404) — пробуємо наступну."""
    import re
    try:
        names = [
            m.name.replace("models/", "")
            for m in client.models.list()
            if "generateContent" in (getattr(m, "supported_actions", None) or ["generateContent"])
        ]
    except Exception:
        return [MODEL]

    def version(n):
        nums = [int(x) for x in re.findall(r"\d+", n)[:2]]
        return nums + [0] * (2 - len(nums))

    bad = ("image", "tts", "audio", "live", "exp", "thinking", "embedding")
    flash = [n for n in names if "flash" in n and not any(b in n for b in bad)]
    def rank(n):
        return ("lite" in n, "preview" in n, [-x for x in version(n)])
    flash.sort(key=rank)
    ordered = ([MODEL] if MODEL in names else []) + [n for n in flash if n != MODEL]
    return ordered[:5] or [MODEL]


def ask_ai(products: list[str], wish: str) -> tuple[list[dict], dict]:
    from google import genai
    from google.genai import types

    client = genai.Client()  # ключ береться з GEMINI_API_KEY
    prompt = PROMPT.format(
        products="\n".join(f"- {p}" for p in products),
        basics=", ".join(DEFAULT_BASICS),
        wish=wish or "немає особливих побажань",
    )
    last_err = None
    attempt = 0
    for model in candidate_models(client):
        for _ in range(2):
            attempt += 1
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=SCHEMA,
                        temperature=0.7,
                    ),
                )
                data = json.loads(resp.text)
                usage = resp.usage_metadata
                print(f"  (модель: {model})")
                meta = {
                    "model": model,
                    "input_tokens": getattr(usage, "prompt_token_count", 0) or 0,
                    "output_tokens": getattr(usage, "candidates_token_count", 0) or 0,
                    "attempts": attempt,
                }
                return data["recipes"], meta
            except Exception as e:  # мережа, ліміти, перевантаження, зламаний JSON
                last_err = e
                msg = str(e).split(".")[0][:90]
                print(f"  ⚠ {model}, спроба {attempt}: {msg}")
                if "404" in str(e) or "NOT_FOUND" in str(e):
                    break  # модель недоступна, одразу до наступної
                time.sleep(2)
    raise RuntimeError(f"AI недоступний: {last_err}")


def print_recipe(i: int, r: dict, problems: list[str]) -> None:
    badge = "✅ Можна приготувати зараз" if r["status"] == "now" else "🛒 Треба докупити"
    print(f"\n{i}. {r['title']}  —  {badge}  (~{r['time_minutes']} хв)")
    for ing in r["ingredients"]:
        mark = {"user": "•", "basic": "◦", "missing": "🛒"}.get(ing["source"], "?")
        amount = f" — {ing['amount']}" if ing.get("amount") else ""
        print(f"   {mark} {ing['name']}{amount}")
    buy = [ing["name"] for ing in r["ingredients"] if ing["source"] == "missing"]
    if buy:
        print(f"   Купити: {', '.join(buy)}")
    for n, step in enumerate(r["steps"], 1):
        print(f"   {n}) {step}")
    if problems:
        print("   ❗ Валідатор знайшов проблему:")
        for p in problems:
            print(f"      - {p}")


def log(entry: dict) -> None:
    LOG_FILE.parent.mkdir(exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_products() -> list[str]:
    raw = input("Які продукти є? (через кому): ").strip()
    return [p.strip() for p in raw.split(",") if p.strip()]


def manual_mode() -> None:
    print("Режим «ДО»: вирішуй, що приготувати, як зазвичай (без AI).")
    products = read_products()
    input("Натисни Enter, коли ПОЧНЕШ думати/шукати рецепт...")
    start = time.time()
    dish = input("Натисни Enter, коли вирішиш. Що обрала? ").strip()
    elapsed = round(time.time() - start)
    missing = input("Чогось не вистачило для цієї страви? (так/ні): ").strip().lower().startswith("т")
    log({
        "mode": "manual", "ts": datetime.now().isoformat(timespec="seconds"),
        "products": products, "chosen": dish, "decision_seconds": elapsed,
        "had_missing_ingredient": missing,
    })
    print(f"Записано: {elapsed} с.")


def ai_mode() -> None:
    products = read_products()
    if not products:
        print("Порожній список продуктів."); return
    wish = input("Побажання (швидко / гостре / солодке / Enter — пропустити): ").strip()

    start = time.time()
    try:
        recipes, meta = ask_ai(products, wish)
    except RuntimeError as e:
        print(f"\n{e}\nFallback: відкрий збережені рецепти в logs/ або спробуй пізніше.")
        log({"mode": "ai", "ts": datetime.now().isoformat(timespec="seconds"),
             "products": products, "wish": wish, "error": str(e)})
        return

    all_problems = []
    for i, r in enumerate(recipes, 1):
        problems = validate_recipe(r, products, DEFAULT_BASICS)
        all_problems.append(problems)
        print_recipe(i, r, problems)

    choice = input("\nЯку страву обираєш? (номер, 0 — жодна): ").strip()
    elapsed = round(time.time() - start)
    rating = input("Оцінка порад 1–5 (Enter — пропустити): ").strip()
    note = input("Коментар (Enter — пропустити): ").strip()

    log({
        "mode": "ai", "ts": datetime.now().isoformat(timespec="seconds"),
        "products": products, "wish": wish,
        "recipes": recipes,
        "validator_problems": all_problems,
        "chosen": int(choice) if choice.isdigit() else 0,
        "decision_seconds": elapsed,
        "rating": int(rating) if rating.isdigit() else None,
        "note": note, **meta,
    })
    print(f"Записано в лог. Час на рішення: {elapsed} с.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--manual", action="store_true", help="режим 'до' без AI")
    args = parser.parse_args()
    manual_mode() if args.manual else ai_mode()