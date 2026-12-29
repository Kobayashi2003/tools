---
name: galgame-collection-audit
description: 整理後のゲーム・特典・関連メディア・索引が保存規則に合うかを点検する。通常整理、メーカー整理、抜きゲー整理の最終確認と、既存資料の単独監査に使う。
---

# 整理結果の監査

整理担当から対象版、開発元の原名、実際の保存先、対象工程と検証記録を受け取る。単独の監査は読み取り専用。収集サイトの再検索、取得、購入、ゲームやパッチの実行は行わない。調査の完了と配置の適合は別に判定する。

## 対象と除外

- 開発元ごとに、対象作品だけを渡す。原名は `@skills/_shared/layout/collection-layout.md#ゲームフォルダの命名と媒体別の配置` に従う。開発元が不明な場合や共同開発で帰属が決まらない場合は、推測で続行せず要確認とする。
- `.local/exclusions.toml` はこのスキル直下の任意のローカル設定。例は `developers = ["Sample Brand"]`。前後の空白と大文字小文字を無視し、Unicode 正規化後の名前全体で照合する。未作成なら除外なし。読めない設定は確認不可として報告する。
- 除外はこの監査に限る。対象外のメーカーのファイル検査・修正・索引の個別照合を行わず、件数を別記する。依頼された整理、配置時の破損・上書き防止、バックアップの検証は省かない。

## 実行

`skills/` から [audit_game.py](scripts/audit_game.py) を実行する。作品フォルダを省略すると、ファイルを調べず除外判定だけを返す。部分的な整理、独自配置、家庭用、メーカー集約では除外判定だけを実行し、該当する工程の記録と下表で照合する。標準のPC作品全体を監査するときだけ、実在する絶対パスを渡す。

```powershell
$check = 'audit/galgame-collection-audit/scripts/audit_game.py'
python -B -X utf8 $check --developer 'Sample'
python -B -X utf8 $check --developer 'Sample' 'X:/Collection/Sample/1. ゲーム - PC/[240229] Title'
python -B -X utf8 $check --developer 'Sample' --box 'X:/Collection/Sample/1. ゲーム - PC/[240229] Anniversary Pack'
python -B -X utf8 $check --developer 'Sample' --nukige 'X:/Staging/[Sample][240229] Title'
```

通常のセット整理（`@skills/organizer/galgame-regular-organizer/references/collection-box.md`）で確認済みのBOXだけをまとめて `--box` で渡す。通常単品・抜きゲーとは別に実行する。名称やフォルダの有無からBOXを推定しない。BOXのALBUMとSPECIALは存在するディレクトリが空かどうかを検査する。内容と未配置の特典は同梱一覧・メディア検査で照合する。パッチはBOX共通と収録作別の一階層を許し、作品ごとに番号を検査する。

標準出力は JSON。`excluded` は除外、`eligible` は対象判定のみ。`checked` はスクリプトの検査範囲で指摘なし。`review` は指摘あり、`blocked` は一部でも検査不能。後二者は終了コード 1、入力・設定エラーは 2。複数作品では `games` 内の `issues` と `blocked` を作品ごとに読む。除外・検査不能・対象判定だけの結果を合格に数えない。

## 本体の判定

`games[].media` はファイル構成から見た状態。形式検査の `checked` と本体の取得完了は別に扱う。

- `present` は媒体内に本体候補あり。実行・ハッシュ照合は行わないため、版・枚数・内容の一致は下表で確認する。
- `unfound` は未取得、`not_required` は収集不要。マーカーの根拠を `@skills/_shared/layout/collection-layout.md#本体の収集対象とマーカー` と照合する。とくにセット版の全収録作と所持版の対応、専用資料の有無を確認する。
- `review` はマーカーの欠落・競合・形式違反、本体との併存、収集不要マーカーだけのフォルダ、空の媒体、未識別形式や欠損など。未整理の実物が別の場所にないか調べる。`blocked` は判定に必要な場所を読めない場合。どちらも未取得と断定せず、自動修正しない。

## 目視照合と引き渡し

実際に整理した範囲だけを確認する。個別工程の依頼で対象外の場所まで調べない。既存の検証結果は最終配置と一致する限り再利用する。

| 対象 | 確認すること |
| --- | --- |
| 開発元・版 | VNDBの作品IDと開発元ID、発売日、同版の媒体と別版の区別を根拠と照合する。`check-edition-label` は版名を省けるかの確認候補。`check-developer-prefix` は重ねたメーカー表記の候補。商品名自体に含まれる名称は残す。独自配置では指定先を基準とする。 |
| 本体・BONUS | `@skill:galgame-game-archive` の枚数・相対参照・ハッシュの記録と、`@skill:galgame-official-archive` の用途を照合。付属資料名は実在する種類のみ。`check-disc-companion` は同名の対がない場合の候補。参照先を確認できた組は報告時に除外する。残る欠品・不明点は利用者確認として引き渡し、配置や他の工程を止めない。 |
| シリアル・ミニゲーム | シリアルは通常ファイル・名前・サイズだけを検査し、値は出力しない。`check-serial-location` は単独の番号か、パッチの付属物かを確認。`check-minigame` は親作品との関係、独立発売の有無を確認する。 |
| 空フォルダ | 配布時からある本体内部の空フォルダは保持。整理先が空なら、作業残り・別の場所にある実物・未取得を記録と照合する。空だけで欠品や削除可と判定しない。未解決なら担当工程へ返す。 |
| BOX | 同梱一覧と照合し、収録作・公式のディスク番号・媒体・点数・適用先、両側のパスとコピー検証記録を確認。意図した二か所の保存を重複と数えない。 |
| パッチ・セーブ | `@skills/archive/galgame-patch-archive/references/naming.md` と `@skill:galgame-save-archive#保存する` に従い、公式原本・版・独立配布単位、略称、余分な外層や配布サイト案内の残りを確認。`check-backup-only` はバックアップだけが残った可能性を示す。対応するパッチ本体を確認し、一式を保持する。 |
| 関連メディア | `@skills/media/references/audits.md` の棚卸し結果で、対応版、重複候補、マーカー、単体画像とBKの配置を確認。抜きゲーは指定されたALBUM・SPECIALの実パスだけを使い、販売・音源調査や索引は扱わない。 |
| 付属媒体 | `@skills/media/references/classification.md` と原本・利用用一式の対応表を照合。`check-supplement-disc` はBONUS・PATCH内のディスク候補。通常単品内の付属盤、抽出漏れ、原本欠落、音声の二重登録を確認する。独立媒体か本体必須か、抽出が可能かは検査結果だけで断定しない。 |
| 通常の索引 | 対象ページの最終生成後に同じメディア検査手順でID、パス、画像、JSONとHTMLを照合。統合索引の `--developer` には除外判定を通った開発元だけを指定する。対象がなければ実行しない。調査の残件は形式違反と分ける。 |

単独監査では指摘と根拠、期待する配置、確認できなかった範囲を返す。整理中は担当工程に差し戻し、依頼範囲で根拠が明確な箇所を直した後に変更箇所と参照先だけを再検査する。競合・根拠不足・同じ指摘の再発時は変更を止め、残件として `@skills/_shared/references/organization-report.md` に渡す。
