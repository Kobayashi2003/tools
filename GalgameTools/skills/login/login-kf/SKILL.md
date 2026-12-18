---
name: login-kf
description: 緋月ScarletMoon（绯月、KF）にログインするときに使う。保存済みCookieの確認と再ログインを行う。
---

# 緋月のログイン

GalgameTools ディレクトリから実行する。

```powershell
uv run --no-project --with playwright python skills/login/site_login.py check kf
```

Cookieが未保存または期限切れなら `check kf` を `refresh kf` に変える。利用者は [緋月の公式ログイン画面](https://bbs.kfpromax.com/login.php) で認証し、掲示板にログアウトの表示があることを確認してから専用ウィンドウを閉じる。

Cookieの保存と再検証は [共通のログイン手順](../site-logins.md) に従う。
