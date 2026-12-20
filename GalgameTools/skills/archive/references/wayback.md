# Wayback Machineで公式配布を調べる

公式ページが閉鎖している場合や、現行サイトに配布ページ・ファイルがない場合に使う。元ページでリンクを確認し、ページと配布ファイルの保存状況を分けて調べる。

- `https://archive.org/wayback/available?url=<元URL>&timestamp=<YYYYMMDD>` で最寄りの保存を確認する。作品の公開前後・正常運営期を優先し、後年のドメイン転売ページを除外する。
- CDXは `https://web.archive.org/cdx/search/cdx?url=<ホスト/作品パス/*>&output=json&filter=statuscode:200&collapse=urlkey` を使う。作品パスの範囲で `matchType=prefix` または末尾 `*` を使う。`matchType=domain` は全サイトへ範囲が広がる。
- バナーなどの差し替え履歴は `collapse=digest` で探す。元URLごとに内容を確認し、別版を `YYYYMMDD時点` に保管してもよい。これは保存日であり初公開日ではない。
- 生データは `https://web.archive.org/web/<timestamp>id_/<元URL>` で確認する。実際の最終URLを記録し、`http/https`、`www`、`:80` の違いにも注意する。
- MP3・ZIP・動画はページだけ残り、ファイルの保存がない場合がある。欠落は個別URLで調べ、保存なし・404・一時的タイムアウト・転売ページを区別する。ZIPがなく個別画像が揃う場合、パッケージと内容の取得状態を別々に報告する。
- SSL EOF・タイムアウトは間隔を置き、低並列で有限回再試行する。通常のブラウザーで同じ検索URLや保存日時のURLを開き、本文表示と全リソースの読込を分けて確認する。CLIだけ失敗する場合は、設定を変えずシステムプロキシの反映を確認する。CDXの失敗だけで保存なしとせず、失敗箇所を記録して他の資料を確認する。
