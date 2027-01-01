"""Pass an explicitly prepared result from an analysis process to the local inline viewer."""

from collections.abc import Iterable
from itertools import islice
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import time
from typing import Annotated
from typing import Protocol
from typing import Self
from typing import runtime_checkable
from uuid import uuid4

import pyarrow as pa
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import FiniteFloat
from pydantic import ValidationError
from pydantic import model_validator

from inquiry_lab.data import DataArgumentError
from inquiry_lab.data import _arrow_json_value
from inquiry_lab.data import _open_data
from inquiry_lab.data import _select_columns


MAX_ROWS = 200
MAX_COLUMNS = 30
MAX_BYTES = 64 * 1024
MAX_INTEGER = 2**53 - 1
Cell = str | int | FiniteFloat | bool | None
Columns = Annotated[list[str], Field(min_length=1, max_length=MAX_COLUMNS)]
Rows = Annotated[list[list[Cell]], Field(max_length=MAX_ROWS)]

# The local MCP host may start with a different TMPDIR from the analysis process.
_DIRECTORY = (
    Path("/tmp") / f"inquiry-lab-tables-{os.getuid()}"
    if os.name == "posix"
    else Path(tempfile.gettempdir()) / "inquiry-lab-tables"
)
_LIFETIME = 24 * 60 * 60


@runtime_checkable
class _Frame(Protocol):
    """Column and row selection shared by eager Polars and pandas DataFrames."""

    @property
    def columns(self) -> Iterable[str]:
        """Return the ordered column labels."""
        ...

    def __len__(self) -> int:
        """Return the row count."""
        ...

    def head(self, n: int, /) -> Self:
        """Return the first n rows."""
        ...

    def __getitem__(self, names: list[str], /) -> Self:
        """Return the columns in the order specified by names."""
        ...


