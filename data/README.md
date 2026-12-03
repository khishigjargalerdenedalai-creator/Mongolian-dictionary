# OCR database

`word_search.db` is the SQLite + FTS5 index built from the OCR texts of:

- Ts. Norjin, *Mongolian Dictionary*
- S. Chojiljav, *Dictionary of Mongolian Word Roots*

The compressed PDFs are kept as GitHub release assets (`pdf-v1`) and are not
committed to the source tree. Vercel proxies range requests to them for the
PDF.js page viewer.

Please respect the rights of the original dictionary publishers.

To rebuild this database from local OCR text, set `NORJIN_OCR_DIR` and
`YZ_OCR_DIR` and run:

```bat
python build_db.py
```
