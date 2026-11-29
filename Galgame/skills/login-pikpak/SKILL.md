---
name: login-pikpak
description: PikPak Web DriveのCookieを保存し、Cookieだけでファイル一覧を復元できるか検証する。ギャルゲー音声のPikPak調査で認証が必要なときに使う。
---

# PikPak Web Drive のログイン

[共通の起動とCookie保存](../_shared/site-logins.md)に従う。以下のコマンドは Galgame ディレクトリから実行する。

```powershell
uv run --no-project --with playwright python skills/_shared/site_login.py check pikpak
```

Cookieを取り直す場合は `refresh pikpak` に変える。利用者が通常の Chrome で [公式 Web Drive](https://mypikpak.com/drive/all) の Google 認証を済ませ、ファイル一覧に入ってから専用ウィンドウを閉じる。PikPakのCookieだけをこのスキルの `.sessions/cookies.dpapi` に保存する。

2026-11-29 の実機確認では、保存済みCookieだけを新規コンテキストに入れてもファイル一覧は表示されなかった。Cookieとサイトのローカルストレージを一時的に同じ新規コンテキストへ読み込む対照確認では表示された。Cookieのみの再利用が失敗した場合は PikPak を未確認とし、他の調査経路を続ける。

処理から開く場合は共通スクリプトの `open_pikpak(playwright.chromium)` を使う。ファイル一覧を確認できた場合だけ処理を続け、終了時にコンテキストを閉じる。
