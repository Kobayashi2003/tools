# コレクションの分類と共通配置

通常整理・抜きゲー共通。利用者指定と確認済みの既存配置を優先する。開発元固有の階層や対象外の範囲は[ローカル規則](collection-overrides.md)で確認する。

パスの定義は [collection-layout.toml](collection-layout.toml) で管理し、基準の `roots.*` は環境変数を優先し、未設定時は `SKILLS_ROOT` 内の `_shared/.local/paths.toml`（[設定例](paths.example.toml)）から取得する。表の分類と用途はこの文書で管理する。`skills/` で `python -B _shared/scripts/check_layout.py --sync` を実行すると既存行のパスとルート名が更新される。

## 保存名の変換

1. 開発元・作品・商品の原名で照合し、版、日付、マーカーを決める。検索語、表示名、ID、除外リストには原名を使う。
2. 新しく付けるファイル名・フォルダ名だけを変換する。`@skills/_shared/scripts/paths.py` はテンプレート内の名称を自動変換する。単独の保存名には `--filename` を使う。`\ / : * ? " < >` と縦線を順に `＼ ／ ： ＊ ？ ＂ ＜ ＞ ｜` に、改行は1回につき `_` に置き換える。例として `A/B: Side?` は `A／B： Side？` になる。指定パス全体、テンプレートの区切り、配布物内部の名前には適用しない。
3. 予約名、末尾の空白・ピリオド、残る制御文字は保留する。変換後の候補を同じ親フォルダの既存名・今回の予定名と大文字小文字を区別せず比較する。例として `A/B` と `A／B` が重なる場合、同一商品・同一版の確認前に上書きや統合をせず、原名と保存先を報告する。

## 通常整理

- 未指定なら部分整理・完全整理の両方でメーカーと対象版を探す。対象版を優先し、新規メーカーは部分整理へ。両方に候補があり版でも決まらなければ利用者に確認する。
- メーカーの整理先から `audio.main`、`audio.web` の該当する下位分類、`otherMedia` を解決する。原本・利用用一式とマーカーは商品単位の分類（`@skills/media/references/classification.md`）に従う。BONUSは確認済みのゲームフォルダから該当する `bonus.*` を解決する。
- パッチは対応版のゲームフォルダを基準にする。修正の配布形態が未確定なら `patch.update` と `patch.updatePackage` を、番号の要否が未確定なら該当種別の単独用と番号付きを渡す。全CGセーブは `fullSavePathTemplate` の基準となるゲームフォルダを確定し、`{archiveName}` はそのまま渡す。
- メディア索引はメーカー別なら既存のメーカー整理先に1メーカー1ページで作る。完全整理・部分整理の統合索引は、別指定がなければ `mediaIndex.root` を使い、統合索引の配置と題名を使う。索引内部の配置は索引ファイルと画像の相対配置（`@skills/media/galgame-media-index/references/media-index-layout.md`）を使う。

## ファイルツリーの例

通常整理・抜きゲー整理・作業領域の例。波括弧の部分は対象に合わせて置き換え、該当する内容があるフォルダだけを使う。

```text
${roots.collection}/
├── セーブデータ/  （保護対象）
├── メディア索引/
├── コレクション - ギャルゲー - 部分整理/
└── コレクション - ギャルゲー - 完全整理/
    └── {developer}/
        ├── 1. ゲーム - PC/
        │   ├── [YYMMDD] 本体を探している作品/
        │   │   └── GAME_UNFOUND.txt
        │   ├── [YYMMDD] 専用資料のある再販BOX/
        │   │   ├── GAME_NOT_REQUIRED.txt
        │   │   └── ALBUM/
        │   │       └── [ABCD-001] 特典CD/
        │   ├── [YYMMDD] 記念BOX/
        │   │   ├── GAME_DISC/
        │   │   │   └── Disc 01「作品A」/
        │   │   ├── ALBUM/
        │   │   │   └── Disc 02「作品A」[ABCD-002] サウンドトラック/
        │   │   └── SPECIAL/
        │   │       └── Disc 03「デジタル特典集」/
        │   └── [{releaseDateYYMMDD}] {title}/
        │       ├── SERIAL.txt
        │       ├── GAME_FILES/
        │       ├── GAME_DISC/
        │       │   └── マニュアル・レーベル/
        │       ├── BONUS/
        │       │   ├── ミニゲーム/
        │       │   │   └── {title}/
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
        ├── 1. ゲーム - 家庭用/
        ├── 2. 音声/
        │   ├── {productName}/
        │   │   └── BK/
        │   └── {markerPrefix}{productName}.{extension}
        ├── 2. 音声 - WEB公開/
        │   ├── WEBドラマ/
        │   ├── WEBラジオ/
        │   ├── WEBボイス/
        │   └── WEB公開曲/
        ├── 3. その他のメディア/
        │   └── [YYMMDD]「作品名」追加データディスク/
        └── 4. 画集・設定資料集/

${roots.nukige}/
└── コレクション - ギャルゲー - 抜きゲー/
    └── [{developer}][{releaseDateYYMMDD}] {title}/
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
| 統合メディア索引の出力先 | `mediaIndex.root` | `メディア索引` | `roots.collection` | 完全整理・部分整理の統合索引 |
| 作業記録・ログ・仮展開 | `workspace.archive` | `游戏收藏整理记录` | `roots.workspace` | 作業記録・ログ・仮展開の保存先 |
| 整理済みの元圧縮ファイル | `workingArea.processedArchives` | `処理済みアーカイブ` | 元圧縮ファイルがあった入力元フォルダ | 検証済みで削除許可のない外包（`@skills/AGENTS.md#original-release-archives`） |
| 保護するプレイ用セーブ | `save.live` | `セーブデータ` | `roots.collection` | 整理対象から外す |

