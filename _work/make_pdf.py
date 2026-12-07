#!/usr/bin/env python3
"""
Build the downloadable, print-ready book  ->  assets/Nhan-Thoai-Nguyen-Hong-Phuc.pdf

  * same data/*.json the website reads, so every word is Tin's, untouched
  * A5 book (148 x 210 mm), pages in print order:
      front cover · inside cover · half-title · frontispiece · title · colophon · epigraph · contents
      · every part opening on a right-hand page · the family's closing page · inside cover · back cover
  * mirrored margins (wider inner margin for the binding), running heads and page numbers on the outer edge
  * total page count is a multiple of 4, so it can be printed and folded/bound as a book
  * the look follows the website's book: Fraunces / Lora / Be Vietnam Pro / Patrick Hand, coral-rose-lilac

Each part is rendered on its own with headless Chrome (Chrome starts every document on a right-hand page,
so mirrored margins stay correct), then PyMuPDF joins them, adds blank pages, running heads, page numbers,
bookmarks and page labels.

Run:   python3 _work/make_pdf.py          (needs Google Chrome and `pip install --user pymupdf`)
"""
import html, json, os, re, shutil, subprocess, tempfile, time
from concurrent.futures import ThreadPoolExecutor

import fitz

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "assets", "Nhan-Thoai-Nguyen-Hong-Phuc.pdf")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
BUILD = os.path.join(HERE, "pdf-build")
MM = 72 / 25.4
W, H = 148, 210

book = json.load(open(f"{ROOT}/data/book.json"))
cover = book["cover"]
T = book["totals"]
esc = lambda s: html.escape(s, quote=True)
FONTS = (open(f"{HERE}/fonts/fonts.css").read() + open(f"{HERE}/fonts/fonts2.css").read()).replace("url(fonts/", f"url(file://{HERE}/fonts/")
PARTS = len(book["sections"]) - 2


_gid = [0]


def gtext(text, pt, weight=600, italic=False):
    """gradient title as inline SVG in px with no viewBox
    (Chrome prints CSS background-clip:text with a hairline box, and misplaces gradients inside a scaled viewBox)"""
    _gid[0] += 1
    g = f"g{_gid[0]}"
    px = pt * 4 / 3
    w = len(text) * px * (0.5 if italic else 0.56) + px * 0.5           # roughly the width of the words
    h = px * 1.28
    font = f"{'italic ' if italic else ''}{weight} {px:.1f}px Fraunces, Lora, serif"
    return (f'<svg class="gsvg" aria-hidden="true" width="{w:.0f}" height="{h:.0f}" style="display:inline-block;vertical-align:top;overflow:visible">'
            f'<defs><linearGradient id="{g}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{w:.0f}" y2="{px * .3:.0f}">'
            f'<stop offset="0" stop-color="#f2603f"/><stop offset=".55" stop-color="#e8497e"/><stop offset="1" stop-color="#9a6cf0"/></linearGradient></defs>'
            f'<text x="{w / 2:.0f}" y="{px:.0f}" text-anchor="middle" fill="url(#{g})" style="font: {font}">{esc(text)}</text></svg>')


def sec_name(s):
    return "Mở đầu" if s["id"] == "open" else "HẾT" if s["id"] == "end" else f"Phần {s['label']}"


BASE_CSS = r"""
:root {
  --ink: #3a2433; --muted: #7d6272; --accent: #d9482f; --coral: #ff7a59; --rose: #ff8fa8; --line: #efd5cc; --tint: #fdf0eb;
  --grad: linear-gradient(135deg, #ff8a5c 0%, #ff6f91 58%, #b78cff 118%);
  --grad-text: linear-gradient(100deg, #f2603f, #e8497e 55%, #9a6cf0);
  --display: 'Fraunces', 'Lora', Georgia, serif; --read: 'Lora', Georgia, serif;
  --ui: 'Be Vietnam Pro', system-ui, sans-serif; --hand: 'Patrick Hand', 'Be Vietnam Pro', cursive;
}
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; font: 400 10.2pt/1.66 var(--read); color: var(--ink); orphans: 3; widows: 3; }
a { color: inherit; text-decoration: none; }
h1, h2 { margin: 0; font-family: var(--display); font-weight: 600; }
.ot { position: absolute; left: 0; top: 0; font-size: 1pt; line-height: 1; color: transparent; white-space: nowrap; }
.eyebrow { font: 600 7.2pt var(--ui); letter-spacing: .22em; text-transform: uppercase; color: var(--accent); margin: 0; }
.ornament { width: 34mm; height: .55mm; margin: 6mm auto; background: linear-gradient(90deg, transparent, var(--coral), var(--rose), transparent); position: relative; }
.ornament::after { content: ""; position: absolute; left: 50%; top: 50%; width: 2.4mm; height: 2.4mm; transform: translate(-50%, -50%) rotate(45deg); background: var(--grad); }
"""

