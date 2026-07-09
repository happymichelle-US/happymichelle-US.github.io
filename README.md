# happymichelle-US.github.io

Personal academic website of Michelle M. Zhu, Ph.D. — https://happymichelle-us.github.io

- `index.html` / `style.css` — the site
- `cv.pdf` — compiled CV (linked from the site)
- `cv-src/` — LaTeX source for the CV. Rebuild with:

```sh
cd cv-src
latexmk -pdf -interaction=nonstopmode -halt-on-error cv-llt.tex
cp cv-llt.pdf ../cv.pdf
```