### メーカーと作品の分類

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件・説明 |
| --- | --- | --- | --- | --- |
| 抜きゲーの作品 | `nukige.game` | `[{developer}][{releaseDateYYMMDD}] {title}` | 抜きゲーのルート | メーカー階層なし。命名は下記PCゲームと共通 |
| 抜きゲーの音声 | `nukige.audio` | `ALBUM` | 対応ゲームフォルダ | 通常整理の音声下位分類もここに集約 |
| 抜きゲーのその他のメディア | `nukige.otherMedia` | `SPECIAL` | 対応ゲームフォルダ | 一式を保持 |
| メーカー | `developerPath` | `{developer}` | コレクションのルート | `{developer}` は下記の開発元の原名。 |
| PCゲーム | `pcGamePathTemplate` | `{developer}/1. ゲーム - PC/[{releaseDateYYMMDD}] {title}` | コレクションのルート | `{developer}` は下記の開発元の原名、`{releaseDateYYMMDD}` は下記の精度で示す発売日、`{title}` は作品名。 |
| 家庭用ゲーム | `consoleGameDirectory` | `1. ゲーム - 家庭用` | メーカーの整理先 | 作品から同梱物を調べる際に既存の機種別構成を保持 |
| 音声商品・音声特典・ライブ録音・DLsite音声 | `audio.main` | `2. 音声` | メーカーの整理先 | — |
| 無料の独立WEB公開音声の親フォルダ | `audio.web` | `2. 音声 - WEB公開` | メーカーの整理先 | 該当する下位分類を使用 |
| 無料の独立WEBドラマ | `audio.webDrama` | `2. 音声 - WEB公開/WEBドラマ` | メーカーの整理先 | — |
| 無料の独立WEBラジオ | `audio.webRadio` | `2. 音声 - WEB公開/WEBラジオ` | メーカーの整理先 | — |
| 無料の独立WEBボイス | `audio.webVoice` | `2. 音声 - WEB公開/WEBボイス` | メーカーの整理先 | — |
| 無料のWEB公開曲 | `audio.webMusic` | `2. 音声 - WEB公開/WEB公開曲` | メーカーの整理先 | — |
| 映像・画像盤・パッチ盤・ミニゲーム盤・複合商品 | `otherMedia` | `3. その他のメディア` | メーカーの整理先 | — |
| 画集・設定資料集 | `printMaterials` | `4. 画集・設定資料集` | メーカーの整理先 | — |

### ゲームと同梱物の分類

#### ゲームフォルダの命名と媒体別の配置

