# OCR database

`word_search.db` is the SQLite + FTS5 index built from the OCR texts of:

- Ts. Norjin, *Mongolian Dictionary*
- S. Chojiljav, *Dictionary of Mongolian Word Roots*

The database is included in this repository (~40 MB). Please respect the
rights of the original dictionary publishers.

To rebuild it from local OCR text, set `NORJIN_OCR_DIR` and `YZ_OCR_DIR` and run:

```bat
python build_db.py
```
