import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

import inquiry_lab as il
from inquiry_lab.cli import main
from inquiry_lab.tree_map import HypothesisNode
from inquiry_lab.tree_map import ResearchNode


PLUGIN = Path(__file__).resolve().parents[1] / "plugins/inquiry-lab"
pytestmark = pytest.mark.skipif(os.name != "posix", reason="plugin uses POSIX shell commands")


def run_hook(cwd, event, **fields):
    hooks = json.loads((PLUGIN / "hooks/hooks.json").read_text())["hooks"]
    commands = [
        hook["command"]
        for group in hooks[event]
        if re.search(group.get("matcher", ".*"), fields.get("source", ""))
        for hook in group["hooks"]
    ]
    env = {
        **os.environ,
        "PLUGIN_ROOT": str(PLUGIN),
        "PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]]),
    }
    payload = {"hook_event_name": event, "cwd": str(cwd), "session_id": "parent", **fields}
    responses = []
    for command in commands:
        result = subprocess.run(
            ["/bin/sh", "-c", command],
            input=json.dumps(payload),
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
        assert not result.stderr
        if result.stdout:
            responses.append(json.loads(result.stdout))
    return responses


@pytest.fixture
def analysis(tmp_path):
    workspace = tmp_path / "売上 分析"
    path = workspace / "tree.json"
    assert main(["init", str(workspace), "--title", "店舗比較"]) == 0
    tree = il.tree("C", "店舗比較")
    for hypothesis, parent in (("H1", "C"), ("H2", "H1"), ("H3", "C")):
        tree.add(HypothesisNode(id=hypothesis, parent=parent, hypothesis="非公開の仮説"))
    for research, parent in (("R1", "H1"), ("R2", "H2"), ("R3", "H3"), ("R4", "H1")):
        tree.add(ResearchNode(id=research, parent=parent, question="非公開の調査"))
    tree.dump(path)
    return path


def update_research(tree, node, *flags):
    assert main(["tree", "update", str(tree), "research", node, *flags]) == 0


def register(cwd, worker, tree, *assignment):
    state = cwd / ".inquiry-lab" / f"{worker}.json"
    assert main(["state", "start", str(state), "--tree", str(tree), *assignment]) == 0
    return state


def test_resume_and_compact_restore_current_scope_and_open_work(analysis, tmp_path):
    tree = str(analysis)
    state = register(tmp_path, "parent", analysis, "--core")
    assert main(["tree", "update", tree, "hypothesis", "H2", "--status", "Pruned"]) == 0
    for node, status in (("R2", "Running"), ("R3", "Blocked"), ("R1", "Done")):
        update_research(tree, node, "--status", status)
    sample = PLUGIN.parents[1] / "docs/examples/history/000001.json"
    assert (
        main(["history", "record", "--workspace", str(analysis.parent), "--input", str(sample)])
        == 0
    )
    before = analysis.read_bytes()
    [response] = run_hook(tmp_path, "SessionStart", source="resume")
    output = response["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    context = output["additionalContext"]
    assert "Core C" in context and "000001.json" in context
    assert "Running" in context and "R2" in context
    assert "Blocked" in context and "R3" in context
    assert "R1" not in context and "非公開" not in context
    assert analysis.read_bytes() == before

    assert main(["state", "update", str(state), "--hypothesis", "H1"]) == 0
    [response] = run_hook(tmp_path, "SessionStart", source="compact")
    context = response["hookSpecificOutput"]["additionalContext"]
    assert "H1" in context and "R2" in context and "R3" not in context
    assert main(["state", "finish", str(state)]) == 0
    assert not run_hook(tmp_path, "SessionStart", source="compact")


def test_stop_checks_only_child_assignment_and_continues_at_most_once(analysis, tmp_path):
    register(tmp_path, "parent", analysis, "--hypothesis", "H1")
    register(tmp_path, "child", analysis, "--hypothesis", "H1", "--research", "R1")
    for node in ("R1", "R4"):
        update_research(analysis, node, "--status", "Active")
    event = {"agent_id": "child", "stop_hook_active": False}
    [response] = run_hook(tmp_path, "SubagentStop", **event)
    assert response["decision"] == "block"
    assert "R1" in response["reason"] and "R4" not in response["reason"]
    assert not run_hook(tmp_path, "SubagentStop", agent_id="child", stop_hook_active=True)
    assert not run_hook(tmp_path, "SubagentStop", agent_id="sibling", stop_hook_active=False)

    update_research(
        analysis,
        "R1",
        "--status",
        "Blocked",
        "--result",
        "入力待ち",
        "--add-reference",
        "run",
        "runs/001/result.md",
    )
    assert not run_hook(tmp_path, "SubagentStop", **event)


def test_stop_checks_results_and_references_for_started_observations(analysis, tmp_path):
    register(tmp_path, "child", analysis, "--hypothesis", "H1")
    event = {"agent_id": "child", "stop_hook_active": False}
    update_research(analysis, "R1", "--status", "Done", "--result", "結果")
    update_research(analysis, "R4", "--status", "Done", "--add-reference", "run", "r.md")
    [response] = run_hook(tmp_path, "SubagentStop", **event)
    assert "R1" in response["reason"] and "R4" in response["reason"]
    update_research(analysis, "R1", "--add-reference", "run", "runs/001/result.md")
    update_research(analysis, "R4", "--status", "Running", "--result", "処理中")
    assert not run_hook(tmp_path, "SubagentStop", **event)


def test_todo_only_requires_handoff_when_the_research_is_explicitly_assigned(analysis, tmp_path):
    state = register(tmp_path, "child", analysis, "--hypothesis", "H1")
    event = {"agent_id": "child", "stop_hook_active": False}
    assert not run_hook(tmp_path, "SubagentStop", **event)
    assert main(["state", "update", str(state), "--hypothesis", "H1", "--research", "R1"]) == 0
    [response] = run_hook(tmp_path, "SubagentStop", **event)
    assert response["decision"] == "block" and "R1" in response["reason"]
    assert "R4" not in response["reason"]


def test_resume_limits_output_and_keeps_free_text_out_of_instructions(analysis, tmp_path):
    tree = il.load_tree(analysis)
    for index in range(12):
        tree.add(ResearchNode(id=f"job{index}", parent="H1", question="内容", status="Running"))
    tree.add(ResearchNode(id="R\n非公開", parent="H1", question="内容", status="Blocked"))
    tree.dump(analysis)
    state = register(tmp_path, "parent", analysis, "--core")
    [response] = run_hook(tmp_path, "SessionStart", source="compact")
    context = response["hookSpecificOutput"]["additionalContext"]
    assert "job9" in context and "ほか2件" in context and "job10" not in context
    assert "非公開" not in context
    assert main(["state", "update", str(state), "--hypothesis", "H1", "--research", "job5"]) == 0
    [response] = run_hook(tmp_path, "SessionStart", source="compact")
    context = response["hookSpecificOutput"]["additionalContext"]
    assert "job5" in context and "job9" not in context and "Blocked" not in context


def test_missing_or_unreadable_state_never_blocks_an_unrelated_turn(tmp_path):
    assert not run_hook(tmp_path, "SessionStart", source="compact")
    assert not (tmp_path / ".inquiry-lab").exists()
    state = tmp_path / ".inquiry-lab/child.json"
    state.parent.mkdir()
    state.write_text("{")
    [response] = run_hook(tmp_path, "SubagentStop", agent_id="child", stop_hook_active=False)
    assert "systemMessage" in response and "decision" not in response
    assert state.read_text() == "{"
