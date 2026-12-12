# コレクションの分類と共通配置

Iドライブの通常整理で使う分類ごとのパス変数、パス、相対パスの基準を示す。利用者指定と確認済みの既存配置を優先する。

## Iドライブの通常整理

- 整理先の指定がない場合は、部分整理と完全整理の両方で既存メーカーと対象の発売版を確認する。対象版の既存フォルダを優先し、メーカーがどちらにもなければ部分整理を使う。候補が両方にあり対象版でも決められない場合は利用者に確認する。
- 音声はメーカー整理先から `audio.main`、`audio.other` の該当する下位分類、`mixedContent` を解決する。マーカーは対応する音声分類に置く。BONUSは確認済みのゲームフォルダから該当する `bonus.*` を解決する。
- パッチは対応版のゲームフォルダから該当する種別のテンプレートを解決する。単独配布か複数配布か未確認で番号付きのテンプレートがある種別では、両方を渡す。全CGセーブは `fullSavePathTemplate` の基準となるゲームフォルダを確定し、`{archiveName}` はそのまま渡す。
- 音声索引はメーカー別なら既存のメーカー整理先に1メーカー1ページで作る。完全整理・部分整理の統合索引は、別指定がなければ `audioIndex.combinedRoot` を使い、既存HTMLとJSONの名前・タイトルを保持する。索引内部の配置は [索引ファイルと画像の相対配置](../audio/galgame-audio-index/references/audio-index-layout.md) を使う。

## ファイルツリーの例

Iドライブの既存配置を基にした例。波括弧の部分は対象に合わせて置き換え、該当する内容があるフォルダだけを使う。

```text
I:/
├── コレクション - ギャルゲー - 部分整理/
└── コレクション - ギャルゲー - 完全整理/
    └── {publisher}/
        ├── 1. ゲーム - PC/
        │   └── [{releaseDateYYMMDD}] {title}/
        │       ├── GAME_FILES/
        │       ├── GAME_DISC/
        │       │   └── マニュアル・レーベル/
        │       ├── BONUS/
        │       │   └── ムービー/
        │       ├── PATCH/
        │       │   └── {patchPackageName}/
        │       ├── PATCH_CRACK/
        │       │   └── crack/
        │       ├── PATCH_UNCENSORED/
        │       │   └── uncensored patch{methodSuffix}/
        │       └── SAVE_FULL/
        │           └── {archiveName}/
        ├── 2. 音声/
        │   ├── {productName}/
        │   │   └── BK/
        │   └── {markerPrefix}{productName}.{extension}
        ├── 2. 音声 - ほか/
        │   └── WEBドラマ/
        ├── 3. 複合コンテンツ/
        └── 4. 画集・設定資料集/
```

## 分類

### ルートと作業領域

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件・説明 |
| --- | --- | --- | --- | --- |
| 部分整理 | `collectionRootNames.partial` | `コレクション - ギャルゲー - 部分整理` | `I:/` | 部分整理用 |
| 完全整理 | `collectionRootNames.complete` | `コレクション - ギャルゲー - 完全整理` | `I:/` | 完全整理用 |
| 統合音声索引の出力先 | `audioIndex.combinedRoot` | `I:/音声索引` | 絶対パス | 完全整理・部分整理の統合索引 |
| 作業記録・ログ・仮展開 | `workingArea.directoryName` | `游戏收藏整理记录` | 指定された作業場所 | 作業記録・ログ・仮展開の保存先 |
| 整理済みの元圧縮ファイル | `workingArea.processedArchives` | `処理済みアーカイブ` | 元圧縮ファイルがあった入力元フォルダ | 配置・検証済みの元圧縮ファイルの保管先 |
| 保護するプレイ用セーブ | `protectedSaveRoots` | `I:/セーブデータ` | 絶対パス | 整理対象から外す |

