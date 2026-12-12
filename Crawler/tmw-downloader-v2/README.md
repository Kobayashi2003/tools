# tmw-downloader-v2

Reads the TMW Reading Club's Discord recommendation channels (book, manga, audiobook, visual
novel) into a local page you can search, filter and bookmark. A recommendation's button opens
a private TMW Archive book list that the downloader uses to check and fetch the files.

## Setup

Requires [uv](https://docs.astral.sh/uv/); dependencies are in `pyproject.toml`. Copy `.env.example` to `.env` and
set `TMW_TOKEN` to your Discord account token: open Discord in a browser, F12 → Network, and copy
the `Authorization` header of any `/api/v9/…` request. The token is your whole account; keep it
out of version control.

## Run

```bash
uv run main.py                     # serve the page on http://127.0.0.1:18040
uv run main.py --print             # print the newest recommendations and exit
uv run main.py --grab <message>    # download these (ids or Discord links) and exit
uv run main.py --doctor            # test the token and the gateway step by step
```

On Windows, `start.ps1` / `stop.ps1` start and stop the server.

The page is a grid of covers, a month at a time, with the clubs' channels as tabs (the rest
under **More**). Clicking a card shows it in the panel on the right (**Details**: its covers,
blurb and files), beside **Queue** and **Marks**. Below 1500px wide that panel slides over the
grid. Filter by download status, bookmark, type, or recommender (click their name). Sort by
newest, oldest, or most reactions.

**Get** (or `d`) queues a single book. For a share with several books it opens **Archive files**
in Details with the available books selected. Uncheck any titles you want to skip and use the
queue button to confirm. **Get n shown** opens a review of the filtered shares with the same
file controls. **Look** (`Enter`) lists the files without requesting download URLs. `?` shows
the keyboard shortcuts.

New files go into `downloads/<club>/<series>/` or a standalone book's title folder. An occupied
filename gets a stable suffix if its contents differ. The ledger records book IDs and content
hashes, so a verified copy can be shared across recommendations. Existing files and records stay
in place. Partial files resume if the file host supports byte ranges.

The archive charges the account once per book when it issues a download URL. A queued list stops
when the quota is exhausted and keeps any books already on disk. **Refresh quota** in **Queue**
reads the account's remaining downloads, limit and next reset through the archive entrance.
The reset is shown in the browser's local time zone. Successful archive downloads update the balance.

The first online sync refreshes up to 100 messages at each existing channel cache's edge to
restore the download buttons. New messages keep their button metadata as they are read.

| Option | Description | Default |
|---|---|---|
| `--grab POST…` | Download these and exit | — |
| `--out DIR` | Where downloads land | `downloads/` |
| `--history` | Read back `7d`, `2w`, `3m`, `1y`, `all`, or N messages; needs `--channel_id` | — |
| `--count` | Stop after N messages this run; needs `--channel_id` | no limit |
| `--tail` | Show only what arrives after this launch | off |
| `--cap` | Cap the posts sent to the page (`0` = all) | `0` |
| `--channel_id` / `--guild_id` | Channel to open | #book-recommendations |
| `--offline` | Serve the cache without contacting Discord | off |
| `--port` / `--config` | | `18040` / `config.json` |
| `--print` / `--no-open` | List the newest on the console / don't open a browser | off |

## Configuration

Behaviour is in `config.json` (see `config.example.json`); the token, proxy and paths come from
the environment. The command line wins, then the environment, then `config.json`.

| Variable | Purpose |
|---|---|
| `TMW_TOKEN` | Account token (environment only) |
| `TMW_PROXY` | Proxy for every connection, gateway included: a URL, or `none` for direct; default empty, which uses `HTTPS_PROXY` / `HTTP_PROXY`, else the Windows system proxy |
| `TMW_PORT` | Local port |
| `TMW_CACHE_DIR` / `TMW_STATE_FILE` / `TMW_DOWNLOAD_DIR` | Message cache / bookmarks / downloads |

| Setting | Purpose | Default |
|---|---|---|
| `press_pause` | Seconds between two button presses | `2.0` |
| `press_wait` | How long to wait for the bot's reply | `25.0` |
| `link_margin_minutes` | Remaining life a signed cover link needs to be reused | `120` |
| `timeout` / `read_timeout` | Connect / idle-transfer timeout | `30` / `120` |
| `retry` | Tries for Discord requests and file transfers | `4` |

## Troubleshooting

- **"could not reach Discord's gateway"**: nothing was pressed. Run `--doctor`; if Discord needs
  a tunnel, switch the system proxy on or set `TMW_PROXY`; the gateway follows the same proxy as everything else.
- **"the reader did not answer in time"**: the file host is flaky; **try again** resumes from the
  `.part` file.
- **"the archive list expired"**: retry the download to request a fresh book list.
- A second instance steps to the next free port and says so at startup; if the page behaves like
  an old version, look for a stale server.
