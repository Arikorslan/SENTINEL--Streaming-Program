"""Build docs/manual/Sentinel-CCTV-User-Manual-<version>.pdf from source/manual.html.

Steps: optimise screenshots (PNG -> JPEG), number chapters/sections/figures, render with
Chromium (two passes so the table of contents has real page numbers), stamp running headers and
footers, add PDF bookmarks and metadata.

    python docs/manual/tools/build_manual.py

Requires: playwright (with Chromium), pypdf, reportlab, opencv-python-headless.
"""

from __future__ import annotations

import html
import io
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import cv2
from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas

MANUAL = Path(__file__).resolve().parent.parent
ROOT = MANUAL.parent.parent
IMAGES = MANUAL / "images"
sys.path.insert(0, str(ROOT))
from server import __version__ as VERSION  # noqa: E402

OUTPUT = MANUAL / f"Sentinel-CCTV-User-Manual-{VERSION}.pdf"
RELEASE_DATE = "October 2026"
MAX_IMAGE_WIDTH = 2200
JPEG_QUALITY = 86


@dataclass
class Heading:
    level: int
    ident: str
    title: str
    number: str
    marker: str
    page: int = 0


# ---- Images -------------------------------------------------------------------------------------


def optimise_images() -> None:
    """Convert captured PNG screenshots to compact JPEGs (the PDF and the package stay small)."""
    for png in sorted(IMAGES.glob("*.png")):
        image = cv2.imread(str(png))
        if image is None:
            raise SystemExit(f"Unreadable image: {png}")
        height, width = image.shape[:2]
        if width > MAX_IMAGE_WIDTH:
            scale = MAX_IMAGE_WIDTH / width
            image = cv2.resize(image, (MAX_IMAGE_WIDTH, round(height * scale)), cv2.INTER_AREA)
        target = png.with_suffix(".jpg")
        cv2.imwrite(str(target), image, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        png.unlink()
        print("optimised", target.name)


# ---- HTML assembly ------------------------------------------------------------------------------

HEADING = re.compile(r'<h([12]) id="([^"]+)">(.*?)</h\1>', re.S)


def number_headings(body: str) -> tuple[str, list[Heading]]:
    headings: list[Heading] = []
    chapter = section = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal chapter, section
        level, ident, title = int(match[1]), match[2], match[3].strip()
        if level == 1:
            chapter, section = chapter + 1, 0
            number = str(chapter)
        else:
            section += 1
            number = f"{chapter}.{section}"
        marker = f"ZQ{len(headings):03d}QZ"
        headings.append(Heading(level, ident, re.sub(r"<[^>]+>", "", title), number, marker))
        mark = f'<span class="mk">{marker}</span>'
        if level == 1:
            return (
                f'<section class="chapter-start"><p class="eyebrow">Chapter {number}</p>'
                f'<h1 id="{ident}">{mark}{title}</h1></section>'
            )
        return f'<h2 id="{ident}">{mark}<span class="num">{number}</span>{title}</h2>'

    return HEADING.sub(replace, body), headings


def number_figures(body: str) -> str:
    count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return f'<figcaption><span class="fig">Figure {count}</span> '

    return re.sub(r"<figcaption>", replace, body)


def fill_xrefs(body: str, headings: list[Heading]) -> str:
    numbers = {h.ident: h.number for h in headings}

    def replace(match: re.Match[str]) -> str:
        ident = match[1]
        if ident not in numbers:
            raise SystemExit(f"Unknown cross-reference: #{ident}")
        return f'<a href="#{ident}" class="xref">{numbers[ident]}</a>'

    return re.sub(r'<a href="#([^"]+)" class="xref"></a>', replace, body)


def absolute_images(body: str) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match[1]
        path = IMAGES / name
        if not path.exists():
            raise SystemExit(f"Missing image: {path}")
        return f'src="{path.as_uri()}"'

    return re.sub(r'src="images/([^"]+)"', replace, body)


def toc_html(headings: list[Heading]) -> str:
    rows = []
    for h in headings:
        page = str(h.page) if h.page else "&nbsp;"
        cls = "toc1" if h.level == 1 else "toc2"
        rows.append(
            f'<a class="{cls}" href="#{h.ident}"><span class="tn">{h.number}</span>'
            f'<span class="tt">{html.escape(h.title)}</span><span class="dots"></span>'
            f'<span class="tp">{page}</span></a>'
        )
    return "\n".join(rows)


def cover_html() -> str:
    hero = (IMAGES / "web-02b-grid.jpg").as_uri()
    return f"""
<section class="cover">
  <div class="cover-top">
    <div class="brand"><span class="logo">◈</span> SENTINEL</div>
    <div class="edition">Version {VERSION} · {RELEASE_DATE}</div>
  </div>
  <div class="cover-title">
    <p class="kicker">PRIVATE CAMERA OPERATIONS</p>
    <h1 class="title">User Manual</h1>
    <p class="subtitle">Live view, recording, alerts, webcam agents and GPU acceleration:
    browser and desktop dashboards for Windows, Linux and Raspberry Pi.</p>
  </div>
  <div class="hero"><img src="{hero}"></div>
  <div class="cover-foot">
    <span>Sentinel CCTV {VERSION}</span><span>Developed by Ariko &amp; Arena</span>
  </div>
</section>"""


CSS = """
@page { size: A4; margin: 21mm 17mm 19mm 17mm; }
@page cover { margin: 0; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: 'Liberation Sans', 'DejaVu Sans', sans-serif; font-size: 10.2pt;
       line-height: 1.5; color: #1d2733; margin: 0; }
.mk { font-size: 1px; color: #ffffff; letter-spacing: 0; }
h1, h2, h3, .title, .brand, .eyebrow, .toc-title { font-family: 'Noto Sans CJK SC',
       'DejaVu Sans', sans-serif; }
/* Cover */
.cover { page: cover; height: 297mm; width: 210mm; position: relative; overflow: hidden;
         background: radial-gradient(circle at 85% 8%, #134e4a 0, rgba(19,78,74,0) 45%),
                     linear-gradient(160deg, #0b1118 0%, #0e1a24 55%, #0b1118 100%);
         color: #e6edf3; padding: 22mm 20mm; break-after: page; }
.cover-top { display: flex; justify-content: space-between; align-items: center; }
.brand { font-size: 17pt; font-weight: 700; letter-spacing: .32em; }
.logo { color: #5eead4; }
.edition { font-size: 9.5pt; color: #8b9bab; letter-spacing: .06em; }
.cover-title { margin-top: 30mm; }
.kicker { color: #5eead4; font-size: 9.5pt; letter-spacing: .28em; font-weight: 700; margin: 0; }
.title { font-size: 46pt; line-height: 1.05; margin: 4mm 0 5mm; font-weight: 700; color: #fff; }
.subtitle { font-size: 12.5pt; color: #a9b7c4; max-width: 150mm; margin: 0; }
.hero { position: absolute; left: 20mm; right: 20mm; top: 128mm; border-radius: 4mm;
        overflow: hidden; border: 1px solid #2f4a52; }
.hero img { width: 100%; display: block; }
.cover-foot { position: absolute; left: 20mm; right: 20mm; bottom: 16mm; display: flex;
              justify-content: space-between; font-size: 9pt; color: #8b9bab;
              border-top: 1px solid #253442; padding-top: 4mm; }
/* Contents */
.toc { break-after: page; }
.toc-title { font-size: 24pt; margin: 0 0 2mm; color: #0b1118; }
.toc-sub { color: #5b6b7a; margin: 0 0 7mm; }
.toc a { display: flex; align-items: baseline; text-decoration: none; color: #1d2733; }
.toc1 { font-weight: 700; font-size: 11pt; margin-top: 3.2mm; }
.toc2 { font-size: 9.6pt; margin-left: 9mm; color: #3b4a59 !important; margin-top: .6mm; }
.tn { width: 9mm; flex: none; color: #0f766e; }
.toc2 .tn { width: 10mm; color: #5b6b7a; }
.dots { flex: 1; border-bottom: 1px dotted #a7b3bf; margin: 0 2mm; transform: translateY(-1mm); }
.tp { min-width: 7mm; text-align: right; }
/* Chapters */
.chapter-start { break-before: page; border-bottom: 2px solid #14b8a6; margin-bottom: 6mm;
                 padding-bottom: 2mm; }
.eyebrow { color: #0f766e; font-size: 9pt; letter-spacing: .25em; font-weight: 700;
           text-transform: uppercase; margin: 0; }
h1 { font-size: 22pt; margin: 1mm 0 0; color: #0b1118; line-height: 1.2; }
h2 { font-size: 13.5pt; color: #0b1118; margin: 7mm 0 2.5mm; break-after: avoid; }
h2 .num { color: #0f766e; margin-right: 3mm; }
p { margin: 0 0 3mm; }
p.lead { font-size: 11.5pt; color: #33424f; }
a { color: #0f766e; }
code, pre, kbd { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.6pt; }
code { background: #eef3f6; border-radius: 1mm; padding: .2mm 1mm; color: #0b3b52;
       overflow-wrap: anywhere; }
pre { background: #0f1720; color: #d7e3ec; padding: 3.5mm 4mm; border-radius: 2mm;
      white-space: pre-wrap; break-inside: avoid; margin: 0 0 4mm; line-height: 1.45; }
kbd { border: 1px solid #b8c4cf; border-bottom-width: 2px; border-radius: 1mm; padding: 0 1.2mm;
      background: #f7f9fb; }
ul, ol { margin: 0 0 4mm; padding-left: 6mm; }
li { margin-bottom: 1.4mm; }
ol.steps { list-style: none; counter-reset: step; padding-left: 0; }
ol.steps li { counter-increment: step; position: relative; padding-left: 10mm; min-height: 7mm;
              break-inside: avoid; }
ol.steps li::before { content: counter(step); position: absolute; left: 0; top: -.2mm;
                      width: 6.4mm; height: 6.4mm; border-radius: 50%; background: #0f766e;
                      color: #fff; font-weight: 700; font-size: 9pt; text-align: center;
                      line-height: 6.4mm; }
ul.checklist { list-style: none; padding-left: 0; }
ul.checklist li { padding-left: 7mm; position: relative; }
ul.checklist li::before { content: "✓"; position: absolute; left: 0; color: #0f766e;
                          font-weight: 700; }
table { width: 100%; border-collapse: collapse; margin: 1mm 0 5mm; font-size: 9.3pt;
        break-inside: auto; }
tr { break-inside: avoid; }
th { background: #0f1720; color: #e6edf3; text-align: left; font-weight: 700; padding: 2mm 2.6mm; }
td { border-bottom: 1px solid #dde4ea; padding: 2mm 2.6mm; vertical-align: top; }
tr:nth-child(even) td { background: #f6f8fa; }
.pill { display: inline-block; background: #e6f6f4; color: #0f766e; border-radius: 3mm;
        padding: .3mm 2.4mm; font-weight: 700; font-size: 8.8pt; }
.pill.admin { background: #0f766e; color: #fff; }
figure { margin: 2mm 0 6mm; break-inside: avoid; text-align: center; }
figure img { width: auto; max-width: 100%; max-height: 150mm; border: 1px solid #c9d3dc;
             border-radius: 1.6mm; display: block; margin: 0 auto; }
figure.narrow img { width: 66%; }
figure.half img { width: 72%; }
figure.phone img { width: 40%; }
figure img.tall { width: auto; max-width: 100%; max-height: 118mm; }
figcaption { font-size: 8.8pt; color: #5b6b7a; margin-top: 2mm; }
.fig { font-weight: 700; color: #0f766e; margin-right: 1mm; }
.callout { border-left: 1.4mm solid; border-radius: 1.4mm; padding: 2.8mm 4mm; margin: 2mm 0 5mm;
           break-inside: avoid; font-size: 9.6pt; }
.callout b:first-child { display: block; margin-bottom: .6mm; font-size: 9.8pt; }
.callout.tip { background: #ecfdf5; border-color: #10b981; }
.callout.tip b:first-child { color: #047857; }
.callout.note { background: #eff6ff; border-color: #3b82f6; }
.callout.note b:first-child { color: #1d4ed8; }
.callout.warn { background: #fff7ed; border-color: #f97316; }
.callout.warn b:first-child { color: #c2410c; }
dl { margin: 0 0 4mm; columns: 2; column-gap: 9mm; }
dt { break-after: avoid; }
dd { break-inside: avoid; }
.row3 { display: flex; gap: 3mm; margin: 2mm 0 5mm; }
.row3 .callout { flex: 1; margin: 0; }
dt { font-weight: 700; color: #0b1118; margin-top: 2mm; }
dd { margin: .4mm 0 0 6mm; color: #33424f; }
table.trouble td:first-child { font-weight: 700; }
p.end { margin-top: 10mm; color: #6b7b8a; font-size: 8.8pt; border-top: 1px solid #dde4ea;
        padding-top: 3mm; }
"""


def document(body: str, headings: list[Heading]) -> str:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Sentinel CCTV User Manual {VERSION}</title><style>{CSS}</style></head><body>
{cover_html()}
<section class="toc"><h2 class="toc-title">Contents</h2>
<p class="toc-sub">Sentinel CCTV {VERSION} · browser and desktop dashboards</p>
{toc_html(headings)}</section>
{body}
</body></html>"""


# ---- Rendering ----------------------------------------------------------------------------------


def render(page, source: str, workdir: Path) -> bytes:  # noqa: ANN001 - Playwright Page
    path = workdir / "manual.html"
    path.write_text(source, encoding="utf-8")
    page.goto(path.as_uri(), wait_until="load")
    page.wait_for_timeout(300)
    return page.pdf(format="A4", print_background=True, prefer_css_page_size=True)


def locate(pdf: bytes, headings: list[Heading]) -> None:
    reader = PdfReader(io.BytesIO(pdf))
    texts = [p.extract_text() or "" for p in reader.pages]
    for h in headings:
        h.page = next((i + 1 for i, t in enumerate(texts) if h.marker in t), 0)
        if not h.page:
            raise SystemExit(f"Marker not found for heading {h.number} {h.title}")


def chapter_for(page: int, headings: list[Heading]) -> str:
    current = ""
    for h in headings:
        if h.level == 1 and h.page <= page:
            current = f"{h.number} · {h.title}"
    return current


def stamp(pdf: bytes, headings: list[Heading]) -> PdfWriter:
    reader = PdfReader(io.BytesIO(pdf))
    writer = PdfWriter(clone_from=reader)
    total = len(writer.pages)
    for index, page in enumerate(writer.pages):
        number = index + 1
        if number == 1:
            continue  # cover
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        buffer = io.BytesIO()
        c = canvas.Canvas(buffer, pagesize=(width, height))
        left, right = 48.2, width - 48.2
        c.setStrokeColor(HexColor("#14b8a6"))
        c.setLineWidth(0.6)
        c.line(left, height - 40, right, height - 40)
        c.setFont("Helvetica-Bold", 7.6)
        c.setFillColor(HexColor("#0f766e"))
        c.drawString(left, height - 34, "SENTINEL CCTV")
        c.setFont("Helvetica", 7.6)
        c.setFillColor(HexColor("#5b6b7a"))
        c.drawString(left + 62, height - 34, f"User Manual {VERSION}")
        label = chapter_for(number, headings) or "Contents"
        c.drawRightString(right, height - 34, label)
        c.setStrokeColor(HexColor("#dde4ea"))
        c.line(left, 36, right, 36)
        c.drawString(left, 25, "Developed by Ariko & Arena")
        c.setFont("Helvetica-Bold", 8)
        c.setFillColor(HexColor("#1d2733"))
        c.drawRightString(right, 25, f"{number}  /  {total}")
        c.save()
        buffer.seek(0)
        page.merge_page(PdfReader(buffer).pages[0])
    return writer


def add_outline(writer: PdfWriter, headings: list[Heading]) -> None:
    writer.add_outline_item("Cover", 0)
    writer.add_outline_item("Contents", 1)
    parent = None
    for h in headings:
        title = f"{h.number}  {h.title}"
        if h.level == 1:
            parent = writer.add_outline_item(title, h.page - 1)
        else:
            writer.add_outline_item(title, h.page - 1, parent=parent)
    writer.page_mode = "/UseOutlines"


def main() -> None:
    optimise_images()
    source = (MANUAL / "source" / "manual.html").read_text(encoding="utf-8")
    source = re.sub(r"<!--.*?-->", "", source, flags=re.S)
    body, headings = number_headings(source)
    body = absolute_images(fill_xrefs(number_figures(body), headings))
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        first = render(page, document(body, headings), Path(tmp))
        locate(first, headings)
        before = [h.page for h in headings]
        final = render(page, document(body, headings), Path(tmp))
        locate(final, headings)
        if [h.page for h in headings] != before:
            final = render(page, document(body, headings), Path(tmp))
            locate(final, headings)
        browser.close()
    writer = stamp(final, headings)
    add_outline(writer, headings)
    for page in writer.pages:
        page.compress_content_streams()
    writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)
    writer.add_metadata(
        {
            "/Title": f"Sentinel CCTV User Manual {VERSION}",
            "/Author": "Ariko & Arena",
            "/Subject": "Installation, live view, recording, alerts, agents, GPU acceleration",
            "/Keywords": "Sentinel, CCTV, NVR, RTSP, user manual",
            "/Creator": "docs/manual/tools/build_manual.py",
        }
    )
    with OUTPUT.open("wb") as handle:
        writer.write(handle)
    print(f"wrote {OUTPUT.relative_to(ROOT)} · {len(writer.pages)} pages")


if __name__ == "__main__":
    main()
