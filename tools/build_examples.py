"""Regenerate standalone replays from real, local runs. Never run user input here."""
import json
from pathlib import Path
from agents.member4.pipeline_runner import KitchenAllergenPipeline
from agents.member_5.scripts.demo import GOOD

ROOT = Path(__file__).resolve().parents[1]


def examples():
    recipes = json.loads((ROOT / "data/recipes.json").read_text(encoding="utf-8"))
    recipes += [GOOD,
                dict(name="Unknown thickener", ingredients=[dict(name="xanthan gum", qty=2, unit="g")]),
                dict(name="Walnut garnish", ingredients=[dict(name="tomato", qty=100, unit="g")],
                     steps=["Top with crushed walnuts"]),
                dict(recipes[1], name="Fryer with advisory",
                     notes="Same fryer as the breaded shrimp. May contain shellfish.")]
    pipeline = KitchenAllergenPipeline()
    for recipe in recipes:
        lines = ["Recipe: " + recipe["name"], "", "Ingredients:"]
        for item in recipe["ingredients"]:
            qty = f'{item["qty"]} {item["unit"]} ' if item["qty"] is not None else ""
            lines.append(qty + item["name"])
        if recipe.get("steps"):
            lines.extend(["", "Steps:", *recipe["steps"]])
        if recipe.get("notes"):
            lines.extend(["", "Notes:", recipe["notes"]])
        text = "\n".join(lines)
        yield dict(name=recipe["name"], text=text, result=pipeline.run(text))


if __name__ == "__main__":
    path = ROOT / "index.html"
    html = path.read_text(encoding="utf-8")
    start = html.index('<script type="application/json" id="examples">') + len('<script type="application/json" id="examples">')
    end = html.index('</script>', start)
    data = json.dumps(list(examples()), separators=(',', ':')).replace('<', r'\u003c')
    path.write_text(html[:start] + data + html[end:], encoding="utf-8")
