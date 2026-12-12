# inquiry-lab 開発ガイド

レビューで発見した問題のレポートは必ず日本語で記載する。

## 目的と現在の範囲

inquiry-labは、分析の進行を支援するCodexプラグインと、分析の問い・試行結果・統合レポートを
記録するワークスペースのテンプレートを展開するPython CLI。
分析にはPython、SQL、Notebookなど任意の実行手段を使える。
コマンドは `inquiry-lab init`、`inquiry-lab run new`、`inquiry-lab history record`、`inquiry-lab history render`、`inquiry-lab data inspect`、`inquiry-lab data values`、`inquiry-lab json inspect`、`inquiry-lab state start / show / update / finish`、`inquiry-lab tree init / status / add-hypothesis / add-research / add-tree / adopt-tree / add-recheck / update / search / details / ancestors`。
利用方法と生成物の構成は [README.md](README.md) を参照する。

現行CLIはテンプレート展開、runの自動採番、試行・判断のJSON記録、作業履歴のMarkdown出力、共有treeの保存・担当範囲の復元を扱う。分析の実行、結果の採用・完了の判定、履歴sequenceの自動採番は管理しない。
`data` はCSV・TSV・Parquetの読み取り専用の基本確認を扱い、EDAの観測範囲・欠損定義・省略の契約を揃える。
`json inspect` はJSONの指定階層の直下を表示する。`--key` はドット区切りと繰り返し指定に対応し、ネストした値は型と件数だけを示す。
Notebook Workbenchにも同等CLIを残せるが、inquiry-labは実行時に依存しない。
`visualize` はPython APIとして、見た目を固定した分析用グラフの描画・保存を扱う。
`visualize.ml.classifier.plot_roc_curve` は2値分類のROC曲線とAUCを保存する。
`visualize.common.plot_histogram` は一般の数値列の分布を保存し、任意の `hue` 列で色分けする。
横軸と配色を共有した群別の箱ひげ図を上部に添える。
`visualize.common.plot_scatter` は2つの数値列の関係を散布図で保存し、任意の `hue` 列で色分けする。
`visualize.common.plot_count` はカテゴリ別件数・群内割合を棒グラフで保存し、未集計なら行数、集計済みなら指定件数列を合計する。
`plot_calibration_curve` は確率の較正曲線と、同じビンのサンプル数を重ねて保存する。
`plugins/inquiry-lab/skills/analyze/` が分析の進行・記録・最終レポートを扱う。
`plugins/inquiry-lab/skills/clarify/` は問いと、何が分かれば十分かを利用者と合意する。目的の相談や、analyze・modelingで目的の解釈や条件の優先順位が決まらない場合に使う。
`plugins/inquiry-lab/skills/proxy-measure-design/` は直接測れない性質を表す指標やラベルを定義し、目的に照らした検証結果と適用範囲をrunで返す。
`plugins/inquiry-lab/skills/modeling/` は予測モデルの新規構築・改善、範囲を指定した設定比較・特徴量設計の入口。
学習・評価と性格把握を出発点に、広い仮説探索と深掘りを繰り返し、事実から全体の見立てを更新する。
`plugins/inquiry-lab/skills/models-understanding/` は構成・性能・入力依存と過去の変更への反応から性格を帰納的に把握し、runで返す。
必要な範囲の誤差分析を使い、次の行動の決定は呼出元が担当する。
`plugins/inquiry-lab/skills/eda/` は表形式・イベントと反復観測・予測準備の見方を組み合わせ、観察結果から次の問いと区切りを判断する。一回分の比較を指定した依頼にも応じる。
`plugins/inquiry-lab/skills/dataset-profile/` は一つのデータセットの基本把握を担い、一件の意味・収録範囲・値の読み方と、必要に応じて項目間・時点間に観測した関連をrunで返す。
`plugins/inquiry-lab/skills/parameter-tuning/`、`plugins/inquiry-lab/skills/feature-design/`、`plugins/inquiry-lab/skills/error-analysis/` は、
設定の比較・選定、特徴量の選択・設計、モデルの誤差診断をそれぞれ扱う。
各Skillの基本手順と終了条件は `SKILL.md`、詳細は `references/`、レポート雛形は `assets/` に置く。
レポート雛形は見出しと最低限の項目に絞り、執筆指示はSkillの出力節または参照文書を正本とする。
分析の入口はanalyzeとmodelingとし、EDAを含む専門Skillの自動選択は無効にする。
`plugins/inquiry-lab/skills/inquiry-lab-api/` は実装時の公開関数の選択・入力条件・呼び出し方を扱い、自動選択を有効にする。
分析方法・終了判断は分析側に残し、APIの詳細と使用例はこのSkillの `references/` に集約する。
プラグインmanifestとリポジトリ用marketplaceで、このSkillを提供する。
段階別Skill、分析レポート自動生成、MCPサーバー、
CLIによる学習・探索の自動実行は未実装。
過去の引き継ぎにある構想を、実装済みの機能や確定した仕様として扱わない。

