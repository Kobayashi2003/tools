/* The download queue, from the page's side.
 *
 * The page previews an archive share before queueing its selected books.
 * Archive download links expire, so the worker requests them when needed.
 *
 * So this asks, then watches. It polls while anything is moving and stops when
 * nothing is, and it tells the cards what changed rather than redrawing the
 * feed itself. */

import { $, alarm, el, sizeBar, toast } from "./dom.js";
import { get, post } from "./net.js";
import { state } from "./store.js";

const POLL_MS = 900;
let timer = null;

const changeHooks = [];
/* The cards, the dock and the bar listen; this module knows what the queue is
 * doing and nothing about what is on screen. */
export const onGrabs = (fn) => changeHooks.push(fn);
const announce = (jobs) => { for (const hook of changeHooks) hook(jobs); };

/* ---------- polling ---------- */

/* A job that finished put files on disk, and the card should say so at once. The
 * server has already recorded this; mirroring it is what makes the mark appear as
 * the last byte lands rather than on the next reload. */
function rememberHeld(job, held) {
  if (!held || !state.index.some((post) => post.job === job)) return;
  state.held.set(job, held);
  if (held.complete) state.taken.add(job);
  else state.taken.delete(job);
}

function adopt(data) {
  const before = state.jobState;
  const oldPending = state.grabs.pending_books || [];
  state.grabs = data || { tasks: [], active: 0, queued: 0, failed: 0 };
  const now = new Map();
  const disk = new Set();
  for (const task of state.grabs.tasks || []) {
    now.set(task.job, task.state);
    rememberHeld(task.job, task.held);
    for (const file of task.files || []) {
      if (file.state === "done" || file.state === "held") disk.add(file.book_id);
    }
  }
  state.jobState = now;

  // Only the jobs whose word changed are worth telling anyone about; a running
  // job's progress is told too, so its bar moves.
  const moved = new Set();
  for (const [job, word] of now) if (before.get(job) !== word) moved.add(job);
  for (const job of before.keys()) if (!now.has(job)) moved.add(job);
  for (const task of state.grabs.tasks || []) if (task.state === "working") moved.add(task.job);
  const pending = state.grabs.pending_books || [];
  for (const [job, claim] of state.claims) {
    for (const file of claim.files) {
      if (!file.on_disk && disk.has(file.book_id)) {
        file.on_disk = true;
        moved.add(job);
      }
      if (pending.includes(file.book_id) !== oldPending.includes(file.book_id)) moved.add(job);
    }
    const n = claim.files.filter((file) => file.on_disk).length;
    if (claim.held && n && !now.has(job)) {
      rememberHeld(job, { ...claim.held, n, complete: n === claim.files.length });
    }
  }

  paintQueueRow();
  paintSheet();
  if (moved.size) announce([...moved]);
  document.dispatchEvent(new Event("tmw:book-slots"));
  if (state.grabs.error && !state.grabs.active) alarm(state.grabs.error);
  return state.grabs;
}

function startPolling() {
  if (timer) return;
  timer = setInterval(async () => {
    try {
      const data = await adopt(await get("api/grabs"));
      if (!data.active && !data.queued) stopPolling();
    } catch (err) {
      stopPolling();
      alarm("Lost track of the downloads: " + err.message);
    }
  }, POLL_MS);
}

function stopPolling() {
  clearInterval(timer);
  timer = null;
}

/* A queue outlives the tab it was started from, so the page asks on arrival
 * what is already running rather than assuming nothing is. */
export async function checkGrabs() {
  try {
    const data = adopt(await get("api/grabs"));
    if (data.active || data.queued) startPolling();
  } catch (err) {
    paintQueueRow();
  }
}

/* ---------- acting ---------- */

export function quotaAvailable() {
  const quota = state.grabs.quota;
  if (!quota || (quota.resets_at && Date.parse(quota.resets_at) <= Date.now())) return null;
  return Math.max(0, quota.remaining - (state.grabs.reserved_books || []).length);
}

