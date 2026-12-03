"""OCR текстүүдээс хайлтын SQLite DB үүсгэнэ.

Ашиглах:
    python build_db.py
"""
import os, re, sqlite3, sys, time
from pathlib import Path
from translit import normalize, tokens

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "word_search.db"
NORJIN = Path(os.environ.get("NORJIN_OCR_DIR", r"C:\Users\User\AppData\Local\Temp\opencode\norjin_full"))
YZ = Path(os.environ.get("YZ_OCR_DIR", r"C:\Users\User\AppData\Local\Temp\opencode\yz_band"))

SOURCES = {
    "norjin": {
        "name": "Ц.Норжин — Монгол хэлний толь",
        "pdf": r"D:\Books\toli\Ц.Норжин Монгол хэлний толь.pdf",
        "dir": NORJIN,
        "printed_offset": 23,
    },
    "yaz": {
        "name": "С.Чойжилжав — Монгол үгсийн язгуурын толь",
        "pdf": r"D:\Books\toli\Yazguuriin toli.pdf",
        "dir": YZ,
        "printed_offset": 6,
    },
}


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        OUT.unlink()
    conn = sqlite3.connect(OUT)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript("""
        CREATE TABLE pages (
            id INTEGER PRIMARY KEY,
            source TEXT NOT NULL,
            page_pdf INTEGER NOT NULL,
            page_printed INTEGER,
            text TEXT NOT NULL,
            norm TEXT NOT NULL,
            tokens TEXT NOT NULL
        );
        CREATE INDEX idx_pages_source ON pages(source);
        CREATE INDEX idx_pages_source_page ON pages(source, page_pdf);
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
    """)

    rows = []
    for source, cfg in SOURCES.items():
        d = cfg["dir"]
        files = sorted(d.glob("p*.txt")) if d.exists() else []
        print(f"{source}: {len(files)} files", flush=True)
        for fn in files:
            m = re.match(r"p(\d+)\.txt$", fn.name, re.I)
            if not m:
                continue
            p = int(m.group(1))
            try:
                text = fn.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                text = ""
            if not text.strip():
                continue
            rows.append((
                source, p, p - cfg["printed_offset"], text,
                normalize(text), " ".join(tokens(text)),
            ))

    conn.executemany(
        "INSERT INTO pages(source,page_pdf,page_printed,text,norm,tokens) VALUES (?,?,?,?,?,?)",
        rows,
    )
    conn.executescript("""
        CREATE VIRTUAL TABLE pages_fts USING fts5(
            tokens, content='pages', content_rowid='id', tokenize='unicode61 remove_diacritics 0'
        );
        INSERT INTO pages_fts(pages_fts) VALUES('rebuild');
    """)
    conn.executemany(
        "INSERT INTO meta(key,value) VALUES (?,?)",
        [
            ("built_at", time.strftime("%Y-%m-%d %H:%M:%S")),
            ("pages_total", str(len(rows))),
            ("norjin_pages", str(sum(1 for r in rows if r[0] == "norjin"))),
            ("yaz_pages", str(sum(1 for r in rows if r[0] == "yaz"))),
        ],
    )
    conn.commit()
    conn.execute("INSERT INTO pages_fts(pages_fts) VALUES('optimize')")
    conn.commit()
    conn.close()
    print("saved", OUT, "rows", len(rows))


if __name__ == "__main__":
    main()