## 実装の入口と開発方針

- `plugins/inquiry-lab/.codex-plugin/plugin.json`：プラグイン内の `./skills/` を参照する。
- [create-analysis-template](.agents/skills/create-analysis-template/SKILL.md) は、analyze・EDA などの分析手順と雛形を保守するリポジトリ開発用 Skill。
- [create-modeling-template](.agents/skills/create-modeling-template/SKILL.md) は、modeling とモデル系専門 Skill の手順・参照文書・レポート雛形を保守するリポジトリ開発用 Skill。
- `.agents/plugins/marketplace.json`：`source.path: "./plugins/inquiry-lab"` で同プラグインを公開する。
  CLI は利用者が明示的に導入する。Codex の SessionStart hook はプラグインと PATH 上の CLI の版を比較する。
- `plugins/inquiry-lab/hooks/analysis.py` は作業ディレクトリの `.inquiry-lab/` に登録した state を参照する。
  SessionStart は再開・圧縮時に親の調査状況を補い、SubagentStop は子の担当調査の記録漏れを一度だけ確認する。テストは `tests/test_analysis_hooks.py`。
- `src/inquiry_lab/cli.py`：引数解析とCLIハンドラー。
  `argparse` の `set_defaults(func=...)` で登録し、`func(**args)` で呼び出す構成を保つ。
- `src/inquiry_lab/tree_map/cli.py`：tree JSON のノード追加・更新と再検証参照の登録。filelock で CLI 間の読み込みから保存までを直列化し、候補版と再検証参照を同じ書き込みで保存する。テストは `tests/test_tree_cli.py`。
  TreeNode は独立分析を指す葉。最初の再検証または採用で出典 Core の知見を固定する。仮説の result を再検証する場合も当時の本文を保存する。テストは `tests/test_linked_trees.py`。
  search・details・ancestors は親の木を読み、`details --source` は出典の現在の Core を読む。検索範囲・出力のテストは `tests/test_tree_search.py`。
- `src/inquiry_lab/history.py`：履歴JSONの検査・保存と、短い `作業履歴.md`・各ループの詳細 `history/NNNNNN.md` の生成。
- `src/inquiry_lab/data.py`：単一ファイルの基本確認と値の全件集計。PyArrowでParquetを読み、CSV/TSVの文字列を保持する。
  `plugins/inquiry-lab/skills/eda/references/data-inspection.md` に結果の読み方と範囲を集約する。
  表示上限と走査範囲を区別し、未集計の欠損をゼロと扱わない。テストは `tests/test_data.py`。
- `src/inquiry_lab/json_inspection.py`：JSONの読み取り専用の階層参照と表示。
  キー名にドットを含むJSONと重複キーを拒否する。全体を読み込み、表示項目数と長い値を制限して省略を明示する。
  テストは `tests/test_json_inspection.py`。
- `src/inquiry_lab/json_parsing.py`：JSON inspection と作業者 state の入力で重複・ドット付きキーを拒否。
- `src/inquiry_lab/state.py`：作業者ごとの明示したファイルに共有treeの参照先と担当範囲（全体・仮説・仮説直下の調査）を保存する。
  showは全体担当には最新のCore、仮説・調査担当にはCoreの目的、担当仮説とその再検証参照、直下の調査・TreeNode、指定時は調査IDを返す。updateは同じtree内で担当を切り替え、finishは指定したstateを削除する。
  `plugins/inquiry-lab/skills/analyze/references/tree.md`が着手・再開・終了の正本。テストは`tests/test_state.py`。
- `src/inquiry_lab/workspace.py`：テンプレート読込と展開。
  テンプレートは `importlib.resources` から読み、インストール先や実行時のcwdに依存させない。
- `src/inquiry_lab/visualize/common.py`：MLに限らない汎用の描画・保存。
  `plot_histogram` はPolars DataFrameと対象列 `column`、任意の色分け列 `hue` を受け取る。
  対象列全体からNumPyの `auto` でビンを決め、群間で共有する。
  縦軸は件数で、`hue` のカテゴリは最大20群。テストは `tests/test_visualize_common.py`。
  上部の箱ひげ図は中央値・四分位範囲・1.5 IQRのひげと外側の点を示す。
  `plot_scatter` は数値列 `x`・`y` と任意の `hue` を受け取り、同じ行の値を1点として全行を描画する。
  両関数とも指定列の欠損・非有限値を拒否し、群の値順に配色して件数を添える。
  `plot_count`はカテゴリ列`column`、任意の`hue`・集計済み件数列`count`を受け取り、横棒を並べる。
  `normalize=True`で群内割合を表示する。カテゴリ・群は各20まで、件数列は非負整数とし、合計0の群は割合表示で拒否する。
