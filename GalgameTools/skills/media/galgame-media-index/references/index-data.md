# メディア索引のデータと再生成

指定された索引出力先とページ単位を使う。既存JSONがある場合はそのファイルを更新し、新規JSONの既定の相対パスは [索引の保存先](media-index-layout.md#索引の保存先) を使う。HTMLの再生成はこのスキルのルートから実行する。必要なのはPythonの標準ライブラリだけ。

```powershell
python -B scripts/build_index.py "<索引元データのパス>" "<指定された索引出力先>"
```

作品別・メーカー別のHTMLは指定先の `メディア索引.html` に生成する。HTMLはデータを埋め込むため `file:///` から直接開ける。画像は出力先からの相対パスを参照する。[画像の保存先と命名](media-index-layout.md#索引の画像フォルダ) に従う。データの変更はJSONに反映して再生成する。コピーは項目別のボタンと、現在の絞り込み結果に含まれる有効な音源リンクの一括コピーに対応する。

統合索引は `combined: true` と `title` を設定する。各商品の `company` には整理担当が確定した開発元の原名（`developer`）を入れる。商品IDと手動ラベル用の `storageId` は改題しても維持する。統合索引では `storageId` に索引ごとに一意な固定名を必ず付ける。別の統合索引から移した商品の `manualMarksFrom` には移動元の `storageId` を指定する。画像パスは出力先からの相対パスで、HTML名は通常 `<title>.html`。既存の完全整理・部分整理の統合索引では、指定された出力先の `mediaIndex.combinedHtml` と `mediaIndex.combinedJson`、規定の `title` を使う。販売確認ツールは `未所持メディア一覧（完全整理）` と `未所持メディア一覧（部分整理）` を受け付ける。

## 調査先と表示

- 共通の報告基準（`@skills/_shared/references/organization-report.md#調査範囲と判定`）を用いる。工程は商品・版 `release`、画像 `artwork`、音源 `sources`、現物 `offers`、正規配信 `digitalOffers`。対象は商品別 `sitePlan` の指定、索引共通の `sitePlan`、標準の調査先（`@skills/media/review-sites.json`）の順で工程ごとに決まる。新規調査は依頼範囲を配列で明示し、追加・限定・再開を反映する。対象外は `[]`、保留は `null`。未指定の工程は上位の指定を継承し、指定がなければ収録種別に応じた標準先（`@skills/media/references/search-guidelines.md#工程と対象サイト`）を使う（掲載中の `archived` は既定で商品・版と画像のみ）。既存商品の一部だけを更新するときは、既存の調査計画と対象外の記録を保つ。今回の作業範囲を理由に未確認先を消さない。Yahoo!はオークション・フリマを別々に扱う。新規の画像調査では `公式販売店` を対象の店舗名に置き換え、店舗ごとに `sitePlan.artwork` と `siteChecks.artwork` で同じ名前を使う。
- 商品情報と画像は `siteChecks.release` と `siteChecks.artwork` にサイト名をキーとする配列で記録する。各行は `status`（`found`、`not_found`、`verify`、`blocked`、`unchecked`）、確認日 `checkedAt`、検索語・範囲 `query`、根拠 `note`。該当資料には `url` を付ける。入手先と販売の3工程は既存の同名欄を使い、重複転記しない。手元の画像や既存の参考リンクだけでサイト検索を完了扱いしない。
- 個別結果を得ても同じ経路に未取得のページや未照合候補がある場合、該当する記録に `remaining`（日本語の具体的な残件）を付ける。例 `"remaining": "全8ページのうち6～8ページと候補2件を確認"`。結果のない中断は `unchecked`、アクセス不能は `blocked` とする。完了時に残件を再確認してからこの項目を外す。在庫の更新だけでは外さない。
- 1工程1サイトを1件とする。対象の全記録に確認日と根拠があり未完がなければ調査済み。該当なしも完了に含む。アクセス制限・更新失敗、候補の要確認、未調査・記録なしは未完。以前の「音源あり」で省いた販売先は記録なしとして残す。古い一括記録から個別のサイト結果を推測しない。対象外の過去の記録は保持する。受け取った結果が今回の範囲を網羅するかを公開前に照合する。
- `edition`、`medium`、`bonusStore`、`contents` は商品別の版・媒体・特典元・収録内容。曲順や確認項目は改行して記す。`artChecks` には `Cover`、`Disc`、`Back`、`Obi`、`BK` ごとの調査結果を文字列で持つ。個別配布の名称・容量・検証範囲・消費額は `fileName`、`size`、`verifiedThrough`（文字列）と `kfb`（非負整数）。機密情報を含む生成物はローカル利用に限定する。

対象を限定した場合の入力例

```json
{
  "sitePlan": {
    "release": ["公式サイト", "Seesaa Wiki"],
    "artwork": ["駿河屋"],
    "sources": [],
    "offers": ["メルカリ"],
    "digitalOffers": []
  },
  "siteChecks": {
    "release": {"公式サイト": [{"status": "not_found", "checkedAt": "2026-12-17", "query": "製品・特典欄", "note": "対象の品番は未掲載"}]},
    "artwork": {"駿河屋": [{"status": "blocked", "checkedAt": "2026-12-17", "query": "品番", "note": "HTTP 403"}]}
  }
}
```

この例ではSeesaa Wikiとメルカリの結果がなければ1/4件完了。駿河屋の画像確認は販売調査に加算しない。

## 操作

- 画面幅1000px以上・高さ540px以上では、絞り込み、商品一覧、詳細の3列。狭い場合は絞り込みと商品行から開く。詳細は「入手先・販売」「商品・画像」「調査記録」。スラッシュキーで検索、空白区切りの語をすべて含む商品を表示。一覧の上下矢印、Home、Endで移動する。
- 対応状況と予算は単一選択、所持状況・入手先・調査状況は各グループ内のいずれか、追加条件はすべて。グループ間はすべてを満たす商品を表示する。未選択の0件の状態は隠す。「すべての状態」で左の条件、「条件をクリア」で全検索条件を解除する。
- 「調査状況の集計」は表示中の商品ごとに各調査先の対象数、調査済み、要確認、確認不可、未調査・記録なしを集計する。件数を選び、商品名から個別の調査記録へ移動する。
- 「調査先」と「調査結果」は同一工程・同一サイトで照合する。サイト指定のない「調査済み」は対象全件の完了。「販売中のショップ」は当該店に販売中の記録がある商品に限り、その店の固定価格だけで予算判定と価格順を計算する。販売状況の最終確認に失敗した場合は過去の記録を保持し、在庫あり・予算の集計に含めない。
- 「要確認」は具体的な候補の版・内容・注文可否等が未確定。「過去の情報」は失効・終了・買取・募集等の記録。「入手先を確認できず」は対象の入手先・販売調査が完了し、取得可能な音源も販売中の出品もない状態。

## 表示と分類

画面の見出し・操作・状態・説明は日本語。作品名、商品名、ファイル名、引用原文と識別子は保持する。テーマはライト、ダーク、システム設定。固定の訳語は `assets/index-captions.json`、保存分類・収録種別の語彙は `@skills/media/categories.json` で管理する。

- `section` は `audio.main`（商品・特典音声）、`audio.web`（無料の独立WEB公開音声）、`otherMedia`（その他のメディア）、`unknown`（判定保留）の一つ。商品単位の分類（`@skills/media/references/classification.md`）に従い、BOX内の保存先やパス文字列だけで決めない。
- `categories` は独立して収録された内容のキーを重複なく一つ以上指定する。例えば `["drama","patch"]` は第3分類の一商品としてドラマ・パッチ両方の検索に一致する。主商品に従属する歌詞や壁紙は種別に加えない。未確認の収録分があれば `unknown` を含め、確認後に置き換える。詳しい収録内容や盤内パスは `contents`、媒体は `medium`、実物と抽出先は `localEvidence` に記録する。
- 配信IDは確認できた場合だけ `dlsiteId` に文字列で保存する。商品自身の品番 `catalog` と区別する。販売元・配信形態を収録種別にしない。

`refreshEnabled: true` は完全整理・部分整理の統合索引で [販売状況の更新](offer-refresh.md) を有効にする。作品別・メーカー別の索引とその他の統合索引ではこの設定を省略する。`out_of_stock` は商品ページが欠品、`removed` は掲載終了または商品ページ消滅。確認不能の試行は `refreshCheck` に残す。個別の最新判定と元の調査証拠は別に保持する。

### テンプレートの編集

- 構造と文言の入口は assets/media-index.html、明暗テーマ・プルダウン・レイアウトのスタイルは assets/media-index.css。テーマ・検索条件・ショップの選択欄に同じ field-select を使う。カスタマイズ非対応のブラウザーでは標準の選択欄を使う。
- 調査先の照合と調査記録は assets/review.js、テーマの初期表示と保存は assets/index-theme.js、一覧・詳細・絞り込みは assets/media-index.js、商品リンク確認は assets/offer-ui.js。生成スクリプトはすべてをHTML本体に埋め込み、元のファイルを開くだけで閲覧できる。

## 所持状況の表示

メディア整理が判定した ローカルの所持状況（`@skill:galgame-media-organizer#ローカルの所持状況`）を受け取り、次の優先度で表示する。

| 優先度 | `localState` |
| --- | --- |
| P1 | `missing` |
| P2 | `partial`・`upgrade` |
| P3 | `purchased`・`included`・`reissued`・`alternate` |
| P4 | `archived` |
| 未確認 | `unverified` |

`included`、`reissued`、`alternate` では詳細の「収録先の商品」または「所持している対応版」に、対応する所持版の情報と画像を表示する。`ownedMedia` に実際に確認した収録先を1件ずつ追加し、`title`（品番や版名を含む収録先名）、`contents`（対応する盤・トラック・内部ファイルと収録範囲）、`localPath`、確認できた `format`、必要な `reference`（出典URL）を記録する。所持版のジャケット・盤面・冊子などは `ownedMedia[].artwork` に保存し、対象商品の `artwork` と区別する。収録先がセットの場合は対応するセットの画像を使い、画像の説明に媒体を明記する。画像を確認できない場合は `artNote` を記録する。旧マーカーしか根拠がない場合は `ownedMediaNote` に未確認の内容を記録し、対応版を確かめてから `ownedMedia` を追加する。

版別の照合結果を記録するときは `contentMatch` に `full`（全編一致）、`partial`（一部）、`different`（異なる）、`unknown`（未確認）のいずれかを使う。所持版を示す `ownedMedia` と判定根拠を残し、未記入を一致とみなさない。

対象版の整理を終えた項目と全収録内容の一致を確認した項目（`@skill:galgame-media-release-review#全収録内容の照合`）は、所持版の保存先を参照し、対象版用のファイルを複製せずに未所持メディア一覧の `entries` から元データの `resolvedEntries` に移す。商品ID、所持状況、所持版の保存先・画像、照合根拠を維持する。生成HTMLに埋め込むのは掲載対象の `entries` とその表示設定。一部しか一致していない複合商品、全編一致が未確認の項目、別編集の項目は `entries` に残す。

通常の処理待ちはP1とP2。P3は入手先の調査結果にかかわらず通常の処理待ちから外す。自費購入・収録済みの画像およびTXTは 未所持マーカーの規則（`@skill:galgame-media-organizer#未所持マーカー`）を参照する。

## 必須項目

- 最上位は `company`、`checkedAt`、`entries`。日付は `YYYY-MM-DD`。

- `entries` と `resolvedEntries` の各商品は `id`、`title`、`work`、`section`、`categories`、`localState`。`id` はASCII英数字・ハイフン・アンダースコアを使用し、`entries` と `resolvedEntries` を通して一意にする。同じ版のタイトル変更、再調査、掲載の再開では元のIDを維持する。掲載の再開時は `resolvedEntries` にある元の記録を `entries` へ戻す。

- `localState` は上表のいずれか。`title` は表示・コピー用、`filename` は拡張子や記号を含む実ファイル名。`localPath`、`catalog`、`localFormat`、`targetFormat`、`localEvidence`、`note`、`artNote` は必要に応じて追加する。`localPath` は対象商品自身の実物またはマーカーを指す。別商品に収録された場合は収録先を `ownedMedia[].localPath` に記録し、対象のパスと混同しない。画像マーカーに置き換えた場合は `filename` と `localPath` に実ファイルを記録し、所持状態と商品IDを維持する。

対応版の画像は対象商品の画像フォルダー内の `収録先/01`、`収録先/02` などに保存する。対象商品の画像ファイルはそのまま参照する。

## 既存目録の移行

移行は指定された更新の範囲内で一度だけ行う。元データと画像を別に保全し、掲載中・解決済みの両方に保存分類と収録種別を付ける。単一の分類から複合商品の中身を推測しない。全編一致の対象範囲を再確認し、未確認の残りがあれば掲載に戻す。ID・保存キー・所持版とその画像・根拠・サイト別の計画と履歴を引き継ぐ。配置変更は実物の移動確認後にパスへ反映する。

別の出力先で件数とIDの集合、マーカー、画像、手動設定、販売確認機能を検証してから切り替える。既設の起動ファイルがあれば、[販売状況の更新](offer-refresh.md)のスクリプトと引数を同時に切り替える。ファイルの場所が変わる場合は元のページが使えるうちに同じブラウザーで手動設定を控え、移行後に照合する。検証が終わるまで元の目録を保持する。

## 利用者の手動ラベル

利用者は商品ごとに「購入済み」「購入予定」「入手困難」「収集対象外」のいずれかを設定・解除できる。「入手困難」は現状入手できない場合、「収集対象外」は収集を終了する場合に使う。設定した商品は「対応待ち」から外れる。「購入済み」はP3に反映し、解除すると元の所持状況に戻る。元データが購入済みなら解除で未所持として表示する。HTMLの操作でJSONや実ファイルのマーカーを書き換えない。ラベルは同じブラウザープロファイルの `localStorage` に保存する。同じ保存領域では `storageId` と商品IDで一商品一状態を保つ。`storageId` のない単独索引はページのパスに依存する。`manualMarksFrom` による引き継ぎは移動先で未設定のときだけ行い、明示した解除も優先する。保存方式やブラウザーの変更時は、切替前に明示的な解除を含むラベルを退避し、移行後にID・状態別に照合する。旧データの有無を新しいページだけで判断しない。

## 価格

確認された販売中の現物・正規配信から、対象を入手できる最安の固定価格を換算する。予算の上限は100元（人民元）。確認できた最安値が上限以内なら「予算内」、上限を超えるなら「予算超過」と表示する。価格を確認できた商品は「予算（100元）」で絞り込める。明記された送料を加算し、送料不明時は商品価格で判定する。入札中の価格、落札済み・売り切れ・買取・候補の価格は計算に含めない。複数曲の対象に単曲の価格を当てない。

価格調査を更新するときは、[中国外貨取引センターの中間値](https://www.chinamoney.com.cn/chinese/bkccpr/index.html?tab=2)を確認し、`assets/exchange-rates.json` の確認日と1通貨単位あたりの人民元を更新する。HTMLは生成時の相場を埋め込む。通貨または対象価格が表示文字列から確定しない行は `"priceForTarget": {"amount": 2970, "currency": "JPY"}` を付ける。発売形態や対象範囲が異なる場合は各行の根拠を `note` に残す。

## 追加の状態フィルター

既定の状態フィルターを優先する。固有の事情をさらに絞り込む場合は、最上位に `statusFilters` を定義する。例は `{"statusFilters":[{"id":"special-cue-pairing","label":"CUE照合待ち"}]}`。IDは `special-` で始まる半角小文字・数字・ハイフンの一意な識別子。該当する商品に `"statusFilterIds":["special-cue-pairing"]` を設定する。追加状態を付ける際も商品ごとに `localState` で優先度を判断し、`localEvidence` に根拠を記録する。例では音源が一部ありCUEの確認が必要なら `partial` を使う。追加フィルターは「その他の条件」に表示し、複数選択時はすべてを満たす商品を表示する。追加ラベルの色は商品の優先度に合わせ、フィルターの色は該当商品のうち最優先のものに合わせる。

## 経路別の項目

- `sources` のキーは `AList`、`緋月`、`KHInsider`、`PikPak`。`offers` は中古・現物販売で、主なキーは「メルカリ」「Yahoo!オークション」「Yahoo!フリマ」「駿河屋」。`digitalOffers` は正規ダウンロード販売で、OTOTOY、DLsite、BOOTHなどの販売店名をキーにする。各キーの値は1件以上の結果の配列。各欄は有効な音源または販売中の商品を先に出し、次に手掛かりと過去の結果を出す。各グループ内では調査先の順序に従う。該当なし・未調査・調査対象外は折りたたみ欄で確認できる。

- 調査先のキーは `sitePlan` と結果で一致させる。Yahoo!の一括記録で個別サイトの調査を完了扱いにしない。生成・販売確認・監査で `scripts/site_review.py` の判定を共用する。保留中の工程があれば「調査保留」を表示し「全件調査済み」から除く。`siteReview` は表示用の派生値で、元のJSONに書き戻さない。

- 音源の `status` は `valid`（取得可）、`verify`（具体的な候補の確認待ち）、`blocked`（取得制限）、`expired`（失効）、`lead`（参考となる手掛かり）、`not_found`（該当なし）、`unchecked`（未調査）。

- 売買の `status` は `blocked`（確認不可）、 `available`（販売中）、`verify`（出品内容・在庫などの確認待ち）、`sold`（売り切れ・落札済み）、`out_of_stock`（在庫切れ）、`removed`（掲載終了・ページ消滅）、`buyback`（買取）、`lead`（参考となる手掛かり）、`not_found`、`unchecked`、`not_applicable`（旧データで調査対象外）。音源ありを理由に新規調査を省略しない。販売中なら `price`、`shipping`、`saleType` を記録する。Yahoo!の2サービスは新規調査では別のキーに記録する。`digitalOffers` の販売中の行は `price` と `saleType` を記録し、確認できた `formats` と `region` を文字列で追加できる。曲目、マスタリング、付属物の差は `note` に記録する。

- 調査済みの行は `checkedAt` と根拠を示す `note` を必ず付ける。`url` は共有または商品ピンポイントURL、`label` はその表示名、`postUrl` は掲示板の投稿URL。共有用 `extractionCode` と `archivePassword` は文字列で個別入力する。

- `artwork` は `path`、`kind`（`BK`、`Cover`、`Disc`、`Back`）、`label`、`sourceUrl` を持つ配列。`path` は生成するHTMLがあるフォルダからの相対パス。既存のローカル画像で元URLが不明なら `origin: "local"` を使う。`references` は `url` と `label` の配列。

## 例

```json
{
  "company": "サンプルメーカー",
  "checkedAt": "2026-11-14",
  "entries": [
    {
      "id": "example-001",
      "title": "[261030]「作品名」[ABC-001] 特典ドラマCD",
      "work": "作品名",
      "catalog": "ABC-001",
      "section": "audio.main",
      "categories": ["drama"],
      "localState": "missing",
      "filename": "[261030]「作品名」[ABC-001] 特典ドラマCD.txt",
      "localPath": "2. 音声/[261030]「作品名」[ABC-001] 特典ドラマCD.txt",
      "sources": {
        "AList": [
          {
            "status": "not_found",
            "checkedAt": "2026-11-14",
            "note": "作品名と品番で検索。"
          }
        ],
        "緋月": [
          {
            "status": "verify",
            "url": "https://pan.baidu.com/s/example",
            "extractionCode": "0123",
            "checkedAt": "2026-11-14",
            "note": "共有先の内容は確認中。"
          }
        ]
      },
      "artwork": [
        {
          "path": "メディア索引資料/画像/example-001/盤面.jpg",
          "kind": "Disc",
          "label": "盤面",
          "sourceUrl": "https://example.com/disc"
        }
      ]
    }
  ]
}
```

例の画像とURLはダミー。実際に保存した画像と確認結果で置き換える。
