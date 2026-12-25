"""Extract a book PDF to text with PDF and printed page numbers, plus its table of contents.

Usage: python extract_book.py <book.pdf> <output dir (must be git-ignored)>
Writes text/<name>.txt (one "===== PDF p.N / printed p.M =====" line per page) and toc/<name>.txt.
Printed numbers come from page labels when the PDF has them, else from a lone number at the page edge; "?" if unknown.
Check a few pages by eye before citing.
"""
import os, re, sys
import pymupdf


def printed(page):
    label = page.get_label()
    if label:
        return label
    lines = [s.strip() for s in page.get_text().splitlines() if s.strip()]
    for s in lines[:2] + lines[-2:]:
        m = re.fullmatch(r'(\d{1,4})|(\d{1,4})\s*[|｜].*|.*[|｜]\s*(\d{1,4})', s)
        if m:
            return next(g for g in m.groups() if g)
    return '?'


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    src, out = sys.argv[1:3]
    name = re.sub(r'[^\w.-]+', '_', os.path.splitext(os.path.basename(src))[0])
    for d in ('text', 'toc'):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    doc = pymupdf.open(src)
    pages = [(i + 1, printed(p), p.get_text()) for i, p in enumerate(doc)]
    with open(os.path.join(out, 'text', name + '.txt'), 'w', encoding='utf-8', newline='\n') as f:
        for n, m, t in pages:
            f.write(f'===== PDF p.{n} / printed p.{m} =====\n{t}\n')
    with open(os.path.join(out, 'toc', name + '.txt'), 'w', encoding='utf-8', newline='\n') as f:
        for level, title, n in doc.get_toc():
            m = pages[n - 1][1] if 0 < n <= len(pages) else '?'
            f.write('  ' * (level - 1) + f"{title.replace(chr(0), '').strip()}\tPDF p.{n}\tprinted p.{m}\n")
    empty = [n for n, _, t in pages if len(t.strip()) < 20]
    print(f'{name}: pages {len(pages)}, printed number unknown {sum(m == "?" for _, m, _ in pages)}, almost no text {len(empty)} (look at these as images): {empty[:40]}')


if __name__ == '__main__':
    main()
