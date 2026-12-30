# inquiry-lab 開発ガイド

レビューで発見した問題のレポートは必ず日本語で記載する。

分析の進め方・採否・終了はエージェントが判断し、Python CLI はワークスペースの作成、記録・復元、データの基本確認を担う。公開仕様は変更に関係する [README](README.md) の節と現行の実装・テストで確認する。

## スキルを変更するとき

- [保守方針](plugins/inquiry-lab/maintenance/policy.md)に役割分担と追加基準がある。分析の入口は `analyze` と `modeling`、実装支援は `inquiry-lab-api`。専門スキルは入口から参照するか明示して使う。
- 分析の進行や観察の設計には [create-analysis-template](.agents/skills/create-analysis-template/SKILL.md)、モデル改善や診断の設計には [create-modeling-template](.agents/skills/create-modeling-template/SKILL.md) を使う。
- 方法を選べる場面では、選択を変える証拠や制約を示す。共通の取り決めは[記録](plugins/inquiry-lab/skills/analyze/references/history-recording.md)、[委任・再開](plugins/inquiry-lab/skills/analyze/references/tree.md)、[予測用データの利用](plugins/inquiry-lab/skills/modeling/references/data-usage.md)の該当箇所で保守する。

## 実装で守る契約

- [CLI](src/inquiry_lab/cli.py) のハンドラーは `argparse` の `set_defaults(func=...)` で登録し、`func(**args)` で呼び出す。
- [ワークスペース](README.md#cliの動作)では既存データを保護する。`init` は新規ディレクトリに限り、`run new` は欠番を埋めず最大番号の次を確保する。失敗時の後始末は今回作った範囲に限る。run番号と履歴の `sequence` は独立している。
- 共有treeのCLI更新は読み込みから保存までをロックする。再検証・採用に使った時点の結論を保存し、現在の出典と区別する。[独立分析の扱い](README.md#独立した分析を前提に使う)
- 配布したテンプレートは作業ディレクトリに依存しないよう `importlib.resources` から読む。EDAの[正本](plugins/inquiry-lab/skills/eda/assets/result.md)を変更したら[同梱版](src/inquiry_lab/templates/eda-result.md)にも反映し、一致を確認する。Notebook Workbench由来の変更では[由来とライセンス](README.md#コードテンプレートskillの由来)を確認する。
- データ確認では[走査範囲・欠損・表示の省略](plugins/inquiry-lab/skills/eda/references/data-inspection.md)を区別する。可視化用の依存は `visualize` extraに分け、[公開APIの仕様と例](plugins/inquiry-lab/skills/inquiry-lab-api/SKILL.md)を実装に合わせる。

## 変更に応じた検証

- 文書は参照先・実装との整合性と `git diff --check` を確認する。スキルの選択条件を変えたら、該当する依頼と近い対象外の依頼で区別できるか確かめる。
- コードやテンプレートは[開発用の検証](README.md#開発)に沿って pytest、Ruff、ビルドを実行する。配布設定や同梱内容を変えたら、wheelを別環境に導入し、リポジトリ外で `init` の生成物を確認する。
- プラグイン定義はJSON、スキル参照、[marketplace](.agents/plugins/marketplace.json)からの読み込みを確認する。
