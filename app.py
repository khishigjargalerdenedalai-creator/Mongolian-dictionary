import difflib, json, os, re, sqlite3, urllib.request
from pathlib import Path
from urllib.parse import quote
from flask import Flask, request, render_template, abort, jsonify, Response, stream_with_context
from markupsafe import Markup, escape
from translit import (normalize, variants, roots, headword_hits,
                      has_cyrillic, cyr_search_forms, cyr_to_scholar)

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "word_search.db"
PAGE_INDEX_PATH = ROOT / "data" / "page_index.json"
PAGE_PACK_LOCAL = ROOT / "data" / "pages"
WORD_LEXICON_PATH = ROOT / "data" / "khudam_lexicon.json"

# Хуудас бүрийн саарал WebP зураг нэг pack файлд; index нь offset/length.
PAGE_PACK_REMOTE = {
    "norjin": "https://github.com/khishigjargalerdenedalai-creator/Mongolian-dictionary/releases/download/pages-v1/norjin_pages.bin",
    "yaz": "https://github.com/khishigjargalerdenedalai-creator/Mongolian-dictionary/releases/download/pages-v1/yaz_pages.bin",
}
PAGE_INDEX = {}
if PAGE_INDEX_PATH.exists():
    with open(PAGE_INDEX_PATH, encoding="utf-8") as _f:
        PAGE_INDEX = json.load(_f)

SOURCE_NAMES = {
    "norjin": "Ц.Норжин — Монгол хэлний толь",
    "yaz": "С.Чойжилжав — Монгол үгсийн язгуурын толь",
}
SOURCE_SHORT = {"norjin": "Норжин", "yaz": "Язгуурын"}

# GitHub release assets: Vercel source bundle-д 150MB PDF оруулахгүйн тулд.
RELEASE_PDFS = {
    "norjin": "https://github.com/khishigjargalerdenedalai-creator/Mongolian-dictionary/releases/download/pdf-v1/norjin.pdf",
    "yaz": "https://github.com/khishigjargalerdenedalai-creator/Mongolian-dictionary/releases/download/pdf-v1/yaz.pdf",
}

app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False


def connect():
    if not DB.exists():
        raise RuntimeError(f"DB олдсонгүй: {DB}. Эхлээд build_db.py ажиллуулна уу.")
    # Vercel/серверless орчинд файлын систем read-only байдаг.
    uri = "file:" + quote(DB.as_posix(), safe="/:") + "?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def cyr_gloss_pages(conn, term, prefix=False):
    """Норжин толийн хаалтан доторх кирилл тайлбараас хайна."""
    q = term + ("*" if prefix else "")
    try:
        return [r[0] for r in conn.execute(
            "SELECT page_id FROM cyr_fts WHERE cyr_fts MATCH ?", (q,))]
    except sqlite3.OperationalError:
        return []


def fts_ids(conn, term, prefix=False, source=None):
    q = term + ("*" if prefix else "")
    sql = "SELECT rowid FROM pages_fts WHERE pages_fts MATCH ?"
    args = [q]
    if source:
        sql = ("SELECT p.id FROM pages p WHERE p.source=? AND p.id IN "
               "(SELECT rowid FROM pages_fts WHERE pages_fts MATCH ?)")
        args = [source, q]
    try:
        return [r[0] for r in conn.execute(sql, args)]
    except sqlite3.OperationalError:
        return []