- `src/inquiry_lab/visualize/ml/classifier.py`：分類モデル向けのROC曲線・較正曲線の描画と保存。
  配色・レイアウトを固定し、Figure・Axesや任意の描画オプションを公開しない。
  Polars DataFrameと列名を受け取り、既定の列名は `label` と `score`。
  較正曲線は0〜1の10等分で、左軸に陽性率、右軸に同じビンの件数を示す。
  空のビンは曲線を切り、陽性率0にしない。入力確率は0〜1で両クラスを必須とする。
  テストは `tests/test_classifier.py`。描画依存は `visualize` extraに分離する。
- `src/inquiry_lab/templates/`：依頼、試行結果、統合レポートのMarkdownテンプレート。
  汎用雛形は英語、EDA用run雛形は日本語で、利用者が記入する言語は自由。
  EDAの正本は `plugins/inquiry-lab/skills/eda/assets/result.md` とし、変更時は同じ内容を `templates/eda-result.md` へコピーして一致を検証する。
- `tests/test_cli.py`：CLIの公開挙動、生成物、既存データの保護、展開失敗時の後始末を検証する。
- `plugins/inquiry-lab/skills/analyze/SKILL.md`：目的・判断基準の整理と、結果に応じた分析の進行判断。
  データセットの基本把握、EDA、直接測れない性質を表す指標の定義、モデルの理解・誤差診断を扱い、設定比較・特徴量設計はmodelingへ渡す。
  再開に必要な情報と作業履歴の共通構成を扱う。CLIでJSONを記録してMarkdownを生成できる。
  分析先・runの準備と履歴の記録は `plugins/inquiry-lab/skills/analyze/references/history-recording.md` に集約し、各Skillから直接参照する。
  案件別の定量指標や未実装の段階別Skill・CLIを前提にしない。
- `plugins/inquiry-lab/skills/proxy-measure-design/SKILL.md`：見分けたい違いをCoreに置き、仮説の枝で付与規則とその妥当性を検討する。
  `assets/report.md` で定義の採否、適用例、検証根拠と限界をrunにまとめる。
- `plugins/inquiry-lab/skills/modeling/SKILL.md`：学習・評価と性格把握から、広い仮説探索・深掘り・見立ての更新を繰り返す。
  初期構成・設定探索、仮説生成、行動選択、時間内での終了判断の正本。
  `references/data-usage.md`をモデル関連Skillのデータ利用方針の正本とする。
  train・valid・pretest・testの役割、柔軟な分割、AVと開発側の裏付けによるtest評価・再評価を扱う。
  共通の履歴・treeを使い、`references/tree.md`でモデルの参照と委任・再開を定める。
  `assets/report.md`で改善結果と現在地を報告する。
- `plugins/inquiry-lab/skills/models-understanding/SKILL.md`：モデルの構成・性能・入力依存・変更への反応をつなげる。
  定石は仮説の出発点とし、実測から適用範囲と不確実性を伴う見立てを更新する。誤差分析は必要に応じて使う。
  更新後は旧モデルと同じ対象で予測差と誤りの変化を確認し、全体指標に表れない違いも評価する。
  `assets/report.md`の3章でrun結果を返し、直接実行でも`output.md`は更新しない。
