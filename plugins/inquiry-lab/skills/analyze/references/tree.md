# 作業者の現在地と共有 tree

一つの分析の目的を Core に置く。親の問いへの説明候補は HypothesisNode とし、同じ tree で根拠を突き合わせる。
独立して結論と適用条件を返せる問いは別の分析の Core に置き、親にはその分析を指す TreeNode を登録する。

```bash
inquiry-lab tree init tree.json --core-id C --goal '店舗の需要予測が外れる条件を調べる'
inquiry-lab tree add-hypothesis tree.json H1 --core --hypothesis '冬は誤差が大きい' --constraint '同じ店舗群で比較する'
inquiry-lab tree add-research tree.json R1 --parent H1 --question '冬と春の誤差はどう違うか'
```

## 委任の単位

仮説や調査を任せる親は、担当ノードを登録してから、共有 tree の絶対パス、担当仮説 ID、依頼文書、割当 run の場所を子に渡す。調査を任せるときは、その調査 ID も渡す。

- **調査を任せる。** たとえば `H1` の調査 `R1` を任された子は、割当 run に比較の詳細を残し、`R1` に状態・結果・run への参照を記す。仮説の担当者が各調査の結果を照合し、`H1` の結論と状態を更新する。
- **仮説ごと任せる。** 子はその仮説の直下の調査を進め、結果をまとめて仮説の結論と状態まで更新する。独立した仮説は並行して別の子に任せられる。
- **独立した分析を任せる。** 子に問い、利用条件、子の分析先と tree を渡す。子が自分の Core・run・履歴・レポートを管理し、結論と適用条件を Core の知見に記す。親は [TreeNode の採用と再検証](#独立した分析の採用と再検証) に従って、自分の分析で使う範囲を決める。
- **実装や検証を頼む。** 親は作業に必要な条件を伝え、関連する枝があれば tree の絶対パスと仮説 ID を添える。たとえば分析先が `/work/demand` なら、集計コードを頼まれた子は `inquiry-lab tree status /work/demand/tree.json H1` で「同じ店舗群で比較する」という条件を確認し、コードとテスト結果を依頼元に返す。

単独で進める場合は、自分で調査と仮説の両方を更新する。

## 独立した分析の採用と再検証

たとえば、店舗間で売上を比較するために、集計仕様を調べる分析を独立させる。委譲先には既存の `tree init` で Core を用意する。
過去の分析を使う場合は、その tree JSON を直接 `--source` に指定する。登録時の相対パスはコマンドの作業ディレクトリ基準で、保存時に親の JSON から辿れるパスに変換される。

```bash
inquiry-lab tree init definitions.json --core-id C-def --goal '店舗間で売上を比較できる期間を特定する'
inquiry-lab tree add-tree tree.json T1 --core --source definitions.json
inquiry-lab tree details tree.json T1 --source
```

Core 直下には `--core`、ある仮説の前提には `--parent 仮説ID` を使う。親の地図には一件の葉が現れる。
`details TREE T1` で親の記録を読み、`--source` を付けると出典の現在の Core と根拠ノードの ID を読める。個別の調査や run は出典の tree から辿る。

たとえば子の知見 `F1` が「A店とB店では4月以降の売上を同じ定義で比較できる」とする。7月のシステム更新後にも使えるかを確かめるには、同じ親の下に検証用の仮説を置く。

```bash
inquiry-lab tree add-hypothesis tree.json H-check --core --hypothesis '7月の更新後も両店の集計定義が一致する'
inquiry-lab tree add-recheck tree.json H-check T1 --finding F1
inquiry-lab tree add-research tree.json R-check --parent H-check --question '更新後の返品を両店がどう集計したか'
```

検証する側・される側には仮説と TreeNode を使える。仮説の結論を調べるときは `add-recheck TREE 検証側ID 対象仮説ID` とする。
参照にはその時点の結論の本文が残る。同じ tree 内なら別の枝からも参照できる。`tree search TREE --rechecks 対象ID` で、その結論を問い直した枝を探せる。

照合で7月から返品の扱いが変わったと分かった場合は、検証の結論と親の採用範囲を次のように記録する。

```bash
inquiry-lab tree update tree.json hypothesis H-check --status Fixed --result '7月からB店だけ返品の扱いが変わった'
inquiry-lab tree adopt-tree tree.json T1 --reason 'A店・B店の4〜6月の比較に適用する'
inquiry-lab tree update tree.json core --add-evidence comparison '4〜6月の売上を両店で比較する' T1 H-check
```

登録だけの TreeNode は `linked`。初めてその知見を再検証すると、Core の目的・状態・全知見の ID と本文を親に保存し、`candidate` になる。
採用時はその候補を使う。直接採用する場合は採用時点の Core を保存する。`adopted` は親が採用理由を記録したことを示す。
採用後も別の枝で結論を再検証できる。出典の更新版を使うときは同じ親に新しい TreeNode を置き、どの版を使った判断かをノード ID で辿れるようにする。

## 着手と再開

仮説・調査の担当者は着手時に自分の保存先を決め、`state start` で担当を記録する。並行する作業者には別々のパスを使う。
以下は分析先から実行する例。再開や引き継ぎに使えるよう、コマンドが返す state の絶対パスを依頼や作業記録に残す。

```bash
inquiry-lab state start agents/A/state.json --tree tree.json --hypothesis H1
inquiry-lab state show agents/A/state.json
```

state の中身は共有 tree の参照先と担当仮説 ID の2項目。調査を分担する作業者も同じ仮説 ID を使い、自分の調査 ID は依頼で確認する。

```json
{
  "tree_path": "../../tree.json",
  "hypothesis_id": "H1"
}
```

`start` は指定した tree に仮説が存在することを検証し、親ディレクトリと新しい state を作る。
既存の保存先を指定するとエラーになる。保存時の相対参照は state ファイルの親ディレクトリを基準とする。
再開時や compaction 後、現在地が必要になったら `state show STATE` を実行する。全体進行担当は
`tree details TREE CORE_ID` で全体状態を、`tree search TREE --type hypothesis` で各仮説の状態を確認できる。
検索は `Pruned` の仮説とその子孫を除く。見送った枝を再検討するときは `--include-pruned-branch` を付ける。

`show` は最新の tree を読み、tree の絶対パス、Core の ID と目的、担当仮説の全項目、直下の全調査を JSON で返す。
担当仮説からの再検証参照は `hypothesis.rechecks`、直下で参照する独立分析は `tree_nodes` に現れる。該当がある項目だけを追加する。
調査の問い・状態・結果・参照先は全文を表示する。調査がなければ空配列、未回答の結果は `null`。
仮説 ID が分かっているときは `tree status TREE ID` からも同じ内容を取得できる。
担当を再開するときは `tree ancestors TREE HYPOTHESIS_ID --json` で親仮説の状態・制約と Core の状態を照合し、次の調査に進むか判断する。

## 調査を進める

調査の停止理由は該当する調査の結果に記し、仮説全体を保留するかは仮説の担当者が判断する。
実行 ID・ログ・成果物を run に残し、調査の `references` に参照先を記す。実行中の調査は原本で稼働や出力を確認する。

```bash
inquiry-lab tree update tree.json hypothesis H1 --status Active
inquiry-lab tree update tree.json research R1 --status Blocked --result '春の実績は到着待ち' --add-reference winter runs/001/result.md
```

## 担当の切り替えと終了

同じ作業者が別の枝を引き受けたら、同じ tree 内の既存の仮説を指定して担当を切り替える。
指定に失敗した場合は元の担当が残る。作業を中断するときは state を残す。
作業を終えたら結果と参照先を tree・run に記録してから、自分の state を削除する。

```bash
inquiry-lab tree add-hypothesis tree.json H2 --core --hypothesis '欠品の翌日は誤差が大きい'
inquiry-lab state update agents/A/state.json --hypothesis H2
inquiry-lab state finish agents/A/state.json
```

`finish` は指定した作業者の state ファイルを削除する。全体進行担当は各枝の結論と根拠を照合し、Core の知見と全体状態、共有履歴、統合レポートを更新する。
