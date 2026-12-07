from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from pydantic import ValidationError
import pytest

import inquiry_lab as il
from inquiry_lab.cli import main
from inquiry_lab.exceptions import InvalidConnectionError
from inquiry_lab.tree_map import HypothesisNode
from inquiry_lab.tree_map import TreeNode


@pytest.fixture
def cli(capsys):
    def run(*args):
        code = main([str(arg) for arg in args])
        output = capsys.readouterr()
        assert code == 0, output.err
        return output.out.strip()

    return run


def test_delegation_recheck_and_adoption_across_source_revisions(tmp_path, monkeypatch, cli):
    parent = tmp_path / "parent.json"
    child = tmp_path / "出典" / "tree.json"
    child.parent.mkdir()
    monkeypatch.chdir(tmp_path)
    cli("tree", "init", parent, "--core-id", "C", "--goal", "店舗間で比較する")
    cli("tree", "init", child, "--core-id", "C", "--goal", "集計仕様を調べる")
    cli("tree", "add-hypothesis", parent, "H1", "--core", "--hypothesis", "店舗差がある")
    assert cli(
        "tree", "add-tree", parent, "T1", "--parent", "H1", "--source", "出典/tree.json"
    ) == str(parent)
    saved = json.loads(parent.read_text())
    assert next(n for n in saved["nodes"] if n["id"] == "T1")["source_path"] == "出典/tree.json"

    cli(
        "tree", "add-hypothesis", child, "internal", "--core", "--hypothesis", "返品処理が一致する"
    )
    update = ("tree", "update", child, "core")
    cli(
        *update,
        "--add-evidence",
        "F1",
        "4月以降は比較可能",
        "internal",
        "--add-evidence",
        "F2",
        "対象は既存店",
        "internal",
    )
    cli("tree", "add-hypothesis", parent, "H2", "--parent", "H1", "--hypothesis", "7月も一致する")
    cli("tree", "add-recheck", parent, "H2", "T1", "--finding", "F1")
    candidate = json.loads(cli("tree", "details", parent, "T1"))
    assert candidate["status"] == "candidate"
    assert candidate["snapshot"]["evidence_items"] == [
        {"id": "F1", "finding": "4月以降は比較可能"},
        {"id": "F2", "finding": "対象は既存店"},
    ]

    state = tmp_path / "worker.json"
    cli("state", "start", state, "--tree", parent, "--hypothesis", "H1")
    assert json.loads(cli("state", "show", state))["tree_nodes"] == [
        {k: v for k, v in candidate.items() if k != "type"}
    ]
    cli("state", "update", state, "--hypothesis", "H2")
    assert json.loads(cli("state", "show", state))["hypothesis"]["rechecks"] == [
        {"target_id": "T1", "finding_id": "F1", "conclusion": "4月以降は比較可能"}
    ]

    cli(*update, "--delete-evidence", "F1")
    cli(
        *update,
        "--status",
        "completed",
        "--add-evidence",
        "F1",
        "比較可能なのは4月から6月",
        "internal",
    )
    monkeypatch.chdir(child.parent)
    live = json.loads(cli("tree", "details", parent, "T1", "--source"))
    assert (
        live["id"] == "C" and live["evidence_items"][-1]["finding"] == "比較可能なのは4月から6月"
    )
    cli("tree", "add-tree", parent, "T2", "--parent", "H1", "--source", child)
    cli("tree", "adopt-tree", parent, "T2", "--reason", "更新後の利用期間を採用")
    child.rename(child.with_name("archived.json"))
    cli("tree", "adopt-tree", parent, "T1", "--reason", "当初の比較で使った根拠")
    cli("tree", "update", parent, "core", "--add-evidence", "U1", "4〜6月の比較に使う", "T1", "H2")

    records = json.loads(
        cli("tree", "search", parent, "--type", "tree", "--status", "adopted", "--json")
    )
    first, second = sorted(records, key=lambda record: record["id"])
    assert (
        first["snapshot"] == candidate["snapshot"]
        and first["adoption_reason"] == "当初の比較で使った根拠"
    )
    assert second["snapshot"]["status"] == "completed"
    assert second["snapshot"]["evidence_items"][-1] == {
        "id": "F1",
        "finding": "比較可能なのは4月から6月",
    }
    assert [
        n["id"] for n in json.loads(cli("tree", "search", parent, "--rechecks", "T1", "--json"))
    ] == ["H2"]
    assert json.loads(cli("tree", "search", parent, "--descendants-of", "T1", "--json")) == []
    assert [n["id"] for n in json.loads(cli("tree", "ancestors", parent, "T1", "--json"))] == [
        "H1",
        "C",
    ]


