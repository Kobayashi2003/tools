# メディア整理の読み取り専用検査

Python 3.11 以降。例は `skills/` から実行する。出力は標準出力のJSON。パスを含む記録はリポジトリ外の作業領域に置く。コマンドは収集・削除・修復・再生成を行わない。Windows でファイルに保存する場合は UTF-8 を使う。

## 作品・メディア・マーカー

`--developer` はローカル規則（`@skills/_shared/layout/collection-overrides.md`）の中間分類と商品単位を使う。`skipped` の維持・除外分は検査件数に含めない。`--games`、`--media`、`--box-media` は開発元を推測しない。事前にローカル規則で確認した対象内のパスだけを渡し、開発元指定と混ぜない。

```powershell
python -B -X utf8 media/galgame-media-organizer/scripts/audit_collection.py --developer 'X:/Collection/Sample' | Set-Content -Encoding utf8 'X:/Work/inventory.json'
python -B -X utf8 media/galgame-media-organizer/scripts/audit_collection.py --media 'Y:/Sample/ALBUM' --media 'Y:/Sample/SPECIAL'
python -B -X utf8 media/galgame-media-organizer/scripts/audit_collection.py --box-media 'X:/Collection/Sample/1. ゲーム - PC/[240229] Pack/ALBUM'
```

- `--developer` は通常のメーカー単位。共通のパス定義（`@skills/_shared/layout/collection-layout.toml`）からPC・家庭用ゲーム、音声、WEB公開音声、その他のメディアのディレクトリ名を取得する。独自構成は `--games` に作品の親、`--media` に照合する分類のルートを直接指定する。複数指定可。ゲーム本体の中身やプレイデータは走査しない。
- 通常BOXは `--box-media` で確認済みの `box.audio`・`box.otherMedia` の各ルートを別に検査する。直下の短縮名マーカーを認識し、商品内の画像をマーカーにしない。同一画像はBOXごとに比較する。`check-box-date` は日付を省くべきか、`check-box-product` は実データのない商品フォルダかを確認する。両側の対応は商品IDと版別の配置記録で照合し、BOX専用の結果は索引の `--inventory` に渡さない。
- `games` は作品候補、`media` は音声・映像・書庫等がある場所、`markers` は規定の命名に合う画像・空TXT・拡張子のない空ファイルの候補。実ファイルのあるフォルダと商品数は一致しない。書庫の中身や版、画像の適否は別途照合する。`check-image-only-product` は画像だけが見つかった商品候補。画像集の中身か表紙だけかを手元の資料で確認する。
- `issues` に重複マーカー、同じ階層の同名の実物候補、同じ画像のSHA-256、単体画像だけのBK、規定外のマーカー、空フォルダ、分類不明や読めないパスを出す。個別画像を自動で統合しない。未登録商品の発見には作品単位の外部調査が必要。

`unrecognized-media-root` は未対応の第2・第3分類。走査対象外にした場所を示し、旧配置の中身を未所持扱いしない。`invalid-category-path` は分類名の位置にある通常ファイル、`unrecognized-web-category` はWEB公開直下の未定義分類、`check-product-boundary` は分類直下で商品と断定できないフォルダや分離されたディスク付属ファイル。内容の調査を続け、商品単位を確認してからバックアップする。空のメディアファイルは実物に数えない。`check-disc-companion` は同名ディスクの関連ファイル欠落候補。確認結果に元の所在と欠品名を含める。

## 索引との照合

対象内の開発元だけの棚卸し結果を渡す。`skipped` に示す項目は実物・画像・調査進捗の個別照合から外す。対象外の項目も索引全体の形式とHTMLの一致検査には含める。

```powershell
python -B -X utf8 media/galgame-media-index/scripts/audit_index.py 'X:/Index/source.json' 'X:/Index' --base 'X:/Collection/Sample' --inventory 'X:/Work/inventory.json'
```

- 統合索引の対象を限定するには `--developer Sample` を開発元の原名ごとに付ける。指定名は項目の `company` と完全一致で照合する。件数・調査範囲・ローカルパスの判定は該当項目に限る。JSONの整合性とHTMLの一致はページ全体を検査する。対象件数がゼロなら対象名と掲載範囲を確認する。棚卸し入力も同じ範囲に限定する。
- 引数は元JSONとHTMLのあるフォルダ。`--base` は相対 `localPath` の基準。`--inventory` は任意で複数指定可。入力は同じ範囲の信頼できるローカル資料だけにする。抜きゲー整理では実行しない。
- 通常の生成前検証に加え、掲載中・解決済みのID、登録パス、対応版の資料、相対画像、未反映のマーカー、HTMLと現行テンプレートの差を検査する。更新キーの一致は検査対象外。旧パス、保留中の保存先、索引の対象外も候補に出る。`same-dlsite-id-check-contents` は同じ配信IDの別登録。収録内容と商品ページを確認してから判断し、自動統合しない。
- 完全整理・部分整理の未所持一覧では、掲載済みの解決項目や、所在を確認すべきマーカーのパス漏れを指摘する。その他の目録は所持品も掲載できる。調査だけで現物の記載がない項目には保存先を要求しない。登録済みのパス、ファイル名がある項目、所持・部分所持・品質改善対象の保存先はどの目録でも確認する。
- `--developer` の棚卸しではマーカーの保存分類も照合する。`marker-section-mismatch` は分類の不一致、`expected-marker` は未所持・購入済み商品の保存先がマーカーになっていない場合、`shared-marker` は複数IDによる同じマーカーの参照、`missing-media-payload` は所持版や整理済みの実物として空ファイルやマーカーを指定した場合。フォルダの存在だけでは収録範囲の一致を証明できない。
- `completeSites / requiredSites` は商品別の対象工程・サイト数の合計。`gaps` は未完のサイトを、`deferred` はサイト数に含めない保留工程を商品ID別に列挙する。既存資料に書かれていない検索や収録の一致は推定しない。掲載対象外の作品の調査完了は進捗記録（`@skills/_shared/references/investigation-progress.md`）で確認する。
- 終了コードは両方とも 0 が指摘なし、1 が確認事項あり、2 が引数・入力エラー。検査不能なら入力やパスを直して再検査する。
