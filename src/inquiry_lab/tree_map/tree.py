from collections import defaultdict
from collections import deque
from itertools import chain
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from typing import get_args

from filelock import FileLock

from inquiry_lab.exceptions import DuplicateNodeIdError
from inquiry_lab.exceptions import InvalidConnectionError
from inquiry_lab.exceptions import InvalidSearchFilterError
from inquiry_lab.exceptions import NodeNotFoundError
from inquiry_lab.exceptions import NodeTypeError
from inquiry_lab.exceptions import ParentNotFoundError
from inquiry_lab.tree_map.node import BasicNodes
from inquiry_lab.tree_map.node import CoreChanges
from inquiry_lab.tree_map.node import CoreNode
from inquiry_lab.tree_map.node import CoreSnapshot
from inquiry_lab.tree_map.node import HypothesisNode
from inquiry_lab.tree_map.node import HypothesisStatus
from inquiry_lab.tree_map.node import Recheck
from inquiry_lab.tree_map.node import ResearchNode
from inquiry_lab.tree_map.node import ResearchStatus
from inquiry_lab.tree_map.node import TreeHypothesisChange
from inquiry_lab.tree_map.node import TreeNode
from inquiry_lab.tree_map.node import TreeResearchChange
from inquiry_lab.tree_map.node import TreeStatus
from inquiry_lab.tree_map.serialization import TreeWriter
from inquiry_lab.tree_map.serialization import read_tree_records


def tree_lock(path: Path) -> FileLock:
    # dump replaces the tree inode; all writers lock the same stable sibling.
    if not path.parent.is_dir():
        raise FileNotFoundError(f"Missing tree directory: {path.parent}")
    return FileLock(path.with_name(f".{path.name}.lock"))


SearchType = Literal["hypothesis", "research", "tree"]
_SEARCH_STATUSES = {
    "hypothesis": get_args(HypothesisStatus),
    "research": get_args(ResearchStatus),
    "tree": get_args(TreeStatus),
}


