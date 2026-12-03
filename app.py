import os, sqlite3
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
from flask import Flask, request, render_template, abort, Response, jsonify, url_for, send_file

try:
    import fitz
except Exception:
    fitz = None

from translit import normalize, variants, roots, headword_hits

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "word_search.db"

PDFS = {
    "norjin": os.environ.get("NORJIN_PDF", str(ROOT / "data" / "norjin_compressed.pdf")),
    "yaz": os.environ.get("YZ_PDF", str(ROOT / "data" / "yaz_compressed.pdf")),
}
SOURCE_NAMES = {
    "norjin": "Ц.Норжин — Монгол хэлний толь",
    "yaz": "С.Чойжилжав — Монгол үгсийн язгуурын толь",
}
SOURCE_SHORT = {"norjin": "Норжин", "yaz": "Язгуурын"}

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
    base = normalize(q)
    if len(base) < 2:
        return [], base
    conn = connect()
    full = variants(q)
    root_terms = roots(q)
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

    if not scores:
        # OCR-ийн эхний 5 үсгээр ойролцоо хайх
        prefs = sorted({(v[:5] if len(v) >= 5 else v) for v in full if len(v) >= 4})
        for p in prefs:
            add(fts_ids(conn, p, True, source), 25, "ойролцоо")

    if not scores:
        # OCR-д зай/үсэг хуваагдсан тохиолдолд compact substring
        if len(base) >= 5:
            sql = "SELECT id FROM pages WHERE norm LIKE ?"
            args = [f"%{base}%"]
            if source:
                sql += " AND source=?"
                args.append(source)
            add([r[0] for r in conn.execute(sql, args)], 22, "ойролцоо")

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
    return render_template(
        "index.html", q=q, source=source or "", results=results, grouped=grouped,
        base=base, meta=meta, source_names=SOURCE_NAMES,
    )


@app.route("/page/<source>/<int:page>")
def page_view(source, page):
    if source not in PDFS:
        abort(404)
    conn = connect()
    row = conn.execute(
        "SELECT * FROM pages WHERE source=? AND page_pdf=?", (source, page)
    ).fetchone()
    meta = {r["key"]: r["value"] for r in conn.execute("SELECT key,value FROM meta")}
    conn.close()
    if not row:
        abort(404)
    has_image = fitz is not None and os.path.exists(PDFS.get(source, ""))
    has_pdf = os.path.exists(ROOT / "public" / f"{source}.pdf")
    return render_template(
        "page.html", row=row, source=source,
        source_name=SOURCE_NAMES[source],
        image_url=url_for("page_image", source=source, page=page),
        has_image=has_image, has_pdf=has_pdf,
        q=request.args.get("q", ""), meta=meta,
    )


@lru_cache(maxsize=48)
def render_page_png(source, page, dpi=130):
    if fitz is None:
        raise RuntimeError("PyMuPDF байхгүй")
    pdf = PDFS[source]
    doc = fitz.open(pdf)
    try:
        p = doc[page - 1]
        pix = p.get_pixmap(dpi=dpi, alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()


@app.route("/page_image/<source>/<int:page>.png")
def page_image(source, page):
    if source not in PDFS:
        abort(404)
    try:
        data = render_page_png(source, page)
    except Exception:
        abort(404)
    return Response(data, mimetype="image/png", headers={"Cache-Control": "max-age=86400"})


@app.route("/norjin.pdf")
def norjin_pdf():
    p = ROOT / "public" / "norjin.pdf"
    if not p.exists():
        abort(404)
    return send_file(p, as_attachment=True, download_name="Norjin-Mongolian-Dictionary.pdf")


@app.route("/yaz.pdf")
def yaz_pdf():
    p = ROOT / "public" / "yaz.pdf"
    if not p.exists():
        abort(404)
    return send_file(p, as_attachment=True, download_name="Yazguuriin-Mongolian-Root-Dictionary.pdf")


@app.route("/api/search")
def api_search():
    q = request.args.get("q", "").strip()
    source = request.args.get("source", "").strip() or None
    results, base = search(q, source)
    return jsonify({"q": q, "base": base, "count": len(results), "results": results})


if __name__ == "__main__":
    print("Монгол үгийн хайлт: http://127.0.0.1:5050")
    app.run(host="127.0.0.1", port=5050, debug=False)
