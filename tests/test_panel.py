"""Cross-surface contracts for the local Inquiry Lab MCP app."""

import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters
from mcp.client.stdio import stdio_client
import pytest

import inquiry_lab as il
from inquiry_lab.history import record_entry
from inquiry_lab.panel.projects import assignment
from inquiry_lab.panel.projects import projects
from inquiry_lab.panel.projects import register_project
from inquiry_lab.panel.table import show_table
from inquiry_lab.panel.workspace import list_workspaces
from inquiry_lab.panel.workspace import read_document
from inquiry_lab.panel.workspace import read_workspace
from inquiry_lab.panel.workspace import workspace_path
from inquiry_lab.state import start_state
from inquiry_lab.tree_map import HypothesisNode
from inquiry_lab.tree_map import ResearchNode
from inquiry_lab.workspace import initialize_workspace


def test_marketplace_plugin_manifests() -> None:
    """Keep both plugin formats, hooks, server and CLI releases in sync. Returns None."""
    root = Path(__file__).resolve().parents[1]
    market = json.loads((root / ".agents/plugins/marketplace.json").read_text())
    entry = next(item for item in market["plugins"] if item["name"] == "inquiry-lab")
    plugin = root / entry["source"]["path"]
    portable = json.loads((plugin / "plugin.json").read_text())
    codex = json.loads((plugin / ".codex-plugin/plugin.json").read_text())
    assert portable["version"] == codex["version"] == il.__version__
    assert portable["name"] == codex["name"] == entry["name"]
    extension = portable["extensions"]["com.openai"]
    assert extension["interface"] == codex["interface"]
    assert extension["hooks"] == codex["hooks"]
    assert (plugin / codex["hooks"]).is_file()
    assert (plugin / codex["skills"] / "analyze/SKILL.md").is_file()
    assert plugin / codex["mcpServers"] == plugin / "mcp.json"
    server = json.loads((plugin / "mcp.json").read_text())["mcpServers"]["inquiry-lab"]
    assert (server["type"], server["command"], server["args"]) == ("stdio", "inquiry-lab", ["mcp"])


