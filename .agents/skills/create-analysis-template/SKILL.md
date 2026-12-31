---
name: create-analysis-template
description: "inquiry-labの分析・EDA用スキルとレポート雛形を作成・改訂する。モデル系はcreate-modeling-template。"
---

# 分析用スキルとレポート雛形を保守する

その分野で何を見落としやすく、どの観測で判断を変えるかを考える。たとえば記録の減少が、発生頻度の低下でも収集漏れでも起こるなら、両者を見分ける比較と、区別できないときにも返せる答えに価値がある。

## どこに書くか

- 試行を選ぶ判断は [analyze](../../../plugins/inquiry-lab/skills/analyze/SKILL.md)、観察固有の判断と完了条件は各専門スキルに置く。モデル系は [create-modeling-template](../create-modeling-template/SKILL.md) を使う。
- 既存のスキルと問い・入力・返すものを比べる。データの構造に応じた見方は [EDA](../../../plugins/inquiry-lab/skills/eda/SKILL.md) の参照に加える。用途固有の判断がある場合は[追加基準](../../../plugins/inquiry-lab/maintenance/policy.md#スキルを追加する基準)を使う。
- `description` は近い依頼と区別できる短い説明にする。本文には結果で判断が分かれる点や、妥当性を保つために必要な順序を残す。案件ごとに選べる方法や閾値は、その選び方を示す。条件付きの詳細は使う場面から `references/` にリンクする。

## 何を返せば十分か

一回の観察か探索全体かで、どこまで判断して返すかが変わる。[記録](../../../plugins/inquiry-lab/skills/analyze/references/history-recording.md)と[委任の単位](../../../plugins/inquiry-lab/skills/analyze/references/tree.md#委任の単位)に沿い、個別のrunと統合レポートのどちらを誰が返すかを明確にする。予測用途には[データ利用方針](../../../plugins/inquiry-lab/skills/modeling/references/data-usage.md)が適用される。

レポートを伴う場合は[成果物の共通方針](../../../plugins/inquiry-lab/skills/analyze/references/deliverables.md)に沿い、結論から決め手・反証と原本を辿れるようにする。`assets/` の雛形は大章と最低限の項目に絞り、執筆上の判断は本文か参照文書に置く。

## 変更を確かめる

専門スキルを追加したら担当の入口から選べるようにし、[自動選択の方針](../../../plugins/inquiry-lab/maintenance/policy.md#スキル間の役割分担)に合わせる。専門スキルの `agents/openai.yaml` では `policy.allow_implicit_invocation: false` を指定する。

代表例の観測結果を変え、次の判断と結論がどう変わるかを見る。傾向なしと計測不能、予算到達で返す内容も考える。変更した構文・参照・雛形の整合性を確認する。
