# AGENTS.md

Agentic coding guidelines for NormaDocs — Markdown to academic DOCX/PDF converter.

> **Source of truth:** the root [`AGENTS.md`](../AGENTS.md) covers workflow, commands and quality gates; executable config (`pyproject.toml`, `Makefile`, `.github/workflows/ci.yml`) wins on any conflict. This file covers detailed code-style conventions only — command details are kept brief here to avoid drift between the two files.

## Project Overview

NormaDocs converts Markdown documents to academic-standard DOCX/PDF formats (APA 7th, ICONTEC, IEEE). The pipeline has three stages: **Preprocessor** → **Pandoc** → **Formatter**.

**Requirement**: Pandoc must be installed for conversion to work.

---

## Build / Lint / Test Commands

### Installation
```bash
make install          # Install dev dependencies: pip install -e ".[dev]"
```

### Testing
```bash
make test            # Run all tests with verbose output
make test-cov        # Run tests with coverage (Makefile gate 86%; CI enforces 78%)

# Single test file
pytest tests/test_cli.py -v

# Single test function
pytest tests/test_cli.py::TestCLI::test_convert_command_success -v

# Single test using -k pattern
pytest tests/ -k "test_convert" -v
```

### Linting
```bash
make lint            # ruff check + ruff format check + mypy + pyright
make format          # Auto-fix linting issues in src/ tests/ only (scripts/ excluded)
```

### Security
```bash
make security        # Bandit scan (no skips configured; subprocess goes through utils/subprocess.py)
make semgrep         # Semgrep advanced SAST (p/python + p/security-audit + .semgrep/security.yml)
make gitleaks        # Secret scan over git history (needs gitleaks binary)
```

### Quality Gates
```bash
make check           # lint + test-cov + security (all quality gates)
```

### Build
```bash
make build           # Build wheel + sdist
make clean           # Remove build artifacts and caches
```

---

## Code Style

### General
- **Language**: Python 3.10+
- **Line length**: 100 characters (configured in ruff)
- **Type checking**: MyPy with `strict = true`
- **Docstrings**: Use triple quotes for modules and public APIs

### Formatting
- Use **ruff format** for all formatting (4-space indent, etc.)
- Use `make format` to auto-format (scoped to `src/ tests/`; `scripts/` is excluded from ruff)

### Imports
- **Order**: Standard library → Third-party → Local (following isort rules)
- **Explicit relative imports** for intra-package imports: `from .module import ...` or `from ..module import ...`
- **Known first-party**: `normadocs` (configured in ruff)

```python
# Correct
from pathlib import Path
from typing import Annotated

import typer
from docx import Document

from .config import DEFAULT_OUTPUT_DIR
from .formatters import get_formatter
from .models import DocumentMetadata
```

### Naming Conventions
| Type | Convention | Example |
|------|------------|---------|
| Modules | lowercase, snake_case | `preprocessor.py`, `languagetool_client.py` |
| Classes | PascalCase | `DocumentMetadata`, `MarkdownPreprocessor`, `PandocRunner` |
| Functions/methods | snake_case | `extract_metadata()`, `process()` |
| Constants | UPPER_SNAKE_CASE | `DEFAULT_OUTPUT_DIR`, `PAGEBREAK_OPENXML` |
| Type variables | PascalCase or snake_case | `list[str]`, `dict[str, str]` |
| Private members | _leading_underscore | `_is_special_line()`, `_join_wrapped_lines()` |

### Types
- Use **type hints** for all function signatures
- Use `| None` syntax (Python 3.10+ union syntax, not `Optional[]`)
- Use `from typing import Annotated` for CLI argument annotations with Typer
- Annotate return types explicitly; don't use `-> None` for void returns in abstract methods

```python
# Good
def extract_metadata(lines: list[str]) -> DocumentMetadata:
    ...

def process(self, text: str) -> tuple[str, DocumentMetadata]:
    ...

# Good - using | None syntax
author: str | None = None

# For Typer CLI arguments
input_file: Annotated[Path, typer.Argument(help="Input Markdown file", exists=True, readable=True)]
```

### Data Classes
Use `@dataclass` for simple data models:

```python
from dataclasses import dataclass, field

@dataclass
class DocumentMetadata:
    title: str = "Untitled"
    author: str | None = None
    extra: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> "DocumentMetadata":
        ...
```

### Error Handling
- **CLI errors**: Use `typer.echo(..., err=True)` and `raise typer.Exit(code=1)`
- **Graceful degradation**: Return `False` or `None` on failure; let caller decide
- **Subprocess errors**: Check `returncode != 0`, handle `FileNotFoundError`
- **Chaining exceptions**: Use `raise ... from None` to suppress traceback for expected errors

