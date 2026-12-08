# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

NormaDocs converts Markdown documents to academically-formatted DOCX/PDF files (APA 7th Edition — `apa7estudiante` student profile by default, generic `apa7`/`apa` — ICONTEC NTC 1486, IEEE 8th Edition). It provides automatic title pages, bibliography support (BibTeX/CSL), and applies formatting rules using python-docx. For the full agent workflow guide (gates, gotchas, conventions) see [`AGENTS.md`](AGENTS.md); for detailed code style see [`docs/AGENTS.md`](docs/AGENTS.md).

## Common Commands

```bash
make install      # Install with dev dependencies (requires Pandoc installed)
make test         # Run pytest
make test-cov     # Run tests with coverage (Makefile gate 86%; CI enforces 78%)
make lint         # ruff check + format check (src/ tests/) + mypy --strict + pyright
make format       # Auto-fix code (src/ tests/ only)
make security     # Bandit security scan
make semgrep      # Semgrep advanced SAST (p/python + p/security-audit + .semgrep/security.yml)
make gitleaks     # Gitleaks secret scan (needs gitleaks binary)
make check        # Full quality gate (lint + test-cov + security)
make build        # Build wheel + sdist
```

**Prerequisite**: Pandoc must be installed (`pandoc --version`). Install via your system package manager or from https://pandoc.org/installing.html.

**Optional extras**: `normadocs[pdf]` (WeasyPrint PDF fallback when LibreOffice is absent), `normadocs[pdf-verifier]` (strict APA PDF verification; separate from `pdf`), `normadocs[codeimage]` (`{code}` blocks, plus `wkhtmltopdf` on PATH), OCR tests marked `ocr` (need `tesseract` on PATH). See `AGENTS.md` for the full prerequisite list.

## Architecture

Pipeline orchestrated by `Converter.convert_document` (`src/normadocs/converter.py`), reached from the thin Typer shell in `cli.py`:

1. **Preprocessor** (`src/normadocs/preprocessor.py`) — Extracts metadata (title, author, keywords), builds cover pages, joins hard-wrapped lines, converts multiline tables to pipe tables
2. **PandocRunner** (`src/normadocs/pandoc_client.py`) — Converts Markdown to DOCX, handles BibTeX bibliography and CSL styles
3. **DocumentFormatter** (`src/normadocs/formatters/`) — Applies academic formatting (fonts, margins, spacing, tables). Factory pattern:
   - `formatters/apa/` — APA 7th Edition (subpackage with handlers for citations, cover, equations, figures, keywords, page, paragraphs, styles, tables)
4. Optional PDF generation (LibreOffice preferred, WeasyPrint fallback) and strict APA 7 verification of the PDF (default on for APA styles with `--format pdf|all`)
   - `formatters/icontec.py` — ICONTEC NTC 1486
   - `formatters/ieee.py` — IEEE 8th Edition

**APA 7 Running Head**: The running head (short title in uppercase, left header) is implemented in `apa_page.py`. Use `short_title` in YAML frontmatter to enable it.

## Key Files

| File | Purpose |
|------|---------|
| `src/normadocs/cli.py` | Typer CLI entry point (`normadocs <file.md>`); thin shell over `converter.Converter` |
| `src/normadocs/converter.py` | `Converter.convert_document` — orchestrates all pipeline stages |
| `src/normadocs/config.py` | Constants (margins, fonts, metadata field names) |
| `src/normadocs/models.py` | `DocumentMetadata`, `ProcessOptions`, `ConvertOptions` (frozen CLI options) dataclasses |
| `src/normadocs/pdf_generator.py` | PDF via LibreOffice or WeasyPrint |
| `src/normadocs/languagetool_client.py` | LanguageTool grammar checking |
| `src/normadocs/standards/*.yaml` | YAML configs for each citation standard |

## CLI Examples

```bash
normadocs document.md                          # apa7estudiante (strict APA 7 student profile) by default
normadocs document.md -s icontec -f all        # ICONTEC + PDF
normadocs document.md -b refs.bib -c apa.csl    # With bibliography
```

## Code Standards

- **Type checking**: MyPy `strict = true` + Pyright `standard` mode (both configured in pyproject.toml)
- **Linting**: Ruff (pycodestyle, pyflakes, isort, pyupgrade, bugbear). Scripts in `scripts/` are excluded.
- **Testing**: pytest with pytest-cov (coverage gate 86% in the Makefile, 78% in CI/pyproject; CI runs with warnings as errors)
- **Security**: Bandit (no skips configured in `pyproject.toml` — subprocess calls go through `utils/subprocess.py`), Semgrep (`p/python` + `p/security-audit` + `.semgrep/security.yml`), Gitleaks. The CodeQL and SonarCloud workflows are disabled (`codeql.yml.disabled`, `sonarcloud.yml.disabled`). Zero-suppression policy: no `# noqa`/`# type: ignore`/`# nosec` — CI fails on any annotation. See `AGENTS.md` for the full gate table (including CI's pyright-with-extras divergence).

## Version

Current version is defined in `pyproject.toml` (`0.3.2`). `src/normadocs/__init__.py` reads it via `importlib.metadata` with a hardcoded fallback string — bump the fallback together with `pyproject.toml` when releasing.
