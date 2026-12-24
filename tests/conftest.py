"""Shared fixtures.  Several *different* synthetic datasets are used on purpose:
the platform must never depend on the columns of any particular file."""
import io
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from config import Config  # noqa: E402


@pytest.fixture
def messy_df() -> pd.DataFrame:
    """Students dataset: dirty strings, placeholders, duplicates, outliers."""
    rng = np.random.default_rng(1)
    n = 300
    df = pd.DataFrame({
        "student_id": np.arange(1, n + 1),
        "grade": rng.choice(["A", "B", "C", "D"], n),
        "city": rng.choice(["Cairo", "Giza", "Alex"], n),
        "score": rng.normal(70, 10, n).round(1),
        "hours": rng.integers(0, 12, n).astype(float),
        "passed": rng.choice(["yes", "no"], n),
        "skills": rng.choice(["py;sql", "py", "sql;js", "js;py;sql"], n),
        "joined": pd.date_range("2024-01-01", periods=n).strftime("%Y-%m-%d"),
    })
    df.loc[::17, "score"] = np.nan
    df.loc[5, "score"] = 900.0                       # outlier
    df.loc[[3, 4], "city"] = [" CAIRO ", "cairo"]    # spelling variants
    df.loc[10:12, "grade"] = "unknown"               # placeholder
    df["hours"] = df["hours"].astype(object)
    df.loc[20:22, "hours"] = "n/a"
    return pd.concat([df, df.iloc[:6]], ignore_index=True)


@pytest.fixture
def numeric_only_df() -> pd.DataFrame:
    rng = np.random.default_rng(2)
    return pd.DataFrame(rng.normal(size=(120, 5)), columns=list("abcde"))


@pytest.fixture
def categorical_only_df() -> pd.DataFrame:
    rng = np.random.default_rng(3)
    return pd.DataFrame({"x": rng.choice(list("abc"), 80), "y": rng.choice(["u", "v"], 80),
                         "z": rng.choice(["p", "q", "r", "s"], 80)})


@pytest.fixture(params=["messy", "numeric", "categorical"])
def any_df(request, messy_df, numeric_only_df, categorical_only_df):
    return {"messy": messy_df, "numeric": numeric_only_df, "categorical": categorical_only_df}[request.param]


@pytest.fixture
def app():
    app = create_app(Config(SECRET_KEY="test"))
    app.config["TESTING"] = True
    return app


class Client:
    """Test client that handles the CSRF token like a browser would."""

    def __init__(self, app):
        self.c = app.test_client()
        page = self.c.get("/upload").get_data(as_text=True)
        self.token = re.search(r'name="csrf-token" content="([^"]+)"', page).group(1)

    def post(self, url, data=None, **kw):
        return self.c.post(url, data={**(data or {}), "csrf_token": self.token}, **kw)

    def api(self, url, body):
        return self.c.post(url, json=body, headers={"X-CSRFToken": self.token, "X-Requested-With": "fetch"})

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def upload(self, df: pd.DataFrame, name="data.csv"):
        buffer = io.BytesIO()
        if name.endswith(".csv"):
            df.to_csv(buffer, index=False)
        else:
            df.to_excel(buffer, index=False)
        buffer.seek(0)
        return self.post("/upload", {"file": (buffer, name)}, content_type="multipart/form-data")


@pytest.fixture
def client(app):
    return Client(app)
