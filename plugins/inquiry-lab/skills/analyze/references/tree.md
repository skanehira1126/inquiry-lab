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

- **調査を任せる。** 子は割当 run に詳細を残し、担当する調査に状態・結果・run への参照を記す。仮説の担当者が各調査を照合し、仮説の結論と状態を更新する。
- **仮説ごと任せる。** 子はその仮説の直下の調査を進め、結果をまとめて仮説の結論と状態まで更新する。独立した仮説は並行して別の子に任せられる。
- **独立した分析を任せる。** 子に問い、利用条件、子の分析先と tree を渡す。子が自分の Core・run・履歴・レポートを管理し、結論と適用条件を Core の知見に記す。親は [TreeNode の採用と再検証](#独立した分析の採用と再検証) に従って、自分の分析で使う範囲を決める。
- **実装や検証を頼む。** 親は作業に必要な条件を渡し、関連する枝があれば tree の絶対パスと仮説 ID を添える。子はその条件で作成・検証した成果物を返す。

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

### 担当を記録する

全体進行担当は `--core`、仮説の担当者は `--hypothesis ID`、一つの調査を任された子は `--hypothesis ID --research 調査ID` を使う。調査は指定した仮説の直下に限る。単独で全体を進める場合は `--core` で全体を見渡せる。

Codex ではセッションの作業ディレクトリを基準に、親は `.inquiry-lab/<セッションID>.json`、子は `.inquiry-lab/<子のスレッドID>.json` に自分の state を作る。分析先が別なら `--tree` に絶対パスを渡す。以下は作業ディレクトリが分析先の場合。

```bash
# 全体進行担当が自分のセッションで実行
inquiry-lab state start ".inquiry-lab/${CODEX_SESSION_ID:?}.json" --tree tree.json --core

# R1 を任された子が自分のスレッドで実行
inquiry-lab state start ".inquiry-lab/${CODEX_THREAD_ID:?}.json" --tree tree.json --hypothesis H1 --research R1
```

仮説ごと任された子は `--research` を省く。独立した分析を任された子は自分のスレッドIDと自分の tree で `--core` を使う。実装だけの依頼では登録しない。
`start` の返す絶対パスを依頼や作業記録に残す。既存の担当を再開するときは `start` を繰り返さず、`state show STATE` で tree と担当を照合する。

IDが取得できない場合、指定場所に書き込めない場合や hook を使わない場合は、作業者ごとに別の保存先（例 `agents/A/state.json`）を選び、以下の復元と返却の確認を手動で行う。
`--tree` の相対パスは実行ディレクトリ基準、state に保存された相対パスは state の親ディレクトリ基準で解決する。

### 再開時に実行状況を照合する

再開・compaction 後は `state show STATE` を読む。親の SessionStart hook は `resume`・`compact` で登録済みの担当、実行中・停止中の調査ID（状態ごとに最大10件と残数）、tree と同じ場所にある履歴の最新ファイル名を補足する。子の再開時や、hook の出力がない場合も次の確認を行う。

- **全体進行担当**は Core の状態・知見を読み、`tree search TREE --type hypothesis` と `tree search TREE --type tree` で仮説と独立分析の採用状況を確認する。state がなければ `tree details TREE CORE_ID` で Core を読む。
- **仮説・調査の担当者**は担当仮説（再検証は `hypothesis.rechecks`）、直下の調査と独立分析（`tree_nodes`）、指定した調査ID（`research_id`）を照合する。仮説単位の表示は `tree status TREE HYPOTHESIS_ID` からも得られる。`tree ancestors TREE HYPOTHESIS_ID --json` で親の状態と制約を確認する。
- **実行状況**は以下で確認する。仮説の担当者は `--descendants-of H1` などで配下に絞り、一件の調査の担当者は `state show` の該当調査だけを見る。通常の検索では見送った枝は隠れるが、そこに処理が残る場合もある。

```bash
inquiry-lab tree search tree.json --type research --status Running --include-pruned-branch --json
inquiry-lab tree search tree.json --type research --status Blocked --include-pruned-branch --json
```

再投入の前に、調査の `references` から実行ID・ログ・出力を辿り、現在も稼働中か、終了済みか、停止理由が解消したかを確かめる。見送った枝は再開の要否を別途判断する。全体進行担当は[各runと共有履歴を照合する](history-recording.md#共有treeで任せた試行の記録)。

## 調査を進める

調査に着手したら `Active` にし、実行 ID・ログ・成果物を run に残す。実行を待つ場合は `Running` と進捗、完了時は `Done` と結果、進められない場合は `Blocked` と理由を記し、それぞれ run への参照を残す。仮説全体を保留するかは仮説の担当者が判断する。

```bash
inquiry-lab tree update tree.json hypothesis H1 --status Active
inquiry-lab tree update tree.json research R1 --status Active
inquiry-lab tree update tree.json research R1 --status Blocked --result '春の実績は到着待ち' --add-reference winter runs/001/result.md
```

## 担当の切り替えと終了

同じ tree 内で担当を切り替えるときは `state update STATE --hypothesis H2` などで新しい担当範囲を指定する。`--research` を省くと以前の調査指定は解除される。指定に失敗したら元の担当が残る。中断時には state を残す。

共有 tree の子は、返却時に state の絶対パスを親に渡し、終了確認まで残す。SubagentStop hook は、指定した調査、または担当仮説の直下で着手した調査について、状態・結果・参照が不足していれば一度だけ記録の確認を求める。参照先の内容や結論の妥当性は担当者が確認する。未実施の結果は補わない。

返却を受けた親は担当と記録を照合し、担当が完了した子の state だけを `inquiry-lab state finish STATE` で削除する。全体進行担当は自分の分析先の Core と共有履歴を更新する。自分の担当も終わったら、自分の state を同じ手順で削除する。