- **開発元**　通常整理のメーカー階層と抜きゲーの先頭の角括弧には、VNDBの対象作品の Developer から開いたメーカーの原名を使う。原名欄がない場合はその標準名を使う。例：`Virgin Bride ～堕ちた花嫁～` は `リドルソフト`。発売元、販売元、ローマ字表記や別名を代用しない。
- **照合**　原題・別題、発売日、対象版で作品を特定し、作品IDと開発元IDを記録する。共同開発、未登録、移動先の競合がある場合は自動統合せず、現状と候補を報告する。既存のメーカー階層を改名するときは配下の全作品と関連索引の参照先を確認する。
- **版を分ける基準**　公式情報・更新履歴と現物を照合する。本編が同じパッケージ版とDL版は発売日が違っても同じフォルダに置く。Windows 10対応の改修、HD化、本編の追加など実質的な差がある版は、識別に必要な版名を付けて分ける。
- **作品名**　初出版とそれに本編が一致する版は、手元に一種類しかなくても `初回限定版`・`DL版`・`Disc版` などを省く。通常整理では作品名の前にメーカー名を重ねない。正式商品名に含まれるメーカー名や版名は残す（例：ゆずソフトペンタBOX）。
- **日付**　`released_date` と `{releaseDateYYMMDD}` は同版の最初の発売日を使う。版が未確定なら候補内の最早日を仮採用し、候補と出典を記録する。仮の日付だけで統合・移動しない。
- **日付の精度**　`[YYMMDD]`、日不明は `[YYMMXX]`、年のみは `[YYXXXX]`。年不明は `--field releaseDateYYMMDD=` で括弧ごと省く。未指定なら未解決。期間・推測値は使わない。
- **連載**　一括整理は第1回の実売・配布日を使い、掲載号は出典に残す。完全版・総集編は各商品の発売日を使う。
- **媒体**　下表のうち、実際に所持する媒体のフォルダだけ作る。発売形態とそれぞれの発売日は出典付きで残す。同じ版の本体が一方に揃えば、もう一方を欠品としない。両媒体を指定された場合の不足は媒体別に報告する。
- **セット商品**　通常整理のBOX・パックは商品の発売日と正式名で一式を保持する。対象作品を分ける場合、媒体・付属資料（`gameDisc.materials`）・パッチの解決時に `--field member=作品名` を指定すると、分類直下に作品名が入る。共通の媒体・パッチには指定しない。

#### 本体の収集対象とマーカー

通常整理・抜きゲーとも、判定単位は作品の版。本体がある版にはマーカーを置かない。本体がなく判定済みの版に限り、作品直下に0バイトの通常ファイルを一つだけ置く。空の媒体フォルダや待機用の親フォルダは作らない。

- **本体を収集する版**　独立作品、追加シナリオ・本編の音声・言語切替・動作環境の改修などに実質差がある版は個別に扱う。本体がなければ通常の作品名・日付のまま `game.unfound` を置き、既存の特典・パッチ・セーブはその版に残す。
- **専用資料だけ残す版**　再販・セット版の全収録作品について、所持版で本編を網羅できると確認した場合、または利用者がその版の本体を明示的に収集対象外とした場合に限る。専用資料があれば、その商品の発売日と名称で独立フォルダに残し、`game.notRequired` を置く。専用資料もなければ新設しない。既存フォルダは自動削除しない。
- **要確認**　収録作の一部しか所持していない場合は不足分を特定する。版の違い・所持状況が不明なら判定を保留する。BOXという名称、資料だけのフォルダ、本体整理を今回省いたことだけで対象外としない。