def test_desktop_entrypoints(tmp_path: Path) -> None:
    """Run the CLI over stdio from an unrelated directory. Returns None.

    Args:
        tmp_path: Isolated user home and test project.
    """
    folder = tmp_path / "project/analysis"
    work = initialize_workspace(folder / "売上", "売上")
    tree = il.tree("C", "季節差を調べる")
    tree.add(HypothesisNode(id="H1", parent="C", hypothesis="冬に増える"))
    tree.add(ResearchNode(id="R1", parent="H1", question="月別の差は？"))
    tree.dump(work / "tree.json")
    start_state(folder.parent / ".inquiry-lab/thread-1.json", work / "tree.json", "H1", "R1")
    params = StdioServerParameters(
        command=sys.executable,
        args=["-c", "from inquiry_lab.cli import main; raise SystemExit(main())", "mcp"],
        cwd=tmp_path,
        env={"HOME": str(tmp_path), "USERPROFILE": str(tmp_path)},
    )

    async def exercise() -> None:
        """Check the installed resources and the shared project API. Returns None."""
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            resources = {str(r.uri): r for r in (await client.list_resources()).resources}
            table = tools.pop("show_table")
            assert table.meta["ui"]["visibility"] == ["model"]
            assert "entrypoints" not in table.meta.get("openai/ui", {})
            assert table.annotations.readOnlyHint and not table.annotations.openWorldHint
            view = resources[table.meta["ui"]["resourceUri"]]
            assert view.mimeType == "text/html;profile=mcp-app"
            assert view.meta["openai/ui"]["availableDisplayModes"] == ["inline"]
            assert view.meta["openai/ui"]["preferredDisplayMode"] == "inline"
            assert view.meta["ui"]["csp"] == {"connectDomains": [], "resourceDomains": []}
            html = (await client.read_resource(view.uri)).contents[0].text
            assert 'data-surface="inline"' in html and "{{" not in html
            for tool in tools.values():
                assert tool.meta["ui"]["visibility"] == ["app"]
            for name, surface in [("show_panel", "thread"), ("show_library", "global")]:
                tool = tools[name]
                assert tool.meta["openai/ui"]["entrypoints"] == [{"type": surface}]
                assert tool.inputSchema["properties"] == {}
                resource = resources[tool.meta["ui"]["resourceUri"]]
                assert resource.mimeType == "text/html;profile=mcp-app"
                assert resource.meta["openai/ui"]["preferredDisplayMode"] == "fullscreen"
                html = (await client.read_resource(resource.uri)).contents[0].text
                assert f'data-surface="{surface}"' in html and "{{" not in html

            args = {
                "columns": ["店舗", "前月", "今月", "増減", "新規", "備考"],
                "rows": [["001", 0, 1.5, 1.5, True, None], ["002", 1, None, -1, False, ""]],
                "display": {"増減": "delta"},
                "shared_scale": ["前月", "今月"],
                "source": "runs/003",
            }
            result = await client.call_tool("show_table", args)
            assert not result.isError and result.content == []
            assert result.structuredContent == {
                **args,
                "title": "分析結果",
                "display": {"前月": "bar", "今月": "bar", "増減": "delta"},
            }
            assert (await client.call_tool("show_table", {"columns": [], "rows": []})).isError
            assert (await client.call_tool("show_table", {**args, "rows": [[1]]})).isError

            meta = {"threadId": "thread-1"}
            empty = await client.call_tool("show_panel", {}, meta=meta)
            assert empty.structuredContent == {"projects": [], "selection": None}
            added = await client.call_tool(
                "add_project", {"name": "店舗", "directory": str(folder)}
            )
            project = added.structuredContent["project"]["id"]
            selected = await client.call_tool("show_panel", {}, meta=meta)
            assert selected.structuredContent["selection"] == {
                "project": project,
                "workspace": "売上",
                "node": "R1",
            }
            library = await client.call_tool("show_library", {}, meta=meta)
            assert library.structuredContent["selection"] is None
            other = await client.call_tool("show_panel", {}, meta={"threadId": "other"})
            assert other.structuredContent["selection"] is None
            listing = await client.call_tool("list_analyses", {"project": project})
            assert [item["name"] for item in listing.structuredContent["analyses"]] == ["売上"]
            target = {"project": project, "workspace": "売上"}
            before = (await client.call_tool("get_analysis", target)).structuredContent
            query = {**target, "revision": before["revision"]}
            same = await client.call_tool("get_analysis", query)
            assert same.structuredContent == {"revision": before["revision"]}
            tree.update(research={"id": "R1", "status": "Done", "result": "12月に増加"})
            tree.dump(work / "tree.json")
            changed = (await client.call_tool("get_analysis", query)).structuredContent
            assert changed["done"] == 1 and changed["nodes"][1]["result"] == "12月に増加"
            doc = await client.call_tool("get_document", {**target, "document": "output.md"})
            assert doc.structuredContent["text"] == (work / "output.md").read_text()
            await client.call_tool("remove_project", {"project": project})
            assert (await client.call_tool("get_analysis", target)).isError
            assert il.load_tree(work / "tree.json").get("R1").result == "12月に増加"

    asyncio.run(exercise())


def test_table_rejects_misleading_values_and_scales() -> None:
    """Reject ambiguous columns, loss of integer precision and silent truncation. Returns None."""
    with pytest.raises(ValueError, match="重複"):
        show_table(["売上", "売上"], [[1, 2]])
    with pytest.raises(ValueError, match="数値列"):
        show_table(["店舗"], [["001"], [10]], display={"店舗": "heatmap"})
    with pytest.raises(ValueError, match="数値列"):
        show_table(["売上"], [[1]], shared_scale=["売上", "利益"])
    with pytest.raises(ValueError, match="文字列"):
        show_table(["ID"], [[2**53 + 1]])
    with pytest.raises(ValueError, match="64 KiB"):
        show_table(["備考"], [["a" * 65536]])


