# バックアップコマンド

## 実行環境とコマンド例

スキルのルートから実行する。Windows、Python 3.12 以降、WinRAR 付属の `Rar.exe` が必要。実行ファイルは `--rar`、`PATH`、環境変数 `RAR_EXE` の順に指定を確認する。以下のパスとメーカー名は架空の例。

```powershell
$source = 'X:/Collection'
$target = 'Y:/Backup'
python -B scripts/backup.py estimate --source $source --all
python -B scripts/backup.py plan --source $source --producer SampleBrand --target $target
python -B scripts/backup.py run --source $source --producer SampleBrand --target $target --recovery 5
python -B scripts/backup.py run --source $source --producer SampleBrand --target $target --placeholders-only
python -B scripts/backup.py verify --target $target --all --full
python -B scripts/backup.py restore --target $target --producer SampleBrand --output Z:/Restored
```

## 実行手順

- 単品の例は `--producer SampleBrand --item 'SampleBrand/2. 音声/[2505XX]「作品」'`。対象メーカーの分類は単品指定時も確認する。
- 見積もりは圧縮前のバイト数。保存先には書庫とリカバリレコードに加え、最大項目の圧縮・展開用の空き領域が必要。初回は既存の空ディレクトリを指定する。ディスクを初期化しない。
- 差分判定には相対パス、サイズ、更新日時、リカバリレコードの割合を使う。`--full` は SHA-256 も比較する。書き込み時は書庫をテストし、リカバリレコードのフラグと展開内容を確認する。修復できる損傷の範囲は保証しない。
- `verify` は旧版を含む登録済みファイルの SHA-256 と書庫を確認する。`--full` では一時展開した各ファイルも照合する。復元には信頼できる手元のバックアップだけを使う。同じ保存元パスに対し形式表記が変わった場合、復元対象は現行版のみ。旧台帳で現行版を特定できない場合は停止する。
- 復元先は最初の項目の展開と照合に成功してから作成する。一部だけ復元された場合は成功分を残し、失敗項目を `--item` と別の新しい `--output` で再試行する。
- `REVIEW retained` は元の項目の消失、改名、形式表記の変更などで残った旧ファイルを示す。元パスが異なる場合は別項目として扱う。手動で確認するまで削除しない。
- `.backup/manifest` にメーカー別の台帳、`.backup/backup.log` に保存時の経過を記録する。中断時は接続状態、台帳、未登録の書庫、`.backup/temp` を確認後、同じコマンドを再実行する。`running.lock` は終了後も残る。OS がロックを解放するためファイルの削除は不要。
- 終了コードは正常終了が 0、要確認または失敗が 1、引数の誤りが 2。保留があっても他のメーカーの処理は完了している場合がある。

## 回帰テスト

スキルのルートで `python -B -m unittest discover -s tests` を実行する。テストには一時ディレクトリと模擬ファイルを使う。
