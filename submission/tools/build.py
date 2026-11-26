"""Build the submission report (DOCX + PDF) from submission/report.md.

Run from the repo root:
    uv run --no-project --with pypandoc_binary==1.15 --with playwright --with pypdf python submission/tools/build.py
Needs a Playwright Chromium (`playwright install chromium`) and network access once for Mermaid (jsDelivr).
"""

import json
import re
import subprocess
import zipfile
from pathlib import Path

import pypandoc
from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter

SUB = Path(__file__).resolve().parents[1]
TOOLS = SUB / "tools"
SRC = SUB / "report.md"
IMG = SUB / "img"
NAME = "Delve_Report_Abhilash_N_S_Reddy_24UG00303"
PANDOC = pypandoc.get_pandoc_path()
SERIF = "Times New Roman"
MONO = "Courier New"


def render_mermaid(browser) -> None:
    blocks = re.findall(r"```mermaid\n%% name: (\w+)\n(.*?)```", SRC.read_text(), re.S)
    assert blocks and len(blocks) == SRC.read_text().count("```mermaid"), "every mermaid block needs a %% name: line"
    pg = browser.new_page(device_scale_factor=3, viewport={"width": 1600, "height": 1200})
    pg.set_content('<div id="d"></div><script src="https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"></script>')
    pg.wait_for_function("window.mermaid !== undefined")
    pg.evaluate("""mermaid.initialize({startOnLoad: false, theme: 'neutral', fontFamily: 'Arial',
        themeVariables: {fontSize: '18px'},
        flowchart: {useMaxWidth: false, nodeSpacing: 22, rankSpacing: 34, padding: 8, wrappingWidth: 160},
        er: {useMaxWidth: false, entityPadding: 8, minEntityWidth: 60}})""")
    IMG.mkdir(exist_ok=True)
    for name, code in blocks:
        pg.evaluate(f"""async () => {{
            const {{svg}} = await mermaid.render('m_{name}', {json.dumps(code)});
            document.getElementById('d').innerHTML = svg; }}""")
        pg.locator("#d svg").screenshot(path=IMG / f"diag_{name}.png", omit_background=False)
    pg.close()


# ---------- reference.docx: A4, Times New Roman 12, black headings, bordered tables, page numbers ----------

COVER_STYLES = {
    # name: (size in half-points, bold, space before, space after)
    "Cover Org": (36, True, 0, 120),
    "Cover Text": (24, False, 0, 80),
    "Cover Spacer": (24, False, 600, 600),
    "Cover Title": (72, True, 200, 120),
    "Cover Subtitle": (32, False, 0, 240),
    "Cover Label": (24, False, 0, 60),
    "Cover Name": (30, True, 0, 80),
}


def _style_block(xml: str, style_id: str) -> re.Match:
    m = re.search(rf'<w:style [^>]*w:styleId="{style_id}".*?</w:style>', xml, re.S)
    assert m, style_id
    return m


def _patch_style(xml: str, style_id: str, fn) -> str:
    m = _style_block(xml, style_id)
    return xml[: m.start()] + fn(m.group(0)) + xml[m.end():]


def _fonts(face: str) -> str:
    return f'<w:rFonts w:ascii="{face}" w:hAnsi="{face}" w:eastAsia="{face}" w:cs="{face}"/>'


