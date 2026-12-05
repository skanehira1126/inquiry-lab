# inquiry-lab の保守方針

inquiry-lab は、データを理解したい人や予測モデルの変更を判断したい人のために、問いの合意から観察・比較・報告までを支える。利用者が、今回どこまで答えられたか、その答えをどの観測が支えているかを確かめられることを優先する。

## 設計で迷ったとき

- 試行の範囲と終了条件は、利用者の問い・判断基準・予算で決める。目的や制約の解釈で答えが変わるときに対話へ戻る。担当する比較や診断を終えた専門スキルは、確認できた範囲と根拠を呼出元に返す。
- 全体進行担当が試行を選び、Core・共有履歴・統合レポートを取りまとめる。委任では仮説・調査の担当を決め、実装補助には作業に必要な条件を渡す。単独実行の出力先は各スキルの契約に従う。CLI は記録の保存・表示を担い、分析の実行手段は案件に合わせる。[委任の単位](../skills/analyze/references/tree.md#委任の単位)・[記録手順](../skills/analyze/references/history-recording.md)
- 結論から判断と原本を辿れるようにする。詳しい経過は履歴と run に、結論の理解に必要な数値や反証は報告本文に置く。雛形には章立てと最低限の項目を置き、執筆要件はスキル本文か参照文書で保守する。[成果物の共通方針](../skills/analyze/references/deliverables.md)

## スキル間の役割分担

分析を自動選択する入口は `analyze` と `modeling`。分析の専門スキルは入口から参照するか、利用者が明示して使う。実装支援の `inquiry-lab-api` は公開関数の確認や利用時にも自動選択できる。

| スキル | 利用者・呼出元に返すものと判断の範囲 |
|---|---|
| [analyze](../skills/analyze/maintenance/policy.md) | データや現象を理解したい利用者のために観察・診断を選び、計画、再開、継続・停止、総評を担う。 |
| [clarify](../skills/clarify/maintenance/policy.md) | 利用者と合意した問いと、どこまで分かれば十分かを返す。目的の相談だけでも完了できる。 |
| [proxy-measure-design](../skills/proxy-measure-design/SKILL.md) | 直接測れない性質について、目的に照らして検証した指標の定義と適用範囲、または定義を見送る根拠を返す。 |
| [eda](../skills/eda/maintenance/policy.md) | データの特徴・限界を、一つの観察計画に基づく run として返す。追加の問いは候補として渡す。 |
| [eda-loop](../skills/eda-loop/maintenance/policy.md) | 全体進行担当は反復探索を別担当に委任できる。ループ担当が次の観察と停止を判断し、委任時は統合した知見を全体進行担当に返す。 |
| [modeling](../skills/modeling/maintenance/policy.md) | モデルを作る・変える利用者のために、学習・診断を基に次の試行、全体の採否と終了を決める。範囲指定の比較はその結果を返す。 |
| [models-understanding](../skills/models-understanding/maintenance/policy.md) | 学習済みモデルの構成・性能・入力依存・変更履歴を読み、振る舞いの説明と未確認事項を run で返す。 |
| [error-analysis](../skills/error-analysis/maintenance/policy.md) | 予測と正解を照合し、指定範囲でどこにどの程度の誤差があるかを診断する。改善実験は呼出元が判断する。 |
| [parameter-tuning](../skills/parameter-tuning/maintenance/policy.md) | 基準設定と候補を同条件で比べ、推奨と根拠を返す。採否は委任された範囲で決める。 |
| [feature-design](../skills/feature-design/maintenance/policy.md) | 特徴量の候補を設計し、再学習で表現を比較する。性能・入力依存・処理負担から委任範囲で採否を判断する。 |
| [analysis-testing](../skills/analysis-testing/maintenance/policy.md) | 設定の読込、前処理、結合、学習・推論での情報の混入を実際の処理で確かめ、失敗例と再実行方法を返す。 |
| [inquiry-lab-api](../skills/inquiry-lab-api/maintenance/policy.md) | 実装担当に公開関数の適用条件・使い方を返し、実装依頼ではコードに組み込む。分析方法と評価対象は分析側が決める。 |

## スキルを追加する基準

誰が何を判断するために呼ぶのか、何を受け取ればその作業を終えられるかを、最も近いスキルと比べる。たとえば EDA に反復観測の見方を加えても、返すものは一回分の観察結果なので `eda` の参照を拡張する。観察結果を読んで次の依頼を決め、複数回の知見を統合する仕事には、固有の終了判断がある。

独立した依頼・成果物・終了判断を持つ分析テーマは、担当する入口から選べる専門スキルとして追加する。共通の記録手順と、予測用途ならモデル開発のデータ利用方針を参照する。API の呼び方や同じ検証の別手法を足す場合は、その判断をすでに担うスキルの参照文書と選択条件を更新する。[モデル開発のデータ利用方針](../skills/modeling/references/data-usage.md)
