# バックアップコマンド

## 実行環境とコマンド例

スキルのルートから実行する。Windows、Python 3.12 以降、WinRAR 付属の `Rar.exe` が必要。実行ファイルは `--rar`、`PATH`、環境変数 `RAR_EXE` の順に指定を確認する。以下のパスとメーカー名は架空の例。

```powershell
$source = 'X:/Collection'
$target = 'Y:/Backup'
$index = 'X:/Index/Media.json'
python -B scripts/backup.py estimate --source $source --index $index --all
python -B scripts/backup.py plan --source $source --index $index --developer SampleBrand --target $target
python -B scripts/backup.py run --source $source --index $index --developer SampleBrand --target $target --recovery 5
python -B scripts/backup.py run --source $source --index $index --developer SampleBrand --target $target --placeholders-only
python -B scripts/backup.py verify --target $target --all --full
python -B scripts/backup.py restore --target $target --developer SampleBrand --output Z:/Restored
```

## 実行手順

- `--index` はローカルのメディア索引 JSON。対象が複数の索引にまたがる場合は繰り返し指定する。`estimate`、`plan`、`run` では同じ索引を使う。索引なしで新規の `##` は `[要確認]` になる。`verify` と `restore` は台帳だけで処理できる。
- 保存先には `.backup/collection-v2` が必要。初回は空の保存先に作成する。別の形式の台帳に追記しない。
- 例　`SampleBrand/メディア/[WEB]「作品」番組名 (MP3).rar`、`SampleBrand/メディア/[未所持][WEB]「作品」楽曲.jpg`、`SampleBrand/書籍/資料集 (PDF).rar`。

- `--developer` には開発元の原名を指定する。保存名への変換後に同名となる指定は保留する。`--item` には台帳の `source`（元の分類を含む相対パス）を渡す。
- 単品の例は `--developer SampleBrand --item 'SampleBrand/2. 音声/[2505XX]「作品」'`。対象メーカーの分類は単品指定時も確認する。
- 見積もりは圧縮前のバイト数。保存先には書庫とリカバリレコードに加え、最大項目の圧縮・展開用の空き領域が必要。初回は既存の空ディレクトリを指定する。ディスクを初期化しない。
- 差分判定には相対パス、サイズ、更新日時、リカバリレコードの割合を使う。`--full` は SHA-256 も比較する。書き込み時は書庫をテストし、リカバリレコードのフラグと展開内容を確認する。修復できる損傷の範囲は保証しない。
- `verify` は旧版を含む登録済みファイルの SHA-256 と書庫を確認する。`--full` では一時展開した各ファイルも照合する。復元には信頼できる手元のバックアップだけを使う。同じ保存元パスで形式や状態が変わり保存名が変わると、従来のファイルを `.backup/history/` に保管する。復元対象は現行版のみ。
- 復元先は最初の項目の展開と照合に成功してから作成する。一部だけ復元された場合は成功分を残し、失敗項目を `--item` と別の新しい `--output` で再試行する。
- `EXCLUDED` と `PRESERVED` は新規バックアップの対象外。対象外の項目を欠品に数えず、既存の台帳と書庫を残す。`verify` と `restore` では指定した台帳上の履歴を使う。
- `HISTORY retained` は形式変更などで保持した旧版。`REVIEW retained` は台帳の現行項目が今回の走査範囲に見つからない状態で、確認が必要なため終了コードを1とする。該当メーカー内の対象項目が0件でも照合する。指定外のメーカーや `--placeholders-only` で除外した書庫は判定しない。別の保存元や改名の可能性を確認し、旧版・未確認項目は削除しない。
- `.backup/manifest` にメーカー別の台帳、`.backup/backup.log` に保存時の経過を記録する。中断時は接続状態、台帳、未登録の書庫、`.backup/temp` と `.backup/history` を確認する。`.pending`（更新予定の台帳）や `.previous`（置換前のファイル）が残った場合は削除せず、該当する開発元の処理を止めて報告する。`running.lock` は終了後も残る。OS がロックを解放するためファイルの削除は不要。
- 終了コードは正常終了が 0、要確認または失敗が 1、引数の誤りが 2。保留があっても他のメーカーの処理は完了している場合がある。

## 回帰テスト

スキルのルートで `python -B -m unittest discover -s tests` を実行する。テストには一時ディレクトリと模擬ファイルを使う。