# full pages without running heads: covers, front matter
SHEET_CSS = r"""
@page { size: 148mm 210mm; margin: 0; }
.sheet { position: relative; width: 148mm; height: 209.6mm; overflow: hidden; break-after: page; display: flex; flex-direction: column; align-items: center; text-align: center; }
.sheet:last-child { break-after: auto; }
.sheet.r { padding: 24mm 15mm 22mm 20mm; }   /* right-hand page: binding on the left */
.sheet.v { padding: 24mm 20mm 22mm 15mm; }   /* left-hand page: binding on the right */

/* ---- covers: the same coral → rose → lilac book as on the website ---- */
.cover { color: #3a2433; padding: 14mm 12mm 12mm; justify-content: flex-start; background: #f7f1ea; }
.cover .art { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: 50% 42%; }
.cover .words { position: absolute; z-index: 1; left: 10mm; right: 10mm; top: 12mm; text-align: center; }
.cover .words .tag { font: 15pt/1 var(--hand); letter-spacing: .01em; text-transform: none; color: #c2412d; margin: 0; }
.cover .words h1 { font: 400 40pt/1 var(--hand); letter-spacing: 0; margin: 1.5mm 0 2mm; color: #3a2433; }
.cover .words .sub { font: italic 500 11pt/1.3 var(--display); color: #6d5160; margin: 0; }
.cover .foot { position: absolute; z-index: 1; left: 0; right: 0; bottom: 12mm; display: flex; align-items: center; justify-content: center; gap: 2.2mm; }
.cover .foot img { width: 8mm; height: 8mm; }
.cover .author { font: 15pt/1 var(--hand); letter-spacing: .01em; text-transform: none; margin: 0; color: #3a2433; }
.cover .nick { font: 15pt/1 var(--hand); color: #c2412d; margin: 0; }

.back { justify-content: center; padding: 18mm 18mm 14mm; }
.back .sun { width: 24mm; margin: 0 auto 4mm; filter: drop-shadow(0 1.5mm 3mm rgba(150, 40, 40, .35)); }
.back h2 { font-size: 22pt; color: #fff; margin: 0 0 1mm; }
.back .tag { margin-bottom: 7mm; }
.back .verse { white-space: pre-line; margin: 0 0 7mm; padding: 5mm 6mm; border-radius: 4mm; background: rgba(255, 255, 255, .16); border: .3mm solid rgba(255, 255, 255, .4);
  font: italic 10.5pt/1.6 var(--read); color: #fff; }
.back .verse cite { display: block; margin-top: 2mm; font: 500 7pt var(--ui); font-style: normal; color: #ffd7cb; }
.back .blurb { font: 10pt/1.6 var(--read); color: #fff3ee; margin: 0 0 4mm; }
.back .facts { font: 600 7.4pt var(--ui); letter-spacing: .12em; text-transform: uppercase; color: #ffe2d6; margin: 0; }
.back .bottom { margin-top: auto; font: 8pt/1.6 var(--ui); color: #ffe6dc; }
.back .bottom b { display: block; font: 600 9pt var(--ui); color: #fff; letter-spacing: .04em; }

/* ---- front matter ---- */
.half { justify-content: center; padding-bottom: 50mm; }
.half img { width: 13mm; margin-bottom: 5mm; }
.half h1 { font-size: 26pt; }
.front-photo { justify-content: center; }
.polaroid { position: relative; width: 74mm; padding: 3.5mm 3.5mm 12mm; background: #fff; border-radius: 1.5mm; transform: rotate(-2deg);
  box-shadow: 0 4mm 8mm -3mm rgba(200, 70, 60, .45), 0 .4mm 1.2mm rgba(120, 50, 50, .15); }
.polaroid img { display: block; width: 100%; aspect-ratio: 4 / 5; object-fit: cover; object-position: 50% 28%; border-radius: .8mm; }
.polaroid::before { content: ""; position: absolute; top: -3.4mm; left: 50%; width: 24mm; height: 7mm; transform: translateX(-50%) rotate(-3deg); border-radius: .8mm;
  background: linear-gradient(135deg, rgba(255, 190, 170, .8), rgba(255, 150, 175, .6)); border: .25mm solid rgba(255, 255, 255, .8); }
.polaroid figcaption { position: absolute; left: 0; right: 0; bottom: 2.6mm; font: 17pt/1 var(--hand); color: var(--ink); }
.title-page { justify-content: center; }
.title-page h1 { font-size: 42pt; line-height: 1.02; margin: 3mm 0 2.5mm; }
.title-page .sub { font: italic 500 13pt/1.3 var(--display); margin: 0 0 2mm; }
.title-page .tagline { font: italic 10pt var(--read); color: var(--muted); margin: 0; }
.title-page .by { font: 600 13pt var(--display); margin: 0; }
.title-page .by em { font-weight: 400; color: var(--muted); }
.title-page .dates { font: 500 8pt var(--ui); color: var(--muted); margin: 1.2mm 0 0; letter-spacing: .04em; }
.title-page .credits { font: italic 9.2pt var(--read); color: var(--muted); margin: 6mm 0 0; }
.title-page .home { margin-top: auto; display: flex; align-items: center; gap: 2mm; font: 600 8.5pt var(--display); color: var(--ink); }
.title-page .home img { width: 7mm; }
.colophon { justify-content: flex-end; font: 8.4pt/1.65 var(--read); color: var(--muted); }
.colophon p { margin: 0 0 2.4mm; }
.colophon b { color: var(--ink); }
.epigraph { justify-content: center; padding-bottom: 40mm; }
.epi { white-space: pre-line; padding: 6mm 7mm; border-radius: 5mm; background: var(--tint); border: .3mm solid var(--line); font: italic 11pt/1.7 var(--read); margin: 0; }
.epi cite { display: block; font: 500 7.4pt var(--ui); font-style: normal; color: var(--muted); margin-top: 2.4mm; }
"""

