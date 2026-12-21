# コレクションの分類と共通配置

通常整理と抜きゲー整理の保存先を定義する。利用者指定と確認済みの既存配置を優先する。

パスの定義は [collection-layout.toml](collection-layout.toml) で管理し、基準の `roots.*` は環境変数を優先し、未設定時は `SKILLS_ROOT` 内の `_shared/.local/paths.toml`（[設定例](paths.example.toml)）から取得する。表の分類と用途はこの文書で管理する。`skills/` で `python -B _shared/scripts/check_layout.py --sync` を実行すると既存行のパスとルート名が更新される。

## 通常整理

- 整理先の指定がない場合は、部分整理と完全整理の両方で既存メーカーと対象の発売版を確認する。対象版の既存フォルダを優先し、メーカーがどちらにもなければ部分整理を使う。候補が両方にあり対象版でも決められない場合は利用者に確認する。
- 音声はメーカー整理先から `audio.main`、`audio.other` の該当する下位分類、`mixedContent` を解決する。マーカーは対応する音声分類に置く。BONUSは確認済みのゲームフォルダから該当する `bonus.*` を解決する。
- パッチは対応版のゲームフォルダを基準にする。修正の配布形態が未確定なら `patch.update` と `patch.updatePackage` を、番号の要否が未確定なら該当種別の単独用と番号付きを渡す。全CGセーブは `fullSavePathTemplate` の基準となるゲームフォルダを確定し、`{archiveName}` はそのまま渡す。
- 音声索引はメーカー別なら既存のメーカー整理先に1メーカー1ページで作る。完全整理・部分整理の統合索引は、別指定がなければ `audioIndex.root` を使い、既存HTMLとJSONの名前・タイトルを保持する。索引内部の配置は索引ファイルと画像の相対配置（`@skills/audio/galgame-audio-index/references/audio-index-layout.md`）を使う。

## ファイルツリーの例

通常整理・抜きゲー整理・作業領域の例。波括弧の部分は対象に合わせて置き換え、該当する内容があるフォルダだけを使う。

```text
${roots.collection}/
├── セーブデータ/  （保護対象）
├── 音声索引/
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
        │       │   ├── update101.zip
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

${roots.nukige}/
└── コレクション - ギャルゲー - 抜きゲー/
    └── [{publisher}][{releaseDateYYMMDD}] {title}/
        ├── ALBUM/
        └── SPECIAL/

${roots.workspace}/
└── 游戏收藏整理记录/
```

## 分類

### ルートと作業領域

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件・説明 |
| --- | --- | --- | --- | --- |
| 部分整理 | `collection.partial` | `コレクション - ギャルゲー - 部分整理` | `roots.collection` | 部分整理用 |
| 完全整理 | `collection.complete` | `コレクション - ギャルゲー - 完全整理` | `roots.collection` | 完全整理用 |
| 抜きゲー | `collection.nukige` | `コレクション - ギャルゲー - 抜きゲー` | `roots.nukige` | 作業途中の指定先を優先 |
| 統合音声索引の出力先 | `audioIndex.root` | `音声索引` | `roots.collection` | 完全整理・部分整理の統合索引 |
| 作業記録・ログ・仮展開 | `workspace.archive` | `游戏收藏整理记录` | `roots.workspace` | 作業記録・ログ・仮展開の保存先 |
| 整理済みの元圧縮ファイル | `workingArea.processedArchives` | `処理済みアーカイブ` | 元圧縮ファイルがあった入力元フォルダ | 配置・検証済みの元圧縮ファイルの保管先 |
| 保護するプレイ用セーブ | `save.live` | `セーブデータ` | `roots.collection` | 整理対象から外す |

### メーカーと作品の分類

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件・説明 |
| --- | --- | --- | --- | --- |
| 抜きゲーの作品 | `nukige.game` | `[{publisher}][{releaseDateYYMMDD}] {title}` | 抜きゲーのルート | メーカー階層なし。命名は下記PCゲームと共通 |
| 抜きゲーの音声 | `nukige.audio` | `ALBUM` | 対応ゲームフォルダ | 通常整理の音声下位分類もここに集約 |
| 抜きゲーの複合特典 | `nukige.mixed` | `SPECIAL` | 対応ゲームフォルダ | 一式を保持 |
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

- **版を分ける基準**　公式情報・更新履歴と現物を照合する。本編が同じパッケージ版とDL版は発売日が違っても同じフォルダに置く。Windows 10対応の改修、HD化、本編の追加など実質的な差がある版は、識別に必要な版名を付けて分ける。
- **作品名**　初出版とそれに本編が一致する版は、手元に一種類しかなくても `初回限定版`・`DL版`・`Disc版` などを省く。固有タイトルの一部は残す。
- **日付**　`released_date` と `{releaseDateYYMMDD}` は同じ版で確認した最も早い発売日を使う。版を絞り切れず日付が必要なら、該当し得る版の最も早い発売日を暫定採用し、候補と出典を記録する。推定日だけで版を統合したり既存資料を移したりしない。
- **媒体**　下表のうち、実際に所持する媒体のフォルダだけ作る。発売形態とそれぞれの発売日は出典付きで残す。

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
| 公式修正などの親フォルダ | `patch.update` | `PATCH` | 対応ゲームフォルダ | 公式修正の単一原本は配布時の名前で直下に保存 |
| 公式修正などのパッチ一式 | `patch.updatePackage` | `PATCH/{patchPackageName}` | 対応ゲームフォルダ | `{patchPackageName}` は複数ファイルの一式や同名原本を区別するフォルダ名。 |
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
