# TeleFind interface and behavior

[Setup](setup.png) · [Search](search.png) · [Filters](filters.png) · [No matches](empty.png) · [Chat files](group.png) · [Confirmation](confirm.png) · [Downloads](queue.png) · [Narrow search](mobile.png) · [Narrow file list](mobilegroup.png)

## Find and verify a message

![Search and context](search.png)

The left rail holds Search, Chat files, Downloads and Bookmarks. Indexed chats narrow the search. The magnifier above the list finds a conversation by name. Selecting a different chat in Chat files resets the previous selection.

The middle column holds the query, type counts, order and matches. The right column shows the source conversation. The blue bar marks the selected result, the outlined bubble identifies the source message and yellow marks highlight matched text. Scroll in the conversation without losing the search position. Use the folder in the context header to browse attachments from that chat without carrying over the keyword. Returning to Search restores the previous query and position.

| Control | Result |
|---|---|
| Ctrl+K or Cmd+K | Focus and select the search text |
| Enter | Run a search immediately or open a focused result |
| Up and Down | Step through matches outside text fields. More results load automatically |
| Back to match | Center the source message after scrolling away in the conversation |
| Escape | Close the current dialog, navigation drawer or message panel |
| Bookmark | Toggle a local reference to the message |
| Copy | Copy the message, filename and URL where saving is allowed |
| Open in Telegram | Open the source channel or supergroup message when a valid link exists. The demo shows an explanation instead |

The account directory, signed chat ID and message ID identify a source. The panel reads up to 20 older messages, the match and 19 newer messages from the same chat, ordered by ID. Search filters never hide neighbors. Missing targets produce an error. The client discards late responses after a newer selection.

## Search rules

![Search filters](filters.png)

Input waits 180 ms after typing and ignores intermediate IME composition. NFKC normalization and lowercase conversion are applied to text, captions, filenames and links. Original text is retained for display. SQLite FTS5 trigrams handle longer terms. Literal substring scans preserve one- and two-character matches. Punctuation is treated as text.

| Option | Meaning |
|---|---|
| All | Every whitespace-separated term must appear somewhere in the record, including across fields |
| Phrase | Match the continuous query, preserving internal spacing |
| Any | At least one term must occur |
| Sender name | Match part of the displayed name. Names may be shared by multiple people |
| From and Through | Inclusive dates in the host computer's local time |
| Extensions | Comma-separated extensions such as `pdf, zip, mp4`. A leading dot is optional |
| Minimum size | Inclusive lower bound, calculated with 1,048,576 bytes per MB |

An attachment belongs to Files. Remaining linked messages belong to Links. Other messages belong to Messages. All counts each source once. Newest is the default order. Oldest and Largest are alternatives. A blank query lists everything within scope.

If a continuous Chinese query has no matches, the browser can suggest splitting it into terms. A suggestion appears only when the alternative returns matches under the current filters. It changes the query only when accepted. Partial coverage is indicated above the results.

## Sync and account states

The demo's **Connection & sync** dialog explains how to start the connected workspace. The local sign-in form asks for a phone number, verification code and two-step password when required. TeleFind saves the Telegram session on this computer and opens the connected workspace. Users choose which chats to sync after signing in.

The first-run screen explains how to sign in locally. Choose chats by name and verify their IDs before starting. The first sync reads recent messages. Further passes collect new messages first and then read older history from the saved cursor. The 500 and 5,000 limits apply to older history. All remaining history continues to the oldest accessible item. Re-scan starts at the newest item and removes stale records only after a complete read.

Progress appears in the sidebar. Stopping retains completed batches. Individual chat errors appear after the run. Offline mode can query local data without a network connection. Demo mode is isolated from connected accounts.

## Browse and select files

![File table](group.png)

Search and Chat files use a continuous list. Approaching the bottom appends another batch without replacing visible results. The up arrow jumps back to the top. Clicking a row opens its source. The thumbnail, checkbox and download button each have their own action.

The [sort menu](sort.png) keeps the active order checked. The file browser has list and [grid](grid.png) views. Use the list to compare senders, sizes and dates, or the grid to browse visual content. The [narrow grid](mobilegrid.png) has two columns. Type filters replace the extension filter. Remove an individual search condition with its close icon.

1. Choose a chat. Leave the query empty for the full indexed file list or narrow it first.
2. **Select loaded** toggles all eligible files already loaded. Partial selection shows a mixed checkbox. **Select all** collects the keys and attachment identities of every eligible match in the index. Restricted items remain locked.
3. Exclude individual files if needed. Scrolling, changing layouts and sorting keep the selection. Changing the query, chat, filter or result type resets it.
4. Confirm the count, size and location. The dialog lists up to 50 names and reports how many more remain. The user can group output by chat. The root directory is configurable in the environment.
5. The queue rechecks source identities, restrictions and existing records. New messages arriving after selection are excluded. Duplicate tasks are skipped. A completed file missing from disk can be selected again.

## Preview media

![Photo viewer](viewer.png)

The list requests small embedded previews for visible attachments in batches. A missing thumbnail leaves a photo or play icon. Clicking it opens the original in a full-window viewer. Left and Right switch between media items in the result list or the surrounding conversation. When the video controls have focus, the browser handles those keys. Escape releases the stream. **Show message** opens the source of a result.

Photos start fitted to the viewport. Click again to toggle zoom and scroll to inspect details. Videos use the browser player. The local endpoint rechecks the source and attachment identity and streams single byte ranges so playback can start or seek without waiting for a full download. A failed preview offers **Retry** and the download control. Browser codec support varies. Offline and restricted attachments stay in the file list without live previews.

## Download state and recovery

![Download queue](queue.png)

| State | Action and behavior |
|---|---|
| Queued | Wait for one of three transfer slots |
| Downloading | Pause, cancel, or let the file finish. The source is checked against the indexed attachment before transfer |
| Paused | Keep partial bytes and resume from the last complete 512 KiB boundary |
| Completed | Open the containing folder on Windows. Existing files keep their original names |
| Failed | Inspect the error and retry. Connection timeouts get limited retries. A changed attachment needs a re-scan |
| Canceled | Discard incomplete data and keep a retryable record |

Temporary files are published only when the stream ends and any known byte count agrees. A name collision adds a numeric suffix to the new file. The next connected launch returns interrupted downloads to the queue. Manually paused jobs stay paused.

## Layout

The desktop reference is 1440 × 900. Search results and conversation scroll independently. At 1100 px and below, context becomes a drawer. At 850 px and below, navigation opens from the menu. At 600 px and below, the file table prioritizes the name, size and download action. Keyboard focus is visible. Reduced-motion settings disable transitions.

The interface uses Segoe UI with system fallbacks. Body text is 14 px, conversation labels 15 px and timestamps 12–13 px.

## Appearance

![Search results in dark mode](dark.png)

**System** follows the operating system on first use and when its color scheme changes. The moon and sun in the sidebar switch to an explicit dark or light preference. Choose **Settings → Appearance → System** to follow the system again. Changes preserve the current search, message and file selection. The preference is local to the browser and origin. If browser storage is blocked, the choice works for the current page.

| Element | Light | Dark |
|---|---|---|
| Main canvas | `#FFFFFF` | `#15202D` |
| Body text | `#182639` | `#EDF3FC` |
| Primary button | `#1567CF` | `#226DCC` |
| Selected result | `#EBF4FF` | `#1C3957` |
| Search highlight | `#FFE89A` | `#694C15` |
| Divider | `#E4EAF1` | `#2A3B50` |