# flowing pages: contents and the parts; running heads / page numbers are stamped afterwards
FLOW_CSS = r"""
@page { size: 148mm 210mm; margin: 19mm 14mm 21mm 19mm; }
@page :left  { margin-left: 14mm; margin-right: 19mm; }
@page :right { margin-left: 19mm; margin-right: 14mm; }

/* contents */
.toc-head { text-align: center; margin: 4mm 0 8mm; }
.toc-head h1 { font-size: 24pt; margin-top: 1.5mm; }
.toc { font-size: 8.7pt; line-height: 1.38; }
.toc .row { display: flex; align-items: baseline; gap: 1.6mm; padding: .45mm 0; break-inside: avoid; }
.toc .sec { margin-top: 4.5mm; font: 600 9.6pt var(--ui); color: var(--accent); break-after: avoid; }
.toc .sec:first-child { margin-top: 0; }
.toc .sec small { font: 400 7.4pt var(--ui); color: var(--muted); }
.toc .no { flex: none; width: 8mm; text-align: right; font: 600 7.4pt var(--ui); color: var(--accent); }
.toc .tt { flex: 0 1 auto; min-width: 0; }
.toc .dots { flex: 1 1 4mm; min-width: 4mm; border-bottom: .25mm dotted #d9b1a7; transform: translateY(-.9mm); }
.toc .pg { flex: none; width: 9mm; text-align: right; font: 500 8pt var(--ui); color: var(--muted); }

/* part openers */
.opener { text-align: center; padding-top: 24mm; }
.opener h1 { font-size: 64pt; line-height: 1.05; margin-top: 1mm; }
.opener h1.word { font-size: 36pt; margin-top: 2mm; }
.opener h1 { position: relative; }
.opener .end-note { font: italic 10.4pt/1.6 var(--read); color: var(--muted); max-width: 92mm; margin: 5mm auto 0; }
.opener .ornament { margin: 7mm auto 10mm; }
.opener.solo { padding-top: 10mm; }
.interlude { margin: 0 auto; break-inside: avoid; text-align: center; }
.interlude + .interlude { margin-top: 5mm; }
.interlude img { display: block; margin: 0 auto; max-width: 100%; max-height: 112mm; width: auto; border-radius: 2.5mm; box-shadow: 0 1.6mm 4mm -1.5mm rgba(120, 50, 50, .45); }
.opener.two { padding-top: 14mm; }
.opener.two .imgs { display: flex; gap: 5mm; justify-content: center; align-items: flex-start; }
.opener.two .interlude { flex: 1 1 0; margin: 0; }
.opener.two .interlude img { max-height: 92mm; }
.opener.two .interlude + .interlude { margin-top: 0; }
.interlude figcaption { font: italic 8.6pt var(--read); color: var(--muted); margin-top: 2.6mm; }
.after-opener { break-before: page; }

/* Tin's text, styled like the reader */
.prose p { margin: 0 0 2.7mm; text-align: justify; hyphens: none; overflow-wrap: break-word; }
.entry-no { break-after: avoid; text-align: center; margin: 10mm 0 5mm; font: 600 21pt/1 var(--display); }
.prose > .entry-no:first-child { margin-top: 0; }
.entry-no .num { display: inline-block; position: relative; padding: 0 5mm; }
.entry-no .num::before, .entry-no .num::after { content: ""; position: absolute; top: 52%; width: 12mm; height: .45mm; background: linear-gradient(90deg, transparent, var(--coral)); }
.entry-no .num::before { right: 100%; } .entry-no .num::after { left: 100%; transform: scaleX(-1); }
.bq { margin: 4.4mm 0 4.6mm; padding: .6mm 0 .6mm 4mm; border-left: 1mm solid var(--coral); font-style: italic; break-inside: avoid; }
.bq p { margin: 0; text-align: left; white-space: pre-line; }
.bq cite { display: block; font: 500 7.4pt var(--ui); font-style: normal; color: var(--muted); margin-top: 1.4mm; }
.prose .ln { font: 600 10.6pt/1.45 var(--display); color: var(--accent); margin: 0 0 1.6mm; text-align: left; break-after: avoid; }
.prose .ln + p, .prose .ln + .bq { margin-top: 2mm; }
.prose .ln.end-mark { text-align: center; font: 13pt/1.4 var(--hand); letter-spacing: .04em; color: var(--muted); margin: 8mm 0 0; }

/* the family's page after Tin's last line */
.keep { break-inside: avoid; margin: 12mm 2mm 0; padding: 8mm 7mm 7mm; text-align: center; border-radius: 6mm; background: var(--tint); border: .3mm solid var(--line); }
.keep img.face { width: 48mm; margin: 0 auto; display: block; border-radius: 2mm; }
.end-sun { width: 16mm; margin: 0 auto 2mm; display: block; }
.prose .keep p { text-align: center; }
.keep .said { font: italic 600 14pt/1.25 var(--display); margin: 0 0 3mm; }
.keep .hold { font: 9.8pt/1.65 var(--read); color: var(--muted); margin: 0 0 3.5mm; }
.keep .grow { font: italic 600 12.5pt/1.3 var(--display); margin: 0 0 4mm; }
.keep .love { font: 500 7.6pt var(--ui); letter-spacing: .08em; color: var(--muted); margin: 0; }
"""


