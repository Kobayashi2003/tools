/* The same file rows serve a share's Details and a review of several shares. */

import { $$, el } from "./dom.js";
import { quotaAvailable, queueBooks } from "./grabs.js";
import { state } from "./store.js";

const drafts = new WeakMap();
const updaters = new WeakMap();
const running = new Set(["queued", "opening", "working"]);

export function human(bytes) {
  const units = ["B", "KB", "MB", "GB"];
  let n = bytes, i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return `${i ? n.toFixed(2) : n} ${units[i]}`;
}

function status(post, file) {
  if (file.on_disk) return "On disk";
  if (state.grabs.pending_books?.includes(file.book_id)) return "Queued";
  if (running.has(state.jobState.get(post.job))) return "";
  return null;
}

export function updateBookPickers() {
  for (const picker of $$(".book-picker")) updaters.get(picker)?.();
}

export function bookPicker(groups, { batch = false, onQueued } = {}) {
  const box = el("div", { class: "book-picker" });
  const rows = [];
  const summary = el("span", { class: "book-selection", "aria-live": "polite" });
  const limit = el("span", { class: "book-limit", "aria-live": "polite" });
  const all = el("button", { type: "button", class: "quiet-btn", text: "Select missing", onclick: () => setAll(true) });
  const clear = el("button", { type: "button", class: "quiet-btn", text: "Clear", onclick: () => setAll(false) });
  const submit = el("button", { type: "button", class: "act primary", onclick: queue });
  let submitting = false;

  for (const { post, claim } of groups) {
    if (!drafts.has(claim)) {
      drafts.set(claim, new Set(claim.files.filter((file) => status(post, file) === null).map((file) => file.book_id)));
    }
    const draft = drafts.get(claim);
    const index = el("div", { class: "files" });
    if (batch) box.append(el("h4", { class: "book-group", text: post.title || claim.title }));
    for (const file of claim.files) {
      const input = el("input", { type: "checkbox", "data-book": file.book_id, onchange: () => {
        if (input.checked) draft.add(file.book_id);
        else draft.delete(file.book_id);
        paint();
      } });
      const saved = el("span", { class: "book-check", text: "✓", "aria-hidden": "true" });
      const word = el("span", { class: "book-word" });
      const node = el("label", { class: "f book-row" }, [
        el("span", { class: "book-control" }, [input, saved]),
        el("span", { class: "nm", text: file.name, title: file.name }),
        el("span", { class: "sx" }, [el("span", { class: "sz", text: file.size ? human(file.size) : "" }), word]),
      ]);
      index.append(node);
      rows.push({ post, file, draft, input, saved, word, node });
    }
    box.append(index);
  }

  const tools = el("div", { class: "book-tools" }, [all, clear]);
  if (batch) box.prepend(tools);
  else box.prepend(el("div", { class: "book-head" }, [
    el("h3", { text: `Archive files (${rows.length})` }), tools,
  ]));
  box.append(el("div", { class: "book-footer" }, [
    el("div", { class: "book-tally" }, [summary, limit]), submit,
  ]));

  function setAll(on) {
    for (const row of rows) {
      if (on && status(row.post, row.file) === null) row.draft.add(row.file.book_id);
      else if (!on) row.draft.delete(row.file.book_id);
    }
    paint();
  }

  function paint() {
    const selected = new Map();
    let eligible = 0, checked = 0;
    for (const row of rows) {
      const word = status(row.post, row.file);
      const available = word === null;
      row.input.disabled = !available || submitting;
      row.input.hidden = !available;
      row.saved.hidden = word !== "On disk";
      row.word.textContent = word || "";
      row.input.checked = available && row.draft.has(row.file.book_id);
      row.node.classList.toggle("selected", row.input.checked);
      if (available) eligible++;
      if (row.input.checked) {
        checked++;
        selected.set(row.file.book_id, row.file.size || 0);
      }
    }
    const n = selected.size;
    const size = [...selected.values()].reduce((sum, bytes) => sum + bytes, 0);
    const quota = quotaAvailable();
    const over = quota !== null && n > quota;
    summary.textContent = `${n} selected${size ? ` · ${human(size)}` : ""}`;
    limit.textContent = quota === null ? "" : over
      ? `Choose ${quota} or fewer. ${quota} available after the queue.`
      : `${quota} ${quota === 1 ? "slot" : "slots"} available`;
    limit.classList.toggle("bad", over);
    all.disabled = submitting || checked === eligible;
    clear.disabled = submitting || !checked;
    submit.disabled = submitting || !n || over;
    submit.textContent = submitting ? "Queueing…" : n ? `Queue ${n} ${n === 1 ? "book" : "books"}` : "Queue selected";
  }

  async function queue() {
    const shares = new Map();
    for (const row of rows) {
      if (!row.input.checked) continue;
      if (!shares.has(row.post.id)) shares.set(row.post.id, []);
      shares.get(row.post.id).push(row.file.book_id);
    }
    submitting = true;
    paint();
    const ok = await queueBooks([...shares].map(([id, book_ids]) => ({ id, book_ids })));
    submitting = false;
    if (ok) onQueued?.();
    paint();
  }

  updaters.set(box, paint);
  paint();
  return box;
}