#### ゲームと同梱物の保存先

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件・説明 |
| --- | --- | --- | --- | --- |
| 通常BOXの音声 | `box.audio` | `ALBUM` | BOXのゲームフォルダ | 同梱音声・音声DL特典・そのマーカー。メーカー側の音声も保持 |
| 通常BOXのその他のメディア | `box.otherMedia` | `SPECIAL` | BOXのゲームフォルダ | 第3分類の同梱物・マーカー。メーカー側にも保持 |
| インストール用シリアル・製品キー | `game.serial` | `SERIAL.txt` | 対応ゲームフォルダ | 有効な番号が複数あっても対象を区別して1ファイルにまとめる。値は報告しない |
| ダウンロード版のインストール一式・展開済みのゲーム本体 | `gameFiles.directory` | `GAME_FILES` | 対応ゲームフォルダ | インストール一式、または実行ファイルとゲームデータ一式 |
| 本体未取得 | `game.unfound` | `GAME_UNFOUND.txt` | 対応ゲームフォルダ | 収集対象で本体なし。候補の選択待ちを含む |
| 本体収集不要 | `game.notRequired` | `GAME_NOT_REQUIRED.txt` | 対応ゲームフォルダ | 専用資料のみ保存。所持版との対応または利用者の指定を報告 |
| ゲームディスク | `gameDisc.directory` | `GAME_DISC` | 対応ゲームフォルダ | 既存のディスク別構成を維持 |
| 同梱マニュアル・レーベル・ジャケット | `gameDisc.materials` | `GAME_DISC/{discMaterialTypes}` | 対応ゲームフォルダ | `{discMaterialTypes}` には保存した種類だけを使う。複数なら `マニュアル`、`レーベル`、`ジャケット` の順に `・` でつなぐ。例は `レーベル`、`マニュアル・ジャケット`。既存の適切なディスク側の配置を優先する。 |
| シリアルカードのスキャン | `gameDisc.serialCard` | `GAME_DISC/シリアルカード` | 対応ゲームフォルダ | カード画像のみ。ディスク本体の所持を示さない |
| 公式BONUSの親フォルダ | `bonus.root` | `BONUS` | 対応ゲームフォルダ | 公式素材・付属物の親フォルダ |
| 公式素材・漫画・短編・テーマなど | `bonus.byPurpose` | `BONUS/{purpose}` | 対応ゲームフォルダ | `{purpose}` はBONUSの用途名。 |
| 付属ミニゲーム・おまけシナリオ | `bonus.minigame` | `BONUS/ミニゲーム/{title}` | 対応ゲームフォルダ | `{title}` は特典の題名。利用用一式を保存。専用盤の原本は別に保持。独立発売の作品は別に扱う |
| 単独の宣伝映像 | `bonus.movies` | `BONUS/ムービー` | 対応ゲームフォルダ | — |
| フライヤー | `bonus.flyers` | `BONUS/フライヤー` | 対応ゲームフォルダ | 確認済みの配置例 |
| 攻略資料 | `bonus.guide` | `BONUS/攻略` | 対応ゲームフォルダ | 手順・分岐表 |
| 作品資料 | `bonus.reference` | `BONUS/作品資料` | 対応ゲームフォルダ | 解説・紹介。攻略を含む資料も主目的で分類 |
| 店舗特典 | `bonus.shopExtras` | `BONUS/店舗特典` | 対応ゲームフォルダ | 確認済みの配置例。音声や複合セットは内容による分類を優先 |
| 公式修正などの親フォルダ | `patch.update` | `PATCH` | 対応ゲームフォルダ | 公式修正の単一原本は配布時の名前で直下に保存 |
| 公式修正などのパッチ一式 | `patch.updatePackage` | `PATCH/{patchPackageName}` | 対応ゲームフォルダ | `{patchPackageName}` は複数ファイルの一式や同名原本を区別するフォルダ名。 |
| 認証回避・ディスク不要パッチ | `patch.crack` | `PATCH_CRACK/crack` | 対応ゲームフォルダ | — |
| 複数の独立した認証回避・ディスク不要パッチ | `patch.crackNumbered` | `PATCH_CRACK/crack{number}` | 対応ゲームフォルダ | `{number}` は同じゲーム版におけるパッチ一式ごとの通し番号。 |
| 無修正パッチ | `patch.uncensored` | `PATCH_UNCENSORED/uncensored patch{methodSuffix}` | 対応ゲームフォルダ | `{methodSuffix}` は ` (AI)` または ` (Hand Drawn)`。先頭に半角スペースを1つ含め、制作方式が未確認なら空文字。 |
| 複数の独立した無修正パッチ | `patch.uncensoredNumbered` | `PATCH_UNCENSORED/uncensored patch {number}{methodSuffix}` | 対応ゲームフォルダ | `{number}` は同じゲーム版における別配布ごとの通し番号。`{methodSuffix}` は単独の無修正パッチと同じ条件で付ける。 |
| 全CG・全回想セーブ | `fullSavePathTemplate` | `SAVE_FULL/{archiveName}` | 対応ゲームフォルダ | `{archiveName}` は作品の英語名の略称。 |

### 整理先のメディア商品

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件・説明 |
| --- | --- | --- | --- | --- |
| メディア商品 | `media.product` | `{productName}` | 第2・第3分類の該当先 | `{productName}` はファイル名先頭のマーカー記号を含まない規定の商品名。商品単位のフォルダに使う。 |
| 未所持マーカー | `media.placeholder` | `{markerPrefix}{productName}.{extension}` | 第2・第3分類の該当先 | `{markerPrefix}` はマーカー規則で決めた記号と空白（該当しなければ空文字）。`{productName}` は規定の商品名、`{extension}` は先頭のドットを除く実ファイルの拡張子。画像を優先し、見つからなければ空TXT。 |
| ブックレット・スキャン一式 | `media.artwork.booklet` | `BK` | 商品フォルダ | 複数ページ・複数画像の一式 |
| 単体の表紙・盤面・裏面 | `media.artwork.single` | `{artworkStem}.{extension}` | 商品フォルダ | `{artworkStem}` は `Cover`、`Disc`、`Back` のいずれか。`{extension}` は先頭のドットを除く実ファイルの拡張子。 |

## 共通の配置

- 独自構成は既存の例を優先する。例は CRYSTALiA の特典DLC、あざらしそふとの作品別構成、HOOKSOFT の音声内分類。完全整理の `Lose` はそのメーカーへの明示依頼がある場合のみ変更する。分類フォルダは保存する内容がある場合に作る。
- ゲーム同梱のマニュアル・レーベル・ジャケットは、対応する既存のゲームディスクフォルダを確認し、`gameDisc.materials` に従って配置する。対応先がなければ `bonus.root` 内の既存位置を維持して報告する。