class InquiryTree:
    def __init__(self, core_node: CoreNode):
        self._nodes: dict[str, CoreNode | BasicNodes] = {}
        self._file_path: Path | None = None
        self.core_id = core_node.id

        self._nodes[core_node.id] = core_node

    @property
    def core(self) -> CoreNode:
        node = self.get(self.core_id)
        if not isinstance(node, CoreNode):
            raise NodeTypeError(f"Node {self.core_id!r} must be CoreNode.")
        return node

    def add(self, node: BasicNodes):
        if isinstance(node, TreeNode):
            node = node.model_copy(update={"source_path": node.source_path.resolve()})
        self._validate_rechecks(node)
        self._attach(node)

    def _attach(self, node: BasicNodes) -> None:
        if node.id in self._nodes:
            raise DuplicateNodeIdError(f"Node ID {node.id!r} is already in use.")
        if node.parent not in self._nodes:
            raise ParentNotFoundError(
                f"Cannot add {node.id!r}: parent {node.parent!r} was not found."
            )

        parent_node = self.get(node.parent)
        if isinstance(parent_node, ResearchNode | TreeNode):
            raise InvalidConnectionError(
                f"Cannot add {node.id!r} under {parent_node.node_type} node {parent_node.id!r}: "
                f"{parent_node.node_type} nodes cannot have children."
            )
        if isinstance(parent_node, CoreNode) and isinstance(node, ResearchNode):
            raise InvalidConnectionError(
                f"Cannot add research node {node.id!r} under core {parent_node.id!r}: "
                "research nodes require a hypothesis parent."
            )

        if isinstance(node, TreeNode) and node.source_path == self._file_path:
            raise InvalidConnectionError("A tree cannot reference itself as a source")
        self._nodes[node.id] = node

    def add_tree(self, node_id: str, parent: str, source: str | Path) -> TreeNode:
        """Link an existing tree. Relative input paths are resolved from the current directory."""
        path = Path(source).resolve(strict=True)
        core = self._read_source_core(path)
        node = TreeNode(
            id=node_id, parent=parent, source_path=path, source_core_id=core.id, goal=core.goal
        )
        self._attach(node)
        return node

    def _read_source_core(self, path: Path) -> CoreNode:
        if (
            self._file_path is not None
            and self._file_path.exists()
            and path.samefile(self._file_path)
        ):
            raise InvalidConnectionError("A tree cannot reference itself as a source")
        return load_tree(path).core

    def _tree_node(self, node_id: str) -> TreeNode:
        node = self.get(node_id)
        if not isinstance(node, TreeNode):
            raise NodeTypeError(f"Node {node_id!r} must be TreeNode.")
        return node

    def source_core(self, node_id: str) -> CoreNode:
        """Read the current source Core without changing the parent's saved decision."""
        node = self._tree_node(node_id)
        core = self._read_source_core(node.source_path)
        if core.id != node.source_core_id:
            raise InvalidConnectionError(
                f"Expected source Core {node.source_core_id!r} at {node.source_path}, "
                f"found {core.id!r}"
            )
        return core

    def _snapshot(self, node: TreeNode) -> CoreSnapshot:
        return node.snapshot or CoreSnapshot.from_core(self.source_core(node.id))

    def adopt_tree(self, node_id: str, reason: str) -> TreeNode:
        """Adopt the reviewed candidate, or capture the current Core on first use."""
        node = self._tree_node(node_id)
        if node.adoption_reason is not None:
            raise ValueError(f"Tree node {node_id!r} has already been adopted")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("An adoption reason must be nonempty")
        adopted = node.model_copy(
            update={"snapshot": self._snapshot(node), "adoption_reason": reason}
        )
        self._nodes[node_id] = adopted
        return adopted

    def _recheck_node(self, node_id: str) -> HypothesisNode | TreeNode:
        node = self.get(node_id)
        if not isinstance(node, HypothesisNode | TreeNode):
            raise NodeTypeError(f"Node {node_id!r} must be HypothesisNode or TreeNode.")
        return node

    def _recheck_target(
        self, reviewer_id: str, target_id: str, finding_id: str | None
    ) -> HypothesisNode | TreeNode:
        if reviewer_id == target_id:
            raise InvalidConnectionError("A node cannot recheck itself")
        target = self._recheck_node(target_id)
        if isinstance(target, TreeNode) and finding_id is None:
            raise InvalidConnectionError(
                f"Rechecking tree node {target_id!r} requires a finding ID"
            )
        if isinstance(target, HypothesisNode) and finding_id is not None:
            raise InvalidConnectionError(
                f"Rechecking hypothesis {target_id!r} accepts only its node ID"
            )
        return target

    def add_recheck(self, node_id: str, target_id: str, finding_id: str | None = None) -> None:
        """Record the target conclusion as it was when this recheck started."""
        reviewer = self._recheck_node(node_id)
        target = self._recheck_target(node_id, target_id, finding_id)
        candidate = None
        if isinstance(target, TreeNode):
            assert finding_id is not None
            snapshot = self._snapshot(target)
            link = Recheck(
                target_id=target_id,
                finding_id=finding_id,
                conclusion=snapshot.finding_text(finding_id),
            )
            if target.snapshot is None:
                candidate = target.model_copy(update={"snapshot": snapshot})
        else:
            if target.result is None or not target.result.strip():
                raise ValueError(f"Hypothesis {target_id!r} has no conclusion to recheck")
            link = Recheck(target_id=target_id, conclusion=target.result)
        if link not in reviewer.rechecks:
            links = (*reviewer.rechecks, link)
            if isinstance(reviewer, TreeNode):
                self._nodes[node_id] = reviewer.model_copy(update={"rechecks": links})
            else:
                reviewer.rechecks = links
        if candidate is not None:
            self._nodes[target_id] = candidate

    def _validate_rechecks(self, node: BasicNodes) -> None:
        if isinstance(node, ResearchNode):
            return
        for link in node.rechecks:
            target = self._recheck_target(node.id, link.target_id, link.finding_id)
            # Hypothesis results are editable. Only pinned Core findings can be compared here.
            if isinstance(target, TreeNode):
                assert link.finding_id is not None
                if (
                    target.snapshot is None
                    or target.snapshot.finding_text(link.finding_id) != link.conclusion
                ):
                    raise InvalidConnectionError(
                        f"Recheck on {node.id!r} does not match the snapshot of {target.id!r}"
                    )

    def get(self, node_id: str) -> CoreNode | BasicNodes:
        try:
            return self._nodes[node_id]
        except KeyError as error:
            raise NodeNotFoundError(node_id) from error

    def update(
        self,
        core: CoreChanges | None = None,
        hypothesis: TreeHypothesisChange | None = None,
        research: TreeResearchChange | None = None,
    ):
        if core is not None:
            for evidence in core.get("add_items", []):
                for node_id in evidence.get("node_ids", []):
                    self.get(node_id)
            self.core.update(core)

        if hypothesis is not None:
            self.get_hypothesis(hypothesis["id"]).update(hypothesis)

        if research is not None:
            node_id = research["id"]
            research_node = self.get(node_id)
            if isinstance(research_node, ResearchNode):
                research_node.update(research)
            else:
                raise NodeTypeError(f"Node {node_id!r} must be ResearchNode.")

    def search(
        self,
        node_type: SearchType | None,
        status: str | None = None,
        *,
        children_of: str | None = None,
        descendants_of: str | None = None,
        include_pruned_branch: bool = False,
        rechecks: str | None = None,
    ) -> list[BasicNodes]:
        if node_type is not None and node_type not in _SEARCH_STATUSES:
            raise InvalidSearchFilterError(f"Unknown search node type: {node_type}")
        valid_status = (
            _SEARCH_STATUSES[node_type]
            if node_type is not None
            else tuple(chain.from_iterable(_SEARCH_STATUSES.values()))
        )
        if status is not None and status not in valid_status:
            choices = ", ".join(dict.fromkeys(valid_status))
            raise InvalidSearchFilterError(
                f"Invalid status {status!r}. Expected one of: {choices}"
            )

        if children_of is not None and descendants_of is not None:
            raise InvalidSearchFilterError("children_of and descendants_of are mutually exclusive")
        if children_of is not None:
            candidates = self.children_of(children_of)
        elif descendants_of is not None:
            candidates = self.descendants_of(descendants_of)
        else:
            candidates = [n for n in self._nodes.values() if not isinstance(n, CoreNode)]
        if rechecks is not None:
            self._recheck_node(rechecks)
            candidates = [
                node
                for node in candidates
                if isinstance(node, HypothesisNode | TreeNode)
                and any(link.target_id == rechecks for link in node.rechecks)
            ]
        excluded = set() if include_pruned_branch else self._pruned_branch_ids()
        return [
            n
            for n in candidates
            if n.id not in excluded
            and (node_type is None or n.node_type == node_type)
            and (status is None or n.status == status)
        ]

    def _pruned_branch_ids(self) -> set[str]:
        pruned = set()
        # Parents are registered first, even when loading nodes from disk.
        for node in self._nodes.values():
            if isinstance(node, CoreNode):
                continue
            if node.status == "Pruned" or node.parent in pruned:
                pruned.add(node.id)
        return pruned

    def children_of(self, node_id: str) -> list[BasicNodes]:
        node = self.get(node_id)
        return [
            n for n in self._nodes.values() if not isinstance(n, CoreNode) and n.parent == node.id
        ]

    def descendants_of(self, node_id: str) -> list[BasicNodes]:
        reached = {self.get(node_id).id}
        descendants = []
        # add() registers parents before their children, including when loading a saved tree.
        for node in self._nodes.values():
            if not isinstance(node, CoreNode) and node.parent in reached:
                reached.add(node.id)
                descendants.append(node)
        return descendants

    def ancestors_of(self, node_id: str) -> list[CoreNode | BasicNodes]:
        node = self.get(node_id)

        ancestors = []
        while not isinstance(node, CoreNode):
            node = self.get(node.parent)
            ancestors.append(node)
        return ancestors

    def get_hypothesis(self, hypothesis_id: str) -> HypothesisNode:
        node = self.get(hypothesis_id)
        if not isinstance(node, HypothesisNode):
            raise NodeTypeError(f"Node {hypothesis_id!r} must be HypothesisNode.")
        return node

    def status(self, file_path: str | Path, hypothesis_id: str) -> dict:
        hypothesis = self.get_hypothesis(hypothesis_id)
        children = self.children_of(hypothesis.id)
        view = {
            "tree_path": str(Path(file_path).resolve()),
            "core": {"id": self.core.id, "goal": self.core.goal},
            "hypothesis": hypothesis.model_dump(mode="json"),
            "research_nodes": [
                node.model_dump(mode="json", exclude={"parent"})
                for node in children
                if isinstance(node, ResearchNode)
            ],
        }
        tree_nodes = [
            node.model_dump(mode="json") for node in children if isinstance(node, TreeNode)
        ]
        if tree_nodes:
            view["tree_nodes"] = tree_nodes
        return view

    def dump(self, file_path: str | Path) -> None:
        """Atomically save the tree."""
        destination = Path(file_path).resolve()
        with tree_lock(destination):
            self._dump_locked(destination)

    def _dump_locked(self, destination: Path) -> None:
        if destination.exists() and not destination.is_file():
            raise OSError(f"Expected a regular file: {destination}")

        output = TreeWriter(self, mode="json", destination=destination).dump()
        with TemporaryDirectory(dir=destination.parent, prefix=".tree-") as temporary:
            staged = Path(temporary) / "tree.json"
            with staged.open("w", encoding="utf-8") as stream:
                json.dump(output, stream)
            if destination.is_file():
                staged.chmod(destination.stat().st_mode & 0o777)
            staged.replace(destination)
        self._file_path = destination

    def dump_dict(self):
        writer = TreeWriter(self, mode="python", destination=self._file_path)
        output = writer.dump()

        return output


def load_tree(file_path: str | Path) -> InquiryTree:
    path = Path(file_path).resolve()
    core, nodes = read_tree_records(path)
    tree = InquiryTree(core)
    tree._file_path = path
    children = defaultdict(list)
    known_ids = {core.id}
    for node in nodes:
        if node.id in known_ids:
            raise DuplicateNodeIdError(f"Node ID {node.id!r} is already in use.")
        known_ids.add(node.id)
        children[node.parent].append(node)

    queue = deque([core.id])
    while queue:
        for child in children.pop(queue.popleft(), []):
            tree._attach(child)
            queue.append(child.id)
    if children:
        if missing := children.keys() - known_ids:
            raise ParentNotFoundError(f"Missing parent IDs: {sorted(missing)}")
        unreachable = [node.id for group in children.values() for node in group]
        raise InvalidConnectionError(f"Nodes unreachable from Core: {unreachable}")

    # Cross-branch targets can occur later in the saved file or at a deeper level.
    for node in nodes:
        tree._validate_rechecks(node)
    return tree
