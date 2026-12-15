"""Норжин толийн OCR-оос гарсан кирилл тайлбарыг DB-д нэмнэ.

Ашиглах:
    python add_cyr_glosses.py
"""
import os, re, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "word_search.db"
GLOSS_DIR = Path(os.environ.get("NORJIN_CYR_DIR", r"C:\Users\User\AppData\Local\Temp\opencode\norjin_cyr"))

sys.stdout.reconfigure(encoding='utf-8')

conn = sqlite3.connect(DB)
conn.executescript("""
    DROP TABLE IF EXISTS cyr_fts;
    DROP TABLE IF EXISTS cyr_glosses;
    CREATE VIRTUAL TABLE cyr_fts USING fts5(gloss, page_id UNINDEXED, tokenize='unicode61');
    CREATE TABLE cyr_glosses (page_id INTEGER, gloss TEXT);
    CREATE INDEX idx_cyr_glosses_page ON cyr_glosses(page_id);
""")

page_ids = {}
for pid, pno in conn.execute("SELECT id, page_pdf FROM pages WHERE source='norjin'"):
    page_ids[pno] = pid

n_pages = n_glosses = 0
rows = []
for fn in sorted(GLOSS_DIR.glob("p*.txt")):
    m = re.match(r'p(\d+)\.txt$', fn.name)
    if not m:
        continue
    pno = int(m.group(1))
    pid = page_ids.get(pno)
    if not pid:
        continue
    lines = [l.strip() for l in fn.read_text(encoding='utf-8', errors='ignore').splitlines() if l.strip()]
    if lines:
        n_pages += 1
    for g in lines:
        rows.append((g, pid))
        n_glosses += 1

conn.executemany("INSERT INTO cyr_fts(gloss, page_id) VALUES (?, ?)", rows)
conn.executemany("INSERT INTO cyr_glosses(page_id, gloss) VALUES (?, ?)", [(pid, g) for g, pid in rows])
conn.commit()
conn.execute("INSERT INTO cyr_fts(cyr_fts) VALUES('optimize')")
conn.commit()
conn.close()
print(f'pages with glosses: {n_pages}, glosses: {n_glosses}')
