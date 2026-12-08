"""Regression tests for APA 7 line-break handling (soft/hard breaks, blanks, page breaks)."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

from normadocs.converter import Converter
from normadocs.formatters.apa.apa_paragraphs import APAParagraphsHandler
from normadocs.models import ConvertOptions, DocumentMetadata
from normadocs.verifier.apa_verifier import VerificationContext
from normadocs.verifier.checks.blank_lines import BlankLinesCheck
from normadocs.verifier.checks.headings import HeadingsCheck
from normadocs.verifier.checks.paragraphs import ParagraphsCheck
from normadocs.verifier.docx_analyzer import DOCXAnalyzer

_FRONTMATTER = (
    "---\n"
    'title: "Diagnóstico de saltos de línea"\n'
    'author: "Jane Doe"\n'
    'program: "Ingeniería de Sistemas"\n'
    'institution: "Universidad de Ejemplo"\n'
    'subject: "Métodos de Investigación"\n'
    'instructor: "Dr. Ejemplo"\n'
    'date: "2026-08-13"\n'
    "---\n"
)

_SAMPLE_LINES = [
    "# Resumen",
    "",
    "Este es el resumen con líneas envueltas manualmente",
    "en el código fuente, sin saltos duros entre ellas.",
    "",
    "**Palabras clave:** saltos de línea, APA 7",
    "",
    "# Introducción",
    "",
    "Primer párrafo envuelto en varias líneas fuente",
    "consecutivas que debe quedar como texto continuo.",
    "",
    "",
    "",
    "Segundo párrafo tras líneas en blanco múltiples,",
    "sin párrafos vacíos extra en el documento final.",
    "",
    "Párrafo con corte duro de dos espacios al final" + "  ",
    "y continúa en la misma línea lógica del párrafo.",
    "",
    "Párrafo con corte duro de backslash al final\\",
    "y continúa igualmente sin ruptura de párrafo.",
    "",
    "## Encabezado nivel dos",
    "",
    "Texto bajo el encabezado de nivel dos envuelto",
    "en líneas fuente consecutivas.",
    "",
    "### Encabezado nivel tres",
    "",
    "Texto bajo el encabezado de nivel tres.",
    "",
    "#### Encabezado nivel cuatro",
    "",
    "Texto que continúa en la misma línea tras el",
    "encabezado de nivel cuatro, sin salto intermedio.",
    "",
    "##### Encabezado nivel cinco",
    "",
    "Texto que continúa en la misma línea tras el",
    "encabezado de nivel cinco.",
    "",
    "> Esta es una cita en bloque suficientemente larga como para superar",
    "> las cuarenta palabras exigidas por la norma APA séptima edición,",
    "> redactada con saltos simples que no deben romper el párrafo",
    "> ni introducir líneas en blanco adicionales dentro del bloque.",
    "",
    "- Primer elemento con el texto envuelto",
    "en una segunda línea de la fuente.",
    "- Segundo elemento de la lista.",
    "",
    "```python",
    "primera línea de código con texto",
    "segunda línea de código con texto",
    "```",
    "",
    "| A | B |",
    "|---|---|",
    "| 1 | 2 |",
    "",
    "Nota. Nota escrita por el autor para la tabla.",
    "",
    "# Referencias",
    "",
    "Autor, A. (2020). Título con continuación envuelta",
    "en la segunda línea de la fuente. Editorial.",
    "",
    "# Apéndice A",
    "",
    "Material complementario del apéndice.",
    "",
]


def _page_breaks(paragraph) -> list[str | None]:
    """Return the w:type of every break inside a paragraph element."""
    return [br.get(qn("w:type")) for br in paragraph._element.iter(qn("w:br"))]


def _manual_break_count(paragraph) -> int:
    """Count non-page breaks inside a paragraph element."""
    return sum(1 for b in _page_breaks(paragraph) if b != "page")


def _has_keep_next(paragraph) -> bool:
    """Return whether a paragraph carries w:keepNext."""
    p_pr = paragraph._element.find(qn("w:pPr"))
    return p_pr is not None and p_pr.find(qn("w:keepNext")) is not None


def _find_paragraph(doc, prefix: str):
    """Return the first paragraph whose stripped text starts with prefix."""
    return next(p for p in doc.paragraphs if p.text.strip().startswith(prefix))


def _first_heading_index(doc) -> int:
    """Return the index of the first level-1 heading with text."""
    for index, paragraph in enumerate(doc.paragraphs):
        if paragraph.style.name == "Heading 1" and paragraph.text.strip():
            return index
    return len(doc.paragraphs)


class TestApaLineBreaksEndToEnd(unittest.TestCase):
    """Both APA profiles flow soft breaks and never emit blank body paragraphs."""

    def _convert(self, style: str, tmp: Path):
        source = tmp / "sample.md"
        source.write_text(_FRONTMATTER + "\n".join(_SAMPLE_LINES), encoding="utf-8")
        out_dir = tmp / style
        Converter.convert_document(
            source, ConvertOptions(output_dir=out_dir, format="docx", style=style)
        )
        return Document(str(out_dir / f"sample_{style.upper()}.docx"))

    def test_no_manual_breaks_or_blank_body_paragraphs(self) -> None:
        """Soft/hard breaks join as flowing text; no empty body paragraphs remain."""
        with TemporaryDirectory() as tmp:
            for style in ("apa7estudiante", "apa7"):
                with self.subTest(style=style):
                    doc = self._convert(style, Path(tmp))
                    for paragraph in doc.paragraphs:
                        style_name = paragraph.style.name if paragraph.style else ""
                        if style_name in ("Source Code", "Source", "Code", "Preformatted"):
                            continue
                        self.assertEqual(_manual_break_count(paragraph), 0, paragraph.text)
                    boundary = _first_heading_index(doc)
                    for paragraph in doc.paragraphs[boundary:]:
                        has_drawing = paragraph._element.findall(f".//{qn('w:drawing')}")
                        if not has_drawing:
                            self.assertTrue(paragraph.text.strip(), "blank body paragraph")

    def test_spacing_and_heading_rules(self) -> None:
        """Double spacing, 0pt before/after, keep-with-next on H1-H3, run-in on H4/H5."""
        with TemporaryDirectory() as tmp:
            for style in ("apa7estudiante", "apa7"):
                with self.subTest(style=style):
                    doc = self._convert(style, Path(tmp))
                    resumen = _find_paragraph(doc, "Resumen")
                    self.assertTrue(_has_keep_next(resumen))
                    nivel_dos = _find_paragraph(doc, "Encabezado nivel dos")
                    nivel_tres = _find_paragraph(doc, "Encabezado nivel tres")
                    for heading in (nivel_dos, nivel_tres):
                        self.assertTrue(_has_keep_next(heading))
                        self.assertEqual(heading.paragraph_format.space_before, Pt(0))
                        self.assertEqual(heading.paragraph_format.space_after, Pt(0))
                        self.assertEqual(heading.paragraph_format.line_spacing, 2.0)
                    nivel_cuatro = _find_paragraph(doc, "Encabezado nivel cuatro")
                    self.assertTrue(
                        nivel_cuatro.text.startswith("Encabezado nivel cuatro. Texto que continúa")
                    )
                    self.assertFalse(_has_keep_next(nivel_cuatro))
                    nivel_cinco = _find_paragraph(doc, "Encabezado nivel cinco")
                    self.assertTrue(
                        nivel_cinco.text.startswith("Encabezado nivel cinco. Texto que")
                    )
                    self.assertFalse(_has_keep_next(nivel_cinco))
                    cuerpo = _find_paragraph(doc, "Primer párrafo envuelto")
                    self.assertEqual(cuerpo.paragraph_format.space_before, Pt(0))
                    self.assertEqual(cuerpo.paragraph_format.space_after, Pt(0))
                    self.assertEqual(cuerpo.paragraph_format.line_spacing, 2.0)

    def test_hard_breaks_become_spaces_and_code_survives(self) -> None:
        """Intentional hard breaks flow as spaces; fenced code lines are preserved."""
        with TemporaryDirectory() as tmp:
            doc = self._convert("apa7estudiante", Path(tmp))
            texts = [p.text for p in doc.paragraphs]
            joined = "\n".join(texts)
            self.assertIn("corte duro de dos espacios al final y continúa", joined)
            self.assertIn("corte duro de backslash al final y continúa", joined)
            self.assertIn("primera línea de código con texto", joined)
            self.assertIn("segunda línea de código con texto", joined)
            for paragraph in doc.paragraphs:
                self.assertNotIn("\v", paragraph.text)

    def test_page_breaks_are_real_and_tables_have_notes(self) -> None:
        """References/appendix open pages via page_break_before; no carriers remain."""
        with TemporaryDirectory() as tmp:
            doc = self._convert("apa7estudiante", Path(tmp))
            for name in ("Referencias", "Apéndice A"):
                heading = next(p for p in doc.paragraphs if p.text.strip() == name)
                self.assertTrue(heading.paragraph_format.page_break_before, name)
            page_carriers = [p for p in doc.paragraphs if any(b == "page" for b in _page_breaks(p))]
            self.assertEqual(page_carriers, [])
            block = next(p for p in doc.paragraphs if p.text.startswith("Esta es una cita"))
            self.assertEqual(block.paragraph_format.left_indent, Inches(0.5))
            self.assertEqual(block.paragraph_format.first_line_indent, Inches(0))
            body_elements = list(doc.element.body)
            table_pos = next(i for i, el in enumerate(body_elements) if el.tag == qn("w:tbl"))
            nota_pos = table_pos + 1
            self.assertLess(nota_pos, len(body_elements))
            self.assertTrue("Nota." in "".join(body_elements[nota_pos].itertext()))

    def test_manual_newpage_uses_page_break_before(self) -> None:
        """A user \\newpage becomes page_break_before, never an empty carrier."""
        lines = [
            "# Introducción",
            "",
            "Párrafo antes del salto manual.",
            "",
            "\\newpage",
            "",
            "Párrafo después del salto manual.",
            "",
        ]
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "np.md"
            source.write_text(_FRONTMATTER + "\n".join(lines), encoding="utf-8")
            out_dir = tmp_path / "out"
            Converter.convert_document(
                source,
                ConvertOptions(output_dir=out_dir, format="docx", style="apa7"),
            )
            doc = Document(str(out_dir / "np_APA7.docx"))
            after = next(p for p in doc.paragraphs if p.text.startswith("Párrafo después"))
            self.assertTrue(after.paragraph_format.page_break_before)
            body = doc.paragraphs[_first_heading_index(doc) :]
            self.assertTrue(all(p.text.strip() for p in body))


class TestApaLineBreaksUnit(unittest.TestCase):
    """Synthetic-document tests for the paragraph handler passes."""

    def test_hard_break_runs_join_with_space(self) -> None:
        """A w:br inside body text is replaced by a single space."""
        doc = Document()
        paragraph = doc.add_paragraph(style="Normal")
        paragraph.add_run("primera parte")
        paragraph.runs[0].add_break()
        paragraph.add_run("segunda parte")

        APAParagraphsHandler(doc).process()

        self.assertEqual(doc.paragraphs[0].text, "primera parte segunda parte")
        self.assertEqual(_manual_break_count(doc.paragraphs[0]), 0)

    def test_run_in_heading_skips_intervening_empty_paragraph(self) -> None:
        """An empty paragraph between H4 and body does not block the run-in merge."""
        doc = Document()
        doc.add_heading("Categoría", level=4)
        doc.add_paragraph("")
        doc.add_paragraph("Texto del cuerpo que continúa.", style="Normal")

        APAParagraphsHandler(doc).process()

        texts = [p.text for p in doc.paragraphs]
        self.assertEqual(texts, ["Categoría. Texto del cuerpo que continúa."])

    def test_cover_spacers_survive_but_body_blanks_are_removed(self) -> None:
        """Empty paragraphs before the first heading stay; body blanks are dropped."""
        doc = Document()
        doc.add_paragraph("")
        doc.add_paragraph("")
        doc.add_heading("Introducción", level=1)
        doc.add_paragraph("")
        doc.add_paragraph("Cuerpo del documento.", style="Normal")

        APAParagraphsHandler(doc).process()

        texts = [p.text for p in doc.paragraphs]
        self.assertEqual(texts[:2], ["", ""])
        self.assertEqual(texts[2:], ["Introducción", "Cuerpo del documento."])

    def test_page_break_carrier_converts_to_page_break_before(self) -> None:
        """A carrier paragraph moves its page break onto the following heading."""
        doc = Document()
        doc.add_paragraph("Contenido previo.", style="Normal")
        carrier = doc.add_paragraph()
        run = carrier.add_run()
        br = OxmlElement("w:br")
        br.set(qn("w:type"), "page")
        run._element.append(br)
        doc.add_heading("Referencias", level=1)

        APAParagraphsHandler(doc).process()

        self.assertEqual(len(doc.paragraphs), 2)
        heading = doc.paragraphs[1]
        self.assertEqual(heading.text, "Referencias")
        self.assertTrue(heading.paragraph_format.page_break_before)


class TestLineBreakVerifierSymmetry(unittest.TestCase):
    """Verifier mirrors the formatter: keep-next, manual breaks, run-in context."""

    def _context(self, doc, tmp: Path, strict: bool) -> VerificationContext:
        path = tmp / "verify.docx"
        doc.save(str(path))
        return VerificationContext(
            pdf=MagicMock(), docx=DOCXAnalyzer(path), meta=DocumentMetadata(), strict=strict
        )

    def test_heading_without_keep_with_next_is_flagged(self) -> None:
        """Level-2 heading lacking keep-with-next errors in strict mode."""
        doc = Document()
        heading = doc.add_heading("Métodos", level=2)
        heading.paragraph_format.keep_with_next = False
        doc.add_paragraph("Texto.", style="Normal")
        with TemporaryDirectory() as tmp:
            ctx = self._context(doc, Path(tmp), strict=True)
            issues = HeadingsCheck().run(ctx)
        flagged = [i for i in issues if i.check.endswith("level2_keep_with_next")]
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0].severity, "error")

    def test_heading_with_manual_break_is_flagged(self) -> None:
        """A manual break inside a heading is reported by the headings check."""
        doc = Document()
        heading = doc.add_heading("Métodos", level=2)
        heading.paragraph_format.keep_with_next = True
        heading.runs[0].add_break()
        heading.add_run("cuantitativos")
        doc.add_paragraph("Texto.", style="Normal")
        with TemporaryDirectory() as tmp:
            ctx = self._context(doc, Path(tmp), strict=True)
            issues = HeadingsCheck().run(ctx)
        flagged = [i for i in issues if i.check.endswith("level2_line_break")]
        self.assertEqual(len(flagged), 1)

    def test_body_manual_break_is_flagged_by_strictness(self) -> None:
        """Body hard breaks are errors when strict, warnings otherwise."""
        doc = Document()
        paragraph = doc.add_paragraph(style="Normal")
        paragraph.add_run("primera parte")
        paragraph.runs[0].add_break()
        paragraph.add_run("segunda parte")
        with TemporaryDirectory() as tmp:
            strict_issues = ParagraphsCheck().run(self._context(doc, Path(tmp), strict=True))
            loose_issues = ParagraphsCheck().run(self._context(doc, Path(tmp), strict=False))
        strict_flagged = [i for i in strict_issues if "manual_line_breaks" in i.check]
        loose_flagged = [i for i in loose_issues if "manual_line_breaks" in i.check]
        self.assertEqual(len(strict_flagged), 1)
        self.assertEqual(strict_flagged[0].severity, "error")
        self.assertEqual(len(loose_flagged), 1)
        self.assertEqual(loose_flagged[0].severity, "warning")

    def test_runin_warning_suppressed_before_list_but_not_body(self) -> None:
        """Standalone H4 warns only when following block is mergeable body text."""
        list_doc = Document()
        heading = list_doc.add_heading("Categoría.", level=4)
        heading.paragraph_format.first_line_indent = Inches(0.5)
        for run in heading.runs:
            run.bold = True
            run.italic = False
        list_doc.add_paragraph("ítem de lista", style="List Bullet")
        body_doc = Document()
        heading = body_doc.add_heading("Categoría.", level=4)
        heading.paragraph_format.first_line_indent = Inches(0.5)
        for run in heading.runs:
            run.bold = True
            run.italic = False
        body_doc.add_paragraph("Texto del cuerpo.", style="Normal")
        with TemporaryDirectory() as tmp:
            list_issues = HeadingsCheck().run(self._context(list_doc, Path(tmp), strict=True))
            body_issues = HeadingsCheck().run(self._context(body_doc, Path(tmp), strict=True))
        list_runin = [i for i in list_issues if i.check.endswith("level4_runin")]
        body_runin = [i for i in body_issues if i.check.endswith("level4_runin")]
        self.assertEqual(list_runin, [])
        self.assertEqual(len(body_runin), 1)

    def test_page_break_carrier_is_not_a_blank_line(self) -> None:
        """A page-break carrier before following content passes the blank check."""
        doc = Document()
        doc.add_heading("Introducción", level=1)
        doc.add_paragraph("Texto previo.", style="Normal")
        carrier = doc.add_paragraph()
        br = OxmlElement("w:br")
        br.set(qn("w:type"), "page")
        carrier.add_run()._element.append(br)
        doc.add_paragraph("Texto posterior.", style="Normal")
        doc.add_paragraph("")
        doc.add_paragraph("Texto final.", style="Normal")
        with TemporaryDirectory() as tmp:
            ctx = self._context(doc, Path(tmp), strict=True)
            issues = BlankLinesCheck().run(ctx)
        blanks = [i for i in issues if "blank_line" in i.check]
        self.assertEqual(len(blanks), 1)


if __name__ == "__main__":
    unittest.main()
