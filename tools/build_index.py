"""Split the FDA guidance PDF into one chunk per question -> corpus_index.json"""
import json
import re
from pathlib import Path
from pypdf import PdfReader

HERE = Path(__file__).resolve().parents[1] / "data"


def build():
    lines = []
    for page_no, page in enumerate(PdfReader(HERE / "raw" / "FDA_Guidance_AllergenLabeling_QA.pdf").pages, 1):
        for line in page.extract_text().split("\n"):
            line = line.strip()
            if line and line != "Contains Nonbinding Recommendations" and not line.isdigit():
                lines.append((page_no, line))

    chunks, current = [], None
    for page_no, line in lines:
        if page_no < 4:          # title page, contents, introduction
            continue
        if line.startswith("III.") and "Paperwork" in line:
            break
        match = re.match(r"^([A-E]\.\d+)\s+(.*)", line)
        if match:
            current = {"id": match[1], "page": page_no, "text": match[2]}
            chunks.append(current)
        elif current:
            current["text"] += " " + line
    for chunk in chunks:
        chunk["text"] = re.sub(r"\s+", " ", chunk["text"])

    (HERE / "corpus").mkdir(exist_ok=True)
    (HERE / "corpus" / "corpus_index.json").write_text(json.dumps(chunks, indent=1, ensure_ascii=False), encoding="utf-8")
    return chunks


if __name__ == "__main__":
    print(len(build()), "chunks indexed")
