---
name: galgame-regular-organizer
description: 通常コレクションの指定作品・発売版を整理する。複数作品の指定やメーカー整理からの呼び出しにも対応し、本体・BONUS・パッチ・関連メディア・全CGセーブの必要な工程をつなぐ。
---

# ギャルゲーの通常整理

全件調査は対象作品・発売版から始める。差分整理は追加・変更分と未完の項目を、個別調査は指定された商品・工程だけを扱う。再開の手順（`@skills/_shared/references/investigation-progress.md`）に従い、部分的な結果を作品全体に広げない。

## 範囲と保存先

開発元ごとのローカル規則（`@skills/_shared/layout/collection-overrides.md`）を確認し、引き継いだ判定があれば再利用する。

- 指定された作品・版ごとに、対象サイトと調査範囲（`@skills/_shared/references/investigation-progress.md#対象`）を確定する。メーカー全体の棚卸しはメーカー整理、抜きゲーは専用の整理手順を使う。
- 開発元の原名は共通の命名規則（`@skills/_shared/layout/collection-layout.md#ゲームフォルダの命名と媒体別の配置`）で作品ごとに確認する。
- 利用者指定・引き継いだ保存先を優先する。未指定の保存先は通常整理の配置（`@skills/_shared/layout/collection-layout.md#通常整理`）から必要な分だけ決め、保存先パラメータ（`@skills/AGENTS.md#destination-parameters`）で渡す。対象版や配置先が不明な項目は `deferred` とし、独立した工程を続ける。
- セット商品は[BOXの整理手順](references/collection-box.md)で同梱物と収録作を先に照合し、BOX全体と収録作個別の保存先を分ける。

## 依頼に含まれる工程

| 工程 | 渡すものと結果の使い方 |
| --- | --- |
| 本体の整理（`@skill:galgame-game-archive`） | 入力と既存のゲームフォルダ、媒体・付属資料・シリアルの該当する保存先。付属資料・同梱物の一覧を後続へ渡す。本体整理時は `game.unfound`・`game.notRequired` も解決し、棚卸しと必要な検索の後に `@skill:galgame-game-archive#本体マーカーの確定` へ判定根拠を渡す。 |
| 本体の検索（`@skill:galgame-release-search`） | 検索依頼、または本体収集で不足・破損がある版のみ。候補を利用者に提示し、選択待ちの間も他の工程を進める。本体収集不要の版は自動検索しない。 |
| 公式資料（`@skill:galgame-official-archive`） | BONUSや公式配布が対象、または複数工程で公式情報を共有する場合に使う。WEB音声・付属媒体・パッチの情報と取得済みファイルは担当工程へ渡す。 |
| 関連メディア（`@skill:galgame-media-organizer`） | 目録・同梱一覧・公式資料・既存ファイルと第2・第3分類の該当先を渡す。調査・画像・配置を一度に行い、商品ID、版、収録内容、所持状況、原本と利用用一式の対応を受け取る。 |
| 入手先・販売調査（`@skill:galgame-media-availability`） | 両分類の販売調査と、独立した音声を含む商品の音源調査。取得の可否と対象版の根拠を区別する。 |
| パッチ（`@skill:galgame-patch-archive`） | 対応版のゲームフォルダ、公式情報、既存パッチ、付属媒体と取り出した一式の実パス、種類別の保存先。 |
| 全CGセーブ（`@skill:galgame-save-archive`） | 機種・対象版、対応ゲームフォルダ、セーブ一式の保存先。 |

付属媒体の取り出し（`@skills/media/references/extraction.md`）で返った一式を、パッチまたはBONUS担当へ渡す。原本の配置と抽出の可否を別々に記録する。入手済みファイルはメディア整理に戻し、対象版と完全性を確認して配置する。

同梱物は保存先ごとに担当工程が一度だけ配置する。BOX内とメーカー側の二か所が必要な場合は両方を確認する。既に配置済みなら他の工程には実パスと出典を渡す。独立した画集・設定資料集の整理が対象なら、通常整理の `printMaterials` を使う。

## 集約と報告

- 配置後、整理結果の監査（`@skill:galgame-collection-audit`）で対象作品を確認する。メーカー整理からの依頼では、版ごとの結果、監査記録、商品ID別の変更点を返し、共通フォルダの照合と索引更新は呼び出し元に任せる。
- 直接の依頼では、索引更新が対象ならメディア索引（`@skill:galgame-media-index`）に既存JSON、差分と出力先を渡す。既存索引と対応する商品の追加・解決、マーカーや画像の変更があった場合も、明示的な除外がなければ該当IDの画像と出典を同期する。複数作品を同じ索引に反映する場合は一度にまとめる。
- 直接の依頼では共通フォルダと更新後の索引も対象範囲で一度だけ照合する。整理結果の二表（`@skills/_shared/references/organization-report.md`）を作品ごとに返す。
