---
name: galgame-nukige-organizer
description: 抜きゲーの作品別フォルダを整理する。整理途中の指定先にも対応し、本体・BONUS・パッチ・全CGセーブと、ALBUMの音声資料・画像マーカー、SPECIALの複合特典を扱う。
---

# 抜きゲーコレクションの整理

[調査記録](../../_shared/investigation-progress.md) は対象ゲームごとに残す。ローカル限定の依頼では外部調査を行わない。

## 作品と保存先

- 指定のルートを使う。未指定時は `H:/コレクション - ギャルゲー - 抜きゲー`。整理途中の指定先から別ルートへ移さない。メーカー階層を設けず、ルート直下の対応版を確認する。新規は `[{publisher}][{releaseDateYYMMDD}] {title}`。日付・版・媒体は [共通の命名規則](../../_shared/collection-layout.md#ゲームフォルダの命名と媒体別の配置) に従う。
- すべて対応する作品フォルダ内に置く。既存の分類と指定先を優先し、必要なフォルダだけ作る。未定の新分類には [保存先パラメータ](../../AGENTS.md#destination-parameters) として `deferred` を渡し、元の場所・作品・内容を報告する。本体・BONUS・パッチ・セーブは[ゲームフォルダ基準の相対配置](../../_shared/collection-layout.md#ゲームと同梱物の分類)だけを再利用する。通常コレクションのルートやメーカー階層は補わない。

## 依頼に含まれる工程

| 工程 | このコレクションでの扱い |
| --- | --- |
| [本体の整理](../../archive/galgame-media-archive/SKILL.md) | 作品内の媒体別保存先を渡し、同梱物を確認する。 |
| [本体の検索](../../archive/galgame-release-search/SKILL.md) | 検索依頼、または本体収集で不足・破損がある版だけを調べる。 |
| [公式資料](../../archive/galgame-official-archive/SKILL.md) | 公式BONUSと特典情報を確認する。公式WEB音声の取得は明示依頼時のみ。パッチの配布情報を引き継ぐ。 |
| [音声の整理](../../audio/galgame-audio-organizer/SKILL.md) | この整理先では個別の下位分類を指定せず、`audio.main` と `audio.other` の両方に `ALBUM` を渡す。WEB配信・ライブなども同じ場所にまとめる。音声付属のBK等は商品と一緒に置く。 |
| 複合特典 | 独立した映像などを並列収録する一式は `mixedContent` に `SPECIAL` を指定する。既に配置済みなら実パスだけを後続へ渡す。 |
| [パッチ](../../archive/galgame-patch-archive/SKILL.md) | 対象版・種類別の保存先と、該当する `SPECIAL` 内の特典を渡す。 |
| [全CGセーブ](../../archive/galgame-save-archive/SKILL.md) | 対応版と保存先を渡す。略称が未確定のテンプレートには `{archiveName}` を残す。 |

## 音声の範囲と報告

音声は商品・版・収録内容・ローカル所持状況と画像を確認する。未所持商品のマーカーは音声整理の共通規則に従い、`ALBUM` に置く。音源の入手先・販売価格・在庫の調査、音声索引の作成・同期は呼び出さず、進捗の分母にも含めない。

[作品別の二表](../../_shared/organization-report.md) に、追加・交換した画像マーカー、画像が見つからなかった商品、配置を保留した資料を含める。
