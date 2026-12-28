---
name: galgame-nukige-organizer
description: 抜きゲーの作品別フォルダを整理する。整理途中の指定先にも対応し、本体・BONUS・パッチ・全CGセーブと、ALBUMの音声資料・画像マーカー、SPECIALの複合特典を扱う。
---

# 抜きゲーコレクションの整理

調査記録（`@skills/_shared/references/investigation-progress.md`）は対象ゲームごとに残す。ローカル限定の依頼では外部調査を行わない。

## 作品と保存先

- 指定のルートを使う。未指定時は `collection.nukige`。整理途中の指定先から別ルートへ移さない。メーカー階層を設けず、ルート直下の対応版を確認する。新規は `nukige.game`。作品フォルダを基準に `nukige.audio` と `nukige.mixed` を解決し、各工程にはその絶対パスを渡す。開発元・日付・版・媒体は共通の命名規則（`@skills/_shared/layout/collection-layout.md#ゲームフォルダの命名と媒体別の配置`）に従う。
- すべて対応する作品フォルダ内に置く。既存の分類と指定先を優先し、必要なフォルダだけ作る。未定の新分類には 保存先パラメータ（`@skills/AGENTS.md#destination-parameters`）として `deferred` を渡し、元の場所・作品・内容を報告する。本体・BONUS・パッチ・セーブはゲームフォルダ基準の相対配置（`@skills/_shared/layout/collection-layout.md#ゲームと同梱物の分類`）だけを再利用する。通常コレクションのルートやメーカー階層は補わない。

## 依頼に含まれる工程

| 工程 | このコレクションでの扱い |
| --- | --- |
| 本体の整理（`@skill:galgame-media-archive`） | 作品内の媒体・付属資料・シリアルの該当する保存先を渡し、同梱物を確認する。本体整理時は `game.unfound`・`game.notRequired` も解決し、棚卸しと必要な検索の後に `@skill:galgame-media-archive#本体マーカーの確定` へ判定根拠を渡す。 |
| 本体の検索（`@skill:galgame-release-search`） | 検索依頼、または本体収集で不足・破損がある版だけを調べる。本体収集不要の版は自動検索しない。 |
| 公式資料（`@skill:galgame-official-archive`） | 公式BONUSと特典情報を確認する。公式WEB音声の取得は明示依頼時のみ。パッチの配布情報を引き継ぐ。 |
| 音声の整理（`@skill:galgame-audio-organizer`） | この整理先では個別の下位分類を指定せず、`audio.main` と `audio.other` の両方に同じ音声保存先を渡す。WEB配信・ライブなども同じ場所にまとめる。音声付属のBK等は商品と一緒に置く。 |
| 複合特典 | 独立した映像などを並列収録する一式は `mixedContent` に複合特典の保存先を指定する。既に配置済みなら実パスだけを後続へ渡す。 |
| パッチ（`@skill:galgame-patch-archive`） | 対象版・種類別の保存先と、該当する複合特典の実パスを渡す。 |
| 全CGセーブ（`@skill:galgame-save-archive`） | 対応版と保存先を渡す。略称が未確定のテンプレートには `{archiveName}` を残す。 |

## 音声の範囲と報告

音声は商品・版・収録内容・ローカル所持状況と画像を確認する。未所持商品のマーカーは音声整理の共通規則に従い、音声と同じ保存先に置く。音源の入手先・販売価格・在庫の調査、音声索引の作成・同期は呼び出さず、進捗の分母にも含めない。

配置後、整理結果の監査（`@skill:galgame-collection-audit`）で対象作品と作品内の音声・複合特典を確認する。

作品別の二表（`@skills/_shared/references/organization-report.md`）に、追加・交換した画像マーカー、画像が見つからなかった商品、配置を保留した資料を含める。
