# 独立した分析の参照

`inquiry_lab.tree(core_id, goal)` で新しい木を作り、`inquiry_lab.load_tree(path)` で既存の木を復元する。どちらも `InquiryTree` を返す。例では `definitions.json` の Core に知見 `F1` が記録されている。

```python
import inquiry_lab as il
from inquiry_lab.tree_map import HypothesisNode

parent = il.tree("C", "店舗間の売上を比較する")
linked = parent.add_tree("T1", parent.core_id, "definitions.json")
parent.add(HypothesisNode(id="H2", parent="C", hypothesis="7月以降も定義が一致する"))
parent.add_recheck("H2", linked.id, finding_id="F1")
parent.adopt_tree(linked.id, reason="照合した店舗の4〜6月分に使う")
parent.dump("parent.json")
```

- `add_tree(node_id, parent, source)` は出典の現在の Core ID と目的を読み、`TreeNode` を返す。相対入力は呼び出し時の作業ディレクトリ基準。保存した出典パスは親 JSON の位置から解決する。
- `add_recheck(node_id, target_id, finding_id=None)` は検証対象の結論を検証側の `rechecks` に保存する。対象が TreeNode なら知見 ID、仮説ならその時点の `result` を使う。TreeNode の候補版は最初の再検証で確定する。
- `adopt_tree(node_id, reason)` は候補版を採用し、採用後の TreeNode を返す。直接採用するときはこの呼び出しで出典を読む。TreeNode は取得時点の値を保持する。親が現在持つ版は `parent.get("T1").snapshot`、出典の現在の Core は `parent.source_core("T1")` で読める。
- `parent.search(None, rechecks="T1")` で検証側の枝を探せる。`children_of`、`descendants_of`、`ancestors_of` は親の木の中の階層を辿る。

Python の操作はメモリ上の木を更新する。`dump(path)` で JSON へ保存する。複数の作業者が同じファイルに並行して追記する場合は、読み込みから保存までをロックする tree CLI を使う。[委任と採用の手順](../../analyze/references/tree.md)
