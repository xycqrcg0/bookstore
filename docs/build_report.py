"""把 report.md 转换为符合课程报告格式的 docx。

支持：封面、一二三级标题、正文（首行缩进）、项目符号、编号、管道表格、
代码块、图片与图注、分页标记 {{DATA_DICTIONARY}} 占位替换。
"""
import re
import struct
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BASE = Path(__file__).resolve().parent
REPORT_MD = BASE / "report.md"
DICT_MD = BASE / "data_dictionary.md"
OUT = BASE / "网上书店管理系统-课程设计报告.docx"

IMG_WIDTH = {
    "er_books.png": Cm(9.6),
    "er_purchase.png": Cm(5.6),
    "er_customer.png": Cm(10.0),
    "arch.png": Cm(10.0),
    "01_home.png": Cm(9.5),
    "04_admin.png": Cm(12.0),
    "05_purchase.png": Cm(12.0),
}
DEFAULT_IMG_WIDTH = Cm(11.0)


def set_east_asia(run_or_style, font_name):
    el = run_or_style.element
    rpr = el.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), font_name)


def style_font(style, name, size, bold=False, color=None):
    style.font.name = name
    style.font.size = Pt(size)
    style.font.bold = bold
    if color:
        style.font.color.rgb = RGBColor(*color)
    set_east_asia(style, "宋体" if name == "Consolas" else name)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)


def add_field(paragraph, instr):
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = instr
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr_el)
    run._r.append(fld_sep)
    text_el = OxmlElement("w:t")
    text_el.text = "1"
    run._r.append(text_el)
    run._r.append(fld_end)


def shade(cell, hex_color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def set_cell_margins(table, top=40, bottom=40, left=70, right=70):
    tbl_pr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for tag, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{tag}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tbl_pr.append(mar)


def repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def cant_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def add_inline(paragraph, text, size=None, mono=False):
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        bold = part.startswith("**") and part.endswith("**")
        code = part.startswith("`") and part.endswith("`")
        content = part[2:-2] if bold else (part[1:-1] if code else part)
        run = paragraph.add_run(content)
        if bold:
            run.bold = True
        if code:
            run.font.name = "Consolas"
            set_east_asia(run, "Consolas")
        if size:
            run.font.size = Pt(size)


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def add_paragraph(doc, text, indent=True):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = 1.5
    pf.space_before = Pt(0)
    pf.space_after = Pt(3)
    if indent:
        pf.first_line_indent = Pt(24)
    add_inline(p, text)
    return p


def add_heading(doc, text, level):
    h = doc.add_heading(level=level)
    h.paragraph_format.keep_with_next = True
    h.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    h.paragraph_format.space_after = Pt(6)
    run = h.add_run(text)
    run.font.name = "黑体"
    set_east_asia(run, "黑体")
    run.font.color.rgb = RGBColor(0, 0, 0)
    run.font.size = Pt({1: 16, 2: 14, 3: 12}[level])
    run.bold = True
    return h


def add_list(doc, items, ordered=False):
    for idx, item in enumerate(items, 1):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing = 1.5
        pf.left_indent = Cm(0.95)
        pf.first_line_indent = Cm(-0.45)
        pf.space_after = Pt(2)
        prefix = f"{idx}. " if ordered else "• "
        p.add_run(prefix)
        add_inline(p, item)


def add_code(doc, lines):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = 1.0
    pf.space_before = Pt(4)
    pf.space_after = Pt(6)
    pf.left_indent = Cm(0.5)
    p_pr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), "F4F4F0")
    p_pr.append(shd)
    for i, line in enumerate(lines):
        run = p.add_run(line if line else " ")
        run.font.name = "Consolas"
        set_east_asia(run, "Consolas")
        run.font.size = Pt(8.5)
        if i < len(lines) - 1:
            run.add_break()


def add_table(doc, rows, cover=False):
    header = rows[0]
    body = rows[1:]
    ncols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=ncols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    set_cell_margins(table)
    font_size = 8 if ncols >= 6 else (9 if ncols >= 4 else 10.5)
    if not cover and "键/约束" in "".join(header):
        font_size = 7.5
    for r_idx, row in enumerate(rows):
        for c_idx in range(ncols):
            cell = table.cell(r_idx, c_idx)
            text = row[c_idx] if c_idx < len(row) else ""
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            add_inline(p, text, size=font_size)
            if r_idx == 0 and not cover:
                for run in p.runs:
                    run.bold = True
                shade(cell, "E8E6DD")
            if cover and c_idx == 0:
                for run in p.runs:
                    run.bold = True
                shade(cell, "F4F1E8")
    if not cover:
        repeat_header(table.rows[0])
    if not cover and "键/约束" in "".join(header):
        table.autofit = False
        widths = [Cm(2.2), Cm(3.6), Cm(3.1), Cm(0.9), Cm(1.3), Cm(2.7), Cm(1.8)]
        tbl = table._tbl
        tbl_pr = tbl.tblPr
        tbl_w = tbl_pr.find(qn("w:tblW"))
        if tbl_w is None:
            tbl_w = OxmlElement("w:tblW")
            tbl_pr.append(tbl_w)
        tbl_w.set(qn("w:type"), "dxa")
        tbl_w.set(qn("w:w"), str(int(sum(w.twips for w in widths))))
        layout = tbl_pr.find(qn("w:tblLayout"))
        if layout is None:
            layout = OxmlElement("w:tblLayout")
            tbl_pr.append(layout)
        layout.set(qn("w:type"), "fixed")
        for i, gc in enumerate(tbl.tblGrid.gridCol_lst):
            gc.set(qn("w:w"), str(int(widths[i].twips)))
        for row in table.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = w
    for row in table.rows:
        cant_split(row)
    return table


