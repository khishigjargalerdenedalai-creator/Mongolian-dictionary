# Монгол үгийн хайлт

Хоёр толийн OCR текстээс галигаар үг хайх локал вэб систем.

> **Repo-д OCR DB орсон.** `data/word_search.db` (~40MB) нь хоёр толийн OCR
> текстээс үүссэн SQLite сан. Толь бичгийн эх эрхийг хүндэтгэнэ үү.

## Ажиллуулах

1. `start_site.bat` файлыг хоёр товших.
2. Браузерт `http://127.0.0.1:5050` нээгдэнэ.

Эсвэл:

```bat
cd /d "C:\Users\User\OneDrive\Documents\Default Project\word_search"
python app.py
```

Дараа нь `http://127.0.0.1:5050` руу орно.

## Юу ашигладаг вэ

- **Ц.Норжин “Монгол хэлний толь”** — 3,166 хуудас OCR
- **С.Чойжилжав “Монгол үгсийн язгуурын толь”** — 2,980 хуудас band OCR
- OCR текстүүдээс `data/word_search.db` (SQLite + FTS5) үүсгэдэг
- Галигийн хувилбарууд: `q/k`, `γ/g`, `č/c`, `ǰ/j/z`, `ö/o`, `ü/u`, `š/s`

## Хайлтын зарчим

1. Үгийг галигаар бичнэ: `ǰanggi`, `mösiyeküi`, `qadangγadqa`.
2. Систем дараах дарааллаар хайна:
   - бүтэн үг (OCR-д яг таарсан)
   - үндэс (нөхцөл хасч)
   - ойролцоо (OCR-ийн эхний үсэг/үсгийн алдаа)
3. Илэрц бүр дээр зөвхөн:
   - PDF хуудас
   - хэвлэмэл хуудас
   - таарлын төрөл
   - “Хуудас харах” холбоос

   OCR тайлбарыг илэрцийн жагсаалтад бүтнээр харуулахгүй; тухайн хуудасны
   дэлгэрэнгүй хэсэгт “OCR текст (шалгах)” гэж нуугдмал байдлаар нээнэ.

## Кирилл хайлт

- Кирилл үгийг монгол бичгийн галиг руу хөрвүүлж хайна (`translit.py`).
- Норжин толийн толгой үгийн дараах хаалтан доторх кирилл тайлбарыг
  `mon` OCR-оор гаргаж `cyr_fts` хүснэгтэд индексжүүлнэ.
- `norjin_cyr/` OCR фолдероос `add_cyr_glosses.py` ажиллуулж DB-д нэмнэ.
- `data/khudam_lexicon.json` нь кирилл үгийн монгол бичиг хэлбэрийг
  харуулахад ашиглагдана (Khudam-ийн 28,144 үгийн сан).

## Хуудасны дугаар

- Норжин: `хэвлэмэл = PDF − 23`
- Язгуурын: `хэвлэмэл = PDF − 6`

## Дахин DB үүсгэх

`data/word_search.db` repo-д орсон тул шууд ажиллана. OCR-оос дахин үүсгэх бол:

```bat
set NORJIN_OCR_DIR=C:\path\to\norjin_ocr
set YZ_OCR_DIR=C:\path\to\yz_band
python build_db.py
```

Эсвэл `build_db.py` доторх анхдагч замыг солино.

Анхдагч замууд:

- `C:\Users\User\AppData\Local\Temp\opencode\norjin_full`
- `C:\Users\User\AppData\Local\Temp\opencode\yz_band`

## Файлууд

- `app.py` — Flask сервер, хайлт, PDF хуудасны зураг
- `translit.py` — галиг/OCR хувилбар, үндэс, байршил
- `build_db.py` — SQLite DB builder
- `data/word_search.db` — бэлэн хайлтын сан
- `templates/` — HTML
- `static/style.css` — дизайн

## Vercel дээр

- Vercel Flask-ийг `app.py`-аас автоматаар танина; `vercel.json` шаардлагагүй.
- `data/word_search.db` repo-д байгаа тул хайлт ажиллана.
- `public/norjin.pdf`, `public/yaz.pdf` нь локал 1-bit Group4 шахсан PDF.
  Repo-д ороогүй; GitHub release `pdf-v1` дээр байрлана.
- Vercel дээр `/pdf/norjin`, `/pdf/yaz` нь release asset-аас Range-аар
  дамжуулж, PDF.js хуудасны зургийг browser дээр render хийнэ.
- `public/static/pdfjs/` дотор PDF.js байна.
- Статик CSS-ийг Vercel-д зориулж `public/static/style.css`-д давхар хадгалсан.
- 500 алдаа гарвал Vercel Project → Deployments → Functions logs-оос
  `sqlite3`, `DB` гэсэн мөрүүдийг шалгана.

## PDF шахалт

Эх PDF-үүдээс хөнгөн хувилбар үүсгэх:

```bat
pip install img2pdf
python compress_pdfs.py
```

Энэ нь Norjin-ийг 160 dpi, Yazguuriin-ийг 200 dpi 1-bit Group4 болгоно.


## Анхаарах

OCR нь скан чанараас шалтгаалж алдаатай. Ялангуяа “ойролцоо” гэсэн илэрцийг PDF хуудас дээр нүдээр баталгаажуулна.