- `plugins/inquiry-lab/skills/eda/SKILL.md`：データの構造と関心から観察を組み立て、結果に応じて継続・方向転換・停止を判断する。依頼・tree・履歴にはanalyzeの共通手順を使う。
  [依頼と返却の契約](plugins/inquiry-lab/skills/eda/references/request.md)で、観察の範囲と担当するtreeに応じて返却先を決める。各観察には `assets/result.md`、探索全体の統合には `assets/report.md` を使う。
  データの構造に応じた見方はEDAの参照に加える。実例から用途固有の問い・判断・成果物を説明できる場合は、[専門Skillを追加する基準](plugins/inquiry-lab/maintenance/policy.md#スキルを追加する基準)に従う。
- `plugins/inquiry-lab/skills/parameter-tuning/SKILL.md`：設定の探索・比較と、依頼された評価の完了条件。
- `plugins/inquiry-lab/skills/feature-design/SKILL.md`：経験的な仮説や診断から特徴量の削減・追加・変換を考え、再学習で比較する手順と終了条件。
  仮説を特徴量へ具体化する方法、候補集合の共同評価と表現の採用基準の正本。
- `plugins/inquiry-lab/skills/analysis-testing/SKILL.md` は学習設定の読み込みを含む分析処理のテスト設計・実行・判定を扱う。表形式の特徴量生成・結合と、モデリングでの学習範囲・推論との一致はそれぞれの参照文書に置く。
  新しい用途のテストを追加するときは、このSkillの `references/` に文書を置き、`SKILL.md` に選択条件を加える。
- `plugins/inquiry-lab/skills/error-analysis/SKILL.md`：計画した範囲の誤差を一括診断し、報告して終了する手順。
  `references/diagnostics.md`で変更前後の誤りを比較し、弱点の改善と新たな苦手領域・悪化を確認する。
  各Skillはanalyzeの共通記録を使い、担当するtreeと記録の分担は[委任の単位](plugins/inquiry-lab/skills/analyze/references/tree.md#委任の単位)に従う。
  テーマ追加では独立したSkill・雛形と、担当する入口の参照を更新する。
- `pyproject.toml`：Python 3.12以降、Flitによる配布、pytestとRuffによる検証を定義する。
  基本の実行時依存はParquet対応のPyArrow。可視化用extraはmatplotlib・NumPy・Polars・scikit-learn。
  開発環境ではextraも導入する。依存を追加する場合は必要性と配布への影響を確認する。

## 変更時に守る契約

- 展開先は新規ディレクトリに限定する。空ディレクトリ、既存ファイル、シンボリックリンク
  （リンク先が存在しないものを含む）は拒否し、既存内容を変更しない。
  `run new` は既存の分析先の `runs/` に最大番号＋1のrunを追加する。数字だけの名前のファイル・リンクも採番対象とし、欠番は埋めない。
  数字の名前がなければ001から始める。mkdirで番号を確保し、並行実行の衝突は次の番号で再試行する。
  `runs/` のシンボリックリンクと、存在しない依頼文書を拒否する。依頼の相対パスは分析先基準で解決する。
- タイトルは前後の空白を除いて空でない1行とする。検証に失敗したらディレクトリを作成しない。
  展開中の書込失敗では、initは今回作ったワークスペース、run newは今回作ったrunだけを除去する。
- 成功時は作成先の絶対パスを標準出力へ返す。展開エラーは終了コード1、
  引数エラーは終了コード2で標準エラー出力へ報告する。
- 生成する文書は `requests/001-initial.md`、`runs/001/result.md`、`output.md`。
  成果物用に `runs/001/artifacts/` と `report/` を作る。
  `req-001` と `run-001` は文書を対応させるラベルであり、分析状態ではない。runの番号と履歴sequenceは別物として扱う。
  `init` と `run new` の `--template eda` はEDA用のresult.mdを展開する。依頼文書とoutput.mdは共通雛形を使う。
- Notebook、実行スクリプト、`analysis.yaml`、`run.yaml` は生成しない。
  共有treeは目的を確定して`tree init`で作り、init/run newの生成物は増やさない。
  未実装の検証markerや採用・完了状態を、テンプレートだけで利用者に要求しない。
- テンプレート変更では、問いから結果・根拠・統合レポートへの参照を保つ。
  入力の版、手順、パラメータ、環境、保存した出力を記録できることを確認する。
  Notebook Workbench由来の内容を変更・移植するときは、READMEの由来とライセンス表記も確認する。

## 検証

開発環境は `uv sync` で用意する。コードやテンプレートを変更した場合は、次を実行する。

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv build
```

配布設定やテンプレート同梱を変更した場合は、ビルドしたwheelを別環境へ導入し、
リポジトリ外のcwdから `init` を実行して生成物を確認する。
文書だけの変更では、参照先・現行実装との整合性と `git diff --check` を確認する。
プラグイン定義を変更した場合は、JSON、Skillへの参照、marketplaceからの読込を確認する。

## 将来の拡張を検討するとき

引き継ぎでは、Codex上で分析の問い・手法選択・反復探索・解釈・報告を支援する方向性が
示されている。状況に応じた判断をSkill、機械的な整合性保証をCLIに置く案があるが、
具体的な責務分担は拡張時の要件と現行コードに照らして決める。
MCPの追加やCLIによる学習・探索の自動実行を、初版の前提として先行実装しない。

Notebook Workbenchの分析Skill、analysis CLI、Notebook実行基盤はそれぞれ分けて移行要否を検討する。
現在のinquiry-labにNotebook Workbenchへの実行時依存はない。
移行元の未コミット変更を含む現物を確認し、コマンド名や過去の計画だけで一括移植しない。