### メーカーと作品の分類

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件・説明 |
| --- | --- | --- | --- | --- |
| メーカー | `publisherPath` | `{publisher}` | コレクションのルート | `{publisher}` はメーカーの原名。 |
| PCゲーム | `pcGamePathTemplate` | `{publisher}/1. ゲーム - PC/[{releaseDateYYMMDD}] {title}` | コレクションのルート | `{publisher}` はメーカーの原名、`{releaseDateYYMMDD}` は6桁の発売日、`{title}` は作品名。対応版の既存フォルダを優先する。 |
| アルバム・OST・ドラマ・ASMR・付属ボイス・番組や出演者トークのCD | `audio.main` | `2. 音声` | メーカーの整理先 | — |
| 独立配信・ライブ・DLsite音声の親フォルダ | `audio.other` | `2. 音声 - ほか` | メーカーの整理先 | 該当する下位分類を使用 |
| 無料の独立WEBドラマ | `audio.webDrama` | `2. 音声 - ほか/WEBドラマ` | メーカーの整理先 | — |
| 無料の独立WEBラジオ | `audio.webRadio` | `2. 音声 - ほか/WEBラジオ` | メーカーの整理先 | — |
| 無料の独立WEBボイス | `audio.webVoice` | `2. 音声 - ほか/WEBボイス` | メーカーの整理先 | — |
| 無料のWEB公開曲 | `audio.webMusic` | `2. 音声 - ほか/WEB公開曲` | メーカーの整理先 | — |
| コンサート・ライブ | `audio.live` | `2. 音声 - ほか/ライブ` | メーカーの整理先 | — |
| DLsite音声 | `audio.dlsite` | `2. 音声 - ほか/DLsite音声` | メーカーの整理先 | — |
| 非音声の独立した内容を含む並列セット・複合特典DLC | `mixedContent` | `3. 複合コンテンツ` | メーカーの整理先 | — |
| 画集・設定資料集 | `printMaterials` | `4. 画集・設定資料集` | メーカーの整理先 | — |

### ゲームと同梱物の分類

#### ゲームフォルダの命名と媒体別の配置

- 公式の製品情報・更新履歴と手元のメディアを照合し、ゲーム本編が同じパッケージ版とダウンロード版は、発売日が異なっていても一つの作品フォルダにまとめる。初出のゲーム版と、初出とゲーム本編が同じと確認した発売形態のフォルダ名には作品名を使い、`初回限定版`・`DL版`・`Disc版` などの発売形態を示す表記を省く。手元に一種類しかない場合も同じ命名を使い、固有タイトルに含まれる語は維持する。ディスクイメージとディスク由来の資料は `GAME_DISC`、ダウンロード版のインストール一式や展開済みゲーム本体は `GAME_FILES` に置き、所持する媒体のフォルダだけを作る。`released_date` とフォルダ名の `{releaseDateYYMMDD}` には同じゲーム版のうち確認できた最も早い発売日を使い、各発売形態とその発売日は出典とともに記録する。
- Windows 10 対応のための改修、HD化、ゲーム本編の収録内容の追加など、実質的な差がある版は、区別に必要な版名を付けた別フォルダにする。版の違いが未確認なら既存の配置を維持し、版を特定してからまとめる。

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件・説明 |
| --- | --- | --- | --- | --- |
| ダウンロード版のインストール一式・展開済みのゲーム本体 | `gameFiles.directory` | `GAME_FILES` | 対応ゲームフォルダ | インストール一式、または実行ファイルとゲームデータ一式。既存の `GAME_FIELS` は旧表記として照合対象に含める |
| ゲームディスク | `gameDisc.directory` | `GAME_DISC` | 対応ゲームフォルダ | 既存のディスク別構成を維持 |
| 同梱マニュアル・レーベル・ジャケット | `gameDisc.materials` | `GAME_DISC/{discMaterialTypes}` | 対応ゲームフォルダ | `{discMaterialTypes}` には保存した種類だけを使う。複数なら `マニュアル`、`レーベル`、`ジャケット` の順に `・` でつなぐ。例は `レーベル`、`マニュアル・ジャケット`。既存の適切なディスク側の配置を優先する。 |
| 公式BONUSの親フォルダ | `bonus.root` | `BONUS` | 対応ゲームフォルダ | 公式素材・付属物の親フォルダ |
| 公式素材・漫画・短編・テーマなど | `bonus.byPurpose` | `BONUS/{purpose}` | 対応ゲームフォルダ | `{purpose}` はBONUSの用途名。 |
| 単独の宣伝映像 | `bonus.movies` | `BONUS/ムービー` | 対応ゲームフォルダ | — |
| フライヤー | `bonus.flyers` | `BONUS/フライヤー` | 対応ゲームフォルダ | 確認済みの配置例 |
| 店舗特典 | `bonus.shopExtras` | `BONUS/店舗特典` | 対応ゲームフォルダ | 確認済みの配置例。音声や複合セットは内容による分類を優先 |
| 公式修正などの親フォルダ | `patch.update` | `PATCH` | 対応ゲームフォルダ | 通常パッチの親フォルダ |
| 公式修正などのパッチ一式 | `patch.updatePackage` | `PATCH/{patchPackageName}` | 対応ゲームフォルダ | `{patchPackageName}` はパッチ一式のフォルダ名。 |
| 認証回避・ディスク不要パッチ | `patch.crack` | `PATCH_CRACK/crack` | 対応ゲームフォルダ | — |
| 複数の独立した認証回避・ディスク不要パッチ | `patch.crackNumbered` | `PATCH_CRACK/crack{number}` | 対応ゲームフォルダ | `{number}` は同じゲーム版におけるパッチ一式ごとの通し番号。 |
| 無修正パッチ | `patch.uncensored` | `PATCH_UNCENSORED/uncensored patch{methodSuffix}` | 対応ゲームフォルダ | `{methodSuffix}` は ` (AI)` または ` (Hand Drawn)`。先頭に半角スペースを1つ含め、制作方式が未確認なら空文字。 |
| 複数の独立した無修正パッチ | `patch.uncensoredNumbered` | `PATCH_UNCENSORED/uncensored patch {number}{methodSuffix}` | 対応ゲームフォルダ | `{number}` は同じゲーム版における別配布ごとの通し番号。`{methodSuffix}` は単独の無修正パッチと同じ条件で付ける。 |
| 全CG・全回想セーブ | `fullSavePathTemplate` | `SAVE_FULL/{archiveName}` | 対応ゲームフォルダ | `{archiveName}` は作品の英語名の略称。 |