```python
# CLI error handling pattern: the converter raises NormaDocsError
# subclasses; cli.py is the only place that turns them into exits.
try:
    Converter.convert_document(input_file, opts)
except NormaDocsError as e:
    typer.echo(f"Error: {e}", err=True)
    raise typer.Exit(code=1) from None

# Subprocess pattern: always go through utils/subprocess.py. It resolves
# the binary on PATH (FileNotFoundError = pandoc/libreoffice missing) and,
# with check=True (default), raises CommandFailedError on non-zero exit.
from .utils.subprocess import run_command

result = run_command(cmd, check=False)
if result.returncode != 0:
    logger.error("Pandoc error: %s", result.stderr)
    return False
```

### Logging
- Use `logging.getLogger("normadocs")` for module-level loggers
- Configure with `logging.basicConfig(level=logging.INFO, format="%(message)s")`
- Use `logger.info()` / `logger.error()` instead of print for significant events

```python
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("normadocs")
```

### Testing
- Use **pytest** with **unittest** patterns
- Use `unittest.mock.MagicMock` and `@patch` for mocking
- Use `Typer.CliRunner` for CLI testing
- Place tests in `tests/` directory with `test_*.py` naming

```python
import tempfile
from pathlib import Path
from unittest.mock import patch
from typer.testing import CliRunner

from normadocs.cli import app

runner = CliRunner()

class TestCLI(unittest.TestCase):
    # Orchestration lives in converter.py, so patch there — cli.py is a
    # thin Typer shell. (CliRunner.isolated_filesystem was removed in
    # typer 0.26; use tempfile.TemporaryDirectory as in tests/test_cli.py.)
    @patch("normadocs.converter.PandocRunner")
    @patch("normadocs.converter.get_formatter")
    @patch("normadocs.converter.MarkdownPreprocessor")
    def test_convert_command_success(self, mock_pre, mock_get_fmt, mock_pandoc):
        with tempfile.TemporaryDirectory() as tmp:
            test_md = Path(tmp) / "test.md"
            test_md.write_text("# Title\n\nContent", encoding="utf-8")
            result = runner.invoke(app, [str(test_md)])
            self.assertEqual(result.exit_code, 0)
```

### Architecture Patterns

**Pipeline Pattern** (Preprocessor → Pandoc → Formatter): `Converter.convert_document(input_file, opts)` in `converter.py` orchestrates the stages; `cli.py` only builds `ConvertOptions` and calls it:
```
MarkdownPreprocessor.process(content) → (clean_md, DocumentMetadata)
       ↓
PandocRunner.run(clean_md, output_path, bibliography, csl) → bool
       ↓
DocumentFormatter.process(meta) + .save(output_path)
```

**Factory Pattern** for Formatters with YAML Config:
```python
from .formatters import get_formatter

# Factory loads YAML config automatically
formatter = get_formatter(style, docx_path)
formatter.process(metadata)
formatter.save(output_path)

# Or pass custom config to override YAML defaults
custom_config = {"fonts": {"body": {"name": "Arial", "size": 12}}}
formatter = get_formatter("apa", docx_path, config=custom_config)
```

**Abstract Base Class** for Formatters:
```python
from abc import ABC, abstractmethod

class DocumentFormatter(ABC):
    def __init__(self, doc_path: str, config: dict[str, Any] | None = None):
        self.doc_path = doc_path
        self.doc = Document(doc_path)
        self.config = config if config is not None else {}

    def get_config(self, *keys: str, default: Any = None) -> Any:
        """Get nested config value using dot notation keys."""
        ...

    @abstractmethod
    def process(self, meta: DocumentMetadata) -> None:
        pass

    @abstractmethod
    def save(self, output_path: str) -> None:
        pass
```

### YAML Configuration System

Standards are defined in `src/normadocs/standards/` as YAML files:

```
src/normadocs/standards/
├── __init__.py          # StandardLoader + preloaded configs + style-key mapping (apa/apa7 → apa7)
├── schema.py            # Default configs for each standard
├── apa7.yaml            # APA 7th Edition configuration
├── apa7estudiante.yaml  # APA 7 student profile (CLI default)
├── icontec.yaml         # ICONTEC (NTC 1486) configuration
└── ieee.yaml            # IEEE 8th Edition configuration
```

**Config Structure** (apa7.yaml example):
```yaml
fonts:
  body: {name: "Times New Roman", size: 12}
  headings:
    name: "Times New Roman"
    level1: {alignment: "center", bold: true}
margins:
  unit: inches
  top: 1.0
  bottom: 1.0
  left: 1.0
  right: 1.0
spacing:
  line: double  # or 1.5, single
tables:
  caption_prefix: "Table"
  caption_above: true
  note_suffix: "Author's elaboration."
figures:
  caption_prefix: "Figure"
```

