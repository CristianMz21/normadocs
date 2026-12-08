# AGENTS.md

Compact guide for OpenCode sessions in this repository. Executable sources
win over prose: when `CLAUDE.md` (project brief) or `docs/AGENTS.md` (detailed
code-style guide) disagree with `pyproject.toml`, `Makefile`,
`.github/workflows/ci.yml`, or `src/`, trust the latter — all three agent
files are kept aligned, but executable config still wins on any conflict.
Published docs source is `docs/src/` (`docs/mkdocs.yml` → `docs_dir: src`).

## Project in one paragraph

**NormaDocs** (PyPI: `normadocs`, repo dir: `APAScript`) converts Markdown to
academically-formatted DOCX/PDF — APA 7 (`apa7estudiante` default profile,
`apa`/`apa7` generic), ICONTEC NTC 1486, IEEE 8th. Pipeline:
`cli.py` (thin Typer layer) → `converter.Converter.convert_document`
(orchestration) → `MarkdownPreprocessor` → `PandocRunner` (subprocess to
`pandoc`) → `DocumentFormatter` (python-docx) → optional PDF + APA verifier.
Python ≥ 3.10, PEP 561. Public API from `normadocs/__init__.py`: `Converter`,
`NormaDocsError`, `__version__`.

## Prerequisites (not in pyproject)

- **`pandoc` on `PATH`** — not a pip dep; CI installs via apt. Missing →
  every conversion and most tests fail.
- **LibreOffice** on PATH for `--format pdf|all`, or `normadocs[pdf]`
  (WeasyPrint fallback).
- **`pdf-verifier` extra is separate**: `pip install "normadocs[pdf-verifier]"`
  (pdfplumber + pymupdf). Without it, APA verification hits `ImportError`;
  with strict mode on (the default) the conversion then fails.
- **Code images**: `normadocs[codeimage]` (sqlparse etc. — SQL/codeimage
  tests need it) plus `wkhtmltopdf` on PATH for imgkit rendering.
- **OCR tests** (`test_ocr.py`, `ocr` marker): `tesseract` binary on PATH.
- **LanguageTool** is opt-in: local server (`--language-tool es`), or
  `--lt-docker` (digest-pinned image; remaps port 8081 → 8010).
- **Semgrep** locally via `.[static]`; **gitleaks** binary for `make gitleaks`.

## Commands

```bash
make install      # pip install -e ".[dev]"   (assumes pandoc on PATH)
make test         # pytest tests/ -v          (no coverage gate)
make test-cov     # pytest -W error --cov-fail-under=86 (see CI note below)
make lint         # RUFF_NOQA=1 ruff check + format check (src/ tests/), mypy --strict src/, pyright
make format       # ruff format + ruff check --fix on src/ tests/ only
make security     # bandit -r src/normadocs -c pyproject.toml
make semgrep      # p/python + p/security-audit + .semgrep/security.yml --error src/
make gitleaks     # gitleaks detect --source . --redact -v (needs binary)
make static-analysis  # pyright + semgrep + security + gitleaks
make check        # lint + test-cov + security
make build        # python3 -m build
```

Single test / focused subset:

```bash
pytest tests/test_cli.py::TestCLI::test_convert_command_success -v
pytest tests/ -k "apa_table" -v
pytest tests/unit/ -q
pytest tests/test_preprocessor_strict.py -q
pytest tests/test_ocr.py -m ocr -v   # needs tesseract on PATH
```

## CI / quality gates — read this before submitting

`.github/workflows/ci.yml` is the source of truth, but it still diverges
from the Makefile in ways that bite:

| Gate | Divergence |
| ---- | ---------- |
| Tests/coverage | CI: `--cov-fail-under=78` (matches `[tool.coverage] fail_under`); `make test-cov`: **86**. Local `make check` is stricter. Both use `-W error` with a HarfBuzz-Subset ignore. |
| Bandit scope | CI: `bandit -r src/`; Makefile: `bandit -r src/normadocs`. |
| Pyright | CI runs it via `uv run --frozen --no-build --no-binary-package normadocs --extra codeimage --extra pdf --extra pdf-verifier pyright` so optional imports resolve. Plain local `pyright` needs those extras installed. |
| Python matrix | 3.10–3.13 (tests job); quality/security pin 3.13. |
| Triggers | PRs to `main` only (+ `workflow_call`/`workflow_dispatch`) — no push trigger. Docs-only PRs skip heavy jobs via the `changes` filter; `docs-build` (`mkdocs build --strict` in `docs/`) always runs. |

