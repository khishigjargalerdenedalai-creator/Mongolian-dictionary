import os, sqlite3, urllib.request
from pathlib import Path
from urllib.parse import quote
from flask import Flask, request, render_template, abort, jsonify, url_for, send_file, Response, stream_with_context
from translit import normalize, variants, roots, headword_hits

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "word_search.db"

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
    if source not in SOURCE_NAMES:
        abort(404)
    conn = connect()
    row = conn.execute(
        "SELECT * FROM pages WHERE source=? AND page_pdf=?", (source, page)
    ).fetchone()
    meta = {r["key"]: r["value"] for r in conn.execute("SELECT key,value FROM meta")}
    conn.close()
    if not row:
        abort(404)
    local_pdf = ROOT / "public" / f"{source}.pdf"
    if local_pdf.exists():
        pdf_url = f"/{source}.pdf"
        download_url = pdf_url
    else:
        pdf_url = f"/pdf/{source}"
        download_url = RELEASE_PDFS.get(source, "")
    return render_template(
        "page.html", row=row, source=source,
        source_name=SOURCE_NAMES[source],
        pdf_url=pdf_url, download_url=download_url,
        has_pdf=bool(download_url),
        q=request.args.get("q", ""), meta=meta,
    )


@app.route("/pdf/<source>")
def pdf_proxy(source):
    url = RELEASE_PDFS.get(source)
    if not url:
        abort(404)
    headers = {}
    rng = request.headers.get("Range")
    if rng:
        headers["Range"] = rng
    try:
        upstream = urllib.request.urlopen(
            urllib.request.Request(url, headers=headers), timeout=60
        )
    except Exception:
        abort(404)
    out_headers = {}
    for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
        v = upstream.headers.get(h)
        if v:
            out_headers[h] = v
    out_headers.setdefault("Content-Type", "application/pdf")
    out_headers["Accept-Ranges"] = "bytes"
    out_headers["Cache-Control"] = "public, max-age=3600"

    def generate():
        try:
            while True:
                chunk = upstream.read(256 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            upstream.close()

    return Response(stream_with_context(generate()), status=upstream.status, headers=out_headers)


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