**Loading Config:**
```python
from .standards import StandardLoader, get_default_config, merge_with_defaults

# Load from YAML (merged with defaults)
loader = StandardLoader()
config = loader.load("apa7")

# Get defaults
defaults = get_default_config("apa")

# Merge custom config with defaults
final = merge_with_defaults(custom_config, "apa")
```

**Config Access in Formatters:**
```python
# Via get_config helper (dot notation)
body_font = self.get_config("fonts", "body", "name", default="Times New Roman")

# Avoid chained .get() on nested config in formatters — go through
# get_config(*keys, default=...) so missing levels fall back cleanly.
```

### File Structure
```
src/normadocs/
├── __init__.py              # Package init (version, exports)
├── cli.py                   # Typer CLI entry point (thin shell)
├── converter.py             # Converter.convert_document orchestration (all stages)
├── exceptions.py            # NormaDocsError hierarchy
├── config.py                # Constants (PAGEBREAK_OPENXML, DEFAULT_OUTPUT_DIR, METADATA_FIELDS)
├── models.py                # Dataclasses (DocumentMetadata, ProcessOptions, ConvertOptions)
├── preprocessor.py          # MarkdownPreprocessor (Stage 1)
├── pandoc_client.py         # PandocRunner (Stage 2)
├── pdf_generator.py         # PDFGenerator (LibreOffice/WeasyPrint fallback)
├── languagetool_client.py   # LanguageTool API client
├── codeimage_processor.py   # {code} blocks rendered as images
├── sql_formatter.py         # SQL formatting for code images
├── ocr.py                   # OCR helpers (tesseract; tests use the `ocr` marker)
├── standards/               # YAML configuration files
│   ├── __init__.py          # StandardLoader + preloaded configs + style-key mapping
│   ├── schema.py            # Default configs + merge utilities
│   ├── apa7.yaml            # APA 7th Edition configuration
│   ├── apa7estudiante.yaml  # APA 7 student profile (CLI default)
│   ├── icontec.yaml         # ICONTEC (NTC 1486) configuration
│   └── ieee.yaml            # IEEE 8th Edition configuration
├── formatters/
    ├── __init__.py          # get_formatter() factory + load_standard_config()
    ├── base.py              # Abstract DocumentFormatter (ABC)
    ├── apa/
    │   ├── __init__.py
    │   ├── apa_formatter.py # Main APA formatter orchestrator
    │   ├── apa_styles.py    # Styles + fonts (reads config)
    │   ├── apa_page.py      # Margins + page numbers (reads config)
    │   ├── apa_cover.py     # Cover page (reads config)
    │   ├── apa_paragraphs.py # Paragraph formatting (reads config)
    │   ├── apa_tables.py    # Tables + captions (reads config)
    │   ├── apa_figures.py   # Figures + captions (reads config)
    │   ├── apa_keywords.py  # Keywords + foreign words
    │   ├── apa_citations.py # In-text citations + reference list formatting
    │   └── apa_equations.py # Display-equation numbering
    ├── icontec.py           # ICONTEC formatter
    └── ieee.py              # IEEE 8th Edition formatter
└── verifier/                # APA 7 post-conversion verification (apa_verifier + checks/)
```

---

## Lint Configuration

Ruff configuration (from `pyproject.toml`):
- **Line length**: 100
- **Target Python**: 3.10
- **Rules enabled**: E, F, W, I, UP, B, SIM, RUF
- **Ignored**: none (`ignore = []`). Zero-suppression: no `# noqa`/`# type: ignore`/`# nosec` anywhere in `src/` or `tests/` — CI sets `RUFF_NOQA=1` and fails on any GitHub annotation.

Bandit: no skips configured (only `exclude_dirs` in `[tool.bandit]`); subprocess calls to pandoc/libreoffice are intentional but must go through `utils/subprocess.py`.

---

## Common Issues / Gotchas

1. **Pandoc dependency**: If Pandoc is not installed, conversion will fail. Ensure it's available in PATH.

2. **Subprocess stderr**: Always check `result.stderr` when pandoc/subprocess calls fail.

3. **File encoding**: Use `encoding="utf-8"` explicitly when reading/writing files.

4. **Path handling**: Use `pathlib.Path` for path operations; avoid string concatenation.

5. **Typer argument order**: Required arguments come before options; use `Annotated` for all CLI args with metadata.

6. **DOCX manipulation**: Use `python-docx` for DOCX operations; `Document(doc_path)` to load existing files.

7. **Markdown preprocessing**: The preprocessor joins hard-wrapped lines, converts multiline tables to pipe tables, and inserts page breaks before H1 headings.

8. **Coverage minimum**: 78% in CI/`pyproject.toml`; `make test-cov` locally gates at 86% — new code should maintain or exceed both.