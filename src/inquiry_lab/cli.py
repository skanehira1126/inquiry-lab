import argparse
import json
from pathlib import Path
import sys

from inquiry_lab import __version__
from inquiry_lab.data import DataArgumentError
from inquiry_lab.data import inspect_data
from inquiry_lab.data import list_data_values
from inquiry_lab.data import render_data_text
from inquiry_lab.exceptions import InvalidSearchFilterError
from inquiry_lab.exceptions import NodeNotFoundError
from inquiry_lab.exceptions import NodeTypeError
from inquiry_lab.history import record_entry
from inquiry_lab.history import render_history
from inquiry_lab.json_inspection import JsonArgumentError
from inquiry_lab.json_inspection import inspect_json
from inquiry_lab.state import StateArgumentError
from inquiry_lab.state import finish_state
from inquiry_lab.state import show_state
from inquiry_lab.state import start_state
from inquiry_lab.state import update_state
from inquiry_lab.table import prepare_table
from inquiry_lab.tree_map.cli import TreeArgumentError
from inquiry_lab.tree_map.cli import register_tree_commands
from inquiry_lab.workspace import create_run
from inquiry_lab.workspace import initialize_workspace


def cli_mcp() -> None:
    """分析画面の MCP サーバーを標準入出力で実行し、切断時に None を返す。"""
    from inquiry_lab.panel.server import create_server

    create_server(Path.home() / ".config/inquiry-lab/projects.json").run(transport="stdio")


def cli_init(directory: Path, title: str, template: str) -> None:
    path = initialize_workspace(directory, title, template)
    print(path)


def cli_run_new(workspace: Path, title: str, request: Path, template: str) -> None:
    print(create_run(workspace, title, request, template))


def cli_history_record(workspace: Path, input_file: Path | None) -> None:
    if input_file is None:
        entry = json.load(sys.stdin)
    else:
        entry = json.loads(input_file.read_text(encoding="utf-8"))
    print(record_entry(workspace, entry))


def cli_history_render(workspace: Path) -> None:
    print(render_history(workspace))


def cli_state_start(path: Path, tree: Path, hypothesis: str | None, research: str | None) -> None:
    print(start_state(path, tree, hypothesis, research))


def cli_state_show(path: Path) -> None:
    print(json.dumps(show_state(path), ensure_ascii=False, indent=2))


def cli_state_update(path: Path, hypothesis: str | None, research: str | None) -> None:
    print(update_state(path, hypothesis, research))


def cli_state_finish(path: Path) -> None:
    print(finish_state(path))


def cli_json_inspect(path: Path, keys: list[str], head: int) -> None:
    print(inspect_json(path, keys=keys, head=head), end="")


def cli_data_table(path: Path, columns: list[str] | None, head: int | None) -> None:
    """Prepare a Parquet result, print only its inline table ID and return None.

    Args:
        path: Local Parquet file.
        columns: Ordered display columns or None for all.
        head: Explicit preview length or None for the entire table.
    """
    print(prepare_table(path, columns=columns, head=head))


def cli_data_inspect(
    path: Path, columns: list[str] | None, head: int, null_counts: bool, as_json: bool
) -> None:
    result = inspect_data(path, columns=columns, head=head, null_counts=null_counts)
    print(
        json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
        if as_json
        else render_data_text(result),
        end="\n" if as_json else "",
    )


def cli_data_values(
    path: Path, columns: list[str], by: list[str], limit: int, group_limit: int, as_json: bool
) -> None:
    result = list_data_values(path, columns=columns, by=by, limit=limit, group_limit=group_limit)
    print(
        json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
        if as_json
        else render_data_text(result),
        end="\n" if as_json else "",
    )


