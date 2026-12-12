"""Restore a registered Codex assignment and check delegated work before handoff."""

import json
from pathlib import Path
import re
import subprocess
import sys


def read_cli(*args):
    result = subprocess.run(
        ["inquiry-lab", *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=5,
        check=True,
    )
    return json.loads(result.stdout)


def display_id(value):
    # Hook messages enter the model's instructions. Leave free-form text in the tree.
    return value if re.fullmatch(r"[\w.-]{1,64}", value) else "（IDは原本を参照）"


def summarize(ids):
    extra = f" ほか{len(ids) - 10}件" if len(ids) > 10 else ""
    return "、".join(display_id(item) for item in ids[:10]) + extra


def resume(state, view):
    tree = Path(view["tree_path"])
    scope = []
    lines = [f"inquiry-lab の再開。担当を inquiry-lab state show {state} で確認する。"]
    if hypothesis := view.get("hypothesis"):
        lines.append(f"担当仮説 {display_id(hypothesis['id'])} ({hypothesis['status']})")
        scope = [f"--descendants-of={hypothesis['id']}"]
    else:
        lines.append(f"全体進行 Core {display_id(view['core']['id'])} ({view['core']['status']})")
    if "research_id" in view:
        lines.append(f"担当調査 {display_id(view['research_id'])}")
        nodes = [n for n in view["research_nodes"] if n["id"] == view["research_id"]]
    else:
        nodes = read_cli(
            "tree",
            "search",
            tree,
            "--type",
            "research",
            *scope,
            "--include-pruned-branch",
            "--json",
        )
    for status in ("Running", "Blocked"):
        ids = [n["id"] for n in nodes if n["status"] == status]
        if ids:
            lines.append(f"{status}（{len(ids)}件） {summarize(ids)}")
    history = tree.parent / "history"
    if history.is_dir() and not history.is_symlink():
        latest = max(
            (
                p.stem
                for p in history.glob("*.json")
                if re.fullmatch(r"[0-9]{6}", p.stem) and not p.is_symlink() and p.is_file()
            ),
            default=None,
        )
        if latest:
            lines.append(f"tree と同じ分析先の最新の履歴ファイル history/{latest}.json")
    lines.append(
        "再実行や終了判断の前に、見送った枝も含めて調査の参照先から実行状況と停止理由を照合する。"
        "担当の run と履歴を確認し、全体進行担当は未記録の判断を反映する。"
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": "\n".join(lines),
        }
    }


def check_handoff(view):
    if "hypothesis" not in view:
        return None
    assigned = view.get("research_id")
    missing = []
    for node in view["research_nodes"]:
        if assigned is not None and node["id"] != assigned:
            continue
        if assigned is None and node["status"] == "Todo":
            continue
        if (
            node["status"] in ("Todo", "Active")
            or not (node["result"] or "").strip()
            or not any(ref["content"].strip() for ref in node["references"])
        ):
            missing.append(node["id"])
    if not missing:
        return None
    return {
        "decision": "block",
        "reason": (
            f"inquiry-lab の担当調査 {summarize(missing)} の記録を確認してください。"
            "各 run に観察結果・解釈・次の判断と理由を残し、"
            "調査に状態・結果と run 参照を記録してください。"
            "実行中は Running と進捗・ログの参照、中断時は Blocked と停止理由を残してください。"
            "未実施の作業を完了扱いにせず、記録できなければ理由を返してください。"
        ),
    }


def handle(event):
    if not isinstance(event, dict):
        return None
    name = event.get("hook_event_name")
    if name == "SessionStart" and event.get("source") in ("resume", "compact"):
        worker = event.get("session_id")
    elif name == "SubagentStop" and event.get("stop_hook_active") is False:
        # SubagentStop.session_id belongs to the parent, even for sibling workers.
        worker = event.get("agent_id")
    else:
        return None
    if not isinstance(worker, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", worker):
        return None
    cwd = Path(event["cwd"])
    if not cwd.is_absolute():
        return None
    state = cwd / ".inquiry-lab" / f"{worker}.json"
    if state.parent.is_symlink() or state.is_symlink() or not state.is_file():
        return None
    view = read_cli("state", "show", state)
    return resume(state.relative_to(cwd), view) if name == "SessionStart" else check_handoff(view)


def main():
    try:
        output = handle(json.load(sys.stdin))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        output = {"systemMessage": "inquiry-lab の CLI、state、tree を確認してください。"}
    if output:
        print(json.dumps(output))


if __name__ == "__main__":
    main()
