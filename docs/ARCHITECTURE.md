# Architecture

## Layers

```
Browser (Jinja pages + small vanilla-JS widgets + Plotly)
   │  forms (classic POST + redirect)      │  fetch() JSON  (explorer rows, EDA, charts)
Flask blueprints  (routes/)  ── translate HTTP ⇄ core calls, flash messages, build view-models
   │
core/  ── pure Python/pandas logic, no Flask imports
   └── state.py  Workspace(original, working, processed, train, test, operations, charts, undo)
```

`core` never imports Flask, so every feature is unit-testable without a web server.

## Request lifecycle (cleaning example)

1. `POST /cleaning/apply/handle_missing` (form + CSRF token)
2. `routes/cleaning._parse` turns form fields into keyword arguments
3. `core.cleaning.apply_operation(df, name, params)` returns `(new_df, OperationResult)`
4. `Workspace.commit_cleaning` stores the new frame, appends the log record, pushes an undo snapshot and
   invalidates cached profiles and the (now outdated) preprocessed data
5. flash message + redirect back to the section anchor

Errors raised as `DataPlatformError` subclasses carry user-safe messages; `app.py` turns them into flash
messages (pages) or `{ok:false,error}` JSON (fetch calls). Unexpected exceptions are logged and shown as a
generic message.

## Automatic type detection (`core/profiling.py`)

| Detected type | Rule (summary) |
|---|---|
| numeric | int/float dtype |
| numeric_text | text where ≥ 90 % of non-placeholder values parse as numbers (thousand separators allowed) |
| datetime | datetime dtype, or text where ≥ 80 % look like dates and ≥ 90 % parse |
| boolean | bool dtype or exactly two values from yes/no/true/false/y/n/t/f |
| multi_label | ≥ 20 % of cells contain `;` or `|` and tokens repeat |
| identifier | name ends in *id/key/uuid* and ≥ 90 % unique, or 1…N integer sequence |
| categorical | ≤ 50 distinct values, or ≤ 50 % unique with short text |
| text / constant / empty | otherwise |

## Data-quality score

`score = 35 % completeness + 25 % validity + 20 % uniqueness + 20 % consistency`

* completeness – share of non-empty cells
* validity – cells that are placeholders (`unknown`, `n/a` …) or mixed-type
* uniqueness – share of non-duplicate rows
* consistency – text cells with stray whitespace or case variants of the same value

## Preprocessing order

drop columns → numeric-text coercion → date expansion → drop rows → **split** → impute (train statistics) →
encode → scale (train statistics). Label/one-hot encoders see all rows (they only define category sets).

## Testing strategy

* `tests/test_loader_profiling.py` – readers and detection on messy inputs
* `tests/test_cleaning.py` – every cleaning operation, purity (no input mutation), validation errors
* `tests/test_eda_viz.py` – statistics, filters, every chart type on three different datasets
* `tests/test_preprocessing.py` – pipeline order, leakage guard, encoders, scalers
* `tests/test_app.py` – end-to-end through Flask: CSRF, uploads, multi-sheet Excel, downloads, XSS escaping