Other workflows: `release.yml`, `docs.yml`, `docker-publish.yml` are live;
`codeql.yml.disabled` and `sonarcloud.yml.disabled` are **disabled** (renamed
files) — don't assume they run.

`requirements-ci.txt` is a hash-locked generated file (header has the exact
`uv pip compile` command). Regenerate it after any dependency change or CI's
`pip install --require-hashes` fails. Docs deps lock separately in
`docs/requirements.lock`.

**Zero-suppression policy.** The lint step sets `RUFF_NOQA: "1"`, and a final
`annotations-check` job fails the run if GitHub reports **any** annotation
across all jobs. Practical implications:

- **No** `# noqa`, `# type: ignore`, `# nosec`, `# mypy:`, `# pyright: ignore`
  (or per-code variants) anywhere in `src/` or `tests/`. Fix the root cause.
  Verify locally with `scripts/find_suppressions.sh [path]`.
- Pyright emits `::error`/`::warning` annotations natively under GitHub
  Actions: 0 errors **and** 0 warnings, not merely exit-0. Semgrep runs with
  `--error` plus the repo rules in `.semgrep/security.yml` (restricted
  WeasyPrint fetcher, digest-pinned Docker images, no local-file access in
  image rendering) — any finding fails CI.
- `pyproject.toml` configures **no Bandit skips** (only `exclude_dirs`).
  Subprocess calls to pandoc/LibreOffice are intentional but not exempted:
  route them through `utils/subprocess.py` and keep them clean.

## Repository layout (non-obvious parts only)

```
src/normadocs/
├── cli.py              # Thin Typer shell: builds ConvertOptions, calls Converter
├── converter.py        # Converter.convert_document — all 9 stages live here
├── exceptions.py       # NormaDocsError hierarchy (ConversionError, ValidationError, LT…)
├── preprocessor.py     # Stage 1: metadata, line-joining, cover
├── pandoc_client.py    # Stage 2: subprocess → pandoc for MD→DOCX
├── pdf_generator.py    # LibreOffice (preferred) / WeasyPrint fallback
├── codeimage_processor.py + sql_formatter.py  # {code} blocks / SQL formatting
├── ocr.py              # OCR helpers (tesseract; tests carry the `ocr` marker)
├── models.py           # DocumentMetadata, ProcessOptions, ConvertOptions (frozen)
├── utils/subprocess.py # run_command / get_command_path — use this, check returncode
├── utils/docx_helpers.py # paragraph_style / paragraph_style_name (typed python-docx)
├── standards/          # apa7.yaml, apa7estudiante.yaml, icontec.yaml, ieee.yaml + schema.py
├── formatters/
│   ├── apa/            # ★ Real APA 7 implementation (subpackage, apa_*.py handlers)
│   ├── apa.py          # Backward-compat shim — DO NOT add code here
│   ├── icontec.py, ieee.py, base.py  # base: DocumentFormatter ABC + get_config()
│   └── __init__.py     # get_formatter() factory
└── verifier/           # APA 7 post-conversion verification (apa_verifier + checks/)
```

`tests/fixtures/` isn't a fixture library — it holds one file
(`informe_realista.md`). Unit tests split across `tests/unit/` (incl.
`test_checks/`, `verifier/` subdirs). `_pandoc_raw.docx` at repo root is a
gitignored intermediate.

## CLI pipeline (`normadocs <file.md>`)

`cli.py` defines a single `convert` command; Typer exposes it as the app
itself, so it's invoked as `normadocs paper.md` (tests invoke `app`
directly with `[file]`, no subcommand). `Converter.convert_document`:

1. Validate style/format/input.
2. `MarkdownPreprocessor.process()` → `(clean_md, meta)`
3. `_run_codeimage` if `{code}` blocks present
4. Optional LanguageTool **pre-check** (needs `--language-tool`)
5. `_run_pandoc` → `output_dir/{stem}_{STYLE}.docx`
6. Optional LanguageTool **post-check** on the DOCX
7. `_apply_formatting(style, output_docx, meta)` → `get_formatter(style, …)`
8. Optional PDF generation (`--format pdf|all`)
9. APA 7 verification **only if** style ∈ {apa, apa7, apa7estudiante} **and**
   format ∈ {pdf, all} **and** the PDF was generated **and** `--verify-apa`
   (default on). `apa_strict` defaults on: a failed verification raises
   `ConversionError`. Always: Docker cleanup (unless `--lt-keep-alive`) +
   optional `--lt-report` write.

