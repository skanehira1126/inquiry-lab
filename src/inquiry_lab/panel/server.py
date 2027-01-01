"""Local MCP Apps entrypoints. Only sidebar registration changes local configuration."""

from base64 import b64encode
from hashlib import blake2s
from importlib.resources import files
from pathlib import Path

from mcp.server.fastmcp import Context
from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult
from mcp.types import Icon
from mcp.types import ToolAnnotations

from inquiry_lab import __version__
from inquiry_lab.panel.projects import assignment
from inquiry_lab.panel.projects import project_by_id
from inquiry_lab.panel.projects import projects
from inquiry_lab.panel.projects import register_project
from inquiry_lab.panel.projects import unregister_project
from inquiry_lab.panel.table import show_table
from inquiry_lab.panel.workspace import list_workspaces
from inquiry_lab.panel.workspace import read_document
from inquiry_lab.panel.workspace import read_workspace
from inquiry_lab.panel.workspace import workspace_path


APP_ONLY = {"ui": {"visibility": ["app"]}}
ICON = Icon(
    src="data:image/svg+xml;base64,"
    + b64encode(files("inquiry_lab.panel").joinpath("branch.svg").read_bytes()).decode("ascii"),
    mimeType="image/svg+xml",
)
READ = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)


def _result(**values: object) -> CallToolResult:
    """Return structured data to a view without duplicating records as chat text.

    Args:
        **values: Fields consumed by the app.

    Returns:
        An MCP tool result with one structured payload.
    """
    return CallToolResult(content=[], structuredContent=values)


def _register_resource(server: FastMCP, surface: str, title: str) -> str:
    """Bundle one view from the installed package and register its MCP Apps resource.

    Args:
        server: Local server serving the resource.
        surface: Desktop entrypoint type or inline for the result table.
        title: Display name of the resource.

    Returns:
        Content-versioned URI to attach to the rendering tool.
    """
    inline = surface == "inline"
    mode = "inline" if inline else "fullscreen"
    root = files("inquiry_lab.panel")
    html = root.joinpath("table.html" if inline else "index.html").read_text(encoding="utf-8")
    html = html.replace("{{surface}}", surface).replace("{{version}}", __version__)
    assets = ("table.css", "table.js") if inline else ("app.css", "app.js")
    for asset in ("bridge.js", *assets):
        html = html.replace("{{" + asset + "}}", root.joinpath(asset).read_text("utf-8"))
    # Desktop caches the resource across launches. Invalidate only when its HTML changes.
    revision = blake2s(html.encode(), digest_size=8).hexdigest()
    uri = f"ui://inquiry-lab/{surface}-{revision}.html"
    meta = {
        "ui": {"csp": {"connectDomains": [], "resourceDomains": []}},
        "openai/ui": {"availableDisplayModes": [mode], "preferredDisplayMode": mode},
    }

    @server.resource(uri, name=title, mime_type="text/html;profile=mcp-app", meta=meta)
    def ui() -> str:
        """Return the self-contained view without any user data."""
        return html

    return uri


def _register_view(server: FastMCP, registry: Path, surface: str, title: str) -> None:
    """Register a dedicated tool and UI resource for a desktop entrypoint. Returns None.

    Args:
        server: Server serving the two app surfaces.
        registry: User's project registry.
        surface: OpenAI entrypoint type, global or thread.
        title: Localized label in the desktop host.
    """
    uri = _register_resource(server, surface, title)
    meta = {
        "ui": {"resourceUri": uri, "visibility": ["app"]},
        "openai/ui": {"entrypoints": [{"type": surface}]},
    }

    @server.tool(
        name="show_library" if surface == "global" else "show_panel",
        title=title,
        icons=[ICON],
        description=f"Open Inquiry Lab · {title}",
        annotations=READ,
        meta=meta,
    )
    def open_view(ctx: Context) -> CallToolResult:
        """Return project choices and the host thread's own assignment, if available.

        Args:
            ctx: MCP request context carrying the host's threadId.

        Returns:
            Project metadata and an optional selection. Never guess between projects.
        """
        entries = projects(registry)
        thread = getattr(ctx.request_context.meta, "threadId", None)
        choices = []
        if surface == "thread" and isinstance(thread, str):
            choices = [match for p in entries if (match := assignment(p, thread))]
        return _result(
            projects=[p.model_dump(mode="json") for p in entries],
            selection=choices[0] if len(choices) == 1 else None,
        )


def create_server(registry: Path) -> FastMCP:
    """Build the app server without opening any project or starting a listener.

    Args:
        registry: Per-user location shared by desktop sessions.

    Returns:
        The stdio server with two desktop entrypoints and a model-facing inline table.
    """
    server = FastMCP("Inquiry Lab", log_level="WARNING")
    _register_view(server, registry, "global", "分析一覧")
    _register_view(server, registry, "thread", "仮説ツリー")
    table_uri = _register_resource(server, "inline", "分析結果テーブル")
    server.add_tool(
        show_table,
        title="分析結果テーブル",
        icons=[ICON],
        annotations=READ,
        meta={"ui": {"resourceUri": table_uri, "visibility": ["model"]}},
    )

    @server.tool(
        meta=APP_ONLY,
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, openWorldHint=False
        ),
    )
    def add_project(name: str, directory: str, workdir: str = "") -> CallToolResult:
        """Register an analysis directory explicitly entered in the sidebar.

        Args:
            name: Unique project name.
            directory: Absolute path to the parent of analysis workspaces.
            workdir: Optional directory containing .inquiry-lab, defaulting to the parent.

        Returns:
            The new registration including its ID.
        """
        entry = register_project(registry, name, directory, workdir)
        return _result(project=entry.model_dump(mode="json"))

    @server.tool(
        meta=APP_ONLY,
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False
        ),
    )
    def remove_project(project: str) -> CallToolResult:
        """Remove just one registration from the user's list.

        Args:
            project: ID of the project to forget.

        Returns:
            The ID removed. No workspace files are changed.
        """
        unregister_project(registry, project)
        return _result(removed=project)

    @server.tool(meta=APP_ONLY, annotations=READ)
    def list_analyses(project: str) -> CallToolResult:
        """List the direct workspaces of a registered project.

        Args:
            project: Registered project ID.

        Returns:
            Analysis summaries for this project only.
        """
        item = project_by_id(registry, project)
        return _result(analyses=list_workspaces(item.directory))

    @server.tool(meta=APP_ONLY, annotations=READ)
    def get_analysis(project: str, workspace: str, revision: str = "") -> CallToolResult:
        """Read the tree, runs and history of one analysis.

        Args:
            project: Registered project ID.
            workspace: Direct workspace name.
            revision: Last displayed snapshot token or empty for the first read.

        Returns:
            A full snapshot when changed, otherwise only the token.
        """
        item = project_by_id(registry, project)
        return _result(**read_workspace(workspace_path(item.directory, workspace), revision))

    @server.tool(meta=APP_ONLY, annotations=READ)
    def get_document(project: str, workspace: str, document: str) -> CallToolResult:
        """Read a report or the result of a single run.

        Args:
            project: Registered project ID.
            workspace: Direct workspace name.
            document: Relative name from the displayed analysis's document list.

        Returns:
            Plain-text document content.
        """
        item = project_by_id(registry, project)
        path = workspace_path(item.directory, workspace)
        return _result(text=read_document(path, document))

    return server
