---
name: login-2dfan
description: 2DFanのCookieでログインを検証し、期限切れのCookieを更新する。ギャルゲーの修正パッチや全CGセーブの取得に2DFanの認証が必要なときに使う。
---

# 2DFan のログイン

[共通の起動とCookie保存](../_shared/site-logins.md)に従う。以下のコマンドは Galgame ディレクトリから実行する。

```powershell
uv run --no-project --with playwright python skills/_shared/site_login.py check 2dfan
```

未保存または期限切れなら `refresh 2dfan` に変える。利用者が [2DFanの公式画面](https://2dfmax.top/login) で「记住我」を選んでログインし、専用ウィンドウを閉じる。別コンテキストで検証済みのCookieはこのスキルの `.sessions/cookies.dpapi` に保存される。

リンクや資料は認証したホスト `2dfmax.top` で開く。他のホストが必要なら [2DFanのドメイン発表ページ](https://github.com/2dfan/domains) を確認し、その公式ホストで利用者が認証する。

処理から開く場合は共通スクリプトの `open_2dfan(playwright.chromium)` を使い、終了時にコンテキストを閉じる。ダウンロードやポイント消費の可否は利用者の依頼範囲に従う。
