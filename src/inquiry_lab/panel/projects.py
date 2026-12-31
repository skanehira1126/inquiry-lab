"""User-owned project registrations shared by the sidebar and conversation panels."""

import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

from filelock import FileLock
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import TypeAdapter
from pydantic import ValidationError

from inquiry_lab.json_parsing import parse_json
from inquiry_lab.panel.workspace import is_workspace
from inquiry_lab.state import WorkerState
from inquiry_lab.tree_map import load_tree


class Project(BaseModel):
    """A named, explicitly registered parent directory.

    Args:
        id: Opaque identifier used by views instead of accepting paths on reads.
        name: User-facing project label.
        directory: Absolute, resolved path to the parent of analysis workspaces.
        workdir: Codex working directory containing the worker state folder.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    name: str = Field(min_length=1)
    directory: Path
    workdir: Path


_projects = TypeAdapter(list[Project])


def projects(registry: Path) -> list[Project]:
    """Read registrations anew so different desktop processes see the same choices.

    Args:
        registry: The user's projects.json file.

    Returns:
        Ordered projects or an empty list on first use. Reject malformed registries.
    """
    if registry.is_symlink():
        raise ValueError("登録ファイルにシンボリックリンクは使えません。")
    if not registry.exists():
        return []
    try:
        entries = _projects.validate_json(registry.read_bytes())
    except ValidationError as error:
        raise ValueError("projects.json の形式を確認してください。") from error
    if len({p.id for p in entries}) != len(entries) or any(
        not p.directory.is_absolute() or not p.workdir.is_absolute() for p in entries
    ):
        raise ValueError("projects.json の ID とパスを確認してください。")
    return entries


def project_by_id(registry: Path, project_id: str) -> Project:
    """Look up an existing project without taking a filesystem path from the view.

    Args:
        registry: The user's projects.json file.
        project_id: Identifier issued by registration.

    Returns:
        A registered project. Raises ValueError after removal or directory redirection.
    """
    for item in projects(registry):
        if item.id == project_id:
            if not item.directory.is_dir() or item.directory.resolve() != item.directory:
                raise ValueError("登録した分析フォルダが見つかりません。場所を確認してください。")
            return item
    raise ValueError("プロジェクトが未登録です。登録先を確認してください。")


def _directory(value: str) -> Path:
    """Validate a directory explicitly entered in the sidebar.

    Args:
        value: Absolute directory path, optionally starting with a home shorthand.

    Returns:
        Canonical directory path. Relative and nonexistent paths raise ValueError.
    """
    try:
        path = Path(value.strip()).expanduser()
        if path.is_absolute() and path.is_dir():
            return path.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        pass
    raise ValueError("存在するフォルダの絶対パスを入力してください。")


def register_project(registry: Path, name: str, directory: str, workdir: str = "") -> Project:
    """Register a project without creating or altering its analysis folders.

    Args:
        registry: The user's projects.json file.
        name: Project name shown in both views.
        directory: Existing directory containing the workspaces.
        workdir: Codex working directory. Defaults to the analysis folder's parent.

    Returns:
        New registration. Reject duplicate names and directories.
    """
    folder = _directory(directory)
    if not name.strip() or len(name.splitlines()) != 1:
        raise ValueError("プロジェクト名を1行で入力してください。")
    project = Project(
        id=uuid4().hex,
        name=name.strip(),
        directory=folder,
        workdir=_directory(workdir) if workdir.strip() else folder.parent,
    )
    _change_registry(registry, project=project)
    return project


def _change_registry(
    registry: Path, *, project: Project | None = None, remove: str | None = None
) -> None:
    """Serialize a registration change and atomically replace the file. Returns None.

    Args:
        registry: The user's projects.json file.
        project: Project to append when registering.
        remove: Identifier to forget when unregistering.
    """
    registry.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with FileLock(registry.with_suffix(".lock")):
        entries = projects(registry)
        if project is not None:
            if any(p.name == project.name or p.directory == project.directory for p in entries):
                raise ValueError("同じ名前または分析フォルダが登録済みです。")
            entries.append(project)
        else:
            entries = [p for p in entries if p.id != remove]
        with TemporaryDirectory(dir=registry.parent) as temp:
            staged = Path(temp) / registry.name
            staged.write_bytes(_projects.dump_json(entries, indent=2) + b"\n")
            staged.chmod(0o600)
            staged.replace(registry)


def unregister_project(registry: Path, project_id: str) -> None:
    """Forget a registration, leaving the analysis folder untouched. Returns None.

    Args:
        registry: The user's projects.json file.
        project_id: Registration to forget, including projects on disconnected volumes.
    """
    _change_registry(registry, remove=project_id)


def assignment(project: Project, worker: str) -> dict | None:
    """Match one Codex thread to a workspace without opening arbitrary state targets.

    Args:
        project: Registered project and its expected Codex working directory.
        worker: Thread identifier supplied by the host.

    Returns:
        A selection with the assigned node or None for missing, foreign or invalid states.
    """
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", worker):
        return None
    state = project.workdir / ".inquiry-lab" / f"{worker}.json"
    try:
        if state.resolve() != state or not state.is_file():
            return None
        record = WorkerState.model_validate(parse_json(state.read_text(encoding="utf-8-sig")))
        tree = Path(os.path.abspath(state.parent / record.tree_path))
        if tree.name != "tree.json" or tree.parent.parent != project.directory:
            return None
        if (
            project.directory.resolve() != project.directory
            or not is_workspace(tree.parent)
            or tree.is_symlink()
            or not tree.is_file()
        ):
            return None
        record.check_assignment(load_tree(tree))
    except (ValueError, OSError, RuntimeError, KeyError, TypeError):
        return None
    return {
        "project": project.id,
        "workspace": tree.parent.name,
        "node": record.research_id or record.hypothesis_id,
    }
