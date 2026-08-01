#!/usr/bin/env python3
"""Regenerate the <section id="publications"> block in index.html from cv-src/own-bib.bib.

The LaTeX CV and the website are driven by the same BibTeX file, so the
publication list on the site can never drift from the PDF. Run after editing
own-bib.bib:

    python3 tools/gen_pubs.py

Use --check to verify the site is in sync without writing (exit 1 if stale).
"""

import argparse
import html
import re
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIB = ROOT / "cv-src" / "own-bib.bib"
INDEX = ROOT / "index.html"

# Surname + given-name fragments that identify the CV owner, for bolding.
SELF_FAMILY = "zhu"
SELF_GIVEN = ("michelle", "mengxia", "m.", "m")

JOURNAL_TYPES = {"article"}
CONFERENCE_TYPES = {"inproceedings", "conference", "incollection"}

# LaTeX -> text replacements applied to every field.
LATEX_SUBS = [
    (r"\\&", "&"), (r"\\%", "%"), (r"\\#", "#"), (r"\\_", "_"),
    (r"\\\$", "$"), (r"\\textquotesingle", "'"),
    (r"---", "\u2014"), (r"--", "\u2013"),
    (r"\\'e", "\u00e9"), (r"\\`e", "\u00e8"), (r"\\\"o", "\u00f6"),
    (r"\\\"u", "\u00fc"), (r"\\'a", "\u00e1"), (r"\\~n", "\u00f1"),
    (r"\\c\{c\}", "\u00e7"), (r"\\ss", "\u00df"),
]


def parse_bib(text):
    """Return a list of (entrytype, key, {field: value}) in file order."""
    entries = []
    starts = [m.start() for m in re.finditer(r"(?m)^@", text)] + [len(text)]
    for i in range(len(starts) - 1):
        chunk = text[starts[i]:starts[i + 1]]
        head = re.match(r"@(\w+)\s*\{\s*([^,]+),", chunk, re.S)
        if not head:
            continue
        etype, key = head.group(1).lower(), head.group(2).strip()
        fields = {}
        pos = head.end()
        while pos < len(chunk):
            # Field names may contain underscores/digits (e.g. issue_date).
            fm = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_\-]*)\s*=\s*").match(chunk, pos)
            if not fm:
                break
            name = fm.group(1).lower()
            pos = fm.end()
            if pos >= len(chunk):
                break
            if chunk[pos] in "{\"":
                opener = chunk[pos]
                depth = 0
                end = pos
                for end in range(pos, len(chunk)):
                    c = chunk[end]
                    if c == "{":
                        depth += 1
                    elif c == "}":
                        depth -= 1
                        if depth == 0 and opener == "{":
                            break
                    # A closing quote only counts outside braces, so values
                    # like author="... G{\"o}bel ..." survive intact.
                    elif c == "\"" and opener == "\"" and end > pos and depth == 0:
                        break
                value = chunk[pos + 1:end]
                pos = end + 1
            else:  # bare numeric / macro value
                vm = re.compile(r"[^,}\n]*").match(chunk, pos)
                value = vm.group(0)
                pos = vm.end()
            fields[name] = value
            nxt = re.compile(r"\s*,\s*").match(chunk, pos)
            if not nxt:
                break
            pos = nxt.end()
        entries.append((etype, key, fields))
    return entries


def clean(value):
    """Collapse a raw BibTeX field into display text."""
    if not value:
        return ""
    out = value
    for pat, rep in LATEX_SUBS:
        out = re.sub(pat, rep, out)
    out = out.replace("{", "").replace("}", "")
    out = re.sub(r"\s+", " ", out).strip()
    # Keep trailing periods: they are significant in initials ("Chase Q.").
    return out.rstrip(",; ").strip()


def split_authors(raw):
    """Split a BibTeX author field on top-level ' and '."""
    parts, depth, buf = [], 0, ""
    tokens = re.split(r"(\{|\}|\s+and\s+)", raw)
    for tok in tokens:
        if tok == "{":
            depth += 1
            buf += tok
        elif tok == "}":
            depth -= 1
            buf += tok
        elif re.fullmatch(r"\s+and\s+", tok or "") and depth == 0:
            parts.append(buf)
            buf = ""
        else:
            buf += tok or ""
    parts.append(buf)
    return [p for p in (clean(p) for p in parts) if p]


def format_author(name):
    """Normalise 'Last, First' to 'First Last'; return (display, family)."""
    if "," in name:
        family, given = [s.strip() for s in name.split(",", 1)]
        display = f"{given} {family}".strip()
    else:
        bits = name.split()
        family = bits[-1] if bits else name
        display = name
    return re.sub(r"\s+", " ", display).strip(), family


def is_self(display, family):
    # Surnames arrive as "Zhu" but also "M Zhu" (from "M Zhu, Michelle"),
    # so compare on the final word only. "Jinzhu" must not match.
    words = family.lower().rstrip(".").split()
    if not words or words[-1] != SELF_FAMILY:
        return False
    given = " ".join(display.lower().split()[:-1])
    return any(g in given.split() for g in SELF_GIVEN)


def render_authors(raw):
    out = []
    for name in split_authors(raw):
        display, family = format_author(name)
        esc = html.escape(display)
        out.append(f"<strong>{esc}</strong>" if is_self(display, family) else esc)
    return ", ".join(out)


def entry_year(fields):
    m = re.search(r"\d{4}", fields.get("year", "") or "")
    return int(m.group(0)) if m else 0