class PreparedTable(BaseModel):
    """A bounded, local snapshot containing only the selected values.

    Args:
        columns: Visible names in display order.
        rows: Ordered cells with JSON null for a missing value.
        source: Source label including the extent of any row selection.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    columns: Columns
    rows: Rows
    source: str

    @model_validator(mode="after")
    def check_cells(self) -> Self:
        """Return this table only if names, cell positions and browser integers are safe."""
        if any(not name.strip() for name in self.columns):
            raise ValueError("列名には空白以外の文字を指定してください。")
        if len(set(self.columns)) != len(self.columns):
            raise ValueError("列名が重複しています。")
        for index, row in enumerate(self.rows, start=1):
            if len(row) != len(self.columns):
                raise ValueError(f"{index} 行目の値の数が列数と一致しません。")
            if any(isinstance(v, int) and abs(v) > MAX_INTEGER for v in row):
                raise ValueError(f"{index} 行目の大きな整数は文字列で指定してください。")
        return self


def _check_directory() -> None:
    """Reject redirected or shared storage. Return None for a private directory."""
    info = _DIRECTORY.lstat()
    if not stat.S_ISDIR(info.st_mode) or (
        os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077)
    ):
        raise ValueError("表の一時保存先の所有者とアクセス権を確認してください。")


def _save_table(table: PreparedTable) -> str:
    """Store a private snapshot and return the opaque ID used across processes.

    Args:
        table: Only the values explicitly prepared for display.
    """
    content = table.model_dump_json().encode()
    if len(content) > MAX_BYTES:
        raise ValueError("表が 64 KiB を超えています。表示範囲を絞ってください。")
    _DIRECTORY.mkdir(mode=0o700, exist_ok=True)
    _check_directory()
    cutoff = time.time() - _LIFETIME
    for old in _DIRECTORY.glob("*.json"):
        if re.fullmatch("[0-9a-f]{32}", old.stem):
            try:
                info = old.lstat()
                if stat.S_ISREG(info.st_mode) and info.st_mtime < cutoff:
                    old.unlink()
            except FileNotFoundError:
                pass  # Another preparation removed the same expired result.

    table_id = uuid4().hex
    path = _DIRECTORY / f"{table_id}.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return table_id


def read_prepared_table(table_id: str) -> PreparedTable:
    """Load a previously prepared table by opaque ID, never by an MCP-supplied path.

    Args:
        table_id: The exact ID returned by prepare_table.

    Returns:
        A validated snapshot. Reject missing, expired or invalid results.
    """
    if not re.fullmatch("[0-9a-f]{32}", table_id):
        raise ValueError("prepare_table が返した表 ID を指定してください。")
    try:
        _check_directory()
        path = _DIRECTORY / f"{table_id}.json"
        info = path.lstat()
        if stat.S_ISREG(info.st_mode) and info.st_mtime >= time.time() - _LIFETIME:
            with path.open("rb") as stream:
                content = stream.read(MAX_BYTES + 1)
            if len(content) <= MAX_BYTES:
                return PreparedTable.model_validate_json(content)
    except (OSError, ValidationError):
        pass
    raise ValueError("表が見つからないか、有効期限が切れています。再度準備してください。")


def _size(names: list[str], total: int, head: int | None) -> int:
    """Check the projection before decoding cells and return the requested row count.

    Args:
        names: Selected column names.
        total: Row count of the input.
        head: Explicit preview size, or None for the full input.
    """
    if not 1 <= len(names) <= MAX_COLUMNS or any(not name.strip() for name in names):
        raise ValueError("空白以外の名前がある列を 1〜30 列指定してください。")
    if head is None and total > MAX_ROWS:
        raise ValueError(
            f"全 {total} 行です。集計するか head で先頭 200 行以内を指定してください。"
        )
    return total if head is None else min(head, total)


def _cell(value: object, name: str) -> Cell:
    """Convert a JSON preview value to a display cell without rounding large integers.

    Args:
        value: Value from the shared Arrow inspection code.
        name: Column to identify if conversion is unsupported.

    Returns:
        A finite scalar or null. Reject complex values rather than dropping cells.
    """
    if isinstance(value, int) and abs(value) > MAX_INTEGER:
        return str(value)
    if value is None or isinstance(value, str | int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    raise ValueError(f"列「{name}」は文字列、有限の数値、真偽値、null に変換してください。")


def prepare_table(
    data: _Frame | pa.Table | str | Path,
    *,
    columns: list[str] | None = None,
    head: int | None = None,
) -> str:
    """Prepare a local snapshot for the Inquiry Lab show_table tool.

    Args:
        data: Polars or pandas DataFrame, PyArrow table or local Parquet file.
        columns: Selected labels in display order. Defaults to all columns.
        head: Explicit first 1–200 rows. By default require the entire result to fit.

    Returns:
        An opaque table_id valid for 24 hours on this machine for this user.
    """
    if head is not None and (type(head) is not int or not 1 <= head <= MAX_ROWS):
        raise DataArgumentError("head は 1〜200 の整数で指定してください。")
    if isinstance(data, str | Path):
        path = Path(data)
        if path.suffix.lower() != ".parquet":
            raise DataArgumentError("表示する Parquet ファイルを指定してください。")
        with _open_data(path, columns) as (info, records):
            names = [item["name"] for item in info["columns"]]
            total = info["row_count"]
            count = _size(names, total, head)
            rows = [[_cell(row[name], name) for name in names] for row in islice(records, count)]
        source = path.name
    elif isinstance(data, pa.Table | _Frame):
        labels = data.column_names if isinstance(data, pa.Table) else list(data.columns)
        if any(not isinstance(label, str) for label in labels):
            raise ValueError("DataFrame の列名は文字列で指定してください。")
        names = _select_columns(labels, columns)
        total = len(data)
        count = _size(names, total, head)
        if isinstance(data, pa.Table):
            arrow = data.select(names).slice(0, count)
        else:
            frame = data.head(count)[names]
            to_arrow = getattr(frame, "to_arrow", None)
            arrow = (
                to_arrow()
                if callable(to_arrow)
                else pa.Table.from_pandas(frame, preserve_index=False)
            )
        rows = [
            [_cell(_arrow_json_value(arrow[name][i]), name) for name in names]
            for i in range(count)
        ]
        source = type(data).__name__
    else:
        raise ValueError("DataFrame、PyArrow Table、Parquet ファイルを指定してください。")
    if count < total:
        source += f" · 先頭 {count} 行 / 全 {total} 行"
    return _save_table(PreparedTable(columns=names, rows=rows, source=source))
