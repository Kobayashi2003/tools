# サイト別ログインの共通ルール

サイト認証は [緋月](../login-kf/SKILL.md)、[PikPak](../login-pikpak/SKILL.md)、[2DFan](../login-2dfan/SKILL.md) の該当スキルに渡す。各スキルは Windows の Chrome と uv で [共通スクリプト](site_login.py) を実行する。

- `check <サイト>` は保存済みの Cookie を新規コンテキストに読み込み、認証済みのページを確認する。確認できなければ、期限切れ、通信障害、Cookie のみでは復元できない状態を観察した範囲で報告する。
- `refresh <サイト>` は一時プロファイルの通常の Chrome を開く。利用者が公式ページで認証し、対象ページに入ってからウィンドウを閉じると、スクリプトが Cookie を取り出して検証する。パスワード保存と自動サインインは一時プロファイルで無効にする。CAPTCHA、外部サービス認証、二段階認証は利用者が公式画面で行う。
- `import <サイト> <ファイル>` は利用者が提供した Cookie 配列またはブラウザーのエクスポートから、対象サイトの Cookie だけを検証して保存する。旧専用プロファイルからの移行には `capture <サイト>` を使う。
- Cookie はサイトごとの `.sessions/cookies.dpapi` に現在の Windows ユーザーの DPAPI で暗号化して保存する。Git の除外ルールは各スキルが持つ。Google などの外部認証プロバイダーの Cookie、ローカルストレージ、IndexedDB、ID、パスワードは保存対象外。Cookie の値やエクスポートを会話、ログ、GitHub、共有フォルダに入れない。
