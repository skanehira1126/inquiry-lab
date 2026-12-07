import json
import os
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Literal

from pydantic import BaseModel
from pydantic import ValidationError

from inquiry_lab.exceptions import InvalidConnectionError
from inquiry_lab.exceptions import InvalidTreeFormatError
from inquiry_lab.tree_map.node import BasicNodes
from inquiry_lab.tree_map.node import CoreNode
from inquiry_lab.tree_map.node import HypothesisNode
from inquiry_lab.tree_map.node import ResearchNode
from inquiry_lab.tree_map.node import TreeNode


if TYPE_CHECKING:
    from inquiry_lab.tree_map.tree import InquiryTree


class _SavedTree(BaseModel):
    core: CoreNode
    nodes: list[dict]


def read_tree_records(path: Path) -> tuple[CoreNode, list[BasicNodes]]:
    with path.open(encoding="utf-8") as stream:
        source = json.load(stream)
    try:
        saved = _SavedTree.model_validate(source)
    except ValidationError as error:
        raise InvalidTreeFormatError(str(error)) from error

    models = {cls.node_type: cls for cls in (HypothesisNode, ResearchNode, TreeNode)}
    nodes = []
    for index, fields in enumerate(saved.nodes):
        kind = fields.get("type")
        if not isinstance(kind, str) or kind not in models:
            raise InvalidTreeFormatError(f"nodes[{index}].type is unknown: {kind!r}")
        try:
            node = models[kind].model_validate(fields)
        except ValidationError as error:
            raise InvalidTreeFormatError(f"nodes[{index}]: {error}") from error
        if isinstance(node, TreeNode):
            # A saved decision remains readable even if its source is no longer mounted.
            source_path = Path(os.path.abspath(path.parent / node.source_path))
            node = node.model_copy(update={"source_path": source_path})
        nodes.append(node)
    return saved.core, nodes


class TreeWriter:
    def __init__(
        self, tree: "InquiryTree", mode: Literal["python", "json"], destination: Path | None = None
    ):
        self.tree = tree
        self.mode = mode
        self.destination = destination

    def dump(self) -> dict:
        return {"core": self.dump_core(), "nodes": self.dump_nodes()}

    def dump_core(self) -> dict:
        return self.tree.core.model_dump(mode=self.mode)

    def dump_nodes(self) -> list[dict]:
        nodes = []
        for node in self.tree._nodes.values():
            if isinstance(node, CoreNode):
                continue
            record = node.model_dump(mode=self.mode, exclude_computed_fields=True)
            if isinstance(node, TreeNode):
                source = node.source_path
                if self.destination is not None:
                    if source == self.destination:
                        raise InvalidConnectionError("A tree cannot reference itself as a source")
                    try:
                        source = source.relative_to(self.destination.parent, walk_up=True)
                    except ValueError:
                        # A source on another drive needs an absolute path.
                        pass
                record["source_path"] = str(source)
            nodes.append({"type": node.node_type, **record})
        return nodes