def search(q, source=None, limit=80):
    is_cyr = has_cyrillic(q)
    forms = cyr_search_forms(q) if is_cyr else [q]
    base = normalize(cyr_to_scholar(q)) if is_cyr else normalize(q)
    if len(base) < 2:
        return [], base
    conn = connect()
    full, root_terms = [], []
    for f in forms:
        full.extend(variants(f))
        root_terms.extend(roots(f))
    full = list(dict.fromkeys(x for x in full if x))
    root_terms = list(dict.fromkeys(x for x in root_terms if x))
    scores = {}
    types = {}

    def add(ids, score, kind):
        for pid in ids:
            if score > scores.get(pid, 0):
                scores[pid] = score
                types[pid] = kind

    for term in full:
        if len(term) < 3:
            continue
        add(fts_ids(conn, term, False, source), 100 + len(term), "бүтэн үг")
    for term in root_terms:
        if len(term) < 4:
            continue
        add(fts_ids(conn, term, True, source), 45 + len(term), "үндэс")

    if is_cyr:
        # Норжин толийн хаалтан доторх кирилл тайлбар (толгой үгийн кирилл хэлбэр)
        for w in re.findall(r"[А-Яа-яЁёӨөҮү]{2,}", q.lower()):
            add(cyr_gloss_pages(conn, w), 140, "кирилл тайлбар")
        for w in re.findall(r"[А-Яа-яЁёӨөҮү]{4,}", q.lower()):
            add(cyr_gloss_pages(conn, w[:4], prefix=True), 60, "кирилл тайлбар (эхлэл)")

    if not scores:
        # OCR-ийн эхний 5 үсгээр ойролцоо хайх
        prefs = sorted({(v[:5] if len(v) >= 5 else v) for v in full if len(v) >= 4})
        for p in prefs:
            add(fts_ids(conn, p, True, source), 25, "ойролцоо")

    if not scores:
        # 4 үсгийн эхлэл + ойролцоо тулгалт (урт эгшиг/зөв бичгийн зөрүүг тооцно)
        prefs = sorted({v[:4] for v in full if len(v) >= 4})
        cand = set()
        for p in prefs:
            cand |= set(fts_ids(conn, p, True, source))
        if cand:
            ids = list(cand)[:800]
            ph = ",".join("?" for _ in ids)
            rows = conn.execute(
                f"SELECT id, tokens FROM pages WHERE id IN ({ph})", ids
            ).fetchall()
            best = {}
            for row in rows:
                toks = (row["tokens"] or "").split()[:500]
                ratio = 0.0
                for q in full:
                    for t in toks:
                        if abs(len(t) - len(q)) > 4:
                            continue
                        r = difflib.SequenceMatcher(None, q, t).ratio()
                        if r > ratio:
                            ratio = r
                            if ratio > 0.95:
                                break
                    if ratio > 0.95:
                        break
                if ratio >= 0.72:
                    best[row["id"]] = ratio
            for pid, ratio in sorted(best.items(), key=lambda x: -x[1])[:limit]:
                add([pid], 20 + ratio * 20, "ойролцоо")

    if not scores:
        # OCR-д зай/үсэг хуваагдсан тохиолдолд compact substring
        if len(base) >= 5:
            sql = "SELECT id FROM pages WHERE norm LIKE ?"
            args = [f"%{base}%"]
            if source:
                sql += " AND source=?"
                args.append(source)
            add([r[0] for r in conn.execute(sql, args)], 22, "ойролцоо")

    if not scores and is_cyr:
        # OCR текст доторх шууд кирилл хэсэг (тохиолдвол)
        sql = "SELECT id FROM pages WHERE text LIKE ?"
        args = [f"%{q.strip()}%"]
        if source:
            sql += " AND source=?"
            args.append(source)
        add([r[0] for r in conn.execute(sql, args)], 15, "кирилл бичиг")

    if not scores:
        conn.close()
        return [], base

    ids = list(scores.keys())
    placeholders = ",".join("?" for _ in ids)
    sql = f"SELECT * FROM pages WHERE id IN ({placeholders})"
    if source:
        sql += " AND source=?"
        ids2 = ids + [source]
    else:
        ids2 = ids
    rows = conn.execute(sql, ids2).fetchall()
    conn.close()

    terms_for_head = full + root_terms
    out = []
    for row in rows:
        text = row["text"] or ""
        sc = scores[row["id"]]
        head = headword_hits(text, terms_for_head)
        sc += min(head, 3) * 30
        out.append({
            "id": row["id"],
            "source": row["source"],
            "source_name": SOURCE_NAMES.get(row["source"], row["source"]),
            "source_short": SOURCE_SHORT.get(row["source"], row["source"]),
            "page_pdf": row["page_pdf"],
            "page_printed": row["page_printed"],
            "score": round(sc, 1),
            "kind": types[row["id"]],
            "head": head,
        })
    out.sort(key=lambda x: (-x["score"], x["source"], x["page_pdf"]))
    return out[:limit], base


_word_lexicon = None


def word_lexicon():
    global _word_lexicon
    if _word_lexicon is None:
        if WORD_LEXICON_PATH.exists():
            with open(WORD_LEXICON_PATH, encoding="utf-8") as f:
                _word_lexicon = json.load(f)
        else:
            _word_lexicon = {"by_cyr": {}, "by_latin": {}}
    return _word_lexicon


