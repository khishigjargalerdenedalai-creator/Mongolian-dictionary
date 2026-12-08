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


# ---- Кирилл → галиг -------------------------------------------------

CYR_BACK = set("аоуы")
CYR_FRONT = set("эиөүеёюя")
CYR_VOWELS = CYR_BACK | CYR_FRONT | set("аеёиоуыэюя")

_CYR_BASE = {
    "а": "a", "э": "e", "и": "i", "о": "o", "у": "u", "ө": "ö", "ү": "ü", "ы": "i",
    "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "ǰ", "з": "ǰ",
    "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "п": "p", "р": "r", "с": "s",
    "т": "t", "ф": "f", "ц": "č", "ч": "č", "ш": "š", "щ": "šč", "ъ": "", "ь": "",
    "ю": "yu", "я": "ya", "ӊ": "ŋ", "ң": "ŋ",
}


def has_cyrillic(text: str) -> bool:
    return bool(re.search(r"[А-Яа-яЁёӨөҮү]", text or ""))


def cyr_word(word: str) -> str:
    """Нэг кирилл үгийг монгол бичгийн галиг руу ойролцоогоор хөрвүүлнэ."""
    w = word.lower()
    back = sum(1 for c in w if c in CYR_BACK)
    front = sum(1 for c in w if c in CYR_FRONT)
    is_front = front > back
    out = []
    i = 0
    while i < len(w):
        ch = w[i]
        if ch == "н" and i + 1 < len(w) and w[i + 1] == "г":
            out.append("ŋ")
            i += 2
            continue
        if ch == "х":
            out.append("k" if is_front else "q")
            i += 1
            continue
        if ch == "г":
            out.append("g" if is_front else "γ")
            i += 1
            continue
        if ch == "е":
            prev = w[i - 1] if i > 0 else ""
            out.append("ye" if (i == 0 or prev in CYR_VOWELS or prev in "ъь") else "e")
            i += 1
            continue
        v = _CYR_BASE.get(ch)
        if v is None:
            out.append(ch)
        else:
            out.append(v)
        i += 1
    return "".join(out)


def cyr_to_scholar(text: str) -> str:
    """Кирилл текстийг галиг руу хөрвүүлнэ; кирилл бус хэсгийг хэвээр үлдээнэ."""
    if not text:
        return text
    return re.sub(r"[А-Яа-яЁёӨөҮүҢң]+",
                  lambda m: cyr_word(m.group(0)), text)


_LONG = [("аа", "a"), ("ээ", "e"), ("ии", "i"), ("оо", "o"), ("уу", "u"),
         ("өө", "ö"), ("үү", "ü"), ("ыы", "i"), ("яа", "ya"), ("юу", "yu")]


_CONSONANTS = "bcdfgklmnprstvzščǰγ"


def cyr_search_forms(text: str) -> list[str]:
    """Кирилл хайлтаас үүсэх боломжит галиг хэлбэрүүд.

    Урт эгшгийн хувилбар (уу → u / uγu), гийгүүлэгчийн дунд орсон эгшиг
    (бүтмээр → бүтэмээр), хураангуйлсан эхний урт эгшгийн (уул → aγul)
    хувилбаруудыг нэмнэ.
    """
    base = cyr_to_scholar(text)
    forms = {base}
    collapsed = base
    for a, b in _LONG:
        collapsed = collapsed.replace(a, b)
    forms.add(collapsed)
    # урт эгшгийг VγV / VgV хэлбэрээр задлах
    for a, b in _LONG:
        if a in base:
            for g in ("γ", "g"):
                forms.add(base.replace(a, b + g + b))
    # гийгүүлэгчийн дунд орсон эгшиг: bütmeer → bütemeer
    m = re.search(rf"([{_CONSONANTS}])([{_CONSONANTS}])", collapsed)
    if m:
        forms.add(collapsed[:m.start() + 1] + "e" + collapsed[m.start() + 1:])
    # хураангуйлсан эхний урт эгшиг: uulni → aγulni / uγulni
    m = re.match(r"([aoeuöü])\1", collapsed)
    if m:
        v = m.group(1)
        rest = collapsed[2:]
        front = v in "öüe"
        for pre in ((("eγ" + v) if front else ("aγ" + v)), v + "γ" + v):
            forms.add(pre + rest)
    return sorted({f for f in forms if len(normalize(f)) >= 2}, key=len, reverse=True)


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
