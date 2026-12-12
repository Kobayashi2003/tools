---
name: login-pikpak
description: PikPak Web Driveにログインするときに使う。保存済みCookieでファイル一覧を復元できるか確認し、必要なら再ログインする。
---

# PikPak Web Drive のログイン

Galgame ディレクトリから実行する。

```powershell
uv run --no-project --with playwright python skills/login/site_login.py check pikpak
```

Cookieを取り直す場合は `check pikpak` を `refresh pikpak` に変える。利用者は通常のChromeで [公式Web Drive](https://mypikpak.com/drive/all) のGoogle認証を済ませ、ファイル一覧を表示してから専用ウィンドウを閉じる。

Cookieでファイル一覧を復元できた場合を成功とする。復元できなければログイン未確認として報告する。Cookieの保存と再検証は [共通のログイン手順](../site-logins.md) に従う。