### 整理先の音声商品

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件・説明 |
| --- | --- | --- | --- | --- |
| 音声商品 | `audio.product` | `{productName}` | 該当する音声分類 | `{productName}` はファイル名先頭のマーカー記号を含まない規定の商品名。商品単位のフォルダに使う。 |
| 未所持の占位 | `audio.placeholder` | `{markerPrefix}{productName}.{extension}` | 該当する音声分類 | `{markerPrefix}` はマーカー規則で決めた記号と空白（該当しなければ空文字）。`{productName}` は規定の商品名、`{extension}` は先頭のドットを除く実ファイルの拡張子。画像を優先し、見つからなければ空TXT。 |
| ブックレット・スキャン一式 | `audio.artwork.booklet` | `BK` | 音声商品フォルダ | 複数ページ・複数画像の一式 |
| 単体の封面・盤面・封底 | `audio.artwork.single` | `{artworkStem}.{extension}` | 音声商品フォルダ | `{artworkStem}` は `Cover`、`Disc`、`Back` のいずれか。`{extension}` は先頭のドットを除く実ファイルの拡張子。 |

## 共通の配置

- 音声が主商品で、資料や映像が明確に音声の付属特典ならセットごと `audio.main` に置く。曲とドラマが混在する純音声も同様。MP4等は中身で判定する。主従不明の複合セットや、まとまりを維持すべき特典DLCは一式のまま扱う。Fantiaの有料音声や有料の短編ドラマは音声商品として扱う。
- 独自構成は既存の例を優先する。例は CRYSTALiA の特典DLC、あざらしそふとの作品別構成、HOOKSOFT の音声内分類。完全整理の `Lose` はそのメーカーへの明示依頼がある場合のみ変更する。分類フォルダは保存する内容がある場合に作る。
- ゲーム同梱のマニュアル・レーベル・ジャケットは、対応する既存のゲームディスクフォルダを確認し、`gameDisc.materials` に従って配置する。対応先がなければ `bonus.root` 内の既存位置を維持して報告する。
