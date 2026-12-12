import { api, copyText, esc, isActive, localTime, prefs, toast } from './api.js';
import { startHashCheck } from './archive_hash.js';
import { dialog } from './dialog.js';
import { I } from './icons.js';
import { patch } from './live.js';
import { emptyState } from './ui.js';

const PAGE = 50;
const TABS = [['preview', 'Match preview'], ['linked', 'Linked'], ['unlinked', 'Unlinked']];
const STATUS = {
  new: ['Ready to link', 'k-done'],
  same: ['Already linked', 'k-ignored'],
  changed: ['New location', 'k-partial'],
  conflict: ['Choose a folder', 'k-partial'],
  no_candidate: ['No folder found', 'k-ignored'],
  unlinked: ['Unlinked', 'k-ignored'],
  local_only: ['Local only', 'k-ignored'],
  matched: ['Linked', 'k-done'],
  offline: ['Root offline', 'k-partial'],
  missing: ['Folder missing', 'k-partial'],
};
const FILTERS = {
  preview: ['new', 'changed', 'conflict', 'same', 'unlinked', 'local_only', 'no_candidate'],
  linked: ['matched', 'offline', 'missing'],
  unlinked: [],
};
const keyOf = (row) => JSON.stringify([row.creator_id, String(row.post_id)]);
const ref = ({ creator_id, post_id }) => ({ creator_id, post_id });
const hashable = (row) => row.status === 'matched' && !row.legacy;
const candidateKey = (folder) => JSON.stringify([String(folder.root_id), folder.relative_path]);
const titleOf = (row) => row.title || `Post ${row.post_id}`;
const n = (value) => value.toLocaleString();
const matchCount = (value) => `${n(value)} match${value === 1 ? '' : 'es'}`;
const chip = (status) => {
  const [label, style] = STATUS[status] || [status, 'k-ignored'];
  return `<span class="chip ${style}">${esc(label)}</span>`;
};
const folderActions = (path) => path ? `<div class="row-inline">
  <button class="btn sm" type="button" data-open="${esc(path)}">${I.folder}Open</button>
  <button class="btn sm" type="button" data-copy="${esc(path)}">${I.copy}Copy path</button>
</div>` : '';

function initialScope(params) {
  const creators = [...new Set(params.getAll('creator').filter(Boolean))];
  const ids = [...new Set(params.getAll('post').filter(Boolean))];
  return {
    creators,
    posts: creators.length === 1 ? ids.map((post_id) => ({ creator_id: creators[0], post_id })) : [],
    rematch: params.get('rematch') === '1',
  };
}

