---
name: create-modeling-template
description: "inquiry-labのモデル構築・改善・診断用スキル、参照文書、レポート雛形を作成・改訂する。"
---

# モデル系スキルとレポート雛形を保守する

どの証拠が加われば、候補の採否や次に試す仮説が変わるか。データや計算予算で変わる手法・試行数は選ぶ根拠を示し、比較の妥当性を守る条件は明示する。

## どの判断を変えるか

- 次の試行・全体の採否・終了は [modeling](../../../plugins/inquiry-lab/skills/modeling/SKILL.md)、設定の選定は [parameter-tuning](../../../plugins/inquiry-lab/skills/parameter-tuning/SKILL.md)、特徴量の表現・比較は [feature-design](../../../plugins/inquiry-lab/skills/feature-design/SKILL.md) が担う。
- [models-understanding](../../../plugins/inquiry-lab/skills/models-understanding/SKILL.md) と [error-analysis](../../../plugins/inquiry-lab/skills/error-analysis/SKILL.md) は改善中の診断と、[analyze](../../../plugins/inquiry-lab/skills/analyze/SKILL.md) からの診断だけの依頼の両方を扱う。`description` からモデルを変える依頼と診断だけの依頼を区別できるようにする。
- 分割の役割とtest評価・再評価は[データ利用方針](../../../plugins/inquiry-lab/skills/modeling/references/data-usage.md)、委任・再開は[モデルの引き継ぎ](../../../plugins/inquiry-lab/skills/modeling/references/tree.md)に集約する。

## 結果から判断を辿れるか

基準と候補で何を揃え、何を変えれば狙った効果が読めるかを示す。たとえば主指標が並んだとき、許容範囲内で処理負担を軽くできた場合と、ばらつきが大きく許容低下を超える可能性が残る場合で、採用・現行維持・保留の根拠がどう変わるかを考える。

専門スキルのrunから比較条件と根拠を、[統合レポート](../../../plugins/inquiry-lab/skills/modeling/assets/report.md)から採用中の構成・基準からの変化・停止理由を辿れるようにする。執筆指示はスキル本文か参照文書に、読者に示す項目は `assets/report.md` に置く。見送りや診断だけの依頼にも当てはめ、変更した構文・呼出元・雛形との整合性を確かめる。
