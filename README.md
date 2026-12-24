# Data Analysis Platform

A Flask web application that **analyses any CSV / Excel dataset** without code changes:
upload → explore → clean → analyse → visualise → preprocess → export.

> Nothing in the code refers to specific column names. Column types (numeric, categorical,
> date, multi-value, identifier …) are detected from the values themselves.

## Features (mapped to the project requirements)

| Requirement | Where |
|---|---|
| CSV / Excel upload (multi-sheet workbooks get a sheet picker) | `core/loader.py`, `/upload`, `/sheets` |
| Dimensions, column types, first/last rows, numeric & categorical columns, descriptive stats | **Data Explorer** |
| Missing values (auto, mean, median, mode, constant, ffill/bfill, KNN, drop rows/columns) | **Data Cleaning** |
| Duplicates, type conversion, IQR outliers (remove / cap / blank), placeholder & text clean-up | **Data Cleaning** |
| mean, median, mode, std, min, max, frequency tables, group-by & aggregation, correlation, relationship tests | **Exploratory Analysis** |
| Histogram, bar, pie, box, scatter, line, correlation heatmap (+ violin) – user picks columns | **Visualization** (Plotly, interactive) |
| Label / One-Hot / Ordinal / Multi-hot encoding, StandardScaler, MinMaxScaler (+ Robust), train/test split | **Data Preprocessing** |
| Cleaned data as CSV/Excel, analysis report (PDF + HTML), charts (PNG/SVG/HTML), operation log | **Export & Download** |
| Dashboard with quality score and insights | **Dashboard** |

Bonus items implemented: automatic data-quality report, PDF report, advanced interactive filtering
(Explorer + Visualization), modular architecture, automatic data-type detection, robust error handling,
CSRF protection, unit + end-to-end tests (64 tests, ~86 % coverage).

## Run

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                                          # http://127.0.0.1:5000
```

Tests and lint:

```bash
pip install -r requirements-dev.txt
pytest --cov=core --cov=routes
flake8
```

Bundled datasets (`sample_data/`): the Stack Overflow survey CSV and a small, different, deliberately
messy `retail_sales_demo.xlsx` (regenerate with `python scripts/make_sample_data.py`) – useful for the
"test on a dataset that was not used during development" requirement.

## Project layout

```
app.py              application factory, error handlers, navigation
config.py           all tunable settings (env-overridable)
core/               framework-independent logic (pure functions, fully unit-tested)
  loader.py         CSV/Excel reading, encodings, delimiters, sheets
  profiling.py      automatic type detection, data-quality report
  cleaning.py       cleaning operations (+ registry used by the web layer)
  eda.py            statistics, frequency, group-by, correlation, relationship tests
  filtering.py      row filters shared by Explorer and Visualization
  visualization.py  Plotly charts + catalog that drives the chart form
  preprocessing.py  imputation, encoding, scaling, split (fit on train only)
  reporting.py / static_charts.py / exporting.py   PDF + HTML report, downloads
  state.py          per-session workspaces with undo history
routes/             one Flask blueprint per page (+ security.py: CSRF, headers)
templates/ static/  Jinja templates, CSS, vanilla JS, bundled plotly.js (works offline)
tests/              pytest suite on several different synthetic datasets
```

## Design notes

* **Generic by construction** – every operation takes column names from the user's selection;
  defaults come from detected types. The test-suite runs the whole pipeline on three unrelated datasets.
* **Pure operations** – cleaning functions never mutate their input and return an `OperationResult`
  (what changed, rows/columns before/after); results feed the audit log, undo, and the report.
* **No data leakage** – with a train/test split, imputation statistics and scalers are learned on the
  training rows only.
* **Security** – CSRF tokens on every POST, upload extension whitelist and size limit, files processed in
  memory (never written to disk), Jinja auto-escaping + `textContent` in JS (dataset values cannot inject HTML),
  security headers, sample-file whitelist, same-site redirects only.
* **State** – one in-memory workspace per browser session (LRU + TTL eviction, see `core/state.py`).
  Run a single process (the default); for multi-process deployments swap the store for Redis/disk.

See `docs/ARCHITECTURE.md` for details.

## Quality features

See [Quality reports and filtering](docs/QUALITY_FEATURES.md) for the standalone quality PDF, filter options, type explanations and validation behavior.
