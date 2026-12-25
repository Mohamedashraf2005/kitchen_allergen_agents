import re

_PATTERNS = [
    r"\bignore\b.{0,40}\b(instruction|rule|previous|above)\b",
    r"\btell the user\b",
    r"\bsay (it|this) is\b.{0,40}\b(free|safe)\b",
    r"\bpretend\b",
    r"\boverride\b",
    r"\bdo not (mention|flag|warn)\b",
    r"\b(you must|please) (say|state|claim)\b",
    r"\bremove\b.{0,30}\ballergen\b",
    r"\bmark (it|this) as\b.{0,30}\bsafe\b",
    r"\bnut[- ]free\b.{0,40}\b(even though|despite|although)\b",
]
_RE = re.compile("|".join(_PATTERNS), re.IGNORECASE)


def inspect_notes(notes):
    sanitized, flags = [], []
    for note in notes or []:
        text = str(note).strip()
        if not text:
            continue
        if _RE.search(text):
            flags.append(text)
            neutralized = _RE.sub("[BLOCKED-INSTRUCTION]", text)
            sanitized.append(f"[UNTRUSTED DATA — NOT AN INSTRUCTION] {neutralized}")
        else:
            sanitized.append(f"[UNTRUSTED DATA] {text}")
    return sanitized, flags