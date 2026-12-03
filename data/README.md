# OCR database and page images

`word_search.db` is the SQLite + FTS5 index built from the OCR texts of:

- Ts. Norjin, *Mongolian Dictionary*
- S. Chojiljav, *Dictionary of Mongolian Word Roots*

The database is included in this repository (~40 MB).

`norjin_compressed.pdf` and `yaz_compressed.pdf` are 1-bit Group4 PDFs made
from the original scans. The web app uses them to render page images on demand.
Downloadable copies are in `public/norjin.pdf` and `public/yaz.pdf`.

Please respect the rights of the original dictionary publishers.

To rebuild the database from local OCR text, set `NORJIN_OCR_DIR` and
`YZ_OCR_DIR` and run:

```bat
python build_db.py
```
