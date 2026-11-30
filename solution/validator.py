"""Перевірка відповіді AI: чи не "приписав" він продукти, яких у користувача немає."""
from difflib import SequenceMatcher
import re

DEFAULT_BASICS = ["сіль", "перець", "олія", "цукор", "вода", "спеції"]


def norm(text: str) -> str:
    return re.sub(r"[^\w\s]", " ", text.lower()).strip()


def similar(a: str, b: str) -> bool:
    """М'яке порівняння з урахуванням відмінків: 'яйця' ~ 'яйце', 'картопля' ~ 'картоплю'."""
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    for x in a.split():
        for y in b.split():
            n = min(len(x), len(y))
            if n >= 3 and x[: max(3, n - 1)] == y[: max(3, n - 1)]:
                return True
    return SequenceMatcher(None, a, b).ratio() >= 0.6


def in_list(item: str, items: list[str]) -> bool:
    return any(similar(item, x) for x in items)


def validate_recipe(recipe: dict, user_products: list[str], basics: list[str]) -> list[str]:
    """Повертає список проблем (порожній = все чесно)."""
    problems = []
    missing_declared = []
    for ing in recipe.get("ingredients", []):
        name = ing.get("name", "")
        source = ing.get("source", "")
        if source == "user":
            if not in_list(name, user_products) and not in_list(ing.get("user_item", ""), user_products):
                problems.append(f"'{name}' позначено як твій продукт, але його немає у списку")
        elif source == "basic":
            if not in_list(name, basics) and not in_list(name, user_products):
                problems.append(f"'{name}' позначено як базовий продукт, але він не базовий")
        else:  # missing
            missing_declared.append(name)

    if recipe.get("status") == "now" and missing_declared:
        problems.append("страва позначена 'можна зараз', але потребує докупити: " + ", ".join(missing_declared))
    return problems
