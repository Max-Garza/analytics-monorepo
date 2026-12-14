"""Read published marts and save app files. Nothing here needs a running app."""

import os
from collections.abc import Mapping
from pathlib import Path

import duckdb
import pandas as pd
from analytics_core import find_repo_root

PUBLISHED_VARIABLE = "ANALYTICS_PUBLISHED"


class MissingDataError(FileNotFoundError):
    """Raised when a published mart does not exist, usually before the first pipeline run."""


class SaveError(RuntimeError):
    """Raised when an app must not save; the message is shown to the user."""


class FileChangedError(SaveError):
    """Raised when a file is no longer what the app loaded, so saving would lose work."""


def published_dir(environment: Mapping[str, str] = os.environ) -> Path:
    """Return the folder of published marts.

    Args:
        environment: May name another folder in ``ANALYTICS_PUBLISHED``, as Cube's does.

    Returns:
        That folder, or ``data/published`` in the repository.
    """
    if folder := environment.get(PUBLISHED_VARIABLE):
        return Path(folder)
    return find_repo_root(Path(__file__)) / "data" / "published"


def read_published(table: str, folder: Path) -> pd.DataFrame:
    """Read one mart into memory, holding no file or database open afterwards.

    Args:
        table: Mart name, such as ``dim_date``.
        folder: Folder of published marts.

    Returns:
        Every row of the mart.

    Raises:
        MissingDataError: If the mart has not been published.
    """
    path = folder / f"{table}.parquet"
    if not path.is_file():
        raise MissingDataError(f"{path} does not exist; run the pipeline first")
    # An in-memory database: opening the warehouse would block the pipeline.
    with duckdb.connect() as connection:
        return connection.execute("select * from read_parquet(?)", [str(path)]).df()


def read_text(path: Path) -> str:
    """Return a file's content, or nothing if it does not exist."""
    return path.read_bytes().decode("utf-8") if path.is_file() else ""


def save_csv(path: Path, frame: pd.DataFrame, loaded: str) -> str:
    """Replace a CSV file in one step, unless it changed since it was loaded.

    Args:
        path: File to write.
        frame: New content, written without its index.
        loaded: What ``read_text`` returned when the app loaded the file.

    Returns:
        The new content, to pass as ``loaded`` next time.

    Raises:
        FileChangedError: If the file changed. Nothing is written.
        OSError: If the file cannot be written. The old content is kept.
    """
    if read_text(path) != loaded:
        raise FileChangedError(
            f"{path.name} changed after it was loaded. Nothing was saved: "
            "reload the page and make the edits again."
        )
    text = frame.to_csv(index=False, lineterminator="\n")
    draft = path.with_name(f"{path.name}.tmp")
    try:
        draft.write_bytes(text.encode("utf-8"))
        draft.replace(path)
    finally:
        draft.unlink(missing_ok=True)
    return text
