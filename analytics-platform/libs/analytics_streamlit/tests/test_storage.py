"""Tests for reading marts and saving app files."""

from pathlib import Path

import duckdb
import pandas as pd
import pytest
from analytics_streamlit.storage import (
    FileChangedError,
    MissingDataError,
    published_dir,
    read_published,
    read_text,
    save_csv,
)


def test_published_folder_can_be_redirected(tmp_path: Path) -> None:
    """Without the variable it is the repository's own."""
    assert published_dir({"ANALYTICS_PUBLISHED": str(tmp_path)}) == tmp_path
    assert published_dir({}).parts[-2:] == ("data", "published")


def test_mart_is_read_and_released(tmp_path: Path) -> None:
    """The file can be replaced straight after reading."""
    path = tmp_path / "things.parquet"
    duckdb.sql("select 1 as id").write_parquet(str(path))

    assert read_published("things", tmp_path).to_dict("records") == [{"id": 1}]
    path.unlink()


def test_missing_mart_says_what_to_do(tmp_path: Path) -> None:
    """A fresh repository has published nothing."""
    with pytest.raises(MissingDataError, match="run the pipeline"):
        read_published("things", tmp_path)


def test_save_writes_unix_line_endings(tmp_path: Path) -> None:
    """The same bytes on every system, and no draft left behind."""
    path = tmp_path / "rows.csv"

    text = save_csv(path, pd.DataFrame({"a": ["x"], "b": [None]}), loaded="")

    assert path.read_bytes() == b"a,b\nx,\n"
    assert read_text(path) == text
    assert list(tmp_path.iterdir()) == [path]


def test_save_refuses_a_changed_file(tmp_path: Path) -> None:
    """Someone else's edit survives."""
    path = tmp_path / "rows.csv"
    path.write_bytes(b"a\nother\n")

    with pytest.raises(FileChangedError, match="Nothing was saved"):
        save_csv(path, pd.DataFrame({"a": ["mine"]}), loaded="a\n")

    assert path.read_bytes() == b"a\nother\n"
