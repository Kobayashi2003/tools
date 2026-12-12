# TeleFind

Search indexed Telegram conversations, jump to the matching message, preview photos and videos, and download multiple files at once. The interface is in English. Search supports Unicode, including short Chinese queries.

![Search results and their source conversation](docs/search.png)

[Design and interaction guide](docs/design.md) · [Chat files](docs/group.png) · [Download confirmation](docs/confirm.png) · [Queue](docs/queue.png)

## Appearance

Click the moon or sun next to **TeleFind** to toggle between light and dark. In **Settings → Appearance**, choose **System** to follow the operating system automatically. The browser remembers your preference for each address. The [demo](http://127.0.0.1:21001/) and the [connected workspace](http://127.0.0.1:21000/) have separate preferences.

[Dark mode](docs/dark.png) · [Appearance and account setup](docs/settings.png)

## Browse files and open media

Open **Chat files**, choose a conversation and filter by **Photos**, **Videos**, **Documents** or **Archives**. Switch between the [list](docs/group.png) and [grid](docs/grid.png) using the buttons in the upper right. Keep scrolling for more results. **Select loaded** includes available items already in the list. **Select all** includes every eligible result in the filter, even those below the current scroll position.

Click a thumbnail to open the [viewer](docs/viewer.png). Click a photo to zoom. Use the video controls for playback, seeking and full screen. The message button returns to the source. Escape closes the viewer. A connected session is required for live previews. Telegram supplies the thumbnail data. Originals stream on demand and are saved to the download directory only when you confirm a download. Playback depends on browser codec support.

## Try it without an account

Run these PowerShell commands in the TeleFind project directory with [uv](https://docs.astral.sh/uv/) installed. The project pins Python 3.14. The web client needs no build step.

```powershell
uv sync --locked
.\start.ps1 -Mode demo
```

Open [the demo](http://127.0.0.1:21001/). It uses a separate local profile and never contacts Telegram. Try **Kyoto**, then click the folder icon in the context header. Choose **Select all**. On a fresh demo profile, 18 of 19 attachments in Japan Travel Club are eligible. Confirming saves real sample files to `downloads/demo`. Bookmarks and download records survive restarts.

Stop the managed server with `.\stop.ps1` before switching modes. Pass `-NoBrowser` to the launcher to suppress automatic browser opening.

## Connect your account

1. If `.env` already contains a configured API pair, use it as-is. For a new checkout, copy `.env.example` and set `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` to a matching pair. See [Telegram's application registration guide](https://core.telegram.org/api/obtaining_api_id).
2. If the demo is running, stop it with `.\stop.ps1`, then run `.\start.ps1` from the project directory. Open the [local workspace](http://127.0.0.1:21000/) and click **Sign in to Telegram**.
3. Enter your phone number with its country code. Enter the code Telegram sends you, then your two-step verification password if prompted. The browser sends these values only to the local TeleFind server, which verifies them with Telegram. TeleFind saves the session locally.
4. Choose **Sync chats → Choose chats**, select conversations and click **Start sync**. Try 500 messages first to check coverage.
5. Repeat sync to fetch new messages and extend partial history. A full re-scan also reconciles old edits and deletions. Sync is manual. The local index can be stale between syncs.

The terminal sign-in remains available. Stop the running server before using `uv run python -m app login`.

The server binds to IPv4 loopback and has no separate web login. Run it on a trusted computer. Session files, messages and downloaded files are stored locally without application-level encryption. Never share the session directory. Stopping the server does not revoke your Telegram session.

## Run without the launcher

Use one of these commands in the project directory. Stop the foreground server with Ctrl+C. All server modes accept `--no-browser`.

| Command | Purpose |
|---|---|
| `uv run python -m app demo` | Local examples on port 21001 |
| `uv run python -m app serve` | Connected profile or first-run instructions on port 21000 |
| `uv run python -m app offline` | Search the last local profile without connecting to Telegram, port 21000 |

## Configuration

Set these in `.env` or the process environment. Relative paths resolve from the project folder. Restart after changes.

| Setting | Default | Contents |
|---|---|---|
| `TELEFIND_STATE` | `data/state` | Session, current account ID, bookmarks and download history |
| `TELEFIND_INDEX` | `data/index` | Rebuildable SQLite message and search indexes |
| `TELEFIND_DOWNLOADS` | `downloads` | Files and incomplete transfers, separated by account |
| `TELEFIND_PROXY` | Empty | HTTP CONNECT or SOCKS4/5 URL. Use `none` to connect directly. An empty setting falls back to `HTTPS_PROXY`, `HTTP_PROXY`, then Windows proxy settings. |

To rebuild an index, stop the server and move only the affected account's index directory aside. Sync that account again before retrying pending downloads. Keep the state and download directories intact. Use separate state directories for different login sessions.

## Current limits

- One signed-in account at a time. Search covers indexed messages, captions, URLs and attachment names. It does not read text inside attachments.
- Supported groups and channels can open [Telegram message links](https://core.telegram.org/api/links#message-links). Other chats show local message details. Saving restrictions are respected.
- Very short terms scan normalized text. The browser holds selected attachment IDs in memory. Large histories may take time to index or select.
- Demo and automated checks use local fixtures. Connected sync, permissions and real transfers require verification with an authorized account.

## Development

```powershell
uv run ruff check
uv run ruff format --check
uv run basedpyright
uv run pytest
```

The HTTP test uses port 21002. See the [group port registry](../PORTS.md) for the complete slot. The unbundled web client lives in `web/`. The server, Telegram adapter, search store and download manager live in `app/`.

Icons use the [Lucide license](web/assets/lucide-LICENSE.txt). The example photo is [Kiyomizudera autumn by lumoplank](https://commons.wikimedia.org/wiki/File:Kiyomizudera_autumn.jpg), released under CC0.
