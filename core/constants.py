"""Shared constants (no logic)."""

# Text values that usually mean "this cell has no real value".
# Matching is done on the stripped, lower-cased text.
PLACEHOLDER_TOKENS = frozenset({
    "", "na", "n/a", "#n/a", "n.a.", "nan", "null", "none", "nil", "unknown",
    "missing", "not specified", "not available", "not applicable",
    "undefined", "?", "-", "--", "xx", "xxx", "unspecified", "blank",
})

# Semantic column types produced by ``core.profiling``.
NUMERIC = "numeric"
NUMERIC_TEXT = "numeric_text"
CATEGORICAL = "categorical"
MULTI_LABEL = "multi_label"
DATETIME = "datetime"
BOOLEAN = "boolean"
TEXT = "text"
IDENTIFIER = "identifier"
CONSTANT = "constant"
EMPTY = "empty"

SEMANTIC_LABELS = {
    NUMERIC: "Numeric",
    NUMERIC_TEXT: "Numeric (stored as text)",
    CATEGORICAL: "Categorical",
    MULTI_LABEL: "Multi-value",
    DATETIME: "Date / time",
    BOOLEAN: "Boolean",
    TEXT: "Free text",
    IDENTIFIER: "Identifier",
    CONSTANT: "Constant",
    EMPTY: "Empty",
}

TRUE_WORDS = frozenset({"yes", "y", "true", "t", "1"})
FALSE_WORDS = frozenset({"no", "n", "false", "f", "0"})
MULTI_LABEL_DELIMITERS = (";", "|")
