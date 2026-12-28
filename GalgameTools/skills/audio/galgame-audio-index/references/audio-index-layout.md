# HTML音声索引と関連資料の配置

指定の索引出力先を基準に、HTMLと関連資料を相対配置する。作品別・メーカー別・統合のページ単位は引き継いだ指定を使う。

## ファイルツリーの例

作品別・メーカー別索引

```text
{indexDirectory}/
├── 音声索引.html
└── 音声索引資料/
    ├── 音声索引.json
    └── 图片/
```

統合索引

```text
{indexDirectory}/
├── 未所持の音声一覧（完全整理）.html
├── 未所持の音声一覧（部分整理）.html
└── 音声索引資料/
    ├── 完全整理.json
    ├── 部分整理.json
    └── 图片/
```

## 索引の保存先

| 分類 | パス変数 | パス・テンプレート | パスの基準 | 用途・条件 |
| --- | --- | --- | --- | --- |
| 作品別・メーカー別の索引ページ | `audioIndex.developerHtml` | `音声索引.html` | 指定の索引出力先 | 単独索引 |
| 作品別・メーカー別の索引元データ | `audioIndex.developerJson` | `音声索引資料/音声索引.json` | 指定の索引出力先 | 単独索引の既定の元データ |
| 完全整理・部分整理の統合索引ページ | `audioIndex.combinedHtml` | `未所持の音声一覧（{scope}）.html` | 指定の索引出力先 | 現行の完全整理／部分整理のファイル名 |
| 完全整理・部分整理の統合索引元データ | `audioIndex.combinedJson` | `音声索引資料/{scope}.json` | 指定の索引出力先 | 統合索引の既定の元データ |
| 索引資料 | `audioIndex.assetsRoot` | `音声索引資料` | 各索引の親フォルダ | 索引資料の親フォルダ |
| 索引画像の共通フォルダ | `audioIndex.imagesRoot` | `音声索引資料/图片` | 各索引の親フォルダ | 索引画像の親フォルダ |

`{scope}` は `完全整理` または `部分整理`。配置の読み取り（`@skills/audio/galgame-audio-index/scripts/index_layout.py`）はこの表の `developerHtml`、`combinedHtml`、`combinedJson`、`assetsRoot` を参照する。HTML名はファイル名だけを指定する。`{developer}` と任意の統合索引名には `@skills/_shared/layout/collection-layout.md#保存名の変換` を適用する。元の開発元名と表示タイトルは維持する。

## 索引の画像フォルダ

索引の親フォルダを基準に、画像は `audioIndex.imagesRoot` の下に置く。旧「画像」「部分整理素材」へ新規保存しない。

| 用途 | パス変数 | パス | 相対パスの基準 |
| --- | --- | --- | --- |
| 作品別・メーカー別の索引画像 | `audioIndex.developerImages` | `音声索引資料/图片/{productId}` | 指定の索引出力先 |
| 完全整理・部分整理の統合索引画像 | `audioIndex.combinedImages` | `音声索引資料/图片/{scope}/{developer}/{productId}` | 指定の索引出力先 |
| 索引の封面・盤面・封底 | `audioIndex.imageFile` | `{indexImageStem}.{extension}` | 索引画像の商品IDフォルダ |
| 索引の冊子画像 | `audioIndex.bookletImages` | `册页` | 索引画像の商品IDフォルダ |
| 参照先が不明な旧索引画像 | `audioIndex.unassignedImages` | `音声索引資料/图片/待归类/{originalRelativePath}` | 索引の親フォルダ |

`{productId}` は索引の商品ID、`{indexImageStem}` は封面・盤面・封底の画像名、`{originalRelativePath}` は旧画像フォルダを基準にした相対パス。

商品IDフォルダ直下に「封面」「盘面」「封底」を置く。同種が複数あれば「盘面 02」のように番号を付ける。冊子一式は `audioIndex.bookletImages` の下にページ順が分かる名前を付ける。拡張子は実ファイル形式に合わせる。元URL・版別の証拠・画像種別は索引JSONに保存し、JSONには実ファイルへの相対パスを記録する。複数索引を同じフォルダに置く場合も出力先からの相対パスを使う。

元の参照先を特定できない旧ファイルは `audioIndex.unassignedImages` に元の相対パスごと保持する。新しいパスの確認後に旧ファイルを移し、既存の占位やコレクション本体のファイルは別に扱う。