def _assignment_arguments(parser: argparse.ArgumentParser) -> None:
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument(
        "--core",
        dest="hypothesis",
        action="store_const",
        const=None,
        help="coordinate the whole analysis",
    )
    target.add_argument("--hypothesis", metavar="ID")
    parser.add_argument(
        "--research",
        metavar="ID",
        help="limit the assignment to one direct investigation under --hypothesis",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="inquiry-lab", description="Prepare analysis workspaces and inspect data."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(required=True)
    mcp = commands.add_parser("mcp", help="serve local analysis views over stdio")
    mcp.set_defaults(func=cli_mcp)
    register_tree_commands(
        commands.add_parser("tree", help="inspect and edit a saved inquiry tree")
    )
    state = commands.add_parser("state", help="manage a worker's current assignment")
    actions = state.add_subparsers(required=True)
    start = actions.add_parser("start", help="create a worker state for an existing tree")
    start.add_argument("path", type=Path, metavar="STATE")
    start.add_argument("--tree", type=Path, required=True, metavar="TREE")
    _assignment_arguments(start)
    start.set_defaults(func=cli_state_start)
    show = actions.add_parser("show", help="show the current assignment in the latest tree")
    show.add_argument("path", type=Path, metavar="STATE")
    show.set_defaults(func=cli_state_show)
    update = actions.add_parser("update", help="change assignment within the same tree")
    update.add_argument("path", type=Path, metavar="STATE")
    _assignment_arguments(update)
    update.set_defaults(func=cli_state_update)
    finish = actions.add_parser("finish", help="remove this worker's state file")
    finish.add_argument("path", type=Path, metavar="STATE")
    finish.set_defaults(func=cli_state_finish)
    json_command = commands.add_parser("json", help="inspect JSON files (read-only)")
    json_actions = json_command.add_subparsers(required=True)
    json_inspect = json_actions.add_parser("inspect", help="show values at one JSON level")
    json_inspect.add_argument("path", type=Path)
    json_inspect.add_argument(
        "--key",
        dest="keys",
        action="append",
        default=[],
        help="child key or dotted path (repeatable); arrays use zero-based indices",
    )
    json_inspect.add_argument("--head", type=int, default=20, help="maximum displayed entries")
    json_inspect.set_defaults(func=cli_json_inspect)
    data = commands.add_parser("data", help="inspect CSV, TSV, or Parquet files (read-only)")
    data_actions = data.add_subparsers(required=True)
    table = data_actions.add_parser("table", help="prepare a Parquet result for show_table")
    table.add_argument("path", type=Path)
    table.add_argument("--columns", nargs="+")
    table.add_argument("--head", type=int, help="show only the first N rows (1–200)")
    table.set_defaults(func=cli_data_table)
    inspect = data_actions.add_parser("inspect", help="show schema, row count, and preview")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("--columns", nargs="+")
    inspect.add_argument("--head", type=int, default=5)
    inspect.add_argument(
        "--null-counts", action="store_true", help="scan selected columns for missing values"
    )
    inspect.add_argument("--json", dest="as_json", action="store_true")
    inspect.set_defaults(func=cli_data_inspect)
    values = data_actions.add_parser("values", help="count values across all rows")
    values.add_argument("path", type=Path)
    values.add_argument("--columns", nargs="+", required=True)
    values.add_argument("--by", nargs="+", default=[])
    values.add_argument(
        "--limit", type=int, default=10, help="maximum displayed values per column"
    )
    values.add_argument("--group-limit", type=int, default=20, help="maximum displayed groups")
    values.add_argument("--json", dest="as_json", action="store_true")
    values.set_defaults(func=cli_data_values)
    init = commands.add_parser("init", help="expand analysis templates into a new directory")
    init.add_argument("directory", type=Path, help="new workspace directory (must not exist)")
    init.add_argument("--title", required=True, help="single-line analysis title")
    init.add_argument("--template", choices=("default", "eda"), default="default")
    init.set_defaults(func=cli_init)
    run = commands.add_parser("run", help="prepare run documents")
    run_actions = run.add_subparsers(required=True)
    new = run_actions.add_parser("new", help="create the next numbered run without overwriting")
    new.add_argument("--workspace", type=Path, required=True)
    new.add_argument("--title", required=True, help="single-line run title")
    new.add_argument(
        "--request",
        type=Path,
        default=Path("requests/001-initial.md"),
        help="existing request document, relative to workspace or absolute",
    )
    new.add_argument("--template", choices=("default", "eda"), default="default")
    new.set_defaults(func=cli_run_new)
    history = commands.add_parser("history", help="record and render analysis history")
    actions = history.add_subparsers(required=True)
    record = actions.add_parser("record", help="save a JSON history entry")
    record.add_argument("--workspace", type=Path, required=True)
    record.add_argument("--input", type=Path, dest="input_file", help="JSON file (default: stdin)")
    record.set_defaults(func=cli_history_record)
    render = actions.add_parser("render", help="generate 作業履歴.md from history entries")
    render.add_argument("--workspace", type=Path, required=True)
    render.set_defaults(func=cli_history_render)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = vars(parser.parse_args(argv))
    func = args.pop("func")
    try:
        func(**args)
    except (
        DataArgumentError,
        JsonArgumentError,
        StateArgumentError,
        TreeArgumentError,
        InvalidSearchFilterError,
    ) as error:
        parser.error(str(error))
    except NodeNotFoundError as error:
        print(f"inquiry-lab: Node {error.args[0]!r} was not found.", file=sys.stderr)
        return 1
    except (OSError, ValueError, NodeTypeError) as error:
        print(f"inquiry-lab: {error}", file=sys.stderr)
        return 1
    return 0