def patch_styles(s: str) -> str:
    s = re.sub(r"<w:rFonts\b[^>]*/>", _fonts(SERIF), s, flags=re.S)
    for sid in ("VerbatimChar", "SourceCode"):
        if f'w:styleId="{sid}"' in s:
            s = _patch_style(s, sid, lambda b: b.replace(_fonts(SERIF), _fonts(MONO)))
    sizes = {"Heading1": 32, "Heading2": 26, "Heading3": 24, "Title": 44, "TOCHeading": 32}
    for sid in ["Heading1", "Heading2", "Heading3", "Heading4", "Title", "Subtitle", "TOCHeading"]:
        def fix(b, sid=sid):
            b = re.sub(r"<w:color\b[^>]*/>", '<w:color w:val="000000"/>', b, flags=re.S)
            if sid in sizes:
                b = re.sub(r'<w:sz w:val="\d+"\s*/>', f'<w:sz w:val="{sizes[sid]}"/>', b)
                b = re.sub(r'<w:szCs w:val="\d+"\s*/>', f'<w:szCs w:val="{sizes[sid]}"/>', b)
            if sid.startswith("Heading") or sid == "TOCHeading":
                b = b.replace("<w:rPr>", "<w:rPr><w:b/><w:bCs/>", 1)
            return b
        s = _patch_style(s, sid, fix)
    s = _patch_style(s, "Heading1", lambda b: b.replace('<w:spacing w:before="360" w:after="80" />',
                                                        '<w:pageBreakBefore/><w:spacing w:before="0" w:after="160" />'))
    for sid in ("BodyText", "FirstParagraph"):
        def just(b):
            if "<w:pPr>" in b:
                return b.replace("<w:pPr>", '<w:pPr><w:jc w:val="both"/><w:spacing w:before="0" w:after="140" w:line="288" w:lineRule="auto"/>', 1)
            return b.replace("</w:style>", '<w:pPr><w:jc w:val="both"/><w:spacing w:before="0" w:after="140" w:line="288" w:lineRule="auto"/></w:pPr></w:style>')
        s = _patch_style(s, sid, just)
    for sid in ("ImageCaption", "TableCaption", "CaptionedFigure", "Figure"):
        if f'w:styleId="{sid}"' in s:
            s = _patch_style(s, sid, lambda b: re.sub(r"<w:i\s*/>", "", b).replace(
                "</w:style>", '<w:pPr><w:jc w:val="center"/></w:pPr></w:style>') if "<w:pPr>" not in b else
                b.replace("<w:pPr>", '<w:pPr><w:jc w:val="center"/>', 1))
    borders = "".join(f'<w:{e} w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
                      for e in ("top", "left", "bottom", "right", "insideH", "insideV"))
    s = _patch_style(s, "Table", lambda b: b.replace("<w:tblPr>", f"<w:tblPr><w:tblBorders>{borders}</w:tblBorders>", 1))
    cover = ""
    for name, (sz, bold, before, after) in COVER_STYLES.items():
        sid = name.replace(" ", "")
        b = "<w:b/><w:bCs/>" if bold else ""
        cover += (f'<w:style w:type="paragraph" w:customStyle="1" w:styleId="{sid}"><w:name w:val="{name}"/>'
                  f'<w:basedOn w:val="Normal"/><w:qFormat/><w:pPr><w:jc w:val="center"/>'
                  f'<w:spacing w:before="{before}" w:after="{after}"/></w:pPr>'
                  f'<w:rPr>{_fonts(SERIF)}{b}<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/></w:rPr></w:style>')
    return s.replace("</w:styles>", cover + "</w:styles>")


FOOTER = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
          '<w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
          '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
          '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
          "</w:p></w:ftr>")


def make_reference(dst: Path) -> None:
    base = TOOLS / "pandoc-default-reference.docx"
    subprocess.run([PANDOC, "-o", str(base), "--print-default-data-file", "reference.docx"], check=True)
    zin = zipfile.ZipFile(base)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.namelist():
            data = zin.read(item).decode() if item.endswith((".xml", ".rels")) else zin.read(item)
            if item == "word/styles.xml":
                data = patch_styles(data)
            elif item == "word/document.xml":
                data = re.sub(r"<w:sectPr>.*?</w:sectPr>", (
                    '<w:sectPr><w:footerReference w:type="default" r:id="rIdFooter1"/>'
                    '<w:pgSz w:w="11906" w:h="16838"/>'
                    '<w:pgMar w:top="1440" w:right="1304" w:bottom="1440" w:left="1588" w:header="709" w:footer="709" w:gutter="0"/>'
                    '<w:titlePg/></w:sectPr>'), data, flags=re.S)
                if "xmlns:r=" not in data[:2000]:
                    data = data.replace("<w:document ", '<w:document xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ', 1)
            elif item == "word/_rels/document.xml.rels":
                data = data.replace("</Relationships>", '<Relationship Id="rIdFooter1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/></Relationships>')
            elif item == "[Content_Types].xml":
                data = data.replace("</Types>", '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>')
            elif item == "word/settings.xml":
                data = re.sub(r"(<w:settings\b[^>]*>)", r'\1<w:updateFields w:val="true"/>', data, count=1)
            zout.writestr(item, data)
        zout.writestr("word/footer1.xml", FOOTER)
    base.unlink()


