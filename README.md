# inquiry-lab

分析の進行を支援するCodexプラグインと、分析ワークスペースを作るPython CLIです。
プラグインには、目的と判断基準を整理し、試行結果に応じて次の作業を選ぶ
`analyze`、分析の目的を利用者と合意する `clarify`、直接測れない性質を表す指標を定義する `proxy-measure-design`、モデルの構築・改善を進める `modeling`、性格を把握する `models-understanding`、観察から次の問いを選ぶ `eda`、`parameter-tuning`、`feature-design`、`error-analysis`、分析処理をテストする `analysis-testing` を同梱しています。
コードの実装には `inquiry-lab-api` が公開関数の選択・入力条件・呼び出し方を案内します。
初めて扱う一つのデータセットの基本把握には `dataset-profile` を使います。EDAではデータの全体像を捉え、観測した差や例外が生まれる仕組みを探ります。
テンプレート集はモデルのパラメータチューニング、特徴量選択・エンジニアリング、誤差分析を提供しています。

CLIは `init` で分析先と最初のrun、`run new` で追加runのテンプレートを展開し、
`history` で作業履歴の記録とMarkdown出力を行います。
`tree` は仮説・調査、前提に使った独立分析とその結論の再検証を記録し、`state` は作業者ごとの担当範囲を管理します。
`mcp` は [Codex の分析一覧と仮説ツリー](#codex-の分析一覧と仮説ツリー)にローカルの記録を表示し、[会話内の表](#会話内で分析結果を比較する)で集計結果を比較できます。
`data inspect / values` はCSV・TSV・Parquetの基本確認を行い、EDAで読む範囲・欠損・表示の省略を揃えます。
`json inspect` はJSONの指定階層の直下を表示し、設定や分析結果を確認します。
Python APIの `visualize` は、固定した見た目で分析用の図を描画・保存します。
Pythonスクリプト、SQL、Notebookなど任意の方法で分析し、問いと根拠、現在の結論を
Markdownでつなげて残せます。CLIはエージェントが判断した状態を保存しますが、分析の実行、結果の検証・採用、完了を
自動判定しません。段階別Skill、分析レポートの自動生成、
CLIによる学習・探索の自動実行は未実装です。

## プラグインの導入

Codex にこのリポジトリのmarketplaceを登録し、プラグインをインストールします。

```bash
codex plugin marketplace add skanehira1126/inquiry-lab
codex plugin add inquiry-lab@inquiry-lab
```

ローカルのチェックアウトを使う場合は、そのルートで1行目を `codex plugin marketplace add .` として実行します。
会話内の表や分析画面の表示、分析先の作成、履歴の記録に使う CLI は、[CLIの導入手順](#cliの導入と実行)で別途インストールします。
利用先のリポジトリで新しいセッションを開き、たとえば次のように依頼します。

> `$inquiry-lab:analyze` で、売上の月別変化を調べる分析先を作り、最初の仮説を登録して読み戻してください。

Codex の SessionStart hook は、セッションの開始・再開時に PATH 上の `inquiry-lab --version` を確認します。
プラグインと版が異なる場合、CLI が見つからない場合、版を取得できない場合に警告を表示します。
[担当を登録した分析](#作業者の担当を記録して再開する)では、再開・コンテキスト圧縮後の調査状況の復元と、子エージェントの終了時の記録確認にも hook を使います。
導入・更新は利用者が行います。hook を使うには `python3` を用意し、Codex の `/hooks`
（デスクトップでは Settings → Hooks）で内容を確認して信頼してください。

Codex は `plugins/inquiry-lab/` をインストールします。CLI のソースと依存定義はリポジトリ直下で管理します。
配置仕様は[公式のプラグイン作成ガイド](https://developers.openai.com/plugins/build/plugins)を参照してください。

```text
inquiry-lab/
├── .agents/plugins/marketplace.json # marketplace の一覧
├── plugins/inquiry-lab/             # Codex に配布するディレクトリ
│   ├── .codex-plugin/plugin.json
│   ├── plugin.json                     # プラグイン定義
│   ├── mcp.json                        # ローカルの inquiry-lab mcp を起動
│   ├── LICENSE
│   ├── hooks/                          # CLI版チェック、再開時の復元、子の返却確認
│   └── skills/
│       ├── analyze/
│       │   ├── SKILL.md
│       │   └── agents/openai.yaml
│       ├── clarify/
│       │   ├── SKILL.md                # 分析で答える問いを利用者と合意する
│       │   └── agents/openai.yaml
│       ├── proxy-measure-design/
│       │   ├── SKILL.md                # 直接測れない性質を表す指標の定義と検証
│       │   ├── agents/openai.yaml
│       │   └── assets/report.md
│       ├── modeling/
│       │   ├── SKILL.md                # 学習・評価、広い仮説探索と深掘りによる改善
│       │   ├── agents/openai.yaml
│       │   ├── references/tree.md    # 共有treeを使った再開と仮説の委任
│       │   ├── references/data-usage.md # データ区分、testへの進行条件と再評価
│       │   └── assets/report.md
│       ├── models-understanding/
│       │   ├── SKILL.md                # 構成・性能と変更への反応から性格を把握
│       │   ├── agents/openai.yaml
│       │   └── assets/report.md
│       ├── inquiry-lab-api/
│       │   ├── SKILL.md                # 実装時の公開関数の選択と利用条件
│       │   ├── agents/openai.yaml
│       │   └── references/            # 用途別のAPI契約と使用例
│       ├── eda/
│       │   ├── SKILL.md                # データと目的に応じて見方を組み合わせる
│       │   ├── agents/openai.yaml
│       │   ├── assets/result.md       # 一回分の観察と作業記録
│       │   ├── assets/report.md       # 探索全体の統合レポート
│       │   └── references/
│       │       ├── mechanisms.md      # 現象が生まれる仕組みを仮説と観察から探る
│       │       ├── tabular.md
│       │       ├── data-inspection.md # CLIによる基本確認と結果の読み方
│       │       ├── events.md
│       │       ├── prediction.md
│       │       └── request.md         # 呼出元との依頼・返却の契約
│       ├── dataset-profile/
│       │   ├── SKILL.md                # 一件の意味、収録範囲、値の読み方を確かめる
│       │   ├── agents/openai.yaml
│       │   └── assets/report.md
│       ├── parameter-tuning/
│       │   ├── SKILL.md                # 設定の比較・選定
│       │   ├── agents/openai.yaml     # 自動選択を無効化
│       │   ├── references/            # 分割・指標・不確実性の評価
│       │   └── assets/report.md
│       ├── feature-design/
│       │   ├── SKILL.md                # 特徴量の削減・追加・変換
│       │   ├── agents/openai.yaml
│       │   ├── references/            # 比較設計・重要度の読み方
│       │   └── assets/report.md
│       ├── analysis-testing/
│       │   ├── SKILL.md                # 分析処理のテスト設計・実行・判定
│       │   ├── agents/openai.yaml
│       │   ├── references/             # 表形式の特徴量前処理、モデリングの学習・推論
│       │   └── assets/report.md
│       └── error-analysis/
│           ├── SKILL.md                # 計画した誤差診断を一括実施
│           ├── agents/openai.yaml
│           ├── references/diagnostics.md
│           └── assets/report.md
├── src/inquiry_lab/                # Python CLI・可視化API・文章テンプレート
│   └── panel/                          # MCP サーバー・画面・分析の読み込み
├── tests/
└── pyproject.toml
```

実際の依頼から、用途固有の判断と返すべき成果を明確にできた分析テーマは、`plugins/inquiry-lab/skills/<テーマ名>/` に専門Skillと雛形を置き、analyzeまたはmodelingから参照します。
複数の用途に共通するデータの見方は、`eda` の参照文書と選択条件に加えます。[専門Skillを追加する基準](plugins/inquiry-lab/maintenance/policy.md#スキルを追加する基準)

## 会話内で分析結果を比較する

[MCP Apps の Inline UI](https://developers.openai.com/plugins/build/chatgpt-ui) に対応する会話では、
Inquiry Lab の `show_table` で分析済みの値をその場で確認できます。プロジェクト登録は不要です。
プラグインと CLI を同じチェックアウトから導入して新しい会話で試せます。

> Inquiry Lab の show_table で、晴れと雨の来店客数を時間帯別に比較して。午前は晴れ40人・雨30人、午後は晴れ20人・雨25人。客数のバーは同じ尺度で、雨から晴れを引いた差は正負で表示して。

列名を押すと昇順、降順、元の順に切り替わります。全列を検索でき、8行ずつ表示します。
「表示」で数値列ごとにバー、濃淡、正負、値のみを選べます。尺度は受け取った全行で決まり、絞り込みやページ移動でも変わりません。
セルを選んで「この行を調べる」を押すと、表題、出典、元の行番号、行の値と注目列を含む下書きを今の会話に追加します。
送信は利用者が行います。下書きに対応しない環境ではコピー用の文面が出ます。

### DataFrame・Parquet の値をそのまま表示する

> `runs/003/artifacts/results.parquet` の時間帯・晴れ・雨の3列を Inquiry Lab の会話内の表で見せて。晴れと雨には共通の尺度を使って。

エージェントは分析コードで `prepare_table` を呼び、返った表IDを MCP の `show_table` の `table_id` に渡します。
Python側で扱える入力は Polars または pandas の DataFrame、PyArrow Table、ローカルの Parquet ファイルです。
分析用の Python 環境に `inquiry-lab` を導入して使います。

```python
import inquiry_lab as il

# 集計済みの DataFrame を使う場合
print(il.prepare_table(df, columns=["時間帯", "晴れ", "雨"]))

# 保存済みの Parquet を使う場合
print(il.prepare_table("runs/003/artifacts/results.parquet", columns=["時間帯", "晴れ", "雨"]))
```

Parquet なら、インストール済みの CLI だけでも表IDを発行できます。

```bash
inquiry-lab data table runs/003/artifacts/results.parquet --columns 時間帯 晴れ 雨
```

いずれかの方法で得たIDを使い、エージェントは次のように呼び出します。

```json
{
  "table_id": "<返った表ID>",
  "title": "時間帯別の来店客数（人）",
  "shared_scale": ["晴れ", "雨"]
}
```

- 既定では全行・全列が対象です。200行を超える場合は集計するか、`head=20`（CLI は `--head 20`）のように明示して先頭行を選びます。抜粋時は表示行数と元の行数を併記します。データの利用範囲は[入力を選ぶ](plugins/inquiry-lab/skills/eda/references/data-inspection.md#入力を選ぶ)に従って先に絞ります。
- 表IDは同じ端末・同じユーザーの一時保存先を共有する Python・CLI・MCP 間で使います。選んだ値だけを JSON で保存し、元データの変更は反映しません。IDの有効期間は24時間で、期限切れのファイルは次回の準備時に削除します。
- `show_table` は表IDから行データを取得し、画面用のメタデータで渡します。モデル向けの応答には列名、行数、出典、表示設定などが入り、各セルの値は含まれません。`table_id` と `columns`・`rows` は併用できません。型の扱いは[表の準備](plugins/inquiry-lab/skills/inquiry-lab-api/SKILL.md#会話内の表を準備する)を参照してください。

### 会話中の値を直接渡す

すでに会話にある値を表示する場合の `show_table` の引数例です。

```json
{
  "title": "時間帯別の来店客数",
  "source": "喫茶店の比較例 · 架空データ",
  "columns": ["時間帯", "晴れ（人）", "雨（人）", "雨−晴れ（人）"],
  "rows": [["午前", 40, 30, -10], ["午後", 20, 25, 5]],
  "shared_scale": ["晴れ（人）", "雨（人）"],
  "display": {"雨−晴れ（人）": "delta"}
}
```

`columns` は重複のない列名、`rows` は列順の値の配列です。セルには文字列、有限の数値、真偽値、欠損を表す `null` を渡します。空文字列は `""`、欠損は「—」と表示します。IDや絶対値が 2⁵³ 以上の整数は文字列で渡します。

### 共通の表示設定と上限

- 欠損を除いて数値だけが入る列は既定で `bar` です。`display` で `heatmap`（濃淡）、`delta`（正負）、`plain`（値のみ）にもできます。差分は事前に計算して渡します。負の値を含むバーと `delta` は 0 を中央に置きます。`shared_scale` で同じ単位の列を指定すると、その列同士で尺度を共有します。
- 表は最大200行、30列、結果のJSON全体で64 KiBです。上限を超えるとエラーになります。抜粋なら `source` に対象と抽出条件を添えます。表は受け取った値だけを表示し、出典のパスやURLを開いたり分析先を更新したりしません。

## Codex の分析一覧と仮説ツリー

デスクトップの [Sidebar apps と Conversation panels](https://developers.openai.com/plugins/build/extensions) で、同じ分析先を開けます。
両方に対応するプラグインと CLI を同じチェックアウトから導入してください。
Codex が PATH 上の `inquiry-lab mcp` を標準入出力で起動します。ブラウザーの起動や localhost のポート設定は不要です。
以前の CLI を使っている場合は `inquiry-lab mcp --help` でコマンドがあるか確認し、未対応なら `uv tool install --reinstall .` で更新します。

### Sidebar apps でプロジェクトを登録する

1. Inquiry Lab の「分析一覧」で「プロジェクトを登録」を選びます。
2. プロジェクト名と、分析先をまとめた既存フォルダの絶対パスを入力します。`~/work/sales/analysis` と登録すると、`analysis/forecast/tree.json` の分析名は `forecast` です。
   `tree.json` または `requests/001-initial.md` を持つ直下のフォルダを一覧にします。さらに下のフォルダやシンボリックリンクはたどりません。
3. 会話の作業フォルダは既定で分析フォルダの一つ上です。別の場所に [担当記録](#codex-の-hook-と連携する) がある場合は「会話の担当記録を探す場所」で `.inquiry-lab/` を含むフォルダを指定します。
4. プロジェクトを切り替え、分析名や目的で検索できます。分析を選ぶとその場で詳細を開きます。「新しい会話で続ける」を押すと、分析先を含む下書きが新しい会話に入ります。

登録情報は `~/.config/inquiry-lab/projects.json` に保存し、同じユーザーの各画面で共有します。「登録解除」は一覧から登録を外します。分析先と担当記録は残ります。

### Conversation panels で担当の分析を追う

会話の横で「仮説ツリー」を開くと、Codex が渡した会話 ID に対応する `.inquiry-lab/<会話ID>.json` を照合します。
登録範囲の `tree.json` と担当が一つに決まると、その分析を開き、担当の仮説や調査があれば選択します。それ以外は一覧から選べます。画面での選択は担当記録を変更しません。

- 矢印で子の枝を折りたたみ、行を選ぶと直下に結果、参照、関連する知見が出ます。独立分析は検証・採用時に保存した結論を表示します。
- 「さらに調べる」「根拠を説明」は、分析先と枝の ID を含む指示を今の会話の下書きに追加します。どちらの画面も送信は利用者が行います。下書きに対応しない環境ではコピー用の文面を表示します。
- 両画面の詳細で、履歴、試行ごとの `runs/<番号>/result.md`、レポート `output.md` も読めます。文書はテキストで開き、任意の参照先や URL にはアクセスしません。
- 詳細を表示している間は約2秒ごとに変更を確認し、ツリーや履歴、試行一覧を更新します。一覧は右上の更新ボタンで再取得できます。開いた文書の最新版を読むには閉じて開き直します。

## 分析の入口：analyzeとmodeling

[modeling](plugins/inquiry-lab/skills/modeling/SKILL.md) は、予測モデルの新規構築・改善、範囲を指定した設定比較・特徴量設計の入口です。
現在のデータで学習・評価し、`models-understanding`で性格を把握して、広い仮説探索と深掘りを繰り返します。
比較範囲が決まっている場合は、既存の結果を引き継いで対応する専門Skillを使い、その範囲の結果を返します。
初期調整の要否や規模は、今の設定が後の比較に及ぼす影響、既存の評価と計算予算から判断します。すでに比較に使える基準があれば、そのまま次の仮説を試せます。
状態管理はanalyzeと共通のtreeを使い、[modelingの状態管理](plugins/inquiry-lab/skills/modeling/references/tree.md)で採用中モデル・今回の対象・実行情報を引き継ぎます。
「`$inquiry-lab:modeling` を使って、現在のデータでモデルを作り、仮説の探索と深掘りを繰り返して改善して」と依頼できます。

[models-understanding](plugins/inquiry-lab/skills/models-understanding/SKILL.md) は、構成・性能・入力の使われ方と過去の変更への反応から、モデルの性格を帰納的に捉えます。
importance・係数・SHAP・permutation importanceを必要に応じて選び、説明が足りない点には誤差分析を使います。
定石を仮説の出発点とし、実測に合わせて見立てを更新します。出力はrunの「現在の性格」「変更から分かったこと」「未確認の点と次の候補」です。
直接実行でも`output.md`は更新せず、変更実験や次の行動の決定は呼出元が担当します。

[analyze](plugins/inquiry-lab/skills/analyze/SKILL.md) は、依頼と資料から問いと判断基準を読み取り、必要な試行を選んで結果をまとめます。
データの全体像や特定の現象を調べるには `eda` を使い、モデルの理解・診断には
`models-understanding`、`error-analysis` から目的と入力に合うSkillを選びます。
モデルを変更して比較・改善する依頼はmodelingへ渡します。該当するものがなければ最初の試行に必要な情報から整理します。

`analyze` と `modeling` は、依頼の範囲内で方法や試行の順序を選びます。目的や優先する条件が定まらず判断が分かれるときに [clarify](plugins/inquiry-lab/skills/clarify/SKILL.md) を使います。
問いだけを整理したいときは「`$inquiry-lab:clarify` で、配送の遅れについて何を明らかにしたいか一緒に整理して」と直接依頼できます。合意した問いと、どこまで分かれば役立つかを短く返します。

プラグイン導入後は、たとえば「`$inquiry-lab:analyze` を使って、
分析の目的と判断基準を整理し、必要な試行を進めて」と依頼します。
計画だけの依頼にも対応します。導入前に試す場合は、このリポジトリの
`plugins/inquiry-lab/skills/analyze/SKILL.md` を指定できます。

たとえば「`$inquiry-lab:analyze` で、操作ログと問い合わせから、初めて使う人が申し込みのどの手順で迷いやすいかを見分けられるようにしたい」と依頼できます。
`analyze` は [proxy-measure-design](plugins/inquiry-lab/skills/proxy-measure-design/SKILL.md) を使い、指標の計算方法と使える範囲を、比較の根拠とともに返します。判断に必要な観測が足りない場合は、その理由を示します。

分析の入口は `analyze` と `modeling` で、自動選択を有効にしています。`eda` を含む各専門Skillには `allow_implicit_invocation: false` を設定しています。
各入口から必要な専門Skillを読む構成で、利用者が個別に呼ぶ必要はありません。
明示的なSkill指定は引き続き利用できます。

Python APIの利用は [inquiry-lab-api](plugins/inquiry-lab/skills/inquiry-lab-api/SKILL.md) が担当し、コードの実装や
利用できる関数の確認で自動選択されます。分析の目的・方法・終了条件は分析側のSkillが扱い、
API Skillはその方法に使える関数と入力条件を確認します。各分析Skillからも実装時に参照します。

成果物は、判断する人が読む分析レポートと、試行・根拠・次の判断を作業順に辿るhistoryです。
historyは全テーマで共通とし、最終レポートは各Skillの雛形を使います。
大章はテーマ内で固定し、小見出しと段落を案件の判断に合わせて組み立てます。
MLflowやローカルに保存した結果は原本を参照し、判断に必要な値・表・図を本文にも載せます。
[共通フォーマット](plugins/inquiry-lab/skills/analyze/references/deliverables.md)を参照してください。
試行と判断の正本はJSONで記録できます。分析レポートの自動生成は今後の設計対象です。
最終レポートは、知見を伝えるとともに、結論から主要な判断・証拠・評価の前提まで辿れるようにします。
[チューニング用の雛形](plugins/inquiry-lab/skills/parameter-tuning/assets/report.md)で、結論をレビューする読み順を確認できます。

共通Skillは分析先の準備、試行と判断の記録、再開、総評を担当します。
[共通手順](plugins/inquiry-lab/skills/analyze/references/history-recording.md)に分析先・runの準備、記録の担当、履歴JSONの項目とCLI操作をまとめています。
[チューニング・EDAの履歴記入例](docs/examples/analysis-deliverables.md)では、各試行の記録内容を確認できます。

モデル関連の[データ利用方針](plugins/inquiry-lab/skills/modeling/references/data-usage.md)を共通の正本とし、
train・valid・pretest・testの役割、利用できる区分の選択、AVと開発側の裏付けに基づくtest評価・再評価を扱います。
testは最終ホールドアウトで、必要な場合に開発開始前に確保します。4分割は必須ではありません。
個別の比較・診断の完了条件は専門Skillが定め、全体の進行担当が継続・終了を判断します。
調査や仮説を[委任](plugins/inquiry-lab/skills/analyze/references/tree.md#委任の単位)された子は、共有 tree の担当ノードに結果を記し、割当 run に根拠を残します。
実装を手伝う子も、関連する枝から比較条件を確認できます。独立した分析を任された子は自分の分析先の全体進行担当として、結論と適用条件を自分の Core に残します。
単独実行の出力先は各Skillの指定に従います。

モデルのパラメータを調整する案件では、modelingが[チューニングSkill](plugins/inquiry-lab/skills/parameter-tuning/SKILL.md)を読みます。
分類・回帰・ランキングの標準指標と独自指標から目的に合う基準を選び、候補間の比較と採用判断を進めます。
診断は学習側と利用できるvalid・pretestの性能比較を基本とし、追加の統計診断は必要に応じて選びます。

特徴量の削減・追加・変換を扱う案件では、modelingが[特徴量設計Skill](plugins/inquiry-lab/skills/feature-design/SKILL.md)を使います。
仮説を特徴量へ具体化し、候補集合の再学習で性能・入力依存・処理負担を比較します。
表現の設計・共同評価・採用基準はSkill、診断手法の選択は[models-understanding](plugins/inquiry-lab/skills/models-understanding/SKILL.md)を参照します。
[レポート雛形](plugins/inquiry-lab/skills/feature-design/assets/report.md)では、変更の意図と検証結果、採否の根拠を対応づけます。

[分析処理のテスト](plugins/inquiry-lab/skills/analysis-testing/SKILL.md)は、学習設定を通常のローダーで読み込めるか、特徴量の生成・結合が期待どおりか、学習・推論に利用できない情報が混ざるかを、依頼に合わせて確かめます。
たとえば「`$inquiry-lab:analysis-testing` で、後から届いた注文を加えても過去の予測行の特徴量が変わらないかテストして」と依頼できます。

予測が外れる対象・条件を調べる案件では、[誤差分析Skill](plugins/inquiry-lab/skills/error-analysis/SKILL.md)を使います。
分類・回帰・ランキングの予測と正解について、全体・比較するセグメント・計測する指標や図を先に決め、一括で診断・報告して完了します。
事例確認、SHAPやbootstrapも必要なものを事前に選びます。結果から生じた新しい疑問や改善案は次の分析候補に残します。
開発中の診断とtest評価後の課題分析に使い、変更前後で新たな苦手領域や既存の苦手の悪化も確認します。
改善の実行・採用比較とtestへ進む判断は全体進行担当へ返します。
[レポート雛形](plugins/inquiry-lab/skills/error-analysis/assets/report.md)は、検証項目の報告、傾向が見つかった項目、それぞれの検証方法と内容、適用範囲と次の検証、参考の順にまとめます。
全項目の結果を先に示し、特徴的な傾向から方法と根拠を辿れるようにします。

「`$inquiry-lab:analyze` で、この問い合わせ台帳の一行が何を表し、受付日時や空欄をどう読めばよいか教えて」と頼むと、[dataset-profile](plugins/inquiry-lab/skills/dataset-profile/SKILL.md) を使います。実際の一件を読み解き、値の分布と収録条件、仕様を確認できなかった点をrunにまとめます。文書群や画像集にも使えます。
同じ台帳を日別に集計すれば、「受付の多い日の翌日も受付が多いか」「受付が多い日は、当日と翌日のどちらで対応件数が多いか」といった関係も調べられます。

[eda](plugins/inquiry-lab/skills/eda/SKILL.md) は、データの構造と実例から問いを立て、観察結果を受けて必要な比較を選びます。表形式、イベントと反復観測、予測準備の参照文書を目的に応じて組み合わせます。
「今回は今月と先月の問い合わせ率を比較して、どこまで差が読み取れるか教えて」と範囲を絞れば、その一回の観察と残る問いを返します。

たとえば「`$inquiry-lab:analyze` で、月曜の朝に問い合わせが集中するのはなぜか調べて」と頼むと、[現象が生まれる仕組み](plugins/inquiry-lab/skills/eda/references/mechanisms.md)を探ります。
週末の問い合わせを月曜にまとめて登録しているなら、月曜朝の登録分に週末の送信記録が見つかるはずです。登録時刻しか分からなければ、集中を確認できたのは登録の時点までと伝え、利用者がいつ問い合わせたかを確かめるために必要な記録を示します。

観察ごとの結果・読み取り・限界・再現情報は[観察の雛形](plugins/inquiry-lab/skills/eda/assets/result.md)に沿って `runs/<番号>/result.md` に残します。CLIの `init` と `run new` で `--template eda` を指定すると、この雛形を展開できます。
探索全体を依頼した場合は、[統合レポート](plugins/inquiry-lab/skills/eda/assets/report.md)から問いへの答えと各観察の根拠を辿れます。独立した分析先では `output.md` にまとめ、共有 tree の仮説として任された探索は割当runで返します。[依頼と返却の契約](plugins/inquiry-lab/skills/eda/references/request.md)

## CLIの導入と実行

Python 3.12 以降を使います。プラグインと同じ版のチェックアウトで、次を実行します。
`uv` は CLI と実行時依存を専用環境にインストールします。

```bash
uv tool install .
inquiry-lab --version
```

プラグイン更新後も CLI が古い場合は、対応する版のチェックアウトで `uv tool install --reinstall .` を実行します。
`inquiry-lab` が見つからない場合は `uv tool update-shell` で実行パスを設定し、端末と Codex を開き直してください。

インストール後は、たとえば `inquiry-lab init analyses/sales-change --title "売上変化の分析"` で分析先を作れます。
Parquet対応のPyArrowを依存として導入します。Notebook Workbenchのインストールは不要です。

## データの基本確認

Notebookや分析ワークスペースを作らず、単一のローカルCSV・TSV・Parquetを読み取り専用で確認できます。
trainとtestが混在し、trainだけを調べる場合は、[対象の行と列を先に抽出](plugins/inquiry-lab/skills/eda/references/data-inspection.md#入力を選ぶ)してからCLIに渡します。`--head` や `--by` でtrainだけに絞ることはできません。

```bash
inquiry-lab data inspect data.parquet --head 5 --json
inquiry-lab data inspect data.csv --columns category value --null-counts --json
inquiry-lab data values data.parquet --columns category --by period --limit 10 --group-limit 20 --json
```

`inspect` は列・型・行数・先頭行を返します。欠損数は `--null-counts` 指定時だけ全件集計し、
未指定は未集計と明示します。CSV/TSVは文字列を保持し空文字を欠損と数え、Parquetは保存された型を保持しnullを数えます。
CSV/TSVは行数取得にも全件走査が必要です。Parquetの行数はメタデータ由来で、先頭行は代表標本ではありません。

`values` は列ごとの値と件数を全件集計し、`--by` でグループを指定できます。
表示はJSON表現の辞書順で、頻度上位ではありません。省略件数も返します。
表示上限は走査量や集計メモリの上限ではないため、高カーディナリティの列は対象と費用を確認して選びます。
テキスト表示は長い値を省略し、`--json` は値と観測範囲を構造化して返します。

CSV/TSVはヘッダー付きUTF-8（BOM可）が対象です。ディレクトリのParquet dataset、URL、globは扱いません。
成功時は結果を標準出力へ返し、不正な入力データ・I/Oエラーは終了コード1、引数エラーは2で
標準エラーへ報告します。`--json` は成功時の結果形式を選び、エラーは既存CLIと同じテキスト形式です。
入力ファイルは変更せず、runや履歴は自動作成しません。EDAの中で使う場合は結果と実行条件を該当runに残します。

## JSONの基本確認

設定や分析結果のJSONを確認するときは、`json inspect` で指定階層の直下を表示します。

```bash
inquiry-lab json inspect config.json
inquiry-lab json inspect config.json --key model.params
inquiry-lab json inspect config.json --key model --key params
inquiry-lab json inspect results.json --key trials.0.metrics
```

単純な値はそのまま表示し、直下のオブジェクト・配列は展開せず型と要素数を示します。
`--key` はドット区切りと繰り返し指定を組み合わせられます。配列では0始まりの添字を使います。
キー名そのものに `.` が含まれるJSONは、参照先以外の階層も含めエラーにします。
重複キーも拒否し、どちらの値を読んだかが曖昧な状態を避けます。

オブジェクト・配列は入力順で先頭20項目を表示し、`--head` で表示数を変更できます。
長いキー・値はJSON表現の先頭160文字まで表示し、省略を明示します。
スカラーを参照した場合はその値だけを表示します。出力は閲覧用のテキストです。
入力は単一のローカルUTF-8 JSONファイル（BOM可）で、拡張子によらずJSONとして読みます。
JSONLは対象外です。ファイル全体をメモリへ読み込むため、表示上限やキー指定は読込量を制限しません。
入力を変更せず、runや履歴も自動作成しません。
不正なJSON・I/Oエラーは終了コード1、存在しないキーや不正なオプションは2で標準エラーへ報告します。

## 生成されるワークスペース

```text
analyses/sales-change/
├── requests/
│   └── 001-initial.md    # 問い、対象範囲、入力、制約、受入基準
├── runs/
│   └── 001/
│       ├── result.md    # 手法、結果、根拠、限界
│       └── artifacts/   # この試行の成果物
├── report/             # 読者に渡す図表など
└── output.md           # 現時点の答えと統合レポート
```

汎用テンプレート本文は英語、EDA用run雛形は日本語ですが、記入する言語は自由です。
Notebook、Pythonスクリプト、`analysis.yaml`、`run.yaml` は生成しません。
分析の目的が決まったら、`tree init` で共有する tree を作成します。

最初のrunをEDA用の構成で作る場合は、次のように指定します。

```bash
inquiry-lab init analyses/sales-eda --title "売上データの探索" --template eda
```

依頼文書と `output.md` は共通の雛形です。EDAの一回の観察はrunで完了します。
探索全体の答えは、[担当する範囲](plugins/inquiry-lab/skills/eda/references/request.md#着手と再開)に応じて、自分の分析先では `output.md` に、共有treeの枝では統合用の割当runにまとめます。

## 分析の進め方

目的を合意したら、得られた結果から対象について何が言えるかを考えます。同じ結果を説明できる別の見方があり、それによって答えが変わるときは、両者を見分けられる比較や事例を選びます。[客単価の変化を読み解く例](plugins/inquiry-lab/skills/analyze/SKILL.md#3-分析ループを進める)

1. `requests/001-initial.md` に問い、対象範囲、利用可能な入力、制約、受入基準を記入します。
2. 必要な方法で分析し、`runs/001/result.md` に手法、結果、データ品質の確認、限界を記録します。
   使用した入力の版や取得日、コード・コマンド・クエリ、パラメータ、実行環境、保存した出力への
   参照を残し、結果を追跡できるようにします。
3. `output.md` に問いへの現在の答えをまとめ、根拠となる試行結果へリンクします。
   読者が参照する図表は `report/` に置き、個々の試行の詳細な成果物と区別できます。

コードや実行結果の配置は強制しません。`runs/001/artifacts/` は試行の成果物置き場として使えます。
結論を更新するときは、試行結果に既存の結論への影響を記録し、`output.md` の答え・限界・更新履歴も
合わせて更新します。

追加のrunは、次のように作成します。番号はCLIが割り当てます。

```bash
inquiry-lab run new --workspace analyses/sales-change --title "店舗別の変化を確認"
inquiry-lab run new --workspace analyses/sales-eda --title "期間別の構成を確認" --template eda
```

既存runが `001` だけなら、`runs/002/result.md` と `runs/002/artifacts/` を作り、runラベルを `run-002` に設定します。
`runs/` 直下の数字だけの名前の最大値＋1を使い、欠番は埋めません。数字の名前のファイルやリンクも使用済みとして扱います。
番号がなければ001から始め、3桁未満はゼロ埋めします。並行実行で作成先が衝突した場合は次の番号で再試行します。
成功時に返されたパスを保存先として使ってください。履歴JSONの記録や、履歴の `sequence` の採番は行いません。
既定では `requests/001-initial.md` を参照します。別の依頼には `--request requests/002-followup.md` のように、
分析先を基準とする相対パス、または絶対パスを指定できます。依頼文書は事前に作成してください。
既存runの再開には作成コマンドを使わず、保存済みの文書と成果物を使います。
`req-001` と `run-001` は文書を対応させるラベルです。runの番号を割り当てても、分析の実行・完了状態は管理しません。

## JSONで記録し、作業履歴を読む

同じ店舗別欠測の試行を[記録したJSON](docs/examples/history/000001.json)と
[生成した作業履歴.md](docs/examples/作業履歴.md)で比較できます。架空の集計値です。
履歴には各試行の短い `summary` を並べ、詳細へのリンクを置きます。
[各ループの詳細](docs/examples/history/000004.md)では、仮説・検証・結果・考察・参考を確認できます。
`results` の各要素が「結果」の箇条書きになり、`references` が「参考」のリンクになります。

既存のワークスペースを明示して、1回に1件を記録します。次はリポジトリのルートから
この例を新しいディレクトリに再現するコマンドです。

```bash
uv run inquiry-lab init analyses/missing --title "店舗別の欠測"
cp docs/examples/observations.csv analyses/missing/
for entry in docs/examples/history/*.json; do
  uv run inquiry-lab history record --workspace analyses/missing --input "$entry"
done
uv run inquiry-lab history render --workspace analyses/missing
```

- `record` はファイル（`--input` 省略時は標準入力）のJSONを検査し、`history/000001.json` のように保存します。`sequence` は作業順に付ける1〜999999の整数です。同じ番号の記録は上書きしません。
- 試行は `kind: "run"`、`run_id` と、`hypothesis`・`verification`・`results`・`discussion` の各配列で記します。各要素は1行の箇条書きです。試行を伴わない基準変更や停止判断には `kind: "decision"` を使い、`decision` と `reason` の配列に判断と理由を記します。
- `summary` には、その試行で何が分かり、どう判断したかを1〜2文で記します。経緯は全体像を辿るために必要な量に絞り、詳細な数値・手順・理由は既存の各項目に残します。以前のJSONに `summary` がない場合は、その記録の `current_state` を表示します。
- 両形式に `current_state`（その時点の判断や再開条件）と `references`（`label` と `target` の配列）を含めます。参照がなければ空配列にします。ローカルファイルはワークスペース基準のパス、MLflowなど外部の原本は対象のURLを指定します。
- 試行や判断が過去の記録を使った場合は、その番号を `"depends_on": [1]` のように指定できます。依存元は記録済みの小さい番号に限ります。`title` には図で読みたい短い題を指定できます。
- runの出発点にした過去のrunがあれば、その `sequence` を `base_run` に指定します。最初の試行や独立した試行は省略できます。[run-003の例](docs/examples/history/000004.json)は、原票を調べたrun-002（記録3）が行き詰まり、run-001（記録1）の集計から別の仮説を試したため、`"base_run": 1` と `"depends_on": [3]` を記録しています。
- 明示した依存関係があると、生成文書の冒頭にMermaidの図が出ます。線で結ばれた記録を表示し、各記録の詳細にも元のrunと依存元へのリンクを残します。CLIはMarkdownに `mermaid` コードブロックを書き、図の描画は対応するエディタやビューアが行います。
- `render` は1回で、短い `作業履歴.md` と各記録の詳細 `history/NNNNNN.md` を生成します。履歴には依存図・現在地・作業順の要約を置き、詳細にはJSONの各項目を表示します。ローカルの参考リンクは出力先に合わせて調整します。訂正は正本のJSONを編集し、両方を再生成します。

## 作業者の担当を記録して再開する

全体進行担当は共有 tree に目的と仮説を登録します。各作業者は着手時に、自分の担当範囲を一つの state ファイルに保存します。
以下は分析先で作業者 A が仮説を担当する例です。

```bash
inquiry-lab tree init tree.json --core-id Core-001 --goal '売上予測が外れる条件を調べる'
inquiry-lab tree add-hypothesis tree.json H1 --core --hypothesis '冬は誤差が大きい'
inquiry-lab state start agents/A/state.json --tree tree.json --hypothesis H1
inquiry-lab tree add-research tree.json R1 --parent H1 --question '同じ店舗で冬と春の誤差はどう違うか'
inquiry-lab state show agents/A/state.json
```

`state show STATE` は最新の tree から担当範囲に応じた情報を返します。

| 担当範囲 | `start`・`update` の指定 | `show` の内容 |
|---|---|---|
| 全体進行 | `--core` | Core の目的、状態、知見と根拠 |
| 仮説 | `--hypothesis H1` | Core の目的、担当仮説と再検証参照、直下の調査・独立分析 |
| 一つの調査 | `--hypothesis H1 --research R1` | 仮説の表示に担当調査 ID を追加。H1 直下の調査だけを指定可能 |

同じ tree 内での担当変更には `state update STATE --hypothesis H2` などを使います。`--research` を省くと以前の調査指定は解除されます。

### Codex の hook と連携する

Codex の作業ディレクトリにある `.inquiry-lab/` に、親はセッション ID、子は自身のスレッド ID を使って state を作ります。分析先が異なる場合は `--tree` に絶対パスを渡します。

```bash
# 親のセッションで実行
inquiry-lab state start ".inquiry-lab/${CODEX_SESSION_ID:?}.json" --tree tree.json --core

# R1 を任された子のスレッドで実行
inquiry-lab state start ".inquiry-lab/${CODEX_THREAD_ID:?}.json" --tree tree.json --hypothesis H1 --research R1
```

- 親の `SessionStart` は再開・コンテキスト圧縮時に、担当範囲内の `Running`・`Blocked` の件数と ID、tree と同じ場所の最新の履歴ファイル名を伝えます。見送った仮説の配下も含みます。再実行の前にログや出力で実際の稼働状況を確認してください。
- 子の `SubagentStop` は、担当調査に状態・結果・参照の記録が不足していると、一度だけ子に確認を求めます。仮説を任された子は直下の着手済み調査が対象です。子は各試行の判断と理由を run に残し、親が受領時・再開時に未記録の判断を共有履歴へ反映します。

中断時は state を残します。担当が終わったら `state finish STATE` で削除します。共有 tree の子の state は、親が返却内容を確認してから削除します。
別の場所の state を使う場合や hook を使えない場合は、[着手と再開](plugins/inquiry-lab/skills/analyze/references/tree.md#着手と再開)の手順で手動で確認できます。

## CLIの動作

`init` の展開先は存在しないディレクトリを指定してください。親ディレクトリは必要に応じて作成します。
空のディレクトリ、既存ファイル、シンボリックリンクを含め、既存の展開先は変更せずに拒否します。
タイトルは前後の空白を除いて空でない1行を指定します。成功時は作成先の絶対パスを標準出力へ返します。
展開エラーは終了コード1、引数エラーは終了コード2で標準エラー出力へ報告します。
`run new` は既存の分析先の `runs/` に新しいrunだけを作成します。`runs/` がない場合やシンボリックリンクの場合、
依頼文書が存在しない場合は拒否します。既存の番号を避けて作成し、空ディレクトリやリンクも上書きしません。
展開中の書込失敗では、`init` は作成途中のワークスペース、`run new` は今回作ったrunだけを除去します。

## Pythonで仮説と調査の木を作る

`InquiryTree` は、分析の目的を表す Core を根にして、仮説と調査をメモリ上で管理します。
ノードには木の中で一意のIDを付け、親を先に登録します。Core の子には仮説と独立分析を、
仮説の子には仮説・調査・独立分析を置けます。調査と独立分析は親の木では葉になります。

```python
import inquiry_lab as il
from inquiry_lab.tree_map import HypothesisNode, ResearchNode

tree = il.tree("Core-001", "着順の予測に役立つ要因を調べる")
tree.add(HypothesisNode(id="H1", parent="Core-001", hypothesis="スタート力が着順に影響する"))
tree.add(ResearchNode(id="R1", parent="H1", question="枠番別でもスタート力と着順は関係するか？"))

assert tree.get("R1").parent == "H1"
assert [node.id for node in tree.children_of("H1")] == ["R1"]
assert [node.id for node in tree.ancestors_of("R1")] == ["H1", "Core-001"]
tree.dump("tree.json")
```

`children_of` は直下の子を登録順に、`ancestors_of` は直上の親から Core までを順に返します。
葉の子や Core の祖先は空リストです。未登録IDの検索は `KeyError` になります。

仮説の現在の回答は `result` に記録します。調査では
`question` への回答を `result` に、run や図表の参照先を `references` に置きます。
Core の `evidence_items` には知見 `finding` と根拠の `node_ids` を組にして残せます。
担当者は着手時に `state start` で自分の現在地を保存します。

### 独立した分析を前提に使う

親の問いへの説明候補は `HypothesisNode` に置きます。それ自体の問いに結論と適用条件を返せる分析は、別の Tree の Core に目的を置き、親に `TreeNode` を登録します。委譲してこれから調べる Tree にも、過去に完了した Tree にも同じ操作を使えます。

たとえば出典の知見 `F1` を使う前に、7月のシステム更新後にも当てはまるかを確かめます。

```bash
inquiry-lab tree add-tree tree.json T1 --core --source definitions.json
inquiry-lab tree add-hypothesis tree.json H-check --core --hypothesis '更新後も売上の集計定義は一致する'
inquiry-lab tree add-recheck tree.json H-check T1 --finding F1
inquiry-lab tree adopt-tree tree.json T1 --reason '照合した2店舗の4〜6月分に使う'
```

最初の再検証または採用で、出典の Core の目的・状態・知見一覧を親に保存します。後で出典が変わっても、親が採用するのは検証した版です。更新版には新しい兄弟ノードを登録します。`details tree.json T1` で親に保存した内容を、`--source` を付けて出典の現在の Core を読めます。
委譲・再検証の記録例と Python での操作を参照できます。[共有 tree の手順](plugins/inquiry-lab/skills/analyze/references/tree.md#独立した分析の採用と再検証)・[Python API](plugins/inquiry-lab/skills/inquiry-lab-api/references/tree.md)

### CLIで仮説と調査を追加する

既存の tree JSON に1回のコマンドで1ノードを追加します。新しいノードの ID は利用者が指定し、初期状態は `Todo` です。

```bash
inquiry-lab tree add-hypothesis tree.json H2 --core --hypothesis '会場ごとに傾向が異なる'
inquiry-lab tree add-hypothesis tree.json H3 --parent H2 --hypothesis '冬季は会場差が大きい' --constraint '同じ期間で比較する'
inquiry-lab tree add-research tree.json R2 --parent H3 --question '冬季の会場別の差はどれくらいか？'
```

仮説の親は `--core`（Core 直下）か `--parent ID` のどちらか一方を指定します。
調査には親仮説の `--parent ID` が必須です。仮説の制約は `--constraint` を繰り返して指定できます。

### CLIでノードを更新する

`inquiry-lab tree update` は既存の tree JSON を読み込み、指定した1ノードの更新が成功すると同じファイルに保存し、絶対パスを表示します。

```bash
inquiry-lab tree update tree.json research R1 --status Running
inquiry-lab tree update tree.json research R1 --status Done --result '枠番別でも関係が見られた' --add-reference ref1 runs/001/result.md
inquiry-lab tree update tree.json research R1 --delete-reference ref1
inquiry-lab tree update tree.json hypothesis H1 --clear-result
inquiry-lab tree update tree.json core --status completed --add-evidence F1 'スタート力と着順に関係がある' H1 R1
```

Core は ID を省略します。Hypothesis と Research は `--result` を省略すると既存の結論を保持し、`--clear-result` で消去します。
`--add-evidence` に指定する根拠のノード ID は、すべて同じ tree に登録済みである必要があります。
未登録の ID があれば、同時に指定した知見や状態を含めて更新全体がエラーになります。
根拠の削除には `--delete-evidence ID` を使います。根拠・参照の追加と削除は、同じオプションを繰り返して複数件を指定できます。

### CLIでノードを探して背景を読む

`tree search` は既存の tree JSON から仮説・調査・独立分析を探し、ID、種別、状態、親 ID、本文を1ノード1行で表示します。
`--type hypothesis|research|tree` と `--status` は任意です。状態名は大文字・小文字を区別し、種別を指定した場合はその種別で使える状態から選びます。
TreeNode の状態は登録時の `linked`、検証する候補版を保存した `candidate`、採用理由を記録した `adopted` です。`--rechecks T1` で、そのノードの結論を問い直した枝を検索できます。

```bash
inquiry-lab tree search tree.json --type research --status Blocked
inquiry-lab tree search tree.json --children-of H1
inquiry-lab tree search tree.json --descendants-of H1 --status Blocked --json
inquiry-lab tree search tree.json --include-pruned-branch --status Pruned
inquiry-lab tree details tree.json R1
inquiry-lab tree ancestors tree.json R1
```

`--children-of` は直下の子、`--descendants-of` は全階層の子孫に検索範囲を限定します。指定したノード自身は範囲外です。
どちらか一方を選べ、省略すると木全体から検索します。通常は `Pruned` の仮説自身と全子孫を除外します。
見送った枝の中も検索するときは `--include-pruned-branch` を付けます。種別・状態・親の指定は、その検索範囲内で適用されます。

`details` は Core を含め、指定 ID の全項目を種別付きの JSON オブジェクトで表示します。結果、制約、根拠や参照先を確認できます。
`ancestors` は直上の親から Core までを順に表示します。`search` と `ancestors` の `--json` は各ノードの全項目を配列で返します。
該当が0件なら正常終了し、一覧は「該当なし」、JSON は `[]` になります。

## Pythonからグラフを保存する

可視化を使う分析環境へ、追加依存を含めてインストールします。CLIだけの利用では不要です。

```bash
uv pip install '.[visualize]'
```

上記はリポジトリ直下で実行します。別の環境では `.` をこのリポジトリのパスに置き換えます。

公開関数の選択と共通の保存仕様は [inquiry-lab-api](plugins/inquiry-lab/skills/inquiry-lab-api/SKILL.md) にまとめています。
Polars DataFrameを受け取り、固定した見た目の図を保存します。入力条件と実行できる使用例は次の参照を使います。

| 用途 | 関数 | APIの詳細・使用例 |
|---|---|---|
| 一般の数値列・分類スコアの分布（箱ひげ図付き） | `plot_histogram` | [ヒストグラム](plugins/inquiry-lab/skills/inquiry-lab-api/references/histogram.md) |
| カテゴリ別の件数・群内割合（未集計・集計済み入力） | `plot_count` | [カテゴリ別の件数・割合](plugins/inquiry-lab/skills/inquiry-lab-api/references/count.md) |
| 数値列どうしの関係 | `plot_scatter` | [散布図](plugins/inquiry-lab/skills/inquiry-lab-api/references/scatter.md) |
| 2値分類のROC曲線・AUC | `plot_roc_curve` | [分類モデルのグラフ](plugins/inquiry-lab/skills/inquiry-lab-api/references/classifier.md) |
| 予測確率の較正とビンごとの件数 | `plot_calibration_curve` | [分類モデルのグラフ](plugins/inquiry-lab/skills/inquiry-lab-api/references/classifier.md) |

0.2.0では、分類専用だった `visualize.ml.classifier.plot_score_histogram` を
`visualize.common.plot_histogram` に置き換えています。呼出元はimport先を変更し、
対象列を `column="score"` のように指定してください。

## 開発

このリポジトリで分析手順やレポート雛形を保守するときは、[プラグインの保守方針](plugins/inquiry-lab/maintenance/policy.md)で各スキルの役割と変更先を確認し、テーマに応じて開発用 Skill を使います。

- 「EDA の観察結果をまとめる雛形を見直したい」など、分析の進行・探索に関する変更は [create-analysis-template](.agents/skills/create-analysis-template/SKILL.md) が扱います。
- 「特徴量候補を見送った根拠を比較レポートに残したい」など、モデルの改善・比較・診断に関する変更は [create-modeling-template](.agents/skills/create-modeling-template/SKILL.md) が扱います。

`plugins/inquiry-lab/skills/<テーマ名>/SKILL.md` の `description` は、どんな依頼で選ぶかが分かる短い説明にします。
本文では、目的と入力に応じて何を比べ、どの結果なら見立てを変え、どこで区切るかを示します。
進め方は簡潔にまとめ、出力レポートの雛形を `assets/`、条件に応じて使う詳しい方法を `references/` に置きます。
雛形は見出しと最低限の項目に絞り、執筆指示はSkillの出力節や参照文書へまとめます。
専門Skillの自動選択を無効にし、担当する入口から参照します。入口のanalyze・modelingは自動選択を有効にします。
繰り返し使う計算があれば、そのSkillの `scripts/` に同梱します。

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv build
```

`uv run tox` は Python 3.13 の pytest、Ruff（Polars のスタイル検査を含む）、ty を実行します。
個別に実行する場合は `uv run tox -e py313`、`uv run tox -e ruff`、`uv run tox -e ty` を使います。

分析画面を変更したときは、次のコマンドで会話内の表の表示と操作、登録、担当枝の自動表示、更新、下書きの宛先を確認できます。
テストは一時フォルダに分析先を作り、Codex への下書き要求は検証用の画面で受け止めます。
既存の Chromium を使う場合は `PLAYWRIGHT_CHROMIUM_EXECUTABLE` に実行ファイルを指定し、2行目だけ実行します。

```bash
uv run --with playwright playwright install chromium
uv run --with playwright python scripts/check_panel_ui.py
```

CLIは `src/inquiry_lab/cli.py`、展開処理は `src/inquiry_lab/workspace.py` にあります。
文章テンプレートは `src/inquiry_lab/templates/` に置き、配布パッケージに同梱しています。
汎用の結果・統合レポートの記入内容は[成果物の共通方針](plugins/inquiry-lab/skills/analyze/references/deliverables.md)、
テーマ別の記入内容は各Skillの出力手順を参照します。
EDA用run雛形の正本は `plugins/inquiry-lab/skills/eda/assets/result.md` です。変更時は同じ内容を
`src/inquiry_lab/templates/eda-result.md` へコピーします。テストで両者の一致を検査します。
開発方針、変更時に守る契約、配布物の確認方法は [AGENTS.md](AGENTS.md) を参照してください。

## コード・テンプレート・Skillの由来

`src/inquiry_lab/data.py` と `tests/test_data.py` はNotebook Workbenchの `data_ops.py` と
対応テストを基にしています（Apache-2.0、commit `a2ad2658e29034acfd15e51b8ee81df00f6a7cf7`）。
2026-11-06時点のローカル作業ツリーを確認し、データの取得・JSON表現・集計範囲を引き継ぎ、
エラー処理とCLI登録をinquiry-labの契約へ合わせました。Notebook Workbench側の同等CLIは維持します。

文章テンプレートはNotebook Workbenchの`analysis_templates`を基にしています
（commit `1b2fb66572a1e55fd504b6161a1cf156d09c70e9`、Apache-2.0）。
元の問い・結果・統合レポートの構成を保ち、Notebook固有の参照、実行状態への依存、
未実装の必須項目検査を示すmarkerを除去しています。

`analyze` はNotebook Workbenchの分析Skillと反復分析の設計を基にしています
（Apache-2.0、ベースcommit `a2ad2658e29034acfd15e51b8ee81df00f6a7cf7`）。
2026-11-03時点のローカル作業ツリーにある、未コミットの `SKILL.md` の変更と
未追跡の `references/iterative-analysis.md` も参照しました。
Notebook固有の実行・状態管理を切り離し、問いの整理、判断基準、結果に応じた進行を扱う形へ
変更しています。具体的な保存形式や記録の操作手順は含めていません。

`clarify` は、先の答えを受けて次の問いを選ぶこと、理由を添えて解釈を提案すること、資料から分かる事実を分析側で確かめることを、Matt Pocock の [grilling](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md) から取り入れています。
