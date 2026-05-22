# Author PhD Search

Agentic-but-controlled orchestration for finding academic authors' PhD years.

The package is designed for research data pipelines where exact PhD years must be
source-backed. LLM agents can plan search and adjudicate evidence, but final data
application is gated by deterministic validation.

## Quick Start

```powershell
python -m pip install -e ".[dev]"
copy .env.example .env
```

Run deterministic-only mode:

```powershell
python scripts/run_author_phd_orchestrator.py `
  --input examples/sample_authors.csv `
  --output output/predictions.csv `
  --no-search `
  --no-llm
```

Run with LLM/search keys:

```powershell
$env:OPENROUTER_API_KEY="..."
$env:TAVILY_API_KEY="..."
python scripts/run_author_phd_orchestrator.py `
  --input output/authors.csv `
  --output output/author_phd_orchestrated.csv `
  --checkpoint output/author_phd_state.jsonl `
  --limit 500
```

## Design

The orchestrator treats every author row as a state machine:

```text
queued -> search -> fetch -> parse -> adjudicate -> validate/repair -> done/needs_review
```

The LLM is used only for bounded roles:

- search planning;
- evidence adjudication;
- failure analysis after locked predictions are compared with manual labels.

Exact PhD-year outputs must still be supported by source text that passes the
deterministic validator.

See [docs/architecture.md](docs/architecture.md) for details.

## Input Columns

The CLI accepts CSV files. Recommended columns:

- `author_name`
- `author_institution`
- `paper_title`
- `doi`
- `publication_year`
- `orcid`
- `openalex_author_id`

Optional current pipeline columns are preserved when present:

- `phd_year`
- `evidence_status`
- `evidence_method`
- `evidence_source_url`
- `evidence_excerpt`

## Evaluation

Manual labels should be used only after predictions are locked:

```powershell
python scripts/evaluate_author_phd_predictions.py `
  --predictions output/author_phd_orchestrated.csv `
  --manual output/manual_verified.csv `
  --manual-year-column manual_phd_year `
  --output output/evaluation.csv
```

