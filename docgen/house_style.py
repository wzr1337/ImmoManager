"""Shared black-and-white look for the documents built with python-docx (statement
templates, Nachtrag): Arial, black headings, a header with sender and title, and a
footer with the sender's address and page numbers. The DIN-5008 letters keep their
own vorlage."""

from __future__ import annotations

from docx.document import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "Arial"
BLACK = RGBColor(0, 0, 0)
HEADER_GREY = "D9D9D9"
TEXT_WIDTH = Cm(17)

_STYLE_SIZES = {"Normal": Pt(10), "Title": Pt(16), "Heading 1": Pt(14), "Heading 2": Pt(11)}


def _force_font(style) -> None:
    # The default template binds heading fonts and colours to the theme (blue
    # Calibri Light); theme attributes win over explicit values, so drop them.
    r_pr = style.element.get_or_add_rPr()
    fonts = r_pr.find(qn("w:rFonts"))
    if fonts is not None:
        r_pr.remove(fonts)
    style.font.name = FONT
    fonts = r_pr.find(qn("w:rFonts"))
    fonts.set(qn("w:eastAsia"), FONT)
    color = r_pr.find(qn("w:color"))
    if color is not None:
        r_pr.remove(color)
    style.font.color.rgb = BLACK


def _bottom_border(paragraph) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for key, value in (("val", "single"), ("sz", "6"), ("space", "4"), ("color", "000000")):
        bottom.set(qn(f"w:{key}"), value)
    borders.append(bottom)
    p_pr.append(borders)


def _field(paragraph, instruction: str) -> None:
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), instruction)
    run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")
    size = OxmlElement("w:sz")
    size.set(qn("w:val"), "16")
    r_pr.append(size)
    run.append(r_pr)
    text = OxmlElement("w:t")
    text.text = "1"
    run.append(text)
    field.append(run)
    paragraph._p.append(field)


def shade(cell, fill: str = HEADER_GREY) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shading)


def remove_borders(table) -> None:
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "nil")
        borders.append(element)
    table._tbl.tblPr.append(borders)


def top_border(cell) -> None:
    borders = OxmlElement("w:tcBorders")
    top = OxmlElement("w:top")
    for key, value in (("val", "single"), ("sz", "8"), ("color", "000000")):
        top.set(qn(f"w:{key}"), value)
    borders.append(top)
    cell._tc.get_or_add_tcPr().append(borders)


def apply(doc: Document, *, title: str, sender: str, footer: str) -> None:
    for name, size in _STYLE_SIZES.items():
        style = doc.styles[name]
        _force_font(style)
        style.font.size = size
        if name != "Normal":
            style.font.bold = True
            style.paragraph_format.space_before = Pt(10)
            style.paragraph_format.space_after = Pt(4)

    # The default Header/Footer styles carry a centre tab at 8.25 cm that would catch
    # the first tab, so the title would land mid-page instead of flush right.
    for name in ("Header", "Footer"):
        tabs = doc.styles[name].element.get_or_add_pPr().find(qn("w:tabs"))
        if tabs is not None:
            tabs.getparent().remove(tabs)

    right_edge = TEXT_WIDTH
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2)
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2)
        section.header_distance = section.footer_distance = Cm(1)

        header = section.header.paragraphs[0]
        header.paragraph_format.tab_stops.add_tab_stop(right_edge, WD_TAB_ALIGNMENT.RIGHT)
        header.add_run(sender).bold = True
        header.add_run(f"\t{title}")
        for run in header.runs:
            run.font.size = Pt(9)
        _bottom_border(header)

        line = section.footer.paragraphs[0]
        line.paragraph_format.tab_stops.add_tab_stop(right_edge, WD_TAB_ALIGNMENT.RIGHT)
        line.add_run(f"{footer}\tSeite ").font.size = Pt(8)
        _field(line, "PAGE")
        line.add_run(" von ").font.size = Pt(8)
        _field(line, "NUMPAGES")
