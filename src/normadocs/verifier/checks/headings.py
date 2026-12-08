"""Headings verification for APA 7th Edition.

Verifies heading formatting meets APA 7th Edition requirements:
- Level 1: Centered, Bold, Title Case (ALL CAPS in APA 7)
- Level 2: Left-aligned, Bold, Title Case
- Level 3: Left-aligned, Bold + Italic, Title Case
- Levels 4-5: Indented run-in headings ending with a period
- All headings: Times New Roman
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Literal

from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from ...utils.docx_helpers import paragraph_style_name
from .. import CheckCategory, VerificationIssue

if TYPE_CHECKING:
    from ..apa_verifier import VerificationContext


_RUNIN_RE = re.compile(r"\.\s+\S")
_MERGEABLE_BODY_STYLES = frozenset({"Body Text", "Normal", "First Paragraph"})


class HeadingsCheck:
    """Check heading formatting against APA 7th Edition requirements."""

    def run(self, ctx: VerificationContext) -> list[VerificationIssue]:
        """Run headings verification.

        Args:
            ctx: Verification context with access to PDF and DOCX analyzers.

        Returns:
            List of verification issues found.
        """
        issues: list[VerificationIssue] = []
        headings_found = self._collect_headings(ctx)
        raw_paragraphs = getattr(ctx.docx, "paragraphs", None)
        self._check_all_levels(headings_found, issues, ctx.strict, raw_paragraphs)
        return issues

    def _collect_headings(self, ctx: VerificationContext) -> dict[int, list[dict[str, Any]]]:
        headings_found: dict[int, list[dict[str, Any]]] = {i: [] for i in range(1, 6)}
        for index, p_info in enumerate(ctx.docx.get_paragraphs_info()):
            style_name = p_info.style_name
            if not style_name or not style_name.startswith("Heading"):
                continue
            level = self._parse_heading_level(style_name)
            if level is None or level not in headings_found:
                continue
            headings_found[level].append(
                {
                    "index": index,
                    "text": p_info.text,
                    "alignment": p_info.alignment,
                    "runs": p_info.runs,
                    "first_line_indent": p_info.first_line_indent,
                    "keep_with_next": p_info.keep_with_next,
                    "line_breaks": p_info.line_breaks,
                }
            )
        return headings_found

    def _parse_heading_level(self, style_name: str) -> int | None:
        try:
            level = int(style_name.split()[-1])
        except (ValueError, IndexError):
            return None
        return level

    def _check_all_levels(
        self,
        headings_found: dict[int, list[dict[str, Any]]],
        issues: list[VerificationIssue],
        strict: bool = True,
        raw_paragraphs: list[Paragraph] | None = None,
    ) -> None:
        level3 = self._check_level3
        dispatch: dict[int, Callable[[dict[str, Any], list[VerificationIssue]], None]] = {
            1: self._check_level1,
            2: self._check_level2,
            3: lambda h, i: level3(h, i, strict),
            4: lambda h, i: self._check_level4(h, i, raw_paragraphs),
            5: lambda h, i: self._check_level5(h, i, raw_paragraphs),
        }
        for level, headings in headings_found.items():
            checker = dispatch.get(level)
            if checker is None:
                continue
            for heading in headings:
                checker(heading, issues)
                self._check_line_break(heading, level, issues, strict)
                if level in (1, 2, 3):
                    self._check_keep_with_next(heading, level, issues, strict)

    def _check_keep_with_next(
        self,
        heading: dict[str, Any],
        level: int,
        issues: list[VerificationIssue],
        strict: bool,
    ) -> None:
        """Levels 1-3 headings must keep with the following paragraph."""
        if heading.get("keep_with_next"):
            return
        severity: Literal["error", "warning"] = "error" if strict else "warning"
        issues.append(
            VerificationIssue(
                check=f"{CheckCategory.HEADINGS}.level{level}_keep_with_next",
                severity=severity,
                expected="Keep-with-next (heading stays with following text)",
                actual="Missing keep-with-next",
                evidence=f"Heading {level} '{heading['text']}' lacks keep-with-next",
            )
        )

    def _check_line_break(
        self,
        heading: dict[str, Any],
        level: int,
        issues: list[VerificationIssue],
        strict: bool,
    ) -> None:
        """Headings occupy a single line: no manual breaks inside them."""
        count = int(heading.get("line_breaks", 0) or 0)
        if not count:
            return
        severity: Literal["error", "warning"] = "error" if strict else "warning"
        issues.append(
            VerificationIssue(
                check=f"{CheckCategory.HEADINGS}.level{level}_line_break",
                severity=severity,
                expected="Heading without manual line breaks",
                actual=f"{count} manual line break(s)",
                evidence=f"Heading {level} '{heading['text']}' contains manual breaks",
            )
        )

    def _has_bold(self, runs: list[dict[str, Any]]) -> bool:
        return any(run.get("bold") for run in runs)

    def _has_italic(self, runs: list[dict[str, Any]]) -> bool:
        return any(run.get("italic") for run in runs)

    def _check_level1(self, heading: dict[str, Any], issues: list[VerificationIssue]) -> None:
        runs = heading.get("runs", [])
        has_bold = self._has_bold(runs)
        if heading["alignment"] != "center":
            issues.append(
                VerificationIssue(
                    check=f"{CheckCategory.HEADINGS}.level1_alignment",
                    severity="error",
                    expected="Centered",
                    actual=f"{heading['alignment']}",
                    page=1,
                    evidence=f"Heading 1 '{heading['text']}' is not centered",
                )
            )
        if not has_bold:
            issues.append(
                VerificationIssue(
                    check=f"{CheckCategory.HEADINGS}.level1_bold",
                    severity="error",
                    expected="Bold",
                    actual="Not bold",
                    page=1,
                    evidence=f"Heading 1 '{heading['text']}' is not bold",
                )
            )

    def _check_level2(self, heading: dict[str, Any], issues: list[VerificationIssue]) -> None:
        runs = heading.get("runs", [])
        has_bold = self._has_bold(runs)
        if heading["alignment"] != "left":
            issues.append(
                VerificationIssue(
                    check=f"{CheckCategory.HEADINGS}.level2_alignment",
                    severity="error",
                    expected="Left-aligned",
                    actual=f"{heading['alignment']}",
                    page=1,
                    evidence=f"Heading 2 '{heading['text']}' is not left-aligned",
                )
            )
        if not has_bold:
            issues.append(
                VerificationIssue(
                    check=f"{CheckCategory.HEADINGS}.level2_bold",
                    severity="error",
                    expected="Bold",
                    actual="Not bold",
                    page=1,
                    evidence=f"Heading 2 '{heading['text']}' is not bold",
                )
            )

    def _check_level3(
        self, heading: dict[str, Any], issues: list[VerificationIssue], strict: bool = True
    ) -> None:
        runs = heading.get("runs", [])
        has_bold = self._has_bold(runs)
        has_italic = self._has_italic(runs)
        severity: Literal["error", "warning"] = "error" if strict else "warning"
        if heading["alignment"] != "left":
            issues.append(
                VerificationIssue(
                    check=f"{CheckCategory.HEADINGS}.level3_alignment",
                    severity=severity,
                    expected="Left-aligned",
                    actual=f"{heading['alignment']}",
                    page=1,
                    evidence=f"Heading 3 '{heading['text']}' is not left-aligned",
                )
            )
        if not (has_bold and has_italic):
            issues.append(
                VerificationIssue(
                    check=f"{CheckCategory.HEADINGS}.level3_bold_italic",
                    severity=severity,
                    expected="Bold + Italic",
                    actual=f"bold={has_bold}, italic={has_italic}",
                    page=1,
                    evidence=f"Heading 3 '{heading['text']}' should be bold + italic",
                )
            )

    def _check_level4(
        self,
        heading: dict[str, Any],
        issues: list[VerificationIssue],
        raw_paragraphs: list[Paragraph] | None = None,
    ) -> None:
        self._check_level45(heading, 4, issues, raw_paragraphs)

    def _check_level5(
        self,
        heading: dict[str, Any],
        issues: list[VerificationIssue],
        raw_paragraphs: list[Paragraph] | None = None,
    ) -> None:
        self._check_level45(heading, 5, issues, raw_paragraphs)

    def _check_level45(
        self,
        heading: dict[str, Any],
        level: int,
        issues: list[VerificationIssue],
        raw_paragraphs: list[Paragraph] | None = None,
    ) -> None:
        self._check_level45_alignment(heading, level, issues)
        self._check_level45_indent(heading, level, issues)
        self._check_level45_emphasis(heading, level, issues)
        self._check_level45_period(heading, level, issues, raw_paragraphs)

    def _check_level45_alignment(
        self, heading: dict[str, Any], level: int, issues: list[VerificationIssue]
    ) -> None:
        if heading["alignment"] == "left":
            return
        issues.append(
            VerificationIssue(
                check=f"{CheckCategory.HEADINGS}.level{level}_alignment",
                severity="error",
                expected="Left-aligned",
                actual=f"{heading['alignment']}",
                evidence=f"Heading {level} '{heading['text']}' is not left-aligned",
            )
        )

    def _check_level45_indent(
        self, heading: dict[str, Any], level: int, issues: list[VerificationIssue]
    ) -> None:
        indent = heading.get("first_line_indent")
        indent_inches = None if indent is None else indent / 914400.0
        if abs((indent_inches or 0.0) - 0.5) <= 0.1:
            return
        actual = "No indent" if indent_inches is None else f"{indent_inches:.2f} inch"
        issues.append(
            VerificationIssue(
                check=f"{CheckCategory.HEADINGS}.level{level}_indent",
                severity="error",
                expected="0.5 inch first-line indent",
                actual=actual,
                evidence=f"Heading {level} must use the indented run-in format",
            )
        )

    def _check_level45_emphasis(
        self, heading: dict[str, Any], level: int, issues: list[VerificationIssue]
    ) -> None:
        runs = heading.get("runs", [])
        has_bold = self._has_bold(runs)
        has_italic = self._has_italic(runs)
        expected_italic = level == 5
        if has_bold and has_italic == expected_italic:
            return
        issues.append(
            VerificationIssue(
                check=f"{CheckCategory.HEADINGS}.level{level}_emphasis",
                severity="error",
                expected=("Bold + Italic" if expected_italic else "Bold only"),
                actual=f"bold={has_bold}, italic={has_italic}",
                evidence=f"Heading {level} has incorrect emphasis",
            )
        )

    def _check_level45_period(
        self,
        heading: dict[str, Any],
        level: int,
        issues: list[VerificationIssue],
        raw_paragraphs: list[Paragraph] | None = None,
    ) -> None:
        text = heading["text"].strip()
        if not text.endswith("."):
            issues.append(
                VerificationIssue(
                    check=f"{CheckCategory.HEADINGS}.level{level}_period",
                    severity="error",
                    expected="Heading text ends with a period",
                    actual=heading["text"],
                    evidence=f"Heading {level} run-in text lacks its terminating period",
                )
            )
            return
        if _RUNIN_RE.search(text):
            return
        if not self._next_block_is_mergeable_body(heading, raw_paragraphs):
            # A list, table, block quote or another heading cannot run in:
            # the formatter rightly leaves the heading on its own line.
            return
        issues.append(
            VerificationIssue(
                check=f"{CheckCategory.HEADINGS}.level{level}_runin",
                severity="warning",
                expected="Body text continues on the heading line",
                actual="Heading stands alone on its line",
                evidence=f"Heading {level} must run in with the following text after its period",
            )
        )

    @staticmethod
    def _next_block_is_mergeable_body(
        heading: dict[str, Any], raw_paragraphs: list[Paragraph] | None
    ) -> bool:
        """Return whether the block after a heading is body text it should run into.

        Mirrors the formatter's merge guard: a following body paragraph
        (Body Text/Normal/First Paragraph, no list numbering) a table
        cannot intervene, and links/drawings are handled by the formatter
        itself — here only style and list membership decide.
        """
        if raw_paragraphs is None:
            return True
        index = heading.get("index")
        if not isinstance(index, int) or index >= len(raw_paragraphs):
            return True
        heading_para = raw_paragraphs[index]
        sibling = heading_para._element.getnext()
        while sibling is not None:
            if sibling.tag == qn("w:tbl"):
                return False
            if sibling.tag != qn("w:p"):
                sibling = sibling.getnext()
                continue
            candidate = Paragraph(sibling, heading_para._parent)
            if not candidate.text.strip():
                sibling = sibling.getnext()
                continue
            if paragraph_style_name(candidate) not in _MERGEABLE_BODY_STYLES:
                return False
            p_pr = candidate._element.find(qn("w:pPr"))
            return p_pr is None or p_pr.find(qn("w:numPr")) is None
        # No following block at all: the heading stands alone, so warn.
        return True
