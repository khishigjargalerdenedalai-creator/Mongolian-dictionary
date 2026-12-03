# OCR database

`word_search.db` is the SQLite + FTS5 index built from the OCR texts of:

- Ts. Norjin, *Mongolian Dictionary*
- S. Chojiljav, *Dictionary of Mongolian Word Roots*

The compressed, downloadable PDFs are in `public/norjin.pdf` and
`public/yaz.pdf`. The web app renders pages from them with PDF.js.

Please respect the rights of the original dictionary publishers.

To rebuild this database from local OCR text, set `NORJIN_OCR_DIR` and
`YZ_OCR_DIR` and run:

```bat
python build_db.py
```
