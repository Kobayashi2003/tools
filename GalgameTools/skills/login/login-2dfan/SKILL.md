---
name: login-2dfan
description: 2DFanにログインするときに使う。保存済みCookieの確認と再ログインを行う。
---

# 2DFan のログイン

GalgameTools ディレクトリから実行する。

```powershell
uv run --no-project --with playwright python skills/login/site_login.py check 2dfan
```

Cookieが未保存または期限切れなら `check 2dfan` を `refresh 2dfan` に変える。利用者は [2DFanの公式ログイン画面](https://2dfmax.top/login) で「记住我」を選んでログインし、アカウントメニューに「退出登录」が表示されてから専用ウィンドウを閉じる。

ログインスクリプトのCookie保存と再検証は `2dfmax.top` に対応する。他のホストが必要な場合は [2DFanの公式ドメイン一覧](https://github.com/2dfan/domains) を確認し、その公式ホストで利用者がブラウザーから手動で認証する。スクリプトでの操作は [共通のログイン手順](../site-logins.md) に従う。