Defaults: `--style apa7estudiante`, `--format docx`, `--output-dir ExportDocs/`
(CWD-relative). Output: `{stem}_{STYLE_UPPER}.docx` / `.pdf`. `apa` and `apa7`
both resolve to `standards/apa7.yaml` (`_get_style_key` in
`standards/__init__.py`); `apa7estudiante` has its own YAML but the same
`APADocxFormatter`.

## Conventions that differ from defaults

- **MyPy** `strict = true` + `ignore_missing_imports`; **Pyright** `standard`
  mode, `src/` only. Both must stay clean. Use `str | None`, not `Optional`.
- **Ruff** line length 100; rules E, F, W, I, UP, B, SIM, RUF; `scripts/`
  excluded — put one-off utilities there (not linted).
- **Typer**: `Annotated[Param, typer.Argument(...)]` / `typer.Option(...)`
  with the default after the annotation, not `= typer.Option(...)`.
- **Subprocess**: `utils/subprocess.py` (`run_command`, `get_command_path`);
  always check `returncode`, read `result.stderr` on failure.
  `FileNotFoundError` means pandoc/libreoffice/wkhtmltopdf is missing.
- **python-docx**: only via `utils/docx_helpers.py` (`paragraph_style(styles,
  name)`, `paragraph_style_name(p)`) — never raw `styles["X"]` / `p.style.name`.
- **YAML config**: formatters read via `get_config(*keys, default=…)` on
  `DocumentFormatter` (`formatters/base.py`). The YAML files are the single
  source of truth — no hardcoded constants in handlers. Formatter–verifier
  symmetry: every rule the formatter enforces, the verifier checks, and
  vice versa.
- **Errors**: raise `NormaDocsError` subclasses from the converter; `cli.py`
  catches `NormaDocsError`, echoes to stderr, `raise typer.Exit(code=1) from None`.
- **Logger**: module-level `logger = logging.getLogger("normadocs")`.
- **Version**: `pyproject.toml` is the source of truth; `__init__.py` reads
  installed metadata via `importlib.metadata` with a hardcoded fallback
  string — update the fallback when you bump the version.
- **Dependency pins that look arbitrary**: hatchling `<1.33` (newer emits
  Metadata-Version 2.5 wheels PyPI rejects) and dev `numpy<2.5` (mypy can't
  parse PEP 695 stubs in numpy 2.5 at target 3.10). Read the comments in
  `pyproject.toml` before bumping either.

## Things easy to miss

- **Local-only tooling is gitignored**: `.opencode/`, `.agents/`, `.specify/`,
  `.claude/`, `.atl/`, `skills-lock.json` (see `.gitignore`). A fresh
  checkout has none of it — re-run `npx autoskills` for agent skills, and
  don't commit any of it. `.specify/memory/constitution.md`, when present,
  is a filled constitution (strict APA default, zero-suppression, test-first,
  formatter–verifier symmetry) — but it's local-only, not a committed contract.
- **Adding a standard** touches more than a YAML file: `standards/<name>.yaml`
  + `_ALLOWED_STANDARDS` (`standards/__init__.py`, path-traversal allowlist)
  + `VALID_STYLES` (`converter._validate_inputs`) + `get_formatter` branch
  (`formatters/__init__.py`) + defaults in `standards/schema.py` +
  CLI help text + tests in `tests/` and `tests/unit/`.
  See `docs/CONTRIBUTING.md` for the full checklist.
- **Docs-only changes**: build with `mkdocs build --strict` from `docs/`
  (source in `docs/src/`). A broken nav/link fails CI's `docs-build` job.
- **PR template** (`.github/PULL_REQUEST_TEMPLATE.md`): link the issue
  (`Fixes #…`), `make check` green, tests + docs updated, no fabricated
  adoption claims, no breaking CLI/API change without a migration path.

## Don't

- Don't add suppression comments (`# noqa`, `# type: ignore`, `# nosec`, …)
  — CI's annotations-check fails on any annotation.
- Don't edit `formatters/apa.py`; it's a backward-compat shim.
- Don't hardcode standard values in handlers — YAML + `get_config()` only.
- Don't regenerate or hand-edit `requirements-ci.txt` without the `uv pip
  compile` command in its header.
- Don't commit `tests/temp_*`, `ExportDocs/`, `examples/ExportDocs/*.docx|pdf`,
  `coverage.xml`, `.coverage`, `_pandoc_raw.docx` — all gitignored.
- Don't run `make publish` (twine upload) without explicit user approval.
- Don't bump hatchling/numpy past the pins in `pyproject.toml` without
  re-checking the documented reasons.

<!-- SPECKIT START -->
For additional context about technologies to be used, project structure,
shell commands, and other important information, read the current plan
at specs/003-refactor-architecture/plan.md
<!-- SPECKIT END -->