def add_image(doc, src, caption):
    path = (BASE / src).resolve()
    if not path.exists():
        print(f"missing image: {path}", file=sys.stderr)
        return
    width = IMG_WIDTH.get(Path(src).name, DEFAULT_IMG_WIDTH)
    try:
        w, h = png_size(path)
        if width.cm * h / w > 21.5:  # 防止单页放不下
            width = Cm(21.5 * w / h)
    except Exception:
        pass
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=width)
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    run = cap.add_run(caption)
    run.font.size = Pt(10.5)
    run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)


def parse_table(lines, start):
    rows = []
    i = start
    while i < len(lines) and lines[i].strip().startswith("|"):
        line = lines[i].strip()
        if not re.match(r"^\|[\s:\-|]+\|$", line):
            cells = [c.strip() for c in line.strip("|").split("|")]
            rows.append(cells)
        i += 1
    return rows, i


def build():
    text = REPORT_MD.read_text(encoding="utf-8")
    text = text.replace("{{DATA_DICTIONARY}}", DICT_MD.read_text(encoding="utf-8"))
    lines = text.splitlines()

    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(2.8)
    section.right_margin = Cm(2.6)

    normal = doc.styles["Normal"]
    style_font(normal, "宋体", 12)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(0)

    for name, size in (("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 12)):
        st = doc.styles[name]
        style_font(st, "黑体", size, bold=True, color=(0, 0, 0))

    # 页脚页码
    footer_p = section.footer.paragraphs[0]
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer_p.add_run("第 ")
    add_field(footer_p, "PAGE")
    footer_p.add_run(" 页")

    # ---------- 封面 ----------
    first_body = next(i for i, l in enumerate(lines) if l.startswith("## "))
    cover = lines[:first_body]
    title = next((l[2:].strip() for l in cover if l.startswith("# ")), "课程设计报告")
    subtitle = next((l.strip() for l in cover if l.strip() and not l.startswith(("#", "|"))), "")
    cover_table_start = next((i for i, l in enumerate(cover) if l.strip().startswith("|")), None)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(110)
    run = p.add_run(title)
    run.font.name = "黑体"
    set_east_asia(run, "黑体")
    run.font.size = Pt(30)
    run.bold = True

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(18)
    run = p.add_run(subtitle)
    run.font.name = "黑体"
    set_east_asia(run, "黑体")
    run.font.size = Pt(18)

    if cover_table_start is not None:
        rows, _ = parse_table(cover, cover_table_start)
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(60)
        add_table(doc, rows, cover=True)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(50)
    run = p.add_run("2026 年 12 月")
    run.font.size = Pt(14)
    doc.add_page_break()

    # ---------- 正文 ----------
    i = first_body
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped == "<!-- pagebreak -->":
            doc.add_page_break()
            i += 1
            continue
        if stripped == "<!-- spacer -->":
            doc.add_paragraph()
            i += 1
            continue
        if stripped.startswith("## "):
            add_heading(doc, stripped[3:].strip(), 1)
            i += 1
            continue
        if stripped.startswith("### "):
            add_heading(doc, stripped[4:].strip(), 2)
            i += 1
            continue
        if stripped.startswith("#### "):
            add_heading(doc, stripped[5:].strip(), 3)
            i += 1
            continue
        if stripped.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i].rstrip())
                i += 1
            i += 1
            add_code(doc, code)
            continue
        if stripped.startswith("!["):
            m = re.match(r"!\[(.*?)\]\((.*?)\)", stripped)
            if m:
                add_image(doc, m.group(2), m.group(1))
            i += 1
            continue
        if stripped.startswith("|"):
            rows, i = parse_table(lines, i)
            add_table(doc, rows)
            continue
        if stripped.startswith("- "):
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append(lines[i].strip()[2:].strip())
                i += 1
            add_list(doc, items)
            continue
        if re.match(r"^\d+\.\s", stripped):
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            add_list(doc, items, ordered=True)
            continue
        # 普通段落：合并到空行/特殊行
        para = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (not nxt or nxt.startswith(("#", "|", "```", "![", "- ", "<!--"))
                    or re.match(r"^\d+\.\s", nxt)):
                break
            para.append(nxt)
            i += 1
        add_paragraph(doc, "".join(para))

    doc.core_properties.title = "网上书店管理系统课程设计报告"
    doc.core_properties.author = "常严浩、龚华"
    doc.save(OUT)
    print(f"written {OUT}")


if __name__ == "__main__":
    build()