def doc(title, css, body):
    return (f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{esc(title)}</title>'
            f"<style>{FONTS}\n{BASE_CSS}\n{css}</style></head><body>{body}</body></html>")


def asset(p):
    return "../../" + p


# ------------------------------------------------------------------ pages

def front_cover():
    return doc("Bìa trước", SHEET_CSS, f"""
    <section class="sheet cover">
      <img class="art" src="{asset('assets/img/cover-sketch.jpg')}" alt="">
      <div class="words">
        <p class="tag">{esc(cover['tagline'])}</p>
        <h1>{esc(cover['title'])}</h1>
        <p class="sub">{esc(cover['subtitle'])}</p>
      </div>
      <div class="foot"><img src="{asset('assets/icons/sun-256.png')}" alt="">
        <p class="author">{esc(cover['author'])}</p><p class="nick">({esc(cover['nick'])})</p>
      </div>
    </section>""")


def back_cover():
    return doc("Bìa sau", SHEET_CSS, f"""
    <section class="sheet cover back">
      <img class="sun" src="{asset('assets/icons/sun.png')}" alt="">
      <h2>{esc(cover['title'])}</h2>
      <p class="tag">{esc(cover['subtitle'])}</p>
      <blockquote class="verse">{esc(cover['epigraph'])}<cite>{esc(cover['epigraphSrc'])}</cite></blockquote>
      <p class="blurb">Tin tự giới thiệu quyển sách là “{esc(cover['credits'][2].lower())}”.<br>Hai trăm mục để đọc thong thả, lúc nào tò mò thì ghé.</p>
      <p class="facts">{T['entries']} mục · {PARTS} phần · khoảng {round(T['words'] / 1000)}.000 từ</p>
      <p class="bottom"><b>{esc(cover['author'])} ({esc(cover['nick'])})</b>{esc(cover['dates'])}<br>Xây cùng với sự yêu thương của gia đình</p>
    </section>""")


