"""PDF-үүдийг 1-bit Group4 болгож хөнгөн хувилбар үүсгэнэ.

Ашиглах:
    python compress_pdfs.py
"""
import io, os, shutil, sys, tempfile, time
from pathlib import Path

import fitz
from PIL import Image
import img2pdf

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data"
OUT.mkdir(exist_ok=True)

JOBS = [
    {
        "src": r"D:\Books\toli\Ц.Норжин Монгол хэлний толь.pdf",
        "dst": OUT / "norjin_compressed.pdf",
        "dpi": 160,
    },
    {
        "src": r"D:\Books\toli\Yazguuriin toli.pdf",
        "dst": OUT / "yaz_compressed.pdf",
        "dpi": 200,
    },
]


def build(job):
    src = Path(job["src"])
    dst = job["dst"]
    dpi = int(job["dpi"])
    if not src.exists():
        print("missing", src, flush=True)
        return
    tmp = Path(tempfile.mkdtemp(prefix="pdfg4_"))
    images = []
    try:
        doc = fitz.open(src)
        n = doc.page_count
        print(f"{src.name}: {n} pages @ {dpi} dpi", flush=True)
        t0 = time.time()
        for i in range(n):
            page = doc[i]
            pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
            im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
            # 1-bit: цайвар дэвсгэрийг цагаан, текст/зургийг хар
            bw = im.point(lambda x: 255 if x > 170 else 0, mode="1")
            out = tmp / f"p{i+1:04d}.tif"
            bw.save(out, "TIFF", compression="group4", dpi=(dpi, dpi))
            images.append(str(out))
            if (i + 1) % 100 == 0 or i + 1 == n:
                print(f"  {i+1}/{n}  {time.time()-t0:.0f}s", flush=True)
        doc.close()
        print("  writing pdf...", flush=True)
        with open(dst, "wb") as f:
            f.write(img2pdf.convert(images))
        print(f"  saved {dst}  {dst.stat().st_size/1024/1024:.1f} MB", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    for job in JOBS:
        build(job)
