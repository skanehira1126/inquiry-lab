import errno
import json
import signal

import pytest

import inquiry_lab as il
from inquiry_lab.tree_map import CoreNode
from inquiry_lab.tree_map import HypothesisNode
from inquiry_lab.tree_map import ResearchNode
from inquiry_lab.tree_map.tree import InquiryTree


def test_dump_preserves_findings_and_typed_parent_links(tmp_path):
    tree = il.tree("C", "誤差を説明する")
    parent = HypothesisNode(id="a", parent="C", hypothesis="季節差がある")
    refinement = HypothesisNode(
        id="b",
        parent="a",
        hypothesis="冬に偏る",
        constraints=["評価期間をそろえる"],
        status="Pending",
        result="再観測が必要",
    )
    research = ResearchNode(
        id="c",
        parent="b",
        question="冬の誤差は？",
        status="Blocked",
        result="1月の観測が欠けている",
        references=[{"id": "ref1", "content": "runs/001/result.md"}],
    )
    for node in (parent, refinement, research):
        tree.add(node)
    finding = {"id": "F1", "finding": "冬の評価には欠測がある", "node_ids": ["b", "c"]}
    tree.update(core={"status": "stopped", "add_items": [finding]})

    path = tmp_path / "tree.json"
    tree.dump(path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved == tree.dump_dict()
    assert saved["core"] == {
        "id": "C",
        "goal": "誤差を説明する",
        "status": "stopped",
        "evidence_items": [finding],
    }
    records = sorted(saved["nodes"], key=lambda record: record["id"])
    assert [(row["type"], row["parent"]) for row in records] == [
        ("hypothesis", "C"),
        ("hypothesis", "a"),
        ("research", "b"),
    ]
    assert records[0]["result"] is None
    assert records[1]["constraints"] == ["評価期間をそろえる"]
    restored = il.load_tree(path)
    assert restored.get("c") == research
    assert restored.ancestors_of("c") == [refinement, parent, tree.core]


def test_failed_dump_preserves_previous_file(tmp_path):
    resource = pytest.importorskip("resource")
    path = tmp_path / "tree.json"
    tree = InquiryTree(CoreNode(id="C", goal="目的"))
    tree.dump(path)
    previous = path.read_bytes()
    tree.add(HypothesisNode(id="H", parent="C", hypothesis="a" * 4096))

    # Force a real write failure regardless of how the JSON is serialized or buffered.
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    try:
        resource.setrlimit(resource.RLIMIT_FSIZE, (len(previous), limits[1]))
        with pytest.raises(OSError) as error:
            tree.dump(path)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limits)
        signal.signal(signal.SIGXFSZ, handler)

    assert error.value.errno == errno.EFBIG
    assert path.read_bytes() == previous
