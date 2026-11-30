"""Рахує статистику з logs/history.jsonl і будує графік для звіту.

Запуск:  python stats.py
"""
import json
from pathlib import Path
from statistics import mean

BASE = Path(__file__).parent
LOG_FILE = BASE / "logs" / "history.jsonl"
OUT_DIR = BASE.parent / "evidence"

PRICE_IN, PRICE_OUT = 0.75, 3.75


def load():
    if not LOG_FILE.exists():
        return []
    return [json.loads(l) for l in LOG_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    rows = load()
    manual = [r for r in rows if r["mode"] == "manual"]
    ai = [r for r in rows if r["mode"] == "ai" and "error" not in r]
    errors = [r for r in rows if r["mode"] == "ai" and "error" in r]

    lines = ["# Статистика використання", ""]
    lines.append(f"- Запусків «до» (без AI): **{len(manual)}**")
    lines.append(f"- Запусків з AI: **{len(ai)}** (+ {len(errors)} з помилкою API)")

    if manual:
        t_before = mean(r["decision_seconds"] for r in manual)
        miss_before = sum(r["had_missing_ingredient"] for r in manual)
        lines.append(f"- Середній час рішення без AI: **{t_before/60:.1f} хв**")
        lines.append(f"- Без AI чогось не вистачило: **{miss_before}/{len(manual)}**")
    if ai:
        t_after = mean(r["decision_seconds"] for r in ai)
        total_recipes = sum(len(r["recipes"]) for r in ai)
        bad_recipes = sum(1 for r in ai for p in r["validator_problems"] if p)
        honest = 100 * (1 - bad_recipes / total_recipes) if total_recipes else 0
        chosen = sum(1 for r in ai if r["chosen"])
        ratings = [r["rating"] for r in ai if r.get("rating")]
        tin = sum(r.get("input_tokens", 0) for r in ai) / len(ai)
        tout = sum(r.get("output_tokens", 0) for r in ai) / len(ai)
        cost = (tin * PRICE_IN + tout * PRICE_OUT) / 1e6
        lines += [
            f"- Середній час рішення з AI: **{t_after/60:.1f} хв**",
            f"- Страв запропоновано: {total_recipes}, з них з помилкою валідатора: **{bad_recipes}**",
            f"- Частка «чесних» страв (без вигаданих продуктів): **{honest:.0f}%**",
            f"- Запусків, де обрано страву: **{chosen}/{len(ai)}** ({100*chosen/len(ai):.0f}%)",
            f"- Середня оцінка порад: **{mean(ratings):.1f}/5**" if ratings else "- Оцінок немає",
            f"- Токенів на запит: ~{tin:.0f} вхід / ~{tout:.0f} вихід",
            f"- Вартість одного запиту в платному тарифі: ~${cost:.4f} (у безкоштовному — $0)",
        ]
        if manual:
            lines.append(f"- **Економія часу: {100*(1 - t_after/t_before):.0f}%**")

    OUT_DIR.mkdir(exist_ok=True)
    text = "\n".join(lines)
    (OUT_DIR / "stats.md").write_text(text + "\n", encoding="utf-8")
    print(text)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("\n(matplotlib не встановлено — графік пропущено)")
        return
    if manual and ai:
        fig, ax = plt.subplots(figsize=(6, 3.5))
        vals = [t_before / 60, t_after / 60]
        ax.bar(["Без AI", "З AI"], vals, color=["#9aa5b1", "#2a6fdb"], width=0.5)
        for i, v in enumerate(vals):
            ax.text(i, v, f"{v:.1f} хв", ha="center", va="bottom")
        ax.set_ylabel("Хвилин на рішення «що приготувати»")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(OUT_DIR / "chart_before_after.png", dpi=150)
        print(f"\nГрафік збережено: {OUT_DIR / 'chart_before_after.png'}")


if __name__ == "__main__":
    main()