def test_registration_and_state_limits(tmp_path: Path) -> None:
    """Reject stale or invalid input without damaging registrations. Returns None.

    Args:
        tmp_path: Isolated registry and workspace roots.
    """
    registry = tmp_path / "projects.json"
    work = initialize_workspace(tmp_path / "custom/analysis/one", "One")
    tree = il.tree("C", "売上を確認する")
    tree.dump(work / "tree.json")
    project = register_project(registry, "店舗", str(work.parent), str(tmp_path))
    with pytest.raises(ValueError, match="登録済み"):
        register_project(registry, "別名", str(work.parent))
    with pytest.raises(ValueError, match="絶対パス"):
        register_project(registry, "別名", ".")
    assert projects(registry) == [project]
    state = tmp_path / ".inquiry-lab/worker.json"
    start_state(state, work / "tree.json", None)
    assert assignment(project, "worker") == {
        "project": project.id,
        "workspace": "one",
        "node": None,
    }
    assert assignment(project, "../worker") is None
    state.write_text(json.dumps({"tree_path": str(work / "tree.json"), "hypothesis_id": "gone"}))
    assert assignment(project, "worker") is None
    tree.dump(tmp_path / "tree.json")
    state.write_text(json.dumps({"tree_path": "../tree.json", "hypothesis_id": None}))
    assert assignment(project, "worker") is None
    registry.write_text("broken")
    with pytest.raises(ValueError, match="projects.json"):
        register_project(registry, "他", str(tmp_path))
    assert registry.read_text() == "broken"


def test_workspace_and_document_scope(tmp_path: Path) -> None:
    """Allow direct workspaces and their known result files only. Returns None.

    Args:
        tmp_path: Parent containing direct, nested and linked directories.
    """
    parent = tmp_path / "analyses"
    nested = initialize_workspace(parent / "other/nested", "対象外")
    work = initialize_workspace(parent / "draft", "作成中")
    (parent / "alias").symlink_to(nested, target_is_directory=True)
    (parent / "tree-only").mkdir()
    il.tree("C", "目的").dump(parent / "tree-only/tree.json")
    (work / "runs/002").symlink_to(nested / "runs/001", target_is_directory=True)
    (work / "output.md").rename(work / "old.md")
    (work / "output.md").symlink_to(nested / "output.md")
    listed = list_workspaces(parent)
    assert [record["name"] for record in listed] == ["draft", "tree-only"]
    assert "issue" in listed[0] and listed[1]["goal"] == "目的"
    for name in ("..", ".", "alias", "other/nested", str(nested)):
        with pytest.raises(ValueError):
            workspace_path(parent, name)
    assert read_workspace(work)["documents"] == ["runs/001/result.md"]
    for path in ("../output.md", "output.md", "runs/002/result.md", "old.md", str(nested)):
        with pytest.raises(ValueError):
            read_document(work, path)


def test_invalid_records_do_not_hide_other_results(tmp_path: Path) -> None:
    """Preserve independent history and run indexes across tree repairs. Returns None.

    Args:
        tmp_path: Workspace parent.
    """
    work = initialize_workspace(tmp_path / "sales", "売上")
    (work / "tree.json").write_text("{")
    before = read_workspace(work)
    record_entry(
        work,
        {
            "sequence": 17,
            "kind": "decision",
            "decision": ["継続"],
            "reason": ["追加資料あり"],
            "current_state": "集計待ち",
            "references": [],
        },
    )
    (work / "history/000018.json").write_text("{}")
    during = read_workspace(work, before["revision"])
    assert "issue" in during and during["runs"] == ["001"]
    assert during["history"][0]["issue"] and during["history"][1]["sequence"] == 17
    il.tree("C", "週末").dump(work / "tree.json")
    assert read_workspace(work, during["revision"])["goal"] == "週末"


def test_panel_shows_the_saved_conclusion(tmp_path: Path) -> None:
    """Keep adopted evidence readable after the linked source changes. Returns None.

    Args:
        tmp_path: Direct workspace and separate source.
    """
    source = tmp_path / "source.json"
    child = il.tree("S", "集計条件")
    child.add(HypothesisNode(id="H", parent="S", hypothesis="同じ区分で集計している"))
    child.update(core={"add_items": [{"id": "F", "finding": "比較可能", "node_ids": ["H"]}]})
    child.dump(source)
    parent = il.tree("C", "比較する")
    parent.add_tree("T", "C", source)
    parent.adopt_tree("T", "集計条件が同じ")
    parent.dump(tmp_path / "tree.json")
    source.write_text("invalid")
    linked = read_workspace(tmp_path)["nodes"][0]
    assert linked["status"] == "adopted"
    assert linked["snapshot"]["evidence_items"] == [{"id": "F", "finding": "比較可能"}]
