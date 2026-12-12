# TMW Reading Club download flow on December 2, 2026

The Reading Club moved hosted recommendations to the TMW Archive (書庫) list flow. On December 2 at 18:22 China time, SherbetBananaBoat said the old file-delivery bot had been retired and directed members to the archive. The same account said Tanaka Sensei still handles third-party links. [Retirement announcement](https://discord.com/channels/1545162007354024040/1545550527604199474/1577630958801129483) · [Third-party link follow-up](https://discord.com/channels/1545162007354024040/1545550527604199474/1577632624724410479)

## Recommendation lists

1. The new recommendation posts use ordinary text, cover images, and an embedded `⋯` button. The tested new book and manga posts have no visible `Job` field. [Book post](https://discord.com/channels/1545162007354024040/1545185146745921626/1577665843528077343) · [Manga post](https://discord.com/channels/1545162007354024040/1545654914376798290/1577633173116821614)
2. Clicking the embedded button produces a private reply from 魔導司書 (the archive librarian). Its **Open the list** link uses `books.tmw.moe/recommend/books#…` and is advertised as valid for one hour. The book, manga, and multi-volume book samples all returned this reply. [Single-book post](https://discord.com/channels/1545162007354024040/1545185146745921626/1577665843528077343) · [Multi-volume post](https://discord.com/channels/1545162007354024040/1545185146745921626/1577368146581520585) · [Manga post](https://discord.com/channels/1545162007354024040/1545654914376798290/1577633173116821614)
3. The list is scoped to the entire post and lists individual volumes with title, author, format, and size. The multi-volume sample displayed 68 books and 452.9 MB, per-book EPUB buttons, and **Download all**. Selecting the first volume changed the action to **Download 1**. The page says each book counts toward the daily quota. [Multi-volume post](https://discord.com/channels/1545162007354024040/1545185146745921626/1577368146581520585)

The archive also has a catalog entry point. Its October instructions describe using **Ring the bell** in `#how-to-use` to receive a private key, submitting it on the [archive entrance](https://books.tmw.moe/entrance) within five minutes, and receiving one hour of catalog access. The catalog key lifetime and the recommendation-list lifetime apply to different entry points. [Catalog instructions](https://discord.com/channels/1545162007354024040/1555117276125208586/1555216828031307940)

## Old posts and third-party links

- An old hosted book post from December 1 still displays `Stored in the 書庫`, a `Job`, and `⋯`. Clicking its button on December 2 produced Discord's app-response timeout. [Old hosted post](https://discord.com/channels/1545162007354024040/1545185146745921626/1577158017982398478)
- An audiobook post with a `tp_` job still returned a private Pixeldrain link. On December 1, SherbetBananaBoat also posted a CSV of old third-party links in `#other-general` during the Tanaka Sensei storage reset and pointed `#manga-general` to it. The FAQ still lists `/thirdparty-recommend`. [Audiobook sample](https://discord.com/channels/1545162007354024040/1545655254425534464/1577498720386162868) · [Storage notice](https://discord.com/channels/1545162007354024040/1551491211724857374/1577262009324671086) · [Manga discussion](https://discord.com/channels/1545162007354024040/1545654832742797422/1577262238211772527) · [FAQ](https://discord.com/channels/1545162007354024040/1555117276125208586/1555125508793049169)

## Quota and reset

In October, SherbetBananaBoat described an account limit of 100 files per 24 hours and unlimited logins. The recommendation page requests one signed URL per book, including in a batch. Its displayed total size is independent of the quota. The signing response includes the current limit and remaining count, and a quota refusal uses HTTP 429. [Discord explanation](https://discord.com/channels/1545162007354024040/1545550527604199474/1559088489193144352) · [Recommendation page code](https://books.tmw.moe/_next/static/chunks/0ld8zi-35_qy7.js) · [Archive API client](https://books.tmw.moe/_next/static/chunks/22k_uq5kueu2l.js)

The authenticated catalog's `GET /api/me` returned `limit: 100`, `remaining: 100`, and `resets_at: 2026-12-02T17:00:00.000Z` during verification. This is one observed reset, on December 3 at 01:00 China time. The UI displays the timestamp returned by the server for the account's current window. The public frontend uses the same catalog endpoint to read the current user. [Catalog entrance](https://books.tmw.moe/entrance) · [Archive API client](https://books.tmw.moe/_next/static/chunks/22k_uq5kueu2l.js)

## Downloader implementation

New recommendations carry a `share:` component and an application ID that can differ from the message author. The downloader uses the Discord message ID as its local queue key. **Look** reads the authorized book list, and **Get** requests download URLs one book at a time. The current feed is limited to archive recommendations. [Recommendation parser](src/parse.py) · [Archive client](src/hosted.py) · [Download queue](src/download.py)
