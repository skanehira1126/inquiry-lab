"""Read-only MCP rendering tool for inline or locally prepared analysis results."""

import json
from typing import Annotated
from typing import Literal
from typing import NotRequired
from typing import TypedDict

from mcp.types import CallToolResult

from inquiry_lab.table import MAX_BYTES
from inquiry_lab.table import Columns
from inquiry_lab.table import PreparedTable
from inquiry_lab.table import Rows
from inquiry_lab.table import read_prepared_table


Mode = Literal["bar", "heatmap", "delta", "plain"]


class TableResult(TypedDict):
    """Snapshot sent to the inline viewer.

    Attributes:
        title: Heading of the table.
        source: Optional source or scope label, never resolved as a path.
        columns: Ordered, unique column names.
        rows: Original observations for a manually supplied table.
        row_count: Displayed row count when cells are delivered only to the app.
        display: Initial mode for each numeric column. Other columns are text.
        shared_scale: Numeric columns whose marks should use the same domain.
    """

    title: str
    source: str
    columns: Columns
    rows: NotRequired[Rows]
    row_count: NotRequired[int]
    display: dict[str, Mode]
    shared_scale: list[str]


def _numeric_modes(
    columns: Columns, rows: Rows, overrides: dict[str, Mode], group: list[str]
) -> dict[str, Mode]:
    """Choose marks for numeric columns without coercing IDs, booleans or missing values.

    Args:
        columns: Ordered names of the result columns.
        rows: Rectangular table with null for missing cells.
        overrides: Explicit display choices by column name.
        group: Columns to be plotted on the same scale.

    Returns:
        Modes for all numeric columns. Reject settings for absent or nonnumeric columns.
    """
    modes: dict[str, Mode] = {}
    for i, name in enumerate(columns):
        values = [row[i] for row in rows if row[i] is not None]
        if values and all(type(v) in (int, float) for v in values):
            modes[name] = overrides.get(name, "bar")
    if not (set(group) | overrides.keys()) <= modes.keys():
        raise ValueError("表示設定と共通スケールには値のある数値列を指定してください。")
    if len(group) != len(set(group)):
        raise ValueError("共通スケールの列名が重複しています。")
    return modes


def show_table(
    columns: Columns | None = None,
    rows: Rows | None = None,
    title: str = "分析結果",
    source: str = "",
    display: dict[str, Mode] | None = None,
    shared_scale: list[str] | None = None,
    table_id: str | None = None,
) -> Annotated[CallToolResult, TableResult]:
    """Show a sortable inline table with data bars for reviewing existing analysis results.

    Args:
        columns: For manual input only, unique labels in order including units (up to 30).
        rows: Up to 200 rows in column order. Use JSON numbers, strings for IDs, null
            for missing values. Keep the table within 64 KiB. Omit with table_id.
        title: Short heading. Defaults to 分析結果.
        source: Optional run, scope and sampling notes to display as text.
        display: Optional numeric column name to bar (default), heatmap, plain, or
            delta for precomputed signed differences. No differences are calculated.
        shared_scale: Names of same-unit numeric columns to compare on one scale.
            Other columns scale independently.
        table_id: For DataFrame or Parquet results, pass the ID from
            inquiry_lab.prepare_table(data) or inquiry-lab data table FILE.parquet
            instead of copying columns and rows. No paths are accepted here.

    Returns:
        The table for the conversation, without changing any workspace.
    """
    if table_id is not None:
        if columns is not None or rows is not None:
            raise ValueError("table_id と columns・rows は同時に指定できません。")
        table = read_prepared_table(table_id)
        source = " · ".join(filter(None, (source, table.source)))
    elif columns is None or rows is None:
        raise ValueError("table_id または columns と rows を指定してください。")
    else:
        table = PreparedTable(columns=columns, rows=rows, source=source)
    if not title.strip():
        raise ValueError("表題には空白以外の文字を指定してください。")

    columns, rows = table.columns, table.rows
    group = shared_scale or []
    data = {
        "title": title,
        "source": source,
        "columns": columns,
        "rows": rows,
        "display": _numeric_modes(columns, rows, display or {}, group),
        "shared_scale": group,
    }
    if len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()) > MAX_BYTES:
        raise ValueError("表が 64 KiB を超えています。集計するか、表示範囲を絞ってください。")
    if table_id is not None:
        # The widget needs the cells, but repeating them in model context defeats the handoff.
        data.pop("rows")
        data["row_count"] = len(rows)
        return CallToolResult(content=[], structuredContent=data, _meta={"inquiry-lab/rows": rows})
    return CallToolResult(content=[], structuredContent=data)