export async function queueBooks(selections) {
  try {
    const data = await post("api/grab", { selections });
    adopt(data.grabs);
    startPolling();
    const n = new Set(selections.flatMap((item) => item.book_ids)).size;
    toast(`Queued ${n} ${n === 1 ? "book" : "books"}`);
    return true;
  } catch (err) {
    alarm("Could not queue the selection: " + err.message);
    return false;
  }
}

export async function grab(post_, { previewOnly = false } = {}) {
  const claim = await peek(post_);
  if (!claim) return;
  const [file] = claim.files;
  if (!previewOnly && claim.files.length === 1 && !file.on_disk && quotaAvailable() !== 0
      && !state.grabs.pending_books?.includes(file.book_id)) {
    if (await queueBooks([{ id: post_.id, book_ids: [file.book_id] }])) return;
  }
  document.dispatchEvent(new CustomEvent("tmw:choose-books", { detail: post_.id }));
}

/* Press the button and say what is behind it, without fetching. The claim
 * stays live on the server, so a Get straight afterwards costs no second
 * press -- which matters, because presses are rate-limited and counted. */
export async function peek(post_, { quiet = false } = {}) {
  const channel = state.channel;
  try {
    const data = await post("api/peek", { id: post_.id });
    if (channel !== state.channel) return null;
    const claim = data.claim;
    state.claims.set(post_.job, claim);
    rememberHeld(post_.job, claim.held);
    announce([post_.job]);
    return claim;
  } catch (err) {
    if (!quiet && channel === state.channel) alarm("The bot did not open that one: " + err.message);
    return null;
  }
}

export async function cancelGrab(job) {
  try { adopt(await post("api/grab/cancel", { job })); }
  catch (err) { alarm("Could not stop it: " + err.message); }
}

export async function retryGrab(job) {
  try {
    adopt(await post("api/grab/retry", { job }));
    startPolling();
  } catch (err) { alarm("Could not start it again: " + err.message); }
}

export async function clearGrabs() {
  try { adopt(await post("api/grabs/clear")); }
  catch (err) { alarm("Could not clear the list: " + err.message); }
}

export async function reveal(job) {
  try {
    await post("api/reveal", { job });
  } catch (err) {
    alarm("Could not open the folder: " + err.message);
  }
}

/* ---------- the bar row ---------- */

export function paintQueueRow() {
  const row = $("#queue");
  if (!row) return;
  const { active, queued, failed } = state.grabs;
  const busy = (state.grabs.tasks || []).find((t) => t.state === "working" || t.state === "opening");
  // With the dock on screen its Queue tab says all of this already.
  const on = !!(active || queued || failed) && !document.body.classList.contains("dock-fixed");
  row.hidden = !on;
  if (on) {
    const bits = [];
    if (busy) {
      bits.push(busy.state === "opening"
        ? `Asking the bot for ${busy.title || busy.job}…`
        : `${busy.title || busy.job} — ${busy.pct}% of ${busy.size_human || "?"}`);
    }
    if (queued) bits.push(`${queued} waiting`);
    if (failed) bits.push(`${failed} failed`);
    $("#queue-text").textContent = bits.join("  ·  ") || "Downloading…";
  }
  const n = active + queued;
  for (const id of ["#grabs-count", "#tab-queue-n"]) {
    const count = $(id);
    if (!count) continue;
    count.textContent = n ? String(n) : String((state.grabs.tasks || []).length || "");
    count.dataset.any = n ? "1" : "0";
  }
  sizeBar();
}

/* ---------- the dock's Queue ---------- */

const WORDS = {
  queued: "waiting", opening: "asking the bot", working: "downloading",
  done: "done", failed: "failed", cancelled: "stopped",
};

function fileRow(file) {
  return el("div", { class: "f grab-f " + file.state }, [
    el("span", { class: "nm", text: file.name, title: file.path || file.name }),
    el("span", { class: "sz", text: file.size_human }),
    el("span", { class: "st", text: file.state === "held" ? "on disk" : WORDS[file.state] || file.state }),
    file.error ? el("span", { class: "why", text: file.error }) : null,
  ]);
}