def _match_on_page(q, text):
    """Тухайн хуудсан дээрх хайсан үгтэй тохирсон эхний хэсгийг олно."""
    if not text:
        return None, None
    forms = cyr_search_forms(q) if has_cyrillic(q) else [q]
    terms = []
    for f in forms:
        terms += variants(f) + roots(f)
    terms = [t for t in dict.fromkeys(terms) if len(t) >= 3]
    toks = re.findall(r"[A-Za-z\u0100-\u017F]{2,}", text)
    found = None
    for t in sorted(terms, key=len, reverse=True):
        for tok in toks:
            lt = tok.lower()
            if lt.startswith(t) or (len(t) >= 5 and len(lt) >= 5 and t.startswith(lt[:5])):
                found = tok
                break
        if found:
            break
    if not found:
        return None, None
    idx = text.find(found)
    s = max(0, idx - 90)
    e = min(len(text), idx + len(found) + 140)
    raw = re.sub(r"\s+", " ", text[s:e]).strip()
    snippet = Markup(str(escape(raw)).replace(str(escape(found)), f"<mark>{escape(found)}</mark>", 1))
    return found, snippet


def word_info(q, text):
    q = (q or "").strip()
    if not q:
        return None
    is_cyr = has_cyrillic(q)
    scholar = cyr_to_scholar(q) if is_cyr else q
    lex = word_lexicon()
    if is_cyr:
        mongol = lex.get("by_cyr", {}).get(q.lower(), "")
        cyr_form = q
        kind = "Кирилл бичиг"
    else:
        mongol = lex.get("by_latin", {}).get(normalize(q), "")
        cyr_form = ""
        kind = "Судлаачдын галиг" if re.search(r"[āēīōūǰčšγŋöü]", q) else "Латин бичиг"
    match, snippet = _match_on_page(q, text)
    return {
        "q": q,
        "kind": kind,
        "scholar": scholar,
        "cyr": cyr_form,
        "mongol": mongol,
        "base": normalize(scholar),
        "match": match,
        "snippet": snippet,
    }


@app.after_request
def no_cache_html(response):
    # Vercel/CDN дээр хуучин 500 хуудас кэшлэгдэхээс сэргийлнэ.
    if response.mimetype in ("text/html", "application/json"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.route("/health")
def health():
    conn = connect()
    pages = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    conn.close()
    return jsonify(ok=True, pages=pages)


@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    source = request.args.get("source", "").strip() or None
    results = []
    base = ""
    if q:
        results, base = search(q, source)
    conn = connect()
    meta = {r["key"]: r["value"] for r in conn.execute("SELECT key,value FROM meta")}
    conn.close()
    grouped = {}
    for r in results:
        grouped.setdefault(r["source"], []).append(r)
    converted = cyr_to_scholar(q) if has_cyrillic(q) else ""
    return render_template(
        "index.html", q=q, source=source or "", results=results, grouped=grouped,
        base=base, converted=converted, meta=meta, source_names=SOURCE_NAMES,
    )


@app.route("/page/<source>/<int:page>")
def page_view(source, page):
    if source not in SOURCE_NAMES:
        abort(404)
    conn = connect()
    row = conn.execute(
        "SELECT * FROM pages WHERE source=? AND page_pdf=?", (source, page)
    ).fetchone()
    meta = {r["key"]: r["value"] for r in conn.execute("SELECT key,value FROM meta")}
    try:
        glosses = [r[0] for r in conn.execute(
            "SELECT gloss FROM cyr_glosses WHERE page_id=? ORDER BY rowid", (row["id"],))] if row else []
    except sqlite3.OperationalError:
        glosses = []
    conn.close()
    if not row:
        abort(404)
    q = request.args.get("q", "")
    return render_template(
        "page.html", row=row, source=source,
        source_name=SOURCE_NAMES[source],
        img_url=f"/img/{source}/{page}",
        info=word_info(q, row["text"]),
        glosses=glosses,
        q=q, meta=meta,
    )


@app.route("/img/<source>/<int:page>")
def page_img(source, page):
    entry = PAGE_INDEX.get(source, {}).get(str(page))
    if not entry:
        abort(404)
    off, length = entry
    local = PAGE_PACK_LOCAL / f"{source}_pages.bin"
    if local.exists():
        with open(local, "rb") as f:
            f.seek(off)
            data = f.read(length)
    else:
        url = PAGE_PACK_REMOTE.get(source)
        if not url:
            abort(404)
        req = urllib.request.Request(url, headers={"Range": f"bytes={off}-{off + length - 1}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status != 206:
                    abort(502)
                data = r.read()
        except Exception:
            abort(502)
    return Response(
        data, mimetype="image/webp",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@app.route("/api/search")
def api_search():
    q = request.args.get("q", "").strip()
    source = request.args.get("source", "").strip() or None
    results, base = search(q, source)
    return jsonify({"q": q, "base": base, "count": len(results), "results": results})


if __name__ == "__main__":
    print("Монгол үгийн хайлт: http://127.0.0.1:5050")
    app.run(host="127.0.0.1", port=5050, debug=False)
