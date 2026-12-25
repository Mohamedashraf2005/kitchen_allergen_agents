"""RAG-lite allergen lookup: term match, then evidence from the FDA guidance chunks."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "data"
CHUNKS = {c["id"]: c for c in json.loads((HERE / "corpus" / "corpus_index.json").read_text(encoding="utf-8"))}
FILLER = {"a", "an", "and", "or", "with", "of", "the", "in", "fresh", "chopped",
          "sliced", "diced", "ground", "whole", "raw", "cooked", "salted", "unsalted"}

INDEX = {}   # term -> matching groups (soy sauce -> wheat and soy)
for group in json.loads((HERE / "terms.json").read_text(encoding="utf-8")):
    for term in group["terms"]:
        INDEX.setdefault(term, []).append(group)


def evidence(section, term, size=320):
    """Short passage from a chunk, starting at the sentence that mentions the term."""
    chunk = CHUNKS[section]
    sentences = [s for s in re.split(r"(?<=[.?!])\s+", chunk["text"]) if not s.endswith("?")]
    start = next((i for i, s in enumerate(sentences) if term in s.lower()), 0)
    return f"[FDA {section}, p.{chunk['page']}] {' '.join(sentences[start:])[:size]}"


def match_terms(ingredient: str):
    text = re.sub(r"[^a-z]+", " ", ingredient.lower())
    hits = []
    # Longest term first, so "peanut butter" is not read as dairy "butter"
    for term in sorted(INDEX, key=len, reverse=True):
        text, count = re.subn(rf"\b{term}(?:es|s)?\b", " ", text)
        if count:
            hits += [(term, group) for group in INDEX[term]]

    return hits, text


def lookup_allergen(ingredient: str) -> str:
    hits, text = match_terms(ingredient)
    unknown = [w for w in text.split() if w not in FILLER]
    statuses = {g.get("status", "found") for _, g in hits}
    allergens = sorted({g["allergen"] for _, g in hits if "allergen" in g})
    # Fish, shellfish and tree nuts must be declared by specific name (C.5)
    declare = sorted({term if g.get("specific") else g["allergen"]
                      for term, g in hits if "status" not in g})

    if not hits:
        status = "NOT_FOUND"
    elif "cross_contact" in statuses:
        status = "CROSS_CONTACT"
    elif "ambiguous" in statuses or unknown:
        status = "AMBIGUOUS"
    elif allergens:
        status = "FOUND"
    else:
        status = "NONE"

    lines = [f"{status} | allergens: {', '.join(allergens) or '-'}"
             f" | declare: {', '.join(declare) or '-'}"
             f" | unrecognized: {' '.join(unknown) or '-'}"]
    lines += sorted({evidence(g["section"], term) for term, g in hits})
    return "\n".join(lines)


if __name__ == "__main__":
    while name := input("ingredient (Enter to quit): ").strip():
        print(lookup_allergen(name))
