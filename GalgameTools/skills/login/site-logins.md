# サイト別ログインの共通ルール

通常のログインは [緋月](login-kf/SKILL.md)、[PikPak](login-pikpak/SKILL.md)、[2DFan](login-2dfan/SKILL.md) の該当手順を使う。各スキルはWindowsのChromeとuvで [共通スクリプト](site_login.py) を実行する。

## Cookieの確認と再取得

- `check <サイト>` は保存済みCookieを新規コンテキストに読み込み、認証済みページを確認する。失敗時は、期限切れ、通信障害、Cookieだけでは復元できない状態を観察した範囲で報告する。
- `refresh <サイト>` は一時プロファイルで通常のChromeを開く。利用者が公式ページで認証し、対象ページを確認してウィンドウを閉じると、スクリプトがCookieを取り出して別のコンテキストで検証する。一時プロファイルではパスワード保存と自動サインインを無効にする。CAPTCHA、外部サービス認証、二段階認証は利用者が公式画面で行う。
- 一時プロファイルを削除できない場合は、認証の検証結果とは別に、削除できなかったフォルダのパスを報告する。

## 保存と移行

- 新規コンテキストで認証を再現できた場合に、対象サイトのCookieだけを、そのスキルの `.sessions/cookies.dpapi` に現在のWindowsユーザーのDPAPIで暗号化して保存する。再検証に失敗した場合は保存済みファイルを保持する。Gitの除外ルールは各スキルが持つ。Googleなど外部認証プロバイダーのCookie、ローカルストレージ、IndexedDB、ID、パスワードは保存対象外。Cookieの値やエクスポートを会話、ログ、GitHub、共有フォルダに入れない。
- 利用者が提供したCookie配列やブラウザーのエクスポートは `import <サイト> <ファイル>` で読み込み、対象サイトのCookieを検証して保存する。旧専用プロファイルからの移行には `capture <サイト>` を使う。

## 実装の構成

- [site_login.py](site_login.py) は `check`、`refresh`、`capture`、`import` の入口と既存の呼び出し関数を持つ。
- [session.py](session.py) はChromeの一時プロファイル、Cookieの暗号化・保存、コンテキストの生成と終了を管理する。
- [緋月](sites/kf.py)、[PikPak](sites/pikpak.py)、[2DFan](sites/two_dfan.py) のモジュールは各サイトのログインURL、対象Cookieのドメイン、認証の確認条件を持つ。緋月の旧Cookie保存先と、PikPakの一覧を復元できなかった場合の扱いも各モジュールで管理する。

## スクリプトからの呼び出し

| サイト | 共通スクリプトの関数 |
| --- | --- |
| 緋月 | `open_verified(browser, "kf")` |
| PikPak | `open_pikpak(playwright.chromium)` |
| 2DFan | `open_2dfan(playwright.chromium)` |

戻り値のコンテキストとページは検証済みの状態で渡される。認証確認に失敗した場合は例外が返る。呼び出し側は使用後にコンテキストを閉じる。

## PikPakでファイル一覧を復元できない場合

2026-11-29の実機確認では、Cookieだけを新規コンテキストに入れた場合はファイル一覧が表示されず、サイトのローカルストレージも一時的に読み込んだ対照確認では表示された。通常の保存と復元には対象サイトのCookieだけを使う。ファイル一覧を復元できなければログイン未確認とし、新たに取得したCookieは保存しない。