def front_matter():
    return doc("Trang đầu", SHEET_CSS, f"""
    <section class="sheet r half">
      <img src="{asset('assets/icons/sun-256.png')}" alt="">
      <h1>{gtext(cover['title'], 26)}</h1>
      <div class="ornament"></div>
    </section>
    <section class="sheet v front-photo">
      <figure class="polaroid"><img src="{asset(cover['photo'])}" alt=""><figcaption>{esc(cover['nick'])}</figcaption></figure>
    </section>
    <section class="sheet r title-page">
      <p class="eyebrow">{esc(cover['credits'][0])}</p>
      <h1>{esc(cover['title'])}</h1>
      <p class="sub">{gtext(cover['subtitle'], 13, 500, True)}</p>
      <p class="tagline">{esc(cover['tagline'])}</p>
      <div class="ornament"></div>
      <p class="by">{esc(cover['author'])} <em>({esc(cover['nick'])})</em></p>
      <p class="dates">{esc(cover['dates'])}</p>
      <p class="credits">{esc(cover['credits'][1])} · {esc(cover['credits'][2])}</p>
      <div class="home"><img src="{asset('assets/icons/sun-256.png')}" alt="">Nhà của Tin</div>
    </section>
    <section class="sheet v colophon">
      <p><b>{esc(cover['title'])}</b> · {esc(cover['subtitle'])}</p>
      <p>{esc(cover['author'])} ({esc(cover['nick'])}) · {esc(cover['dates'])}</p>
      <p>{T['entries']} mục · {PARTS} phần · khoảng {round(T['words'] / 1000)}.000 từ</p>
      <p>Bản sách này do gia đình thực hiện để gìn giữ và chia sẻ quyển sách.<br>Chữ nghĩa của Tin, trình bày lại cho dễ đọc.</p>
      <p>Bìa: phác họa từ một tấm ảnh gia đình.</p>
      <p>Xây cùng với sự yêu thương của gia đình</p>
    </section>
    <section class="sheet r epigraph">
      <blockquote class="epi">{esc(cover['epigraph'])}<cite>{esc(cover['epigraphSrc'])}</cite></blockquote>
    </section>
    <section class="sheet v"></section>""")


def contents(folio):
    pg = lambda k: str(folio.get(k, "000"))
    out = ['<header class="toc-head"><p class="eyebrow">Nhàn Thoại</p><h1>' + gtext("Mục lục", 24) + '</h1><div class="ornament"></div></header><div class="toc">']
    for s in book["sections"]:
        rng = f' <small>· mục {s["entries"][0]}–{s["entries"][1]}</small>' if s["entries"] else ""
        out.append(f'<div class="row sec"><span class="tt">{sec_name(s)}{rng}</span><span class="dots"></span><span class="pg">{pg("sec-" + s["id"])}</span></div>')
        for p in s["pages"]:
            for n, title in p.get("heads", []):
                out.append(f'<div class="row"><span class="no">{n}</span><span class="tt">{esc(title)}</span><span class="dots"></span><span class="pg">{pg("e" + str(n))}</span></div>')
    out.append("</div>")
    return doc("Mục lục", FLOW_CSS, "\n".join(out))


def block(b):
    t, x = b["t"], esc(b["x"])
    if t == "n":
        return f'<h2 class="entry-no"><span class="ot">{x}</span><span class="num">{gtext(b["x"], 21)}</span></h2>'
    if t == "q":
        s = f"<cite>{esc(b['s'])}</cite>" if b.get("s") else ""
        return f'<blockquote class="bq"><p>{x}</p>{s}</blockquote>'
    if t == "l":
        if b["x"] == "Lời cuối":
            return ""
        return f'<p class="ln{" end-mark" if b["x"] == "HẾT" else ""}">{x}</p>'
    return f"<p>{x}</p>"