export function mountArchive(el, params) {
  const preset = initialScope(params);
  let scope = preset;
  let roots = [];
  let rootIds = new Set();
  let accounts = [];
  let records = [];
  let scans = [];
  let job = null;
  let result = null;
  let rematchPosts = null;
  let tab = 'preview';
  let page = 0;
  let search = '';
  let status = 'all';
  let rootFilter = '';
  let batchFilter = '';
  let afterCheck = prefs.get('archive.afterCheck') === 'missing' ? 'missing' : 'report';
  let checkedFilter = null;
  let inspected = '';
  const rootsRequested = params.get('roots') === '1';
  let showRoots = rootsRequested;
  let busy = false;
  let checking = false;
  let loaded = false;
  let mounted = true;
  let loadError = '';
  let scanVersion = 0;
  let issuesShown = 100;
  let timer;
  const picked = new Set();
  const choices = new Map();
  const accountNames = new Map();

  const accountName = (id) => accountNames.get(id) || id;
  const rootName = (id) => {
    const folder = roots.find((r) => String(r.id) === String(id));
    return folder?.label || folder?.path || '';
  };
  const active = () => !!job && isActive(job);
  const inScope = (row) => scope.posts.length ? scope.posts.some((post) => keyOf(row) === keyOf(post))
    : !scope.creators.length || scope.creators.includes(row.creator_id);

  function rows() {
    if (tab !== 'preview') return records.filter((r) => inScope(r) && (r.status === 'unlinked') === (tab === 'unlinked'));
    const links = new Map(records.map((r) => [keyOf(r), r]));
    const groups = new Map(FILTERS.preview.map((value) => [value, []]));
    for (const item of job?.preview?.items || []) {
      const link = links.get(keyOf(item));
      if (['new', 'changed', 'conflict'].includes(item.status) && link?.status === 'matched' && !link.legacy && Number(link.revision) > Number(item.revision) &&
          item.candidates?.some((f) => candidateKey(f) === candidateKey(link))) {
        groups.get('same').push({ ...item, status: 'same', current_path: link.path });
      } else {
        groups.get(item.status)?.push(item);
      }
    }
    return [...groups.values()].flat();
  }

  function candidates(row) {
    const explicitRematch = ['unlinked', 'same'].includes(row.status) && job?.preview?.rematch;
    if (!['new', 'changed', 'conflict'].includes(row.status) && !explicitRematch) return [];
    const all = row.candidates || [];
    const main = all.filter((folder) => !folder.old);
    return main.length ? main : all;
  }

  function chosen(row) {
    const available = candidates(row);
    const selected = choices.get(keyOf(row));
    return selected ? available.find((folder) => candidateKey(folder) === selected)
      : row.status !== 'conflict' && available.length === 1 && !available[0].old ? available[0] : null;
  }

  const eligible = (row) => tab !== 'preview' || !!chosen(row);
  const selected = (items) => items.filter((row) => eligible(row) && picked.has(keyOf(row)));
  function filtered(items = rows()) {
    const query = search.trim().toLocaleLowerCase();
    return items.filter((r) =>
      (!checkedFilter || checkedFilter.has(keyOf(r))) &&
      (status === 'all' || r.status === status) &&
      (!rootFilter || String(r.root_id) === rootFilter || r.candidates?.some((c) => String(c.root_id) === rootFilter)) &&
      (!batchFilter || String(r.batch_id) === batchFilter) &&
      (!query || [
        r.title, r.creator_id, accountName(r.creator_id), r.post_id, r.path, r.current_path,
        ...((r.candidates || []).map((folder) => folder.path)),
      ].some((v) => String(v ?? '').toLocaleLowerCase().includes(query))));
  }

  function resetList(resetSearch = false) {
    page = 0;
    picked.clear();
    inspected = '';
    if (resetSearch) {
      search = '';
      status = 'all';
      rootFilter = '';
      batchFilter = '';
      checkedFilter = null;
    }
  }
  const readRecords = async () => { records = await api('archive/records'); };
  const readScans = async () => { scans = await api('archive/scans'); };
  const readRoots = async () => { roots = await api('archive/roots'); };
  const put = (slot, markup) => patch(el.querySelector(`[data-ar-${slot}]`), markup);

  function scopeMarkup() {
    const posts = rematchPosts || scope.posts;
    const special = !!posts.length || scope.creators.length > 1;
    const scopeLabel = posts.length === 1 ? `${accountName(posts[0].creator_id)} / post ${posts[0].post_id}`
      : posts.length ? `${n(posts.length)} selected posts` : scope.creators.map(accountName).join(', ');
    return `<section class="panel ar-scope" aria-label="Scan scope">
      <div class="ar-controls">
        <div class="ar-field">
          <span>Archive folders</span>
          <details class="ar-root-picker" ${el.querySelector('.ar-root-picker')?.open ? 'open' : ''}>
            <summary class="btn" aria-label="Choose archive roots">${I.folder}<span class="clip">${roots.length
              ? roots.length === rootIds.size ? 'All archive roots' : `${n(rootIds.size)} roots selected`
              : 'No roots configured'}</span>${I.chev}</summary>
            <div class="ar-root-options">${roots.length ? roots.map((root) => `
              <label class="check ar-root-option"><input type="checkbox" data-root-choice="${esc(root.id)}" ${rootIds.has(String(root.id)) ? 'checked' : ''}>
                <span><b>${esc(root.label || root.path)}</b>${root.label ? `<small class="mono">${esc(root.path)}</small>` : ''}</span>
              </label>`).join('') : '<p class="muted">Add an archive root below.</p>'}</div>
          </details>
        </div>
        <label class="ar-field"><span>Scan for</span>
          <span class="field"><select data-account>
            ${special ? `<option value=":scope" selected>${esc(scopeLabel)}</option>` : ''}
            <option value="">All creator accounts</option>${accounts.map((a) => `<option value="${esc(a.id)}" ${!special && scope.creators[0] === a.id ? 'selected' : ''}>${esc(accountName(a.id))} (${esc(a.id)})</option>`).join('')}
          </select></span>
        </label>
        <div class="row-inline ar-scope-actions">
          <button class="btn primary" type="button" data-start ${!loaded || busy || active() || !rootIds.size ? 'disabled' : ''}>${I.search}${rematchPosts || scope.rematch ? 'Start rematch' : 'Start matching'}</button>
          <button class="btn" type="button" data-roots aria-expanded="${showRoots}">Manage roots</button>
        </div>
      </div>
      ${rematchPosts ? '<div class="ar-rematch-note"><span class="muted">Rematching the selected posts.</span> <button class="linkbtn" type="button" data-clear-scope>Clear scope</button></div>' : ''}
      ${showRoots ? `<div class="ar-roots">
        <div class="panel-head"><h2>Archive roots</h2><button class="btn sm" type="button" data-add-root ${busy ? 'disabled' : ''}>${I.plus}Add root</button></div>
        ${roots.length ? `<ul class="ar-root-list">${roots.map((root) => `<li><div><b>${esc(root.label || root.path)}</b>
          ${root.label ? `<span class="mono muted">${esc(root.path)}</span>` : ''}</div>
          <button class="btn sm" type="button" data-edit-root="${esc(root.id)}" ${busy ? 'disabled' : ''}>Edit</button>
          <button class="btn sm danger" type="button" data-remove-root="${esc(root.id)}" ${busy ? 'disabled' : ''}>Remove</button></li>`).join('')}</ul>`
          : '<p class="muted">Add the folders that contain your local archive.</p>'}
      </div>` : ''}
    </section>`;
  }

  function progressMarkup() {
    if (!job && !scans.length) return '';
    const labels = { queued: 'Waiting to scan', running: 'Scanning folders', done: 'Scan finished', failed: 'Scan failed', cancelled: 'Scan stopped' };
    const warnings = (job?.preview?.roots || []).filter((r) => r.error || ['offline', 'incomplete', 'partial', 'failed', 'unreadable', 'error'].includes(r.status));
    const issues = job?.preview?.issues || [];
    return `<section class="panel ar-progress" aria-label="Scan progress">
      <div class="panel-head">
        <div class="ar-job" role="status">${active() ? '<span class="spin"></span>' : ''}<b>${esc(job ? labels[job.status] || job.status : 'Scan history')}</b>
          ${job?.error || (active() && job.progress) ? `<span class="${job.error ? 'lvl-error' : 'muted'}">${esc(job.error || job.progress)}</span>` : ''}</div>
        <div class="row-inline">
          ${active() ? `<button class="btn sm" type="button" data-stop="${esc(job.id)}" ${busy ? 'disabled' : ''}>${I.stop}Stop scan</button>`
            : job?.preview ? `<button class="btn sm" type="button" data-close-preview ${busy ? 'disabled' : ''}>Close preview</button>` : ''}
          ${scans.length ? `<label class="field ar-history"><select data-history aria-label="Recent scans" ${busy ? 'disabled' : ''}>
            <option value="" ${active() ? 'disabled' : ''}>Recent scans</option>${scans.map((scan) => `<option value="${esc(scan.id)}" ${String(scan.id) === String(job?.id) ? 'selected' : ''}>#${esc(scan.id)} / ${esc(localTime(scan.created_at) || 'Recent')} / ${esc(labels[scan.status] || scan.status)}</option>`).join('')}
          </select></label>` : ''}
        </div>
      </div>
      ${warnings.length ? `<ul class="ar-warning-list">${warnings.map((r) => `<li><b>${esc(r.label || rootName(r.id) || r.path)}</b> ${esc(r.error || 'Could not scan this folder')}</li>`).join('')}</ul>` : ''}
      ${issues.length ? `<details ${el.querySelector('[data-issues]')?.open ? 'open' : ''} data-issues><summary>Review ${n(issues.length)} scan ${issues.length === 1 ? 'issue' : 'issues'}</summary>
        <ul class="ar-warning-list">${issues.slice(0, issuesShown).map((issue) => `<li><span class="mono">${esc(issue.path)}</span> ${esc(issue.reason)}</li>`).join('')}</ul>
        ${issues.length > issuesShown ? `<div class="row-inline"><span class="muted">Showing ${n(issuesShown)} of ${n(issues.length)}</span> <button class="btn sm" type="button" data-more-issues>Show more</button></div>` : ''}</details>` : ''}
    </section>`;
  }


  function resultMarkup() {
    if (!result) return '';
    if (result.kind === 'check') {
      const { matched, missing, offline, other } = result.counts;
      return `<section class="panel ar-result" aria-label="Operation result">
        <div class="panel-head"><h2>Checked ${matchCount(result.total)}</h2>
          <button class="btn sm icon" type="button" data-dismiss aria-label="Dismiss result">${I.close}</button>
        </div>
        <p role="status">${n(matched)} found · ${n(missing)} missing · ${n(offline)} offline or inaccessible${other ? ` · ${n(other)} no longer linked` : ''}</p>
        <div class="row-inline">
          ${missing ? '<button class="btn sm" type="button" data-check-result="missing">Show missing</button>' : ''}
          ${offline ? '<button class="btn sm" type="button" data-check-result="offline">Show offline</button>' : ''}
        </div>
      </section>`;
    }
    const { saved, skipped = [], kind } = result;
    return `<section class="panel ar-result" aria-label="Operation result">
      <div class="panel-head"><h2>${n(saved)} ${kind === 'unlink' ? 'unlinked' : 'linked'}${skipped.length ? `, ${n(skipped.length)} skipped` : ''}</h2>
        <div class="row-inline">
          ${skipped.length ? '<button class="btn sm" type="button" data-retry>Rematch skipped</button>' : ''}
          <button class="btn sm icon" type="button" data-dismiss aria-label="Dismiss result">${I.close}</button>
        </div>
      </div>
      ${skipped.length ? `<details><summary>Review skipped posts</summary><ul class="ar-warning-list">${skipped.map((r) => `
        <li><span class="mono">${esc(r.creator_id)} / ${esc(r.post_id)}</span> ${esc(r.reason)}</li>`).join('')}</ul></details>` : ''}
    </section>`;
  }

  function rowMarkup(row) {
    const key = keyOf(row);
    const folder = tab === 'preview' ? chosen(row) : row;
    const path = folder?.relative_path || folder?.path || row.current_path;
    const matches = row.candidates?.length || 0;
    return `<tr data-key="${esc(key)}" ${inspected === key ? 'class="ar-current"' : ''}>
      <td class="ar-check"><input type="checkbox" class="ar-box" data-pick="${esc(key)}" aria-label="Select ${esc(titleOf(row))}" ${picked.has(key) && eligible(row) ? 'checked' : ''} ${eligible(row) ? '' : 'disabled'}></td>
      <td><button class="ar-post" type="button" data-inspect="${esc(key)}" title="${esc(titleOf(row))}" aria-expanded="${inspected === key}">${esc(titleOf(row))}</button><span class="mono muted">${esc(row.post_id)}</span></td>
      <td><span class="clip">${esc(accountName(row.creator_id))}</span><span class="mono muted clip">${esc(row.creator_id)}</span></td>
      <td><span class="mono clip" title="${esc(folder?.path || row.current_path)}">${path ? esc(path) : matches ? `${n(matches)} folder${matches === 1 ? '' : 's'}` : '—'}</span>
        ${folder?.root_id ? `<span class="muted clip">${esc(rootName(folder.root_id))}</span>` : ''}</td>
      <td>${chip(row.status)}</td>
    </tr>`;
  }

  function inspectorMarkup(row) {
    const current = row.current_path || row.path;
    const selectedFolder = chosen(row);
    const selectableFolders = candidates(row);
    const postUrl = `#/c/${encodeURIComponent(row.creator_id)}?post=${encodeURIComponent(row.post_id)}`;
    return `<aside class="ar-inspector" aria-label="Archive match details">
      <div class="ar-inspect-head">
        <div><h2>${esc(titleOf(row))}</h2><p class="mono muted">${esc(row.creator_id)} / ${esc(row.post_id)}</p></div>
        <button class="btn sm icon" type="button" data-close-detail aria-label="Close match details">${I.close}</button>
      </div>
      <div class="row-inline">${chip(row.status)}
        ${row.status !== 'local_only' ? `<a class="btn sm ghost" href="${esc(postUrl)}">Open post ${I.ext}</a>` : ''}</div>
      ${current ? `<div class="ar-location"><b>Current archive</b><code>${esc(current)}</code>${folderActions(current)}</div>` : ''}
      ${row.candidates?.length ? `<section class="ar-candidates"><h3>Candidate folders</h3>
        ${row.candidates.map((folder, i) => {
          const id = candidateKey(folder);
          const label = folder.old ? 'Older version' : 'Current version';
          const canChoose = selectableFolders.some((available) => candidateKey(available) === id);
          return `<div class="ar-location">
            <div class="ar-candidate-head">${canChoose ? `<label class="check"><input type="radio" name="archive-candidate" data-candidate="${i}" ${selectedFolder && candidateKey(selectedFolder) === id ? 'checked' : ''}>${label}</label>` : `<b>${label}</b>`}
              <span class="muted">${esc(rootName(folder.root_id))}</span></div>
            <code>${esc(folder.path)}</code>${folderActions(folder.path)}
          </div>`;
        }).join('')}</section>` : ''}
      ${row.versions?.length ? `<section class="ar-candidates"><h3>Older versions</h3>${row.versions.map((folder) =>
        `<div class="ar-location"><code>${esc(folder.path)}</code>${folderActions(folder.path)}</div>`).join('')}</section>` : ''}
      ${tab !== 'preview' ? `<div class="row-inline">
        ${tab === 'linked' ? `<button class="btn sm" type="button" data-row-check="${esc(keyOf(row))}" ${busy ? 'disabled' : ''}>Check match</button>` : ''}
        ${tab === 'linked' && hashable(row) ? `<button class="btn sm" type="button" data-row-hash="${esc(keyOf(row))}" ${busy ? 'disabled' : ''}>Verify SHA-256</button>` : ''}
        <button class="btn sm" type="button" data-row-rematch="${esc(keyOf(row))}" ${busy || active() ? 'disabled' : ''}>${I.sync}Rematch</button>
        ${tab === 'linked' ? `<button class="btn sm danger" type="button" data-row-unlink="${esc(keyOf(row))}" ${busy ? 'disabled' : ''}>Unlink</button>` : ''}
      </div>` : ''}
    </aside>`;
  }

  function bulkMarkup(selection, total) {
    if (!selection.length) return '';
    const size = n(selection.length);
    return `<div class="ar-bulk">
      <strong class="num">${size} selected</strong>
      ${total > selection.length ? `<button class="linkbtn" type="button" data-select-matching>Select all ${n(total)} matching</button>` : ''}
      <button class="linkbtn" type="button" data-clear-picks>Clear selection</button>
      <div class="row-inline ar-bulk-actions">
        ${tab === 'preview' ? `<button class="btn primary" type="button" data-apply ${busy ? 'disabled' : ''}>Apply ${size} match${selection.length === 1 ? '' : 'es'}</button>`
          : `<button class="btn" type="button" data-rematch ${busy || active() ? 'disabled' : ''}>${I.sync}Rematch</button>
            ${tab === 'linked' && selection.some(hashable) ? `<button class="btn" type="button" data-hash-selected ${busy ? 'disabled' : ''}>Verify SHA-256</button>` : ''}
            ${tab === 'linked' ? `<button class="btn danger" type="button" data-unlink ${busy ? 'disabled' : ''}>Unlink ${size}</button>` : ''}`}
      </div>
    </div>`;
  }

  function drawWorkspace() {
    const all = rows();
    const totals = new Map();
    const visibleRoots = new Set();
    const batches = new Set();
    for (const row of all) {
      totals.set(row.status, (totals.get(row.status) || 0) + 1);
      if (row.root_id) visibleRoots.add(row.root_id);
      if (row.batch_id) batches.add(row.batch_id);
      for (const folder of row.candidates || []) visibleRoots.add(folder.root_id);
    }
    const list = filtered(all);
    const pageTotal = Math.max(1, Math.ceil(list.length / PAGE));
    page = Math.min(page, pageTotal - 1);
    const slice = list.slice(page * PAGE, (page + 1) * PAGE);
    const detail = list.find((row) => keyOf(row) === inspected);
    const selection = selected(list);
    const pageEligible = slice.filter(eligible).length;
    const pageSelected = selected(slice).length;
    const emptyTitle = !loaded ? 'Loading archives…' : loadError ? 'Could not load archives' : all.length ? 'No results match these filters'
      : tab === 'linked' ? 'No linked archives' : tab === 'unlinked' ? 'No unlinked posts'
      : active() ? 'Scanning archive folders' : job?.preview ? 'No results in this scan' : 'Match archive folders';
    const emptyHint = loadError || (all.length ? 'Change the search or filters.'
      : tab === 'preview' && !active() && !job?.preview ? 'Choose archive folders and start matching.' : '');
    put('workspace', `<section class="panel flush ar-workspace">
      <div class="ar-toolbar">
        <div class="seg ar-tabs" role="group" aria-label="Archive view">${TABS.map(([value, label]) => `
          <button type="button" data-tab="${value}" aria-pressed="${tab === value}">${label}</button>`).join('')}</div>
        <label class="field ar-search">${I.search}<input type="search" data-search value="${esc(search)}" aria-label="Search archive results" placeholder="Search title, ID or path"></label>
        ${FILTERS[tab].length ? `<label class="field ar-status"><select data-status aria-label="Filter by status"><option value="all">All statuses</option>
          ${FILTERS[tab].map((value) => `<option value="${value}" ${status === value ? 'selected' : ''}>${esc(STATUS[value][0])} (${n(totals.get(value) || 0)})</option>`).join('')}</select></label>` : ''}
        ${visibleRoots.size > 1 ? `<label class="field ar-status"><select data-filter-root aria-label="Filter by archive root">
          <option value="">All roots</option>${[...visibleRoots].map((id) => `<option value="${esc(id)}">${esc(rootName(id) || `Removed root #${id}`)}</option>`).join('')}
        </select></label>` : ''}
        ${batches.size ? `<label class="field ar-status"><select data-filter-batch aria-label="Filter by operation batch">
          <option value="">All batches</option>${[...batches].sort((a, b) => b - a).map((id) => `<option value="${esc(id)}">Batch #${esc(id)}</option>`).join('')}
        </select></label>` : ''}
      </div>
      ${tab === 'linked' ? `<div class="ar-toolbar">
        <button class="btn" type="button" data-check ${busy || !list.length ? 'disabled' : ''}>
          ${busy && checking ? 'Checking…' : `Check ${matchCount(selection.length || list.length)}`}
        </button>
        <label class="row-inline"><span class="muted">After checking</span><span class="field"><select data-after-check aria-label="After checking">
          <option value="report" ${afterCheck === 'report' ? 'selected' : ''}>Report only</option>
          <option value="missing" ${afterCheck === 'missing' ? 'selected' : ''}>Show missing matches</option>
        </select></span></label>
        ${checkedFilter ? '<button class="btn sm" type="button" data-clear-check>Clear check filter</button>' : ''}
      </div>` : ''}
      ${bulkMarkup(selection, list.filter(eligible).length)}
      <div class="ar-body ${detail ? 'ar-inspecting' : ''}">
        <div class="ar-list">
          ${slice.length ? `<div class="table bare fixed ar-table"><table aria-label="Archive matches">
            <colgroup><col class="ar-col-check"><col class="ar-col-post"><col class="ar-col-account"><col><col class="ar-col-status"></colgroup>
            <thead><tr><th class="ar-check"><input type="checkbox" class="ar-box" data-page-check aria-label="Select this page" ${pageEligible ? '' : 'disabled'} ${pageEligible && pageSelected === pageEligible ? 'checked' : ''}></th>
              <th>Post</th><th>Account</th><th>Archive folder</th><th>Status</th></tr></thead>
            <tbody>${slice.map(rowMarkup).join('')}</tbody>
          </table></div>` : emptyState({ icon: I.folder, title: emptyTitle, hint: emptyHint })}
          ${list.length ? `<div class="ar-pages">
            <span class="muted num">${n(page * PAGE + 1)}–${n(page * PAGE + slice.length)} of ${n(list.length)}</span>
            ${pageTotal > 1 ? `<div class="row-inline"><button class="btn sm" type="button" data-page="-1" ${page === 0 ? 'disabled' : ''}>Previous</button><button class="btn sm" type="button" data-page="1" ${page + 1 >= pageTotal ? 'disabled' : ''}>Next</button></div>` : ''}
          </div>` : ''}
        </div>
        ${detail ? inspectorMarkup(detail) : ''}
      </div>
    </section>`);
    const toggle = el.querySelector('[data-page-check]');
    if (toggle) toggle.indeterminate = pageSelected > 0 && pageSelected < pageEligible;
    el.querySelectorAll('[data-pick], [data-page-check], [data-candidate]').forEach((input) => {
      input.checked = input.hasAttribute('checked');
    });
    el.querySelectorAll('[data-inspect]').forEach((button) => {
      button.setAttribute('aria-expanded', String(button.dataset.inspect === inspected));
    });
    const statusFilter = el.querySelector('[data-status]');
    if (statusFilter) statusFilter.value = status;
    const rootSelect = el.querySelector('[data-filter-root]');
    if (rootSelect) rootSelect.value = rootFilter;
    const batchSelect = el.querySelector('[data-filter-batch]');
    if (batchSelect) batchSelect.value = batchFilter;
    const searchBox = el.querySelector('[data-search]');
    if (searchBox && searchBox.value !== search) searchBox.value = search;
  }

  function draw() {
    if (!mounted) return;
    put('scope', scopeMarkup());
    put('progress', progressMarkup());
    put('result', resultMarkup());
    const posts = rematchPosts || scope.posts;
    el.querySelector('[data-account]').value = posts.length || scope.creators.length > 1 ? ':scope' : scope.creators[0] || '';
    el.querySelector('[data-roots]').setAttribute('aria-expanded', String(showRoots));
    const history = el.querySelector('[data-history]');
    if (history) history.value = scans.some((scan) => String(scan.id) === String(job?.id)) ? String(job.id) : '';
    el.querySelectorAll('[data-root-choice]').forEach((input) => {
      input.checked = rootIds.has(input.dataset.rootChoice);
    });
    drawWorkspace();
  }


  async function run(action) {
    if (!mounted || busy) return;
    busy = true;
    draw();
    try {
      await action();
    } catch (error) {
      if (mounted) toast(error.message, true);
    } finally {
      busy = false;
      draw();
    }
  }

  async function readJob(id, version = scanVersion) {
    let fresh;
    try {
      fresh = await api(`archive/scans/${encodeURIComponent(id)}`);
    } catch (error) {
      if (!mounted || version !== scanVersion) return;
      if (!active()) {
        toast(error.message, true);
        return;
      }
      job = { ...job, progress: 'Reconnecting to the scan…' };
      timer = setTimeout(() => readJob(id, version), 2400);
      draw();
      return;
    }
    if (!mounted || version !== scanVersion) return;
    const ready = fresh.preview && (!job?.preview || job.id !== fresh.id);
    job = fresh;
    if (ready && tab === 'preview') rows().forEach((row) => {
      if (row.status === 'new' && chosen(row)) picked.add(keyOf(row));
    });
    if (active()) {
      timer = setTimeout(() => readJob(id, version), 1100);
    } else {
      try {
        await readScans();
      } catch {
        // A finished scan stays usable even if its history could not refresh.
      }
    }
    if (version === scanVersion) draw();
  }

  function openScan(scan) {
    clearTimeout(timer);
    scanVersion++;
    job = scan;
    tab = 'preview';
    result = null;
    choices.clear();
    issuesShown = 100;
    resetList(true);
    draw();
    return readJob(scan.id);
  }

  async function startScan() {
    if (active() || !rootIds.size) return;
    const root_ids = roots.filter((root) => rootIds.has(String(root.id))).map((root) => root.id);
    const posts = rematchPosts || scope.posts;
    const body = { root_ids, rematch: !!rematchPosts || scope.rematch };
    if (posts.length) body.posts = posts;
    else if (scope.creators.length) body.creator_ids = scope.creators;
    await run(async () => {
      const { job: id } = await api('archive/scans', { method: 'POST', body });
      if (!mounted) return;
      rematchPosts = null;
      await openScan({ id, status: 'queued' });
      await readScans();
    });
  }

  async function applyMatches(selection) {
    const scan = job;
    if (!scan?.preview || !selection.length) return;
    const items = selection.map((row) => {
      const { root_id, relative_path } = chosen(row);
      return { ...ref(row), root_id, relative_path };
    });
    const changed = selection.filter((row) => row.current_path && row.current_path !== chosen(row).path).length;
    if (changed) {
      const answer = await dialog({
        title: `Apply ${n(items.length)} archive matches?`,
        body: `<p>${n(changed)} ${changed === 1 ? 'link will point' : 'links will point'} to a different folder.</p>`,
        confirm: 'Apply matches',
      });
      if (!answer || !mounted) return;
    }
    await run(async () => {
      const out = await api(`archive/scans/${encodeURIComponent(scan.id)}/apply`, { method: 'POST', body: { items } });
      result = { ...out, kind: 'apply' };
      const skipped = new Set((out.skipped || []).map(keyOf));
      if (job?.id === scan.id && job.preview) {
        const saved = new Map(items.filter((item) => !skipped.has(keyOf(item))).map((item) => [keyOf(item), item]));
        job = { ...job, preview: { ...job.preview, items: job.preview.items.map((row) => {
          const match = saved.get(keyOf(row));
          const path = row.candidates?.find((folder) => match && candidateKey(folder) === candidateKey(match))?.path;
          return path ? { ...row, status: 'same', current_path: path } : row;
        }) } };
      }
      picked.clear();
      await readRecords();
    });
  }

  async function unlink(selection) {
    if (!selection.length) return;
    const answer = await dialog({
      title: `Unlink ${n(selection.length)} archive${selection.length === 1 ? '' : 's'}?`,
      body: '<p>Move these posts to Unlinked and keep their archive folders on disk.</p>',
      confirm: 'Unlink',
      danger: true,
    });
    if (!answer || !mounted) return;
    await run(async () => {
      const items = selection.map((row) => ({ ...ref(row), revision: row.revision, path: row.path }));
      const out = await api('archive/unlink', { method: 'POST', body: { items } });
      result = { ...out, kind: 'unlink' };
      picked.clear();
      inspected = '';
      await readRecords();
    });
  }

  async function checkMatches(scope) {
    if (!scope.length || busy) return;
    checking = true;
    try {
      await run(async () => {
        const checked = await api('archive/check', { method: 'POST', body: { items: scope.map(ref) } });
        const byKey = new Map(checked.map((row) => [keyOf(row), row]));
        const requested = new Set(scope.map(keyOf));
        records = records.flatMap((row) => {
          const key = keyOf(row);
          if (!requested.has(key)) return [row];
          return byKey.has(key) ? [byKey.get(key)] : [];
        });
        const counts = { matched: 0, missing: 0, offline: 0, other: scope.length - checked.length };
        for (const row of checked) {
          if (row.status === 'unlinked') counts.other++;
          else counts[row.status]++;
        }
        result = { kind: 'check', total: scope.length, counts, keys: new Set(byKey.keys()) };
        if (afterCheck === 'missing' && counts.missing) showCheckResults('missing');
      });
    } finally {
      checking = false;
    }
  }

  function showCheckResults(state) {
    tab = 'linked';
    resetList(true);
    checkedFilter = result.keys;
    status = state;
    draw();
  }

  function prepareRematch(selection) {
    if (!selection.length || active()) return;
    rematchPosts = selection.map(ref);
    picked.clear();
    draw();
    el.querySelector(rootIds.size ? '[data-start]' : '[data-roots]')?.focus();
  }

  async function editRoot(root) {
    const values = await dialog({
      title: root ? 'Edit archive root' : 'Add an archive root',
      fields: [
        { name: 'path', label: 'Folder path', value: root?.path, placeholder: 'J:\\Collections' },
        { name: 'label', label: 'Display name (optional)', value: root?.label, placeholder: 'J drive archive' },
      ],
      confirm: root ? 'Save root' : 'Add root',
    });
    if (!values || !mounted) return;
    const path = values.path.trim();
    if (!path) return toast('Enter an archive folder path.', true);
    await run(async () => {
      const folder = await api(root ? `archive/roots/${encodeURIComponent(root.id)}` : 'archive/roots', {
        method: root ? 'PATCH' : 'POST',
        body: { path, label: values.label.trim() },
      });
      rootIds.add(String(folder.id));
      await readRoots();
      if (root) await readRecords();
    });
  }

  async function removeRoot(root) {
    if (!root) return;
    const answer = await dialog({
      title: 'Remove this archive root?',
      body: `<p class="mono ar-wrap">${esc(root.path)}</p><p>Linked posts under this root will show it as offline. Their folders stay on disk.</p>`,
      confirm: 'Remove root',
      danger: true,
    });
    if (!answer || !mounted) return;
    await run(async () => {
      await api(`archive/roots/${encodeURIComponent(root.id)}`, { method: 'DELETE' });
      rootIds.delete(String(root.id));
      await Promise.all([readRoots(), readRecords()]);
    });
  }


  el.innerHTML = `<div class="view wide archive-view">
    <div class="view-head"><div><h1>Local archives</h1><p class="lede">Match Pawchive posts to folders you already have.</p></div></div>
    <div data-ar-scope></div><div data-ar-progress></div><div data-ar-result></div><div data-ar-workspace></div>
  </div>`;

  el.oninput = (event) => {
    if (!event.target.matches('[data-search]')) return;
    search = event.target.value;
    resetList();
    drawWorkspace();
  };

  el.onchange = (event) => {
    const input = event.target;
    const d = input.dataset;
    if (d.rootChoice !== undefined) {
      if (input.checked) rootIds.add(d.rootChoice);
      else rootIds.delete(d.rootChoice);
      draw();
    } else if (d.account !== undefined && input.value !== ':scope') {
      scope = { creators: input.value ? [input.value] : [], posts: [], rematch: false };
      rematchPosts = null;
      resetList(true);
      draw();
    } else if (d.history !== undefined) {
      if (busy) return;
      const scan = scans.find((s) => String(s.id) === input.value);
      if (scan) openScan(scan);
      else if (!active()) {
        job = null;
        choices.clear();
        resetList(true);
        draw();
      }
    } else if (d.status !== undefined) {
      status = input.value;
      resetList();
      drawWorkspace();
    } else if (d.afterCheck !== undefined) {
      afterCheck = input.value;
      prefs.set('archive.afterCheck', afterCheck);
    } else if (d.filterRoot !== undefined || d.filterBatch !== undefined) {
      if (d.filterRoot !== undefined) rootFilter = input.value;
      else batchFilter = input.value;
      resetList();
      drawWorkspace();
    } else if (d.pick !== undefined) {
      if (input.checked) picked.add(d.pick);
      else picked.delete(d.pick);
      drawWorkspace();
    } else if (d.pageCheck !== undefined) {
      filtered().slice(page * PAGE, (page + 1) * PAGE).filter(eligible).forEach((row) => {
        if (input.checked) picked.add(keyOf(row));
        else picked.delete(keyOf(row));
      });
      drawWorkspace();
    } else if (d.candidate !== undefined) {
      const row = rows().find((item) => keyOf(item) === inspected);
      const folder = row?.candidates?.[Number(d.candidate)];
      if (folder && candidates(row).some((candidate) => candidateKey(candidate) === candidateKey(folder))) {
        choices.set(inspected, candidateKey(folder));
        picked.add(inspected);
        drawWorkspace();
      }
    }
  };

  el.onclick = async (event) => {
    const picker = el.querySelector('.ar-root-picker[open]');
    if (picker && !picker.contains(event.target)) picker.open = false;
    const button = event.target.closest('button');
    if (!button) return;
    const d = button.dataset;
    if (d.roots !== undefined) {
      showRoots = !showRoots;
      draw();
    } else if (d.addRoot !== undefined) {
      await editRoot(null);
    } else if (d.editRoot !== undefined) {
      const root = roots.find((r) => String(r.id) === d.editRoot);
      if (root) await editRoot(root);
    } else if (d.removeRoot !== undefined) {
      await removeRoot(roots.find((r) => String(r.id) === d.removeRoot));
    } else if (d.start !== undefined) {
      await startScan();
    } else if (d.stop !== undefined) {
      await run(async () => {
        await api(`jobs/${encodeURIComponent(d.stop)}/cancel`, { method: 'POST' });
        if (mounted) toast('Stop requested');
      });
    } else if (d.closePreview !== undefined) {
      job = null;
      choices.clear();
      resetList(true);
      draw();
    } else if (d.moreIssues !== undefined) {
      issuesShown += 100;
      draw();
    } else if (d.tab && d.tab !== tab) {
      tab = d.tab;
      resetList(true);
      drawWorkspace();
    } else if (d.page !== undefined) {
      page += Number(d.page);
      inspected = '';
      drawWorkspace();
    } else if (d.clearScope !== undefined) {
      rematchPosts = null;
      draw();
    } else if (d.dismiss !== undefined) {
      result = null;
      draw();
    } else if (d.checkResult !== undefined && result?.kind === 'check') {
      showCheckResults(d.checkResult);
    } else if (d.clearCheck !== undefined) {
      resetList(true);
      drawWorkspace();
    } else if (d.retry !== undefined) {
      prepareRematch(result?.skipped || []);
    } else if (d.open !== undefined) {
      try {
        const out = await api('open', { method: 'POST', body: { path: d.open } });
        if (mounted && out.exact === false) toast('Folder unavailable. Opened the nearest parent.', true);
      } catch (error) {
        if (mounted) toast(error.message, true);
      }
    } else if (d.copy !== undefined) {
      await copyText(d.copy, 'Archive path copied');
    } else if (d.inspect !== undefined || d.closeDetail !== undefined) {
      const previous = inspected;
      inspected = d.inspect && d.inspect !== previous ? d.inspect : '';
      drawWorkspace();
      if (inspected) el.querySelector('[data-close-detail]')?.focus();
      else [...el.querySelectorAll('[data-inspect]')].find((node) => node.dataset.inspect === previous)?.focus();
    } else {
      const list = filtered();
      const selection = selected(list);
      const selectRow = (key) => list.filter((row) => keyOf(row) === key);
      if (d.selectMatching !== undefined) {
        list.filter(eligible).forEach((row) => picked.add(keyOf(row)));
        drawWorkspace();
      } else if (d.clearPicks !== undefined) {
        picked.clear();
        drawWorkspace();
      } else if (d.apply !== undefined) {
        await applyMatches(selection);
      } else if (d.check !== undefined || d.rowCheck !== undefined) {
        await checkMatches(d.rowCheck === undefined ? (selection.length ? selection : list) : selectRow(d.rowCheck));
      } else if (d.hashSelected !== undefined || d.rowHash !== undefined) {
        const scope = d.rowHash === undefined ? selection : selectRow(d.rowHash);
        await run(() => startHashCheck(scope.filter(hashable).map(ref)));
      } else if (d.unlink !== undefined || d.rowUnlink !== undefined) {
        await unlink(d.rowUnlink === undefined ? selection : selectRow(d.rowUnlink));
      } else if (d.rematch !== undefined || d.rowRematch !== undefined) {
        prepareRematch(d.rowRematch === undefined ? selection : selectRow(d.rowRematch));
      }
    }
  };

  const closeDetail = (event) => {
    if (event.key !== 'Escape' || document.querySelector('dialog[open]')) return;
    const picker = el.querySelector('.ar-root-picker[open]');
    if (picker) {
      picker.open = false;
      picker.querySelector('summary').focus();
    } else if (inspected) {
      el.querySelector('[data-close-detail]')?.click();
    }
  };
  el.addEventListener('keydown', closeDetail);
  draw();

  async function init() {
    try {
      const [creators] = await Promise.all([api('creators'), readRoots(), readRecords(), readScans()]);
      if (!mounted) return;
      creators.forEach((c) => accountNames.set(c.id, c.alias || c.name || c.id));
      accounts = [...creators].sort((a, b) => accountName(a.id).localeCompare(accountName(b.id)));
      rootIds = new Set(roots.map((root) => String(root.id)));
      showRoots = rootsRequested || !roots.length;
      if (!preset.creators.length) {
        const previous = scans.find(isActive) || scans.find((scan) => scan.status === 'done');
        if (previous) openScan(previous);
      }
    } catch (error) {
      if (mounted) loadError = error.message;
    } finally {
      loaded = true;
      draw();
    }
  }
  init();

  return {
    cleanup() {
      mounted = false;
      clearTimeout(timer);
      el.removeEventListener('keydown', closeDetail);
      el.onchange = null;
    },
  };
}

