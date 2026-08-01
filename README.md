# happymichelle-US.github.io

Personal academic website of Michelle M. Zhu, Ph.D. — https://happymichelle-us.github.io

- `index.html` / `style.css` — the site
- `cv.pdf` — compiled CV (linked from the site)
- `cv-src/` — LaTeX source for the CV
- `tools/gen_pubs.py` — regenerates the site's publication list from the CV bibliography

`cv-src/own-bib.bib` is the single source of truth for publications: both the
PDF and the website's Publications section are generated from it, so the two
cannot drift apart.

After editing `cv-src/own-bib.bib`, run both steps:

```sh
# 1. rebuild the PDF
cd cv-src
latexmk -pdf -interaction=nonstopmode -halt-on-error cv-llt.tex
cp cv-llt.pdf ../cv.pdf
cd ..

# 2. regenerate the publication list in index.html
python3 tools/gen_pubs.py
```

To check the site is in sync without writing anything (exits non-zero if stale):

```sh
python3 tools/gen_pubs.py --check
```
