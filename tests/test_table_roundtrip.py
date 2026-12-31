"""Check the table and its neighbouring paragraphs after saving and reopening the DOCX."""

from pathlib import Path

import pytest
from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.table import Table
from docx.text.paragraph import Paragraph

from normadocs.formatters import get_formatter
from normadocs.models import DocumentMetadata


def _round_trip(
    doc: DocxDocument, standard: str, tmp_path: Path
) -> tuple[list[Paragraph | Table], int]:
    source = tmp_path / "source.docx"
    output = tmp_path / "formatted.docx"
    doc.save(source)
    formatter = get_formatter(standard, str(source))
    formatter.process(DocumentMetadata(title="Resultados", author="Ana", date="2026"))
    formatter.save(str(output))

    blocks = list(Document(output).iter_inner_content())
    (position,) = [i for i, block in enumerate(blocks) if isinstance(block, Table)]
    return blocks, position


@pytest.mark.parametrize(("standard", "prefix"), [("apa7", "Table"), ("apa7estudiante", "Tabla")])
def test_apa_splits_caption_above_wide_table_and_adds_note_below(
    standard: str, prefix: str, tmp_path: Path
) -> None:
    doc = Document()
    doc.add_paragraph("Tabla 4. Ventas por región")
    table = doc.add_table(rows=2, cols=12)
    table.style = "Table Grid"
    for index, cell in enumerate(table.rows[0].cells, start=1):
        cell.text = f"Mes {index}"
    table.cell(1, 0).text = "Enero"
    table.cell(1, 11).text = "Diciembre"

    blocks, pos = _round_trip(doc, standard, tmp_path)
    number, title, result, note = blocks[pos - 2 : pos + 2]
    assert isinstance(number, Paragraph) and isinstance(title, Paragraph)
    assert isinstance(result, Table) and isinstance(note, Paragraph)
    assert number.text == f"{prefix} 4"
    assert number.runs[0].bold
    assert title.text == "Ventas por región"
    assert title.runs[0].italic
    assert number.alignment == title.alignment == WD_ALIGN_PARAGRAPH.LEFT
    assert note.text.startswith("Nota.")

    assert len(result.columns) == 12
    assert result.alignment == WD_TABLE_ALIGNMENT.CENTER
    assert result._tbl.xpath("./w:tblPr/w:tblW[@w:type='pct']/@w:w") == ["5000"]
    assert result.rows[0]._tr.xpath("./w:trPr/w:tblHeader")
    assert all(cell.paragraphs[0].runs[0].bold for cell in result.rows[0].cells)
    assert result.cell(0, 0)._tc.xpath("./w:tcPr/w:tcBorders/w:bottom/@w:val") == ["single"]
    assert [cell.text for cell in result.rows[1].cells] == ["Enero", *([""] * 10), "Diciembre"]
    for edge in ("top", "bottom"):
        assert result._tbl.xpath(f"./w:tblPr/w:tblBorders/w:{edge}/@w:val") == ["single"]
    for edge in ("left", "right", "insideV", "insideH"):
        assert result._tbl.xpath(f"./w:tblPr/w:tblBorders/w:{edge}/@w:val") == ["none"]


@pytest.mark.parametrize(("standard", "prefix"), [("ieee", "Table"), ("icontec", "Tabla")])
def test_grid_table_preserves_caption_and_two_header_rows(
    standard: str, prefix: str, tmp_path: Path
) -> None:
    doc = Document()
    caption = doc.add_paragraph()
    caption.add_run(f"{prefix} 2").bold = True
    caption.add_run(". Ventas").italic = True
    table = doc.add_table(rows=3, cols=2)
    # ICONTEC retains the source grid. IEEE applies it to an unstyled table.
    if standard == "icontec":
        table.style = "Table Grid"
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Totales"
    for row in table.rows[:2]:
        row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for cell, label in zip(table.rows[1].cells, ("Norte", "Sur"), strict=True):
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        paragraph.add_run(label).bold = True
    table.cell(2, 0).text = "10"
    doc.add_paragraph("Fin del cuadro")

    blocks, pos = _round_trip(doc, standard, tmp_path)
    heading, result, following = blocks[pos - 1 : pos + 2]
    assert isinstance(heading, Paragraph) and isinstance(following, Paragraph)
    assert isinstance(result, Table)
    assert heading.text == f"{prefix} 2. Ventas"
    assert heading.runs[0].bold and heading.runs[1].italic
    assert heading.alignment == WD_ALIGN_PARAGRAPH.JUSTIFY
    assert following.text == "Fin del cuadro"

    assert result.style.style_id == "TableGrid"
    assert result.cell(0, 0).text == "Totales"
    assert result.cell(0, 0)._tc.xpath("./w:tcPr/w:gridSpan/@w:val") == ["2"]
    assert [bool(row._tr.xpath("./w:trPr/w:tblHeader")) for row in result.rows] == [
        True,
        True,
        False,
    ]
    assert [cell.text for cell in result.rows[1].cells] == ["Norte", "Sur"]
    for cell in result.rows[1].cells:
        assert cell.paragraphs[0].runs[0].bold
        assert cell.paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.RIGHT
    assert [cell.text for cell in result.rows[2].cells] == ["10", ""]
    if standard == "ieee":
        body = result.cell(2, 0).paragraphs[0].paragraph_format
        assert body.space_before == body.space_after == 0
        assert body.line_spacing_rule == WD_LINE_SPACING.SINGLE
