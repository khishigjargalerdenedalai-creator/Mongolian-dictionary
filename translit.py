"""Галиг/OCR-ийн хайлтын туслах функцууд.

OCR нь латин галигаар бичигдсэн тул q/k, γ/g, č/c, ǰ/j/z, ö/o, ü/u
зэрэг хувилбаруудыг нэгтгэж хайна.
"""
import re

FRONT = set("eöüi")
BACK = set("aou")

# OCR-д түгээмэл тохиолддог орлуулалтууд
_REPLACEMENTS = [
    ("ǰ", "j"), ("č", "c"), ("š", "s"), ("γ", "g"),
    ("ö", "o"), ("ü", "u"), ("ŋ", "ng"), ("q", "k"),
]

SUFFIXES = [
    "kui", "qui", "gui", "gci", "ci", "ugci", "qun", "kun", "gun",
    "gsad", "qsad", "lugsad", "tara", "tere", "tul", "tül",
    "la", "le", "da", "de", "ta", "te", "ra", "re",
    "l", "r", "n", "d", "g", "k",
]


def normalize(text: str) -> str:
    """Хайлтын үндсэн хэлбэр: жижиг үсэг, латин, ASCII-д ойролцоо."""
    s = (text or "").lower()
    for a, b in _REPLACEMENTS:
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9]", "", s)
    return s


def tokens(text: str) -> list[str]:
    s = (text or "").lower()
    for a, b in _REPLACEMENTS:
        s = s.replace(a, b)
    return re.findall(r"[a-z]{2,}", s)


def variants(word: str) -> list[str]:
    """Нэг үгийн OCR-д боломжтой бичлэгийн хувилбарууд."""
    b = normalize(word)
    out = {b}
    if b:
        for a, c in (("j", "z"), ("c", "ch"), ("s", "sh"),
                     ("g", "gh"), ("k", "h"), ("k", "q")):
            out.add(b.replace(a, c))
    return sorted({x for x in out if len(x) >= 2}, key=len, reverse=True)


def roots(word: str) -> list[str]:
    """Үндэс таамаглах: зөвхөн 5+ үсэгтэй, 1–2 нөхцөл хасна."""
    out = set()
    for v in variants(word):
        if len(v) < 5:
            continue
        level1 = set()
        for s in SUFFIXES:
            if v.endswith(s) and len(v) - len(s) >= 5:
                level1.add(v[:-len(s)])
        out |= level1
        for x in level1:
            for s in SUFFIXES:
                if x.endswith(s) and len(x) - len(s) >= 5:
                    out.add(x[:-len(s)])
    return sorted({x for x in out if len(x) >= 5}, key=len, reverse=True)


def headword_hits(text: str, terms: list[str]) -> int:
    """Мөрүүдийн эхэнд (толгой үг шиг) тохиолдсон тоо."""
    if not terms:
        return 0
    hits = 0
    for line in (text or "").lower().splitlines():
        lt = tokens(line)
        if any(t in lt[:3] for t in terms):
            hits += 1
    return hits


def find_snippet(text: str, terms: list[str], width: int = 260) -> str:
    low = (text or "").lower()
    best = None
    for t in terms:
        idx = low.find(t)
        if idx != -1:
            best = idx
            break
    if best is None:
        return re.sub(r"\s+", " ", (text or "")[: width * 2]).strip()
    start = max(0, best - width // 3)
    end = min(len(text), best + len(t) + width)
    return re.sub(r"\s+", " ", text[start:end]).strip()
