# Quality reports and filtering

## Data quality

Uploading a dataset automatically computes a quality score on the Dashboard.
The score combines completeness (35%), validity (25%), uniqueness (20%),
and consistency (20%). Findings include missing values, duplicates,
placeholders, inconsistent text, and IQR outliers. Suggested actions are
informational. No data is changed until a cleaning operation is applied.

Use **Download quality PDF** on the Dashboard or **Quality PDF** in Export
to download the full assessment, including suggested actions. The general
analysis report remains available in PDF and HTML.

## Interactive filtering

The Data Explorer and Visualization pages share a filter builder. Add
conditions and choose **All conditions** for AND or **Any condition** for OR.
Clear resets the builder. Numeric ranges use `min,max`. Filters affect the
displayed rows or chart and leave the working dataset unchanged.

## Type detection and errors

Data Explorer displays the stored type, detected type and the basis for
each classification. Detection is heuristic. Use Data Cleaning to convert
columns when the inferred type needs correction.

Invalid filter settings, non-finite numeric filter values, and invalid
numeric form values produce user-facing errors. Numeric form fields that
require integers reject fractional values.

## Modules

- `core/profiling.py` detects types and builds column profiles.
- `core/quality.py` checks and scores data quality.
- `core/quality_reporting.py` renders the standalone quality PDF.
- `core/filtering.py` evaluates shared filter conditions.
- `routes/` connects these functions to the web pages and downloads.

Run `python -m pytest` after installing `requirements-dev.txt` to run the
project test suite. New tests cover quality downloads, empty datasets,
type explanations, and all/any filter behavior.
