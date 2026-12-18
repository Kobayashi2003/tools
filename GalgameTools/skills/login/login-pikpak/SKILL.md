---
name: login-pikpak
description: PikPak Web Driveにログインするときに使う。保存済みCookieでファイル一覧を復元できるか確認し、必要なら再ログインする。
---

# PikPak Web Drive のログイン

GalgameTools ディレクトリから実行する。

```powershell
uv run --no-project --with playwright python skills/login/site_login.py check pikpak
```

Cookieを取り直す場合は `check pikpak` を `refresh pikpak` に変える。利用者は通常のChromeで [公式Web Drive](https://mypikpak.com/drive/all) のGoogle認証を済ませ、ファイル一覧を表示してから専用ウィンドウを閉じる。

Cookieだけでファイル一覧を復元できた場合を成功とする。ファイル一覧の応答を受け取れなければ未確認として報告し、既存の保存内容を保つ。正常な空の一覧は成功に含む。Cookieの保存と再検証は [共通のログイン手順](../site-logins.md) に従う。