def render_venue(etype, fields):
    """Return the italicised venue plus volume/issue/pages tail."""
    if etype in JOURNAL_TYPES:
        venue = clean(fields.get("journal") or fields.get("journaltitle", ""))
    else:
        venue = clean(fields.get("booktitle", ""))
    if not venue:
        return ""
    bits = [f"<em>{html.escape(venue)}</em>"]
    volume = clean(fields.get("volume", ""))
    number = clean(fields.get("number") or fields.get("issue", ""))
    if volume:
        bits.append(f"{html.escape(volume)}({html.escape(number)})" if number
                    else html.escape(volume))
    pages = clean(fields.get("pages", ""))
    if pages:
        # clean() has already turned "--" into an en dash, so tighten any
        # dash variant plus the spaces around it ("197 -- 208" -> "197-208").
        pages = re.sub(r"\s*[\u2013\u2014]\s*", "\u2013", pages)
        pages = re.sub(r"\s*-{2,}\s*", "\u2013", pages)
        pages = re.sub(r"\s*-\s*", "-", pages)
        bits.append(html.escape(pages))
    return ", ".join(bits)


def normalise_doi(raw):
    """Strip 'doi:' prefixes and resolver URLs down to a bare DOI."""
    doi = raw.strip()
    doi = re.sub(r"(?i)^\s*doi\s*:?\s*", "", doi)
    # Fields sometimes hold a full resolver URL, occasionally doubled.
    while re.match(r"(?i)^https?://(dx\.)?doi\.org/", doi):
        doi = re.sub(r"(?i)^https?://(dx\.)?doi\.org/", "", doi)
    return doi.strip().rstrip(".")


def render_link(fields):
    doi = normalise_doi(clean(fields.get("doi", "")))
    if doi.startswith("10."):
        href = f"https://doi.org/{doi}"
        return (f' <a class="pub-link" href="{html.escape(href)}"'
                f' target="_blank" rel="noopener">doi</a>')
    url = clean(fields.get("url", ""))
    if url:
        # Some url fields actually contain a DOI ("Doi: 10.12720/...").
        maybe = normalise_doi(url)
        if maybe.startswith("10."):
            href = f"https://doi.org/{maybe}"
            label = "doi"
        elif re.match(r"(?i)^https?://", url):
            href, label = url, "link"
        else:
            return ""
        return (f' <a class="pub-link" href="{html.escape(href)}"'
                f' target="_blank" rel="noopener">{label}</a>')
    return ""


def render_entry(etype, fields):
    # clean() preserves trailing periods for initials; titles don't want one.
    title = re.sub(r"(?<![A-Z])\.$", "", clean(fields.get("title", "")))
    parts = [f'<li><span class="pub-title">{html.escape(title)}</span>']
    authors = render_authors(fields.get("author", ""))
    if authors:
        parts.append(f'<br><span class="pub-authors">{authors}</span>')
    venue = render_venue(etype, fields)
    if venue:
        parts.append(f'<br><span class="pub-venue">{venue}</span>')
    return "".join(parts) + render_link(fields) + "</li>"


def render_group(entries):
    """Group entries by descending year, preserving bib order within a year."""
    by_year = OrderedDict()
    for year in sorted({entry_year(f) for _, _, f in entries}, reverse=True):
        by_year[year] = [(t, f) for t, _, f in entries if entry_year(f) == year]
    lines = []
    for year, items in by_year.items():
        lines.append(f'<h4 class="pub-year">{year}</h4>')
        lines.append('<ul class="pub-list">')
        lines.extend(render_entry(t, f) for t, f in items)
        lines.append("</ul>")
    return lines


def build_section(entries):
    journals = [e for e in entries if e[0] in JOURNAL_TYPES]
    confs = [e for e in entries if e[0] in CONFERENCE_TYPES]
    total = len(journals) + len(confs)
    out = [
        '<section id="publications">',
        "  <h2>Research Publications</h2>",
        f'  <p class="pub-stats">{total} peer-reviewed publications &middot; '
        f"{len(journals)} journal articles &middot; {len(confs)} conference papers "
        "&middot; complete list below; see also the "
        '<a href="cv.pdf" target="_blank" rel="noopener">full CV</a>.</p>',
        '  <h3 class="pub-type" id="journal-articles">Journal Articles '
        f'<span class="count">({len(journals)})</span></h3>',
    ]
    out += render_group(journals)
    out.append('<h3 class="pub-type" id="conference-proceedings">Conference Proceedings '
               f'<span class="count">({len(confs)})</span></h3>')
    out += render_group(confs)
    out.append("</section>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if index.html is out of sync; write nothing")
    args = ap.parse_args()

    entries = parse_bib(BIB.read_text(encoding="utf-8"))
    section = build_section(entries)

    page = INDEX.read_text(encoding="utf-8")
    pattern = re.compile(r'<section id="publications">.*?</section>', re.S)
    if not pattern.search(page):
        sys.exit('error: <section id="publications"> not found in index.html')
    updated = pattern.sub(lambda _: section, page, count=1)

    if args.check:
        if updated != page:
            print("index.html is OUT OF SYNC with cv-src/own-bib.bib "
                  "- run: python3 tools/gen_pubs.py")
            sys.exit(1)
        print("index.html publications are in sync with cv-src/own-bib.bib")
        return

    if updated == page:
        print("index.html already up to date")
    else:
        INDEX.write_text(updated, encoding="utf-8")
        print(f"index.html publications regenerated from {BIB.name}")

    journals = sum(1 for e in entries if e[0] in JOURNAL_TYPES)
    confs = sum(1 for e in entries if e[0] in CONFERENCE_TYPES)
    print(f"  {journals} journal articles, {confs} conference papers, "
          f"{journals + confs} total")


if __name__ == "__main__":
    main()
