---
name: login-kf
description: 緋月ScarletMoon（绯月、KF）のCookieでログインを検証し、期限切れのCookieを更新する。ギャルゲー音声の掲示板調査で認証が必要なときに使う。
---

# 緋月のログイン

[共通の起動とCookie保存](../_shared/site-logins.md)に従う。以下のコマンドは Galgame ディレクトリから実行する。

```powershell
uv run --no-project --with playwright python skills/_shared/site_login.py check kf
```

未保存または期限切れなら `refresh kf` に変える。利用者が [緋月の公式画面](https://bbs.kfpromax.com/login.php) でログインして掲示板を確認し、専用ウィンドウを閉じると、別コンテキストで検証済みのCookieがこのスキルの `.sessions/cookies.dpapi` に保存される。

処理から認証済みの掲示板を開く場合は共通スクリプトの `open_verified(browser, "kf")` を使い、終了時にコンテキストを閉じる。
