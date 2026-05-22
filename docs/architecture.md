# Architecture

This project uses a controlled orchestration pattern:

```text
Python state machine -> deterministic tools -> optional LLM roles -> deterministic validation -> CSV/JSONL outputs
```

The LLM never writes a PhD year directly. It can recommend a decision and source
IDs, but `tools.validate` checks that accepted source text actually supports the
year.

## State

Each author row becomes an `AuthorState`:

- `author`: author and paper metadata;
- `current_result`: previous pipeline output, if supplied;
- `evidence`: normalized evidence candidates;
- `searched_queries`: query history;
- `fetched_urls`: page/PDF fetch history;
- `decision`: LLM decision, if used;
- `validation`: deterministic validator result;
- `output`: final row;
- `trace`: event log for audit and debugging.

## Roles

### Search and Fetch Tools

`tools.search` supports Tavily, Serper, and Exa when API keys are configured.
`tools.fetch` fetches HTML/PDF pages, extracts text, and discovers linked CVs.

### Parser

`tools.parse` extracts exact PhD/doctoral degree years from strong contexts and
rejects common false positives such as seminars, teaching pages, committees,
appointment dates, and current-student statements.

### Adjudicator

`agents.adjudicator` receives compact candidate bundles and returns a strict JSON
decision with accepted source IDs. It is used only when deterministic evidence is
ambiguous or incomplete.

### Validator

`tools.validate` verifies accepted sources and performs deterministic repair from
collected evidence when the LLM chose a weak or wrong year.

## Using Manual Labels

Manual verified labels should not be included in row-level prompts. Use them only
after predictions are locked, then classify failures and promote repeated lessons
into parser, query, ranking, or prompt changes.

Recommended split for a 500-row verified set:

```text
300 tuning rows
100 validation rows
100 locked holdout rows
```

Split by unique author if possible.

