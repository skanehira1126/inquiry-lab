"""Read the same analysis records for the project list and conversation panel."""

from hashlib import blake2s
from pathlib import Path
import re

from inquiry_lab.history import read_entry
from inquiry_lab.tree_map import load_tree


def is_workspace(path: Path) -> bool:
    """Check a direct child of the configured analysis directory without following links.

    Args:
        path: Candidate directory, including workspaces that have no tree yet.

    Returns:
        Whether the directory contains a tree or the initial inquiry-lab request.
    """
    if path.is_symlink() or not path.is_dir():
        return False
    tree = path / "tree.json"
    request = path / "requests/001-initial.md"
    return (not tree.is_symlink() and tree.is_file()) or (
        not request.parent.is_symlink() and not request.is_symlink() and request.is_file()
    )


def workspace_path(parent: Path, name: str) -> Path:
    """Resolve a UI selection within the same scope as the project list.

    Args:
        parent: Registered analysis directory.
        name: Single directory name previously returned by the list.

    Returns:
        The selected workspace. Invalid or unavailable selections raise ValueError.
    """
    if not name or name in {".", ".."} or Path(name).name != name or "\x00" in name:
        raise ValueError("分析先を一覧から選び直してください。")
    path = parent / name
    if not is_workspace(path):
        raise ValueError("分析先が見つかりません。一覧を更新してください。")
    return path


def _tree_view(path: Path, *, summary: bool) -> dict:
    """Read a validated tree without consulting the current linked sources.

    Args:
        path: Workspace directory.
        summary: Omit the detailed evidence and nodes when listing workspaces.

    Returns:
        Core and study counts, plus nodes for detail views or a local status message.
    """
    source = path / "tree.json"
    if source.is_symlink():
        return {"issue": "tree.json がシンボリックリンクです。"}
    if not source.exists():
        return {"issue": "仮説ツリーはまだ作成されていません。"}
    try:
        if not source.is_file():
            raise ValueError
        tree = load_tree(source)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return {"issue": "tree.json を読み込めません。形式とアクセス権を確認してください。"}
    studies = tree.search("research", include_pruned_branch=True)
    view = {
        "goal": tree.core.goal,
        "status": tree.core.status,
        "studies": len(studies),
        "done": sum(node.status == "Done" for node in studies),
        "running": sum(node.status == "Running" for node in studies),
        "blocked": sum(node.status == "Blocked" for node in studies),
    }
    if not summary:
        view["core"] = tree.core.model_dump(mode="json")
        view["nodes"] = [
            {"type": node.node_type, **node.model_dump(mode="json")}
            for node in tree.search(None, include_pruned_branch=True)
        ]
    return view


def list_workspaces(parent: Path) -> list[dict]:
    """Summarize direct analysis folders in a stable order.

    Args:
        parent: Registered analysis directory.

    Returns:
        One entry per workspace, including incomplete or unreadable trees.
    """
    return [
        {"name": path.name, **_tree_view(path, summary=True)}
        for path in sorted(parent.iterdir())
        if is_workspace(path)
    ]


def _records(path: Path, pattern: str) -> list[Path]:
    """List regular numbered records or run directories without following links.

    Args:
        path: History or runs directory.
        pattern: Full filename pattern for the requested record kind.

    Returns:
        Matching paths, newest number first. A missing or linked directory is empty.
    """
    if path.is_symlink() or not path.is_dir():
        return []
    return sorted(
        (
            child
            for child in path.iterdir()
            if re.fullmatch(pattern, child.name) and not child.is_symlink()
        ),
        key=lambda child: (len(child.name), child.name),
        reverse=True,
    )


def read_workspace(path: Path, revision: str = "") -> dict:
    """Read the current tree and the independent run and history indexes.

    Args:
        path: Validated workspace directory.
        revision: Previous response token for this workspace, empty on the initial read.

    Returns:
        A snapshot, or only its revision when no file has changed.
    """
    history = [p for p in _records(path / "history", r"[0-9]{6}\.json") if p.is_file()]
    runs = [p for p in _records(path / "runs", r"[0-9]+") if p.is_dir()]
    documents = [path / "output.md", *(run / "result.md" for run in runs)]
    # Tree saves replace the inode. Re-open by name and sample before loading so that
    # a concurrent replacement always causes another read on the next poll.
    signature = blake2s()
    for item in [path, path / "tree.json", *history, *runs, *documents]:
        try:
            stat = item.lstat()
        except FileNotFoundError:
            continue
        signature.update(str((item.name, stat.st_ino, stat.st_mtime_ns, stat.st_size)).encode())
    current = signature.hexdigest()
    if revision == current:
        return {"revision": current}
    entries = []
    for item in history:
        try:
            entries.append(read_entry(item))
        except (OSError, ValueError, RecursionError):
            entries.append({"sequence": int(item.stem), "issue": "履歴を読み込めません。"})
    return {
        "revision": current,
        "name": path.name,
        **_tree_view(path, summary=False),
        "history": entries,
        "runs": [run.name for run in runs],
        "documents": [
            item.relative_to(path).as_posix()
            for item in documents
            if not item.is_symlink() and item.is_file()
        ],
    }


def read_document(path: Path, document: str) -> str:
    """Read a report or a run result as plain text, never following a recorded URL.

    Args:
        path: Validated workspace directory.
        document: The report name or the relative path to a numbered run's result.

    Returns:
        UTF-8 text. Reject unknown paths and symlinks before reading.
    """
    if not re.fullmatch(r"output\.md|runs/[0-9]+/result\.md", document):
        raise ValueError("対象は output.md と各 run の result.md です。")
    source = path
    for part in document.split("/"):
        source = source / part
        if source.is_symlink():
            raise ValueError("シンボリックリンクは開けません。")
    if not source.is_file():
        raise ValueError("文書が見つかりません。")
    return source.read_text(encoding="utf-8-sig")
