import { api, attempt, esc, isActive } from './api.js';

const STATES = {
  matched: 'Known hashes match', different: 'Exact copies missing',
  incomplete: 'Read errors', no_hashes: 'No network hashes',
  unavailable: 'Folder unavailable', unlinked: 'No saved match', changed: 'Match or source changed',
};
const PAGE = 50;

export async function startHashCheck(items) {
  if (!items.length) return;
  const job = await attempt(() => api('archive/hash-checks', { method: 'POST', body: { items } }));
  if (job) location.hash = `#/archive/hash/${job.job}`;
}

function checkedPost(item) {
  const post = `#/c/${encodeURIComponent(item.creator_id)}?post=${encodeURIComponent(item.post_id)}`;
  const matched = item.expected.filter((file) => file.local).length;
  return `<details class="panel"><summary>
      <strong>${esc(item.title || item.post_id)}</strong>
      <span class="muted mono">${esc(item.creator_id)} / ${esc(item.post_id)}</span>
      <span class="chip ${item.status === 'matched' ? 'k-done' : 'k-partial'}">${esc(STATES[item.status])}</span>
      ${item.expected.length ? `<span class="muted">${matched}/${item.expected.length}</span>` : ''}
    </summary>
    <div class="row-inline"><a class="btn sm" href="${esc(post)}">Open post</a><span class="muted" dir="auto">${esc(item.path || '')}</span></div>
    ${item.unhashed_attachments ? `<p class="muted">Attachments without a network hash: ${item.unhashed_attachments}</p>` : ''}
    ${item.read_errors ? `<p class="muted">Files or folders that could not be read: ${item.read_errors}</p>` : ''}
    ${item.expected.length ? `<div class="table"><table><thead><tr><th>Network file</th><th>SHA-256</th><th>Exact local copy</th></tr></thead>
      <tbody>${item.expected.map((f) => `<tr><td>${esc(f.name)}${f.role === 'cover' ? ' (Cover)' : ''}</td>
        <td><code>${esc(f.sha256)}</code></td><td>${esc(f.local || 'None found')}</td></tr>`).join('')}</tbody></table></div>` : ''}
  </details>`;
}

export function mountArchiveHash(el, id) {
  let mounted = true;
  let timer, job;
  let error = '', filter = '';
  let page = 0;
  let stopping = false;
  function draw() {
    if (!mounted) return;
    const result = job?.result;
    const rows = result?.items.filter((row) => !filter || filter === row.status) || [];
    const slice = rows.slice(page * PAGE, (page + 1) * PAGE);
    el.innerHTML = `<div class="view wide">
      <div class="view-head"><div><h1>Archive SHA-256 check #${esc(id)}</h1>
        <p class="lede">Checks the matched folder against Pawchive’s recorded hashes.</p></div>
        <div class="row-inline"><a class="btn" href="#/archive">Local archive</a><a class="btn" href="#/jobs">Jobs</a></div>
      </div>
      <section class="panel"><div class="row-inline" role="status">
        <strong>${esc(error || job?.error || job?.progress || job?.note || job?.status || 'Loading…')}</strong>
        ${job && isActive(job) ? `<button class="btn sm" data-hash-stop ${stopping ? 'disabled' : ''}>Stop check</button>` : ''}
        ${error ? '<button class="btn sm" data-hash-retry>Refresh result</button>' : ''}
      </div>
      ${result ? `<label class="row-inline"><span>Status</span><span class="field"><select data-hash-filter>
        <option value="">All (${result.items.length.toLocaleString()})</option>
        ${Object.entries(result.counts).map(([key, n]) => `<option value="${esc(key)}" ${key === filter ? 'selected' : ''}>
          ${esc(STATES[key])} (${n.toLocaleString()})</option>`).join('')}
      </select></span></label><small class="muted">A missing exact copy can reflect a different revision or encoding.</small>` : ''}</section>
      ${slice.map(checkedPost).join('')}
      ${rows.length > PAGE ? `<div class="row-inline">
        <button class="btn sm" data-hash-page="-1" ${page ? '' : 'disabled'}>Previous</button>
        <span>${page * PAGE + 1}–${page * PAGE + slice.length} of ${rows.length}</span>
        <button class="btn sm" data-hash-page="1" ${(page + 1) * PAGE < rows.length ? '' : 'disabled'}>Next</button>
      </div>` : ''}
    </div>`;
  }
  async function refresh() {
    clearTimeout(timer);
    try {
      job = await api(`archive/hash-checks/${encodeURIComponent(id)}`);
      error = '';
      if (mounted && isActive(job)) timer = setTimeout(refresh, 1200);
    } catch (e) { error = e.message; }
    draw();
  }
  el.onchange = (e) => {
    if (!e.target.matches('[data-hash-filter]')) return;
    filter = e.target.value;
    page = 0;
    draw();
  };
  el.onclick = async (e) => {
    const button = e.target.closest('button');
    if (!button) return;
    if (button.hasAttribute('data-hash-stop')) {
      stopping = true;
      draw();
      const response = await attempt(() => api(`jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST' }));
      if (!response?.ok) stopping = false;
      if (mounted) refresh();
    } else if (button.hasAttribute('data-hash-retry')) refresh();
    else if (button.dataset.hashPage) { page += Number(button.dataset.hashPage); draw(); }
  };
  draw();
  refresh();
  return { cleanup() { mounted = false; clearTimeout(timer); el.onchange = null; } };
}
