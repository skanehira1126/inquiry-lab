---
name: inquiry-lab-api
description: "inquiry-labのPython APIで作図やtree操作を実装・修正する。利用できる関数の確認にも使う。"
---

# inquiry-labのAPIを使う

関数の確認だけなら適用可否と呼び出し例を返す。実装を頼まれたら、該当する参照を使って既存コードに組み込む。依頼の範囲で動作を確かめ、未実行ならその旨を示す。APIの確認自体に分析runやレポートは要らない。

- 図は分析で決めた対象・分割・除外規則と分母を保てるかで選ぶ。例えば `plot_count` の `normalize=True` は `hue` ごとの合計を分母にする。商品を `column`、店舗を `hue` にすると各店での商品別割合になり、入れ替えると各商品の店舗別割合になる。
- treeでは、過去の判断を確かめるなら親が保存した版を、出典の更新を調べるなら出典の現在のCoreを読む。

## 用途から選ぶ

| 行いたい処理 | 公開関数 | 実装時に読む参照 |
|---|---|---|
| 別の分析の結論を取り込み、再検証する | `InquiryTree.add_tree`・`adopt_tree`・`add_recheck` | [独立した分析の参照](references/tree.md) |
| 数値列の分布をヒストグラムと箱ひげ図で描く | `visualize.common.plot_histogram` | [ヒストグラム](references/histogram.md) |
| カテゴリ別の件数・群内割合を棒グラフで描く | `visualize.common.plot_count` | [カテゴリ別の件数・割合](references/count.md) |
| 2つの数値列の関係を散布図で描く | `visualize.common.plot_scatter` | [散布図](references/scatter.md) |
| 2値分類の識別性能をROC・AUCで示す | `visualize.ml.classifier.plot_roc_curve` | [分類モデルのグラフ](references/classifier.md) |
| 予測確率と実際の陽性率の対応を示す | `visualize.ml.classifier.plot_calibration_curve` | [分類モデルのグラフ](references/classifier.md) |

説明と利用環境が異なるときは、実行環境の版・関数の引数・docstringを確かめる。要件に合う関数がなければ不足を示し、分析条件を保てる別の実装を選ぶ。

## 描画時の共通仕様

- Pythonパッケージと [`visualize` extra](https://github.com/skanehira1126/inquiry-lab/blob/main/README.md#pythonからグラフを保存する) が必要。表のモジュール名に `inquiry_lab.` を付けてimportする。
- 入力はPolars DataFrame。指定列の欠損・非有限値は暗黙に除外されない。前処理が必要なら分析側で対象と理由を決める。
- `output` にはPNG（900×900 px）・SVG・PDFの保存先を渡す。runでは `artifacts/` に保存する。親ディレクトリは自動作成され、同名ファイルは上書きされる。
- 戻り値は保存先の `Path`。入力は変更せず、Figure・Axesや見た目の調整引数は公開しない。
