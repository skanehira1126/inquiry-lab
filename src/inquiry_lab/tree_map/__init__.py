from inquiry_lab.tree_map.node import CoreNode
from inquiry_lab.tree_map.node import HypothesisNode
from inquiry_lab.tree_map.node import ResearchNode
from inquiry_lab.tree_map.node import TreeNode
from inquiry_lab.tree_map.tree import InquiryTree
from inquiry_lab.tree_map.tree import load_tree as load_tree


__all__ = ["CoreNode", "HypothesisNode", "ResearchNode", "TreeNode"]


def tree(core_id: str, goal: str) -> InquiryTree:
    return InquiryTree(CoreNode(id=core_id, goal=goal))