def test_independent_parents_and_rebased_source_paths(tmp_path, monkeypatch):
    source = tmp_path / "source.json"
    original = il.tree("C", "集計仕様")
    original.update(core={"add_items": [{"id": "F", "finding": "初版", "node_ids": []}]})
    original.dump(source)
    first = il.tree("C", "最初の分析")
    assert isinstance(first.add_tree("T", "C", source), TreeNode)
    adopted = first.adopt_tree("T", "初版を使う")
    with pytest.raises(ValidationError):
        adopted.snapshot = None
    original.update(core={"add_items": [{"id": "G", "finding": "追加知見", "node_ids": []}]})
    original.dump(source)
    second = il.tree("C", "次の分析")
    second.add_tree("T", "C", source)
    second.adopt_tree("T", "追加知見も使う")
    assert len(first.get("T").snapshot.evidence_items) == 1
    assert len(second.get("T").snapshot.evidence_items) == 2

    path = tmp_path / "second.json"
    second.dump(path)
    copy = tmp_path / "他の保存先" / "copy.json"
    copy.parent.mkdir()
    il.load_tree(path).dump(copy)
    monkeypatch.chdir(copy.parent)
    assert il.load_tree(copy).source_core("T").id == "C"
    assert json.loads(copy.read_text())["nodes"][0]["source_path"] == "../source.json"
    il.tree("replacement", "別のCore").dump(source)
    restored = il.load_tree(copy)
    with pytest.raises(InvalidConnectionError, match="replacement"):
        restored.source_core("T")
    assert restored.get("T").snapshot.evidence_items[-1].finding == "追加知見"


def test_rechecks_across_branches_restore_original_hypothesis_conclusion(tmp_path):
    source = tmp_path / "child.json"
    il.tree("inner", "独立した照合").dump(source)
    tree = il.tree("C", "比較条件")
    tree.add(HypothesisNode(id="group", parent="C", hypothesis="店舗差"))
    tree.add(HypothesisNode(id="old", parent="group", hypothesis="同じ定義", result="初回は一致"))
    tree.add_tree("review", "C", source)
    tree.add_recheck("review", "old")
    tree.update(hypothesis={"id": "old", "result": None})
    path = tmp_path / "parent.json"
    tree.dump(path)
    data = json.loads(path.read_text())
    data["nodes"].reverse()
    path.write_text(json.dumps(data))
    restored = il.load_tree(path)
    assert restored.search("tree", rechecks="old") == [restored.get("review")]
    assert restored.get("review").rechecks[0].conclusion == "初回は一致"
    assert restored.get("old").result is None

    saved_review = next(node for node in data["nodes"] if node["id"] == "review")
    saved_review["rechecks"][0]["target_id"] = "absent"
    path.write_text(json.dumps(data))
    with pytest.raises(KeyError, match="absent"):
        il.load_tree(path)


@pytest.fixture
def linked_paths(tmp_path):
    source = tmp_path / "source.json"
    child = il.tree("child", "出典")
    child.update(core={"add_items": [{"id": "F", "finding": "知見", "node_ids": []}]})
    child.dump(source)
    path = tmp_path / "parent.json"
    tree = il.tree("C", "親")
    tree.add_tree("T", "C", source)
    tree.add(HypothesisNode(id="H", parent="C", hypothesis="仮説"))
    tree.dump(path)
    return path, source


@pytest.mark.parametrize(
    ("command", "args"),
    [
        ("add-recheck", ["H", "T", "--finding", "missing"]),
        ("add-recheck", ["H", "T"]),
        ("add-recheck", ["T", "H"]),
        ("add-recheck", ["H", "H"]),
        ("add-hypothesis", ["H2", "--parent", "T", "--hypothesis", "内部"]),
        ("adopt-tree", ["T", "--reason", " "]),
    ],
)
def test_invalid_operations_preserve_parent_and_source(linked_paths, command, args, capsys):
    path, source = linked_paths
    before = path.read_bytes(), source.read_bytes()
    assert main(["tree", command, str(path), *args]) == 1
    output = capsys.readouterr()
    assert output.err and not output.out
    assert (path.read_bytes(), source.read_bytes()) == before


def test_refuses_self_source_and_readoption(linked_paths):
    path, source = linked_paths
    alias = path.with_name("alias.json")
    alias.symlink_to(path)
    before = path.read_bytes()
    assert main(["tree", "add-tree", str(path), "self", "--core", "--source", str(alias)]) == 1
    assert path.read_bytes() == before
    tree = il.load_tree(path)
    tree.adopt_tree("T", "最初の判断")
    with pytest.raises(ValueError, match="already"):
        tree.adopt_tree("T", "新しい判断")
    assert tree.get("T").adoption_reason == "最初の判断"
    source.rename(source.with_suffix(".old"))
    source.symlink_to(path)
    assert main(["tree", "adopt-tree", str(path), "T", "--reason", "元が親に変わった"]) == 1
    assert path.read_bytes() == before


def test_failed_snapshot_write_and_concurrent_recheck_adoption(linked_paths, monkeypatch):
    path, source = linked_paths
    before = path.read_bytes()
    source_bytes = source.read_bytes()
    recheck = ["tree", "add-recheck", str(path), "H", "T", "--finding", "F"]
    adopt = ["tree", "adopt-tree", str(path), "T", "--reason", "適用可能"]

    def fail_replace(self, target):
        raise OSError("write failed")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", fail_replace)
        assert main(recheck) == 1
    assert path.read_bytes() == before

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(main, [recheck, adopt])) == [0, 0]
    restored = il.load_tree(path)
    assert restored.get("T").status == "adopted"
    assert restored.get("H").rechecks[0].conclusion == "知見"
    assert source.read_bytes() == source_bytes