def part(s):
    blocks = json.load(open(f"{ROOT}/data/{s['id']}.json"))["pages"]
    name = sec_name(s)
    imgs = "".join(f'<figure class="interlude"><img src="{asset(im["src"])}" alt="">'
                   + (f'<figcaption>{esc(im["cap"])}</figcaption>' if im["cap"] else "") + "</figure>" for im in s["images"])
    if s["id"] == "end":
        head = f'<img class="end-sun" src="{asset("assets/icons/sun.png")}" alt="">'
    elif s["id"] == "open":
        head = '<p class="eyebrow">Nhàn Thoại</p><h1 class="word">' + gtext('Mở đầu', 36) + '</h1>'
    else:
        head = f'<p class="eyebrow">Phần</p><h1><span class="ot">{name}</span>{gtext(s["label"], 64)}</h1>'
    cls = "opener" + ("" if imgs else " solo") + (" two" if len(s["images"]) > 1 else "")
    out = [f'<section class="{cls}">{head}<div class="ornament"></div><div class="imgs">{imgs}</div></section>',
           f'<div class="prose{" after-opener" if imgs else ""}">']
    for page in blocks:
        out.extend(block(b) for b in page)
    if s["id"] == "end":
        out.append(f'<aside class="keep"><img class="face" src="{asset("assets/img/portrait-happy.jpg")}" alt=""></aside>')
    out.append("</div>")
    return doc(name, FLOW_CSS, "\n".join(out))


# ------------------------------------------------------------------ rendering

def render(name, page_html):
    src = os.path.join(BUILD, name + ".html")
    pdf = os.path.join(BUILD, name + ".pdf")
    open(src, "w", encoding="utf8").write(page_html)
    profile = tempfile.mkdtemp(prefix="chrome-pdf-")
    try:
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--generate-pdf-document-outline",
                        "--allow-file-access-from-files", f"--user-data-dir={profile}", f"--print-to-pdf={pdf}", "file://" + src],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=900)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    return pdf


def render_all(jobs):
    t = time.time()
    with ThreadPoolExecutor(max_workers=4) as ex:
        res = dict(zip(jobs, ex.map(lambda k: render(k, jobs[k]), jobs)))
    print(f"  rendered {len(jobs)} documents in {time.time() - t:.0f}s")
    return res


# ------------------------------------------------------------------ assembling

class Stamp:
    """running heads and page numbers in Be Vietnam Pro, on the outer edge of each page"""
    def __init__(self):
        self.f5 = fitz.Font(fontfile=f"{HERE}/fonts/BeVietnamPro-500.ttf")
        self.f6 = fitz.Font(fontfile=f"{HERE}/fonts/BeVietnamPro-600.ttf")

    def tracked(self, page, text, size, font, y, right_edge=None, left_edge=None, track=0.18, color=(0.49, 0.38, 0.45)):
        widths = [font.text_length(ch, size) + size * track for ch in text]
        total = sum(widths) - size * track
        x = (right_edge - total) if right_edge is not None else left_edge
        tw = fitz.TextWriter(page.rect)
        for ch, w_ in zip(text, widths):
            tw.append((x, y), ch, font=font, fontsize=size)
            x += w_
        tw.write_text(page, color=color)

    def apply(self, page, folio, head, recto):
        outer_l, outer_r = 14 * MM, (W - 14) * MM
        if head:
            y = 12.2 * MM
            if recto:
                self.tracked(page, head.upper(), 6.4, self.f6, y, right_edge=outer_r)
            else:
                self.tracked(page, head.upper(), 6.4, self.f6, y, left_edge=outer_l)
        if folio:
            y = (H - 11) * MM
            s = str(folio)
            if recto:
                self.tracked(page, s, 8, self.f5, y, right_edge=outer_r, track=0.04, color=(0.85, 0.28, 0.18))
            else:
                self.tracked(page, s, 8, self.f5, y, left_edge=outer_l, track=0.04, color=(0.85, 0.28, 0.18))


def outline_entries(pdf):
    """page (1-based, inside this part) of every entry number, from Chrome's heading outline"""
    found = {}
    for lvl, title, p in fitz.open(pdf).get_toc():
        m = re.match(r"\s*(\d+)\s*$", title)
        if lvl >= 2 and m:
            found["e" + m.group(1)] = p
    return found


