"""Contracts for preparing results without copying cell data through the model."""

import os
from pathlib import Path
import re

import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import inquiry_lab as il
from inquiry_lab import table
from inquiry_lab.cli import main
from inquiry_lab.panel.table import show_table


@pytest.fixture
def spool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolate the table cache and return its location.

    Args:
        tmp_path: Private directory for this test.
        monkeypatch: Restores the default location afterwards.
    """
    folder = tmp_path / "tables"
    monkeypatch.setattr(table, "_DIRECTORY", folder)
    return folder


def test_dataframe_snapshot(spool: Path) -> None:
    """Preserve cell types and order, while disclosing only selected rows to the view.

    Args:
        spool: Isolated local cache for the resulting snapshot.
    """
    frame = pl.DataFrame(
        {
            "ID": ["001", "002", "003"],
            "差": [-0.25, None, 5],
            "件数": [0, 12, 42],
            "対象": [True, False, False],
            "非表示": ["private"] * 3,
        }
    )
    columns = ["件数", "ID", "対象", "差"]
    table_id = il.prepare_table(frame, columns=columns, head=2)
    assert frame.shape == (3, 5)
    saved = (spool / f"{table_id}.json").read_text()
    assert "private" not in saved and "003" not in saved
    result = show_table(table_id=table_id, source="run-002", display={"差": "delta"})
    assert result.structuredContent == {
        "columns": columns,
        "title": "分析結果",
        "source": "run-002 · DataFrame · 先頭 2 行 / 全 3 行",
        "row_count": 2,
        "display": {"件数": "bar", "差": "delta"},
        "shared_scale": [],
    }
    assert result.meta["inquiry-lab/rows"] == [[0, "001", True, -0.25], [12, "002", False, None]]
    assert result.content == []
    with pytest.raises(ValueError, match="同時"):
        show_table(["a"], [[1]], table_id=table_id)


def test_parquet_cli(spool: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Check explicit preview limits, metadata and stable values after the source changes.

    Args:
        spool: Isolated cache beside the test Parquet file.
        capsys: Captures the ID and argument errors.
    """
    path = spool.parent / "集計.parquet"
    data = pa.table(
        {
            "時刻": pa.array([1234567891] * 250, type=pa.timestamp("ns")),
            "ID": [2**60 + 1] * 250,
            "除外": [[1, 2]] * 250,
        }
    )
    pq.write_table(data, path, row_group_size=1)
    with pytest.raises(SystemExit) as error:
        main(["data", "table", str(path), "--head", "-1"])
    assert error.value.code == 2 and not capsys.readouterr().out
    assert main(["data", "table", str(path)]) == 1
    assert "250" in capsys.readouterr().err and not spool.exists()
    args = ["data", "table", str(path), "--columns", "ID", "時刻", "--head", "2"]
    assert main(args) == 0
    table_id = capsys.readouterr().out.strip()
    assert re.fullmatch("[0-9a-f]{32}", table_id)
    path.rename(path.with_suffix(".old"))
    result = show_table(table_id=table_id)
    assert result.structuredContent["source"] == "集計.parquet · 先頭 2 行 / 全 250 行"
    assert (
        result.meta["inquiry-lab/rows"]
        == [["1152921504606846977", "1970-01-01T00:00:01.234567891"]] * 2
    )


def test_table_selection_errors(spool: Path) -> None:
    """Reject unsafe or unsupported inputs without publishing a partial result.

    Args:
        spool: Isolated cache that must stay empty.
    """
    data = pa.table({"値": [float("nan")]})
    with pytest.raises(ValueError, match="head"):
        il.prepare_table(data, head=-1)
    with pytest.raises(ValueError, match="有限"):
        il.prepare_table(data)
    with pytest.raises(ValueError, match="Parquet"):
        il.prepare_table(spool / "secret.txt")
    with pytest.raises(ValueError, match="unknown columns"):
        il.prepare_table(data, columns=["unknown"])
    with pytest.raises(ValueError, match="表 ID"):
        show_table(table_id="../secret")
    assert not spool.exists()


def test_unavailable_snapshot(spool: Path) -> None:
    """Reject linked and expired snapshots and clean up only expired private results.

    Args:
        spool: Isolated directory for acquired and forged IDs.
    """
    data = pa.table({"値": [0]})
    table_id = il.prepare_table(data)
    file = spool / f"{table_id}.json"
    link = spool / ("a" * 32 + ".json")
    link.symlink_to(file)
    with pytest.raises(ValueError, match="再度"):
        show_table(table_id=link.stem)
    os.utime(file, (0, 0))
    with pytest.raises(ValueError, match="再度"):
        show_table(table_id=table_id)
    current = il.prepare_table(data.slice(0, 0))
    assert show_table(table_id=current).meta["inquiry-lab/rows"] == []
    assert not file.exists() and link.is_symlink()