CSS = f"""
@page {{ size: A4; margin: 25mm 23mm 25mm 28mm; }}
html {{ font-family: "{SERIF}", "Liberation Serif", "Tinos", serif; font-size: 11.5pt; line-height: 1.45; color: #000; }}
body {{ margin: 0; }}
p, li {{ text-align: justify; hyphens: auto; }}
h1 {{ font-size: 17pt; margin: 0 0 10pt; break-before: page; }}
h1#abstract {{ break-before: auto; }}
h2 {{ font-size: 13.5pt; margin: 16pt 0 6pt; break-after: avoid; }}
h3 {{ font-size: 12pt; margin: 12pt 0 4pt; break-after: avoid; }}
code {{ font-family: "{MONO}", "Liberation Mono", monospace; font-size: 0.9em; }}
table {{ border-collapse: collapse; width: 100%; margin: 6pt 0 4pt; font-size: 9.5pt; line-height: 1.3; break-inside: auto; }}
th, td {{ border: 0.6pt solid #888; padding: 3pt 5pt; text-align: left; vertical-align: top; }}
th {{ background: #eee; }}
tr {{ break-inside: avoid; }}
caption {{ caption-side: bottom; font-size: 9.5pt; padding-top: 4pt; text-align: center; }}
figure {{ margin: 10pt 0; text-align: center; break-inside: avoid; }}
figure img {{ max-width: 100%; max-height: 190mm; }}
figcaption {{ font-size: 9.5pt; margin-top: 4pt; }}
img {{ max-width: 100%; }}
.pagebreak {{ break-after: page; }}
[data-custom-style] {{ text-align: center; }}
[data-custom-style="Cover Org"] {{ font-size: 20pt; font-weight: bold; margin-top: 30mm; }}
[data-custom-style="Cover Text"] {{ font-size: 12pt; margin: 3pt 0; }}
[data-custom-style="Cover Spacer"] {{ height: 22mm; }}
[data-custom-style="Cover Title"] {{ font-size: 40pt; font-weight: bold; margin-top: 8mm; }}
[data-custom-style="Cover Subtitle"] {{ font-size: 17pt; margin-bottom: 8pt; }}
[data-custom-style="Cover Label"] {{ font-size: 12pt; font-style: italic; }}
[data-custom-style="Cover Name"] {{ font-size: 16pt; font-weight: bold; margin: 4pt 0; }}
[data-custom-style] p {{ text-align: center; margin: 0; }}
.contents p {{ margin: 0; }}
.contents > p:first-child {{ font-size: 17pt; margin-bottom: 10pt; }}
.toc1 {{ font-weight: bold; margin-top: 6pt; }}
.toc2 {{ margin-left: 18pt; }}
.contents a {{ color: #000; text-decoration: none; display: flex; align-items: baseline; }}
.contents .lbl {{ flex: 0 1 auto; }}
.contents .pg {{ flex: 1 0 auto; text-align: right; }}
.contents .pg::before {{ content: ""; display: inline-block; width: calc(100% - 2.5em); margin: 0 0.4em; border-bottom: 1px dotted #999; }}
a {{ color: #000; }}
"""


def print_pdf(browser, html: Path, out: Path, footer: bool) -> None:
    pg = browser.new_page()
    pg.goto(html.as_uri())
    pg.wait_for_load_state("load")
    pg.pdf(path=str(out), format="A4", prefer_css_page_size=True, print_background=True,
           display_header_footer=footer, header_template="<span></span>",
           footer_template='<div style="width:100%;text-align:center;font-size:9pt;font-family:serif">'
                           '<span class="pageNumber"></span></div>')
    pg.close()


def add_toc_pages(html: Path, pdf: Path) -> None:
    """Find each contents entry's heading in the printed PDF and write its page number into the HTML."""
    pages = [" ".join((p.extract_text() or "").split()) for p in PdfReader(pdf).pages]
    start = next(i for i, t in enumerate(pages) if t.startswith("Abstract"))  # first page after the contents
    text = html.read_text()

    def number(m: re.Match) -> str:
        label = re.sub(r"<[^>]+>", "", m.group(3)).strip()
        plain = " ".join(label.replace("&amp;", "&").split())
        page = next((i + 1 for i in range(start, len(pages)) if plain in pages[i]), None)
        num = f'<span class="pg">{page}</span>' if page else ""
        return f'<div class="{m.group(1)}"><a href="{m.group(2)}"><span class="lbl">{m.group(3)}</span>{num}</a></div>'

    text = re.sub(r'<div class="(toc[12])">\s*<a href="([^"]+)">(.*?)</a>\s*</div>', number, text, flags=re.S)
    html.write_text(text)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        render_mermaid(browser)
        ref = TOOLS / "reference.docx"
        make_reference(ref)
        common = ["--from", "markdown", "--lua-filter", str(TOOLS / "report.lua"), "--resource-path", str(SUB)]
        subprocess.run([PANDOC, str(SRC), *common, "--reference-doc", str(ref), "-o", str(SUB / f"{NAME}.docx")],
                       check=True, cwd=SUB)
        css = TOOLS / "report.css"
        css.write_text(CSS)
        html = TOOLS / "report.html"
        subprocess.run([PANDOC, str(SRC), *common, "-s", "--embed-resources", "--css", str(css),
                        "--metadata", "pagetitle=Delve report", "-o", str(html)], check=True, cwd=SUB)
        pdf_path = SUB / f"{NAME}.pdf"
        print_pdf(browser, html, pdf_path, footer=True)
        add_toc_pages(html, pdf_path)  # second pass: contents with page numbers (same layout, so stable)
        print_pdf(browser, html, pdf_path, footer=True)
        cover = TOOLS / "cover.pdf"
        print_pdf(browser, html, cover, footer=False)
        writer = PdfWriter()
        writer.append(PdfReader(cover), pages=(0, 1))  # title page without a page number
        body = PdfReader(pdf_path)
        writer.append(body, pages=(1, len(body.pages)))
        writer.write(pdf_path)
        cover.unlink()
        browser.close()
    print("built", sorted(x.name for x in SUB.glob(f"{NAME}.*")))


if __name__ == "__main__":
    main()