function taskRow(task) {
  const head = el("div", { class: "grab-head" }, [
    el("button", {
      class: "t", text: task.title || task.job, title: "Show it in the feed",
      onclick: () => document.dispatchEvent(new CustomEvent("tmw:job", { detail: task.job })),
    }),
    el("span", { class: "st", text: WORDS[task.state] || task.state }),
  ]);
  const tools = el("div", { class: "grab-tools" }, [
    task.size ? el("span", { class: "sz", text: `${task.got ? task.pct + "% of " : ""}${task.size_human}` }) : null,
    task.state === "queued" || task.state === "working" || task.state === "opening"
      ? el("button", { class: "quiet-btn", text: "Stop", onclick: () => cancelGrab(task.job) })
      : null,
    task.state === "failed" || task.state === "cancelled"
      ? el("button", { class: "quiet-btn", text: "Try again", onclick: () => retryGrab(task.job) })
      : null,
    task.folder && task.files.length
      ? el("button", { class: "quiet-btn", text: "Open folder", onclick: () => reveal(task.job) })
      : null,
  ]);
  return el("div", { class: "grab " + task.state, "data-job": task.job }, [
    head,
    task.size ? el("div", { class: "meter" }, [el("span", { style: `width:${Math.max(2, task.pct)}%` })]) : null,
    task.error ? el("div", { class: "why", text: task.error }) : null,
    ...task.files.map(fileRow),
    tools,
  ]);
}

/* Rebuilt row by row: a task whose state did not change keeps its node, so the
 * list does not flicker under the pointer on every poll. */
const drawnTasks = new Map();
const quotaDate = new Intl.DateTimeFormat(undefined, {
  month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short",
});

function paintQuota() {
  const quota = state.grabs.quota;
  const reset = quota?.resets_at && new Date(quota.resets_at);
  const fresh = quota && (!reset || reset.getTime() > Date.now());
  $("#archive-quota").textContent = fresh
    ? `Archive · ${quota.remaining} / ${quota.limit} books left`
    : "Archive quota";
  const resetLabel = $("#archive-reset");
  resetLabel.hidden = !(fresh && reset);
  resetLabel.textContent = fresh && reset ? `Resets ${quotaDate.format(reset)}` : "";
}

export async function refreshQuota() {
  const button = $("#quota-refresh");
  button.disabled = true;
  try { adopt(await post("api/quota", {})); }
  catch (err) { alarm("Could not check archive quota: " + err.message); }
  finally { button.disabled = false; }
}

export function paintSheet() {
  const box = $("#grabs-list");
  if (!box) return;
  paintQuota();
  const tasks = state.grabs.tasks || [];
  const { active, queued, failed } = state.grabs;
  $("#grabs-note").textContent = [
    active ? `${active} in flight` : "",
    queued ? `${queued} waiting` : "",
    failed ? `${failed} failed` : "",
  ].filter(Boolean).join("  ·  ") || (tasks.length ? "Nothing running" : "");
  $("#grabs-clear").disabled = !tasks.some((t) => !["queued", "opening", "working"].includes(t.state));
  if (!tasks.length) {
    drawnTasks.clear();
    if (!box.querySelector(".empty-state")) {
      box.replaceChildren(el("div", { class: "empty-state" }, [
        el("span", { class: "es-mark", text: "↓" }),
        el("span", { class: "es-t", text: "Nothing queued" }),
        el("span", { class: "es-h", text: "Use Get or Choose books on a card to add books to the queue." }),
      ]));
    }
    return;
  }
  box.querySelector(".empty-state")?.remove();
  const keep = new Set();
  let prev = null;
  for (const task of tasks) {
    const sig = JSON.stringify(task);
    let node = drawnTasks.get(task.job);
    if (!node || node.dataset.sig !== sig) {
      const fresh = taskRow(task);
      fresh.dataset.sig = sig;
      if (node) node.replaceWith(fresh);
      node = fresh;
      drawnTasks.set(task.job, node);
    }
    keep.add(task.job);
    const want = prev ? prev.nextSibling : box.firstChild;
    if (want !== node) box.insertBefore(node, want);
    prev = node;
  }
  for (const [job, node] of drawnTasks) if (!keep.has(job)) { node.remove(); drawnTasks.delete(job); }
}