def assemble(files, toc_pages_expected=None):
    """interior = everything between the inside covers; returns (interior pages info, folios for the contents)"""
    interior = []          # (source pdf, page index or None for blank, kind, head)
    folio = {}

    def pad_to_recto():
        if len(interior) % 2 == 1:
            interior.append((None, None, "blank", None))

    def add(pdf, kind, head, key=None, entries=None):
        pad_to_recto()
        start = len(interior)
        n = len(fitz.open(pdf))
        for i in range(n):
            interior.append((pdf, i, kind if i else kind + "-first", head))
        if key:
            folio[key] = start + 1
        for k, p in (entries or {}).items():
            folio[k] = start + p
        return n

    add(files["front"], "front", None)
    n_toc = add(files["toc"], "toc", "Mục lục")
    if toc_pages_expected is not None and n_toc != toc_pages_expected:
        raise SystemExit("contents changed length between passes")
    for s in book["sections"]:
        add(files[s["id"]], "body", sec_name(s), "sec-" + s["id"], outline_entries(files[s["id"]]))
    # the printed book needs a multiple of 4 pages: covers (4) + interior
    while (len(interior) + 4) % 4:
        interior.append((None, None, "blank", None))
    return interior, folio, n_toc


def build_pdf(files, interior, folio):
    out = fitz.open()
    out.insert_pdf(fitz.open(files["cover"]))
    out.new_page(width=W * MM, height=H * MM)                       # inside front cover
    stamp = Stamp()
    cache = {}
    for i, (pdf, idx, kind, head) in enumerate(interior):
        if pdf is None:
            out.new_page(width=W * MM, height=H * MM)
            continue
        src = cache.setdefault(pdf, fitz.open(pdf))
        out.insert_pdf(src, from_page=idx, to_page=idx)
        page = out[-1]
        recto = i % 2 == 0
        n = i + 1
        if kind.startswith("front"):
            continue
        if kind.endswith("-first"):                                  # part openers and the first contents page: no head, no number
            continue
        if not page.get_text().strip() and not page.get_images():
            continue
        page.wrap_contents()
        stamp.apply(page, n, head if recto else "Nhàn Thoại", recto)
    out.new_page(width=W * MM, height=H * MM)                       # inside back cover
    out.insert_pdf(fitz.open(files["back"]))

    # bookmarks point at PDF pages (interior page n is PDF page n + 2)
    toc = [[1, "Bìa", 1], [1, "Trang tên sách", 5], [1, "Mục lục", folio["toc"] + 2]]
    for s in book["sections"]:
        toc.append([1, sec_name(s), folio["sec-" + s["id"]] + 2])
        for p in s["pages"]:
            for n, title in p.get("heads", []):
                if "e" + str(n) in folio:
                    toc.append([2, f"{n} · {title}", folio["e" + str(n)] + 2])
    toc.append([1, "Bìa sau", len(out)])
    out.set_toc(toc)
    # page labels: the viewer shows the same numbers as printed on the pages
    out.set_page_labels([
        {"startpage": 0, "prefix": "Bìa ", "style": "D", "firstpagenum": 1},
        {"startpage": 2, "prefix": "", "style": "D", "firstpagenum": 1},
        {"startpage": len(out) - 2, "prefix": "Bìa sau ", "style": "D", "firstpagenum": 1},
    ])
    out.set_metadata({"title": f"{cover['title']} · {cover['author']} ({cover['nick']})", "author": cover["author"],
                      "subject": cover["subtitle"], "keywords": "Nhàn Thoại, Nguyễn Hồng Phúc, Tin",
                      "creator": "Gia đình · Nhà của Tin"})
    out.save(OUT, garbage=4, deflate=True, deflate_fonts=True)
    return len(out)


if __name__ == "__main__":
    os.makedirs(BUILD, exist_ok=True)
    jobs = {"cover": front_cover(), "back": back_cover(), "front": front_matter(), "toc": contents({})}
    for s in book["sections"]:
        jobs[s["id"]] = part(s)
    print("pass 1")
    files = render_all(jobs)
    interior, folio, n_toc = assemble(files)
    folio["toc"] = 7                                                  # contents starts right after the 6 front-matter pages
    print("pass 2 (contents with page numbers)")
    files.update(render_all({"toc": contents(folio)}))
    interior, folio2, _ = assemble(files, n_toc)
    folio2["toc"] = 7
    assert folio2 == folio, "page numbers moved between passes"
    total = build_pdf(files, interior, folio)
    shutil.rmtree(BUILD, ignore_errors=True)
    print(f"wrote {OUT}: {total} pages, {os.path.getsize(OUT) / 1e6:.1f} MB")
