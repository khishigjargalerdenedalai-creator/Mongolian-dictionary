"""Хуудас бүрийг саарал WebP болгож нэг pack файл + index үүсгэнэ.

Гаралт:
    data/pages/norjin_pages.bin, data/pages/yaz_pages.bin  (том, repo-д ороогүй)
    data/page_index.json  (хуудас бүрийн offset, length; жижиг, repo-д орно)

Ашиглах:
    python build_page_pack.py
"""
import io
import json
import time
from multiprocessing import Pool
from pathlib import Path

import fitz
from PIL import Image

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "data" / "pages"
INDEX_PATH = ROOT / "data" / "page_index.json"

SOURCES = {
    "norjin": {"pdf": r"D:\Books\toli\Ц.Норжин Монгол хэлний толь.pdf", "dpi": 160},
    "yaz": {"pdf": r"D:\Books\toli\Yazguuriin toli.pdf", "dpi": 160},
}
WEBP_QUALITY = 72
WORKERS = 8

_doc = None
_dpi = None


def _init(pdf, dpi):
    global _doc, _dpi
    _doc = fitz.open(pdf)
    _dpi = dpi


def _render(pno):
    page = _doc[pno - 1]
    pix = page.get_pixmap(dpi=_dpi, colorspace=fitz.csGRAY, alpha=False)
    im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=WEBP_QUALITY, method=4)
    return pno, buf.getvalue()


def build(source, cfg, index):
    pdf, dpi = cfg["pdf"], cfg["dpi"]
    n = fitz.open(pdf).page_count
    out_path = OUT_DIR / f"{source}_pages.bin"
    print(f"{source}: {n} pages @ {dpi} dpi -> {out_path}", flush=True)
    t0 = time.time()
    entries = {}
    offset = 0
    with open(out_path, "wb") as f, Pool(WORKERS, initializer=_init, initargs=(pdf, dpi)) as pool:
        for i, (pno, data) in enumerate(pool.imap(_render, range(1, n + 1), chunksize=8), 1):
            f.write(data)
            entries[str(pno)] = [offset, len(data)]
            offset += len(data)
            if i % 300 == 0 or i == n:
                print(f"  {i}/{n}  {time.time() - t0:.0f}s  {offset / 1024 / 1024:.1f} MB", flush=True)
    index[source] = entries
    print(f"  saved {out_path.name} {offset / 1024 / 1024:.1f} MB", flush=True)


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    index = {}
    for src, cfg in SOURCES.items():
        build(src, cfg, index)
    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False)
    print("index", INDEX_PATH, flush=True)
    print("done", flush=True)
