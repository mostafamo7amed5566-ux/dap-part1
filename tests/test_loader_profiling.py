import io

import pandas as pd
import pytest

from core import constants as C
from core.exceptions import UnsupportedFileError
from core.loader import read_upload
from core.profiling import (build_quality_report, detect_semantic_type, profile_columns, semantic_groups)


def test_csv_delimiters_and_encoding():
    data = "a;b\n1;é\n2;ü\n".encode("cp1252")
    frame = read_upload(data, "x.csv").frames["data"]
    assert list(frame.columns) == ["a", "b"] and len(frame) == 2


def test_excel_multi_sheet_picks_largest():
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer) as writer:
        pd.DataFrame({"k": [1]}).to_excel(writer, sheet_name="small", index=False)
        pd.DataFrame({"a": range(50), "b": range(50)}).to_excel(writer, sheet_name="big", index=False)
    up = read_upload(buffer.getvalue(), "w.xlsx")
    assert up.is_multi_sheet and up.best_sheet() == "big"


@pytest.mark.parametrize("name,data", [("x.pdf", b"abc"), ("x.csv", b""), ("x.csv", b"\n\n")])
def test_bad_uploads_rejected(name, data):
    with pytest.raises(UnsupportedFileError):
        read_upload(data, name)


def test_duplicate_column_names_made_unique():
    frame = read_upload(b"a,a,\n1,2,3\n", "x.csv").frames["data"]
    assert len(set(frame.columns)) == 3


def test_semantic_detection(messy_df):
    groups = semantic_groups(profile_columns(messy_df))
    assert "student_id" in groups[C.IDENTIFIER]
    assert "score" in groups[C.NUMERIC]
    assert "hours" in groups[C.NUMERIC_TEXT]
    assert "skills" in groups[C.MULTI_LABEL]
    assert "joined" in groups[C.DATETIME]
    assert "passed" in groups[C.BOOLEAN]
    assert "city" in groups[C.CATEGORICAL]


def test_detection_on_empty_and_constant():
    assert detect_semantic_type(pd.Series([None, None])) == C.EMPTY
    assert detect_semantic_type(pd.Series(["a", "a", "a"])) == C.CONSTANT


def test_quality_report_finds_planted_problems(messy_df):
    report = build_quality_report(messy_df)
    kinds = {i["kind"] for i in report["issues"]}
    assert {"missing", "placeholder", "variants", "duplicates", "numeric_text", "outliers"} <= kinds
    assert 0 <= report["score"] <= 100


def test_quality_report_on_clean_data(numeric_only_df):
    report = build_quality_report(numeric_only_df)
    assert report["score"] >= 95
