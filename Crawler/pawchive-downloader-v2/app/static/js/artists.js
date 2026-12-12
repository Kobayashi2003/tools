import { api, attempt, at, esc } from './api.js';
import { dialog } from './dialog.js';
import { I } from './icons.js';
import { emptyState } from './ui.js';

const platforms = { fanbox: 'FANBOX', patreon: 'Patreon' };
const pageSize = 100;
const accountName = (account) => account.alias || account.name || account.id;
const creatorUrl = (cid) => `#/c/${encodeURIComponent(cid)}`;
const artistUrl = (id) => `#/artist/${encodeURIComponent(id)}`;
const allowed = (creator) => Object.hasOwn(platforms, creator.service);
const caption = (creator) => `${accountName(creator)} · ${platforms[creator.service]} · ${creator.id}`;
let mounted = 0;

function routeGuard() {
  const id = ++mounted;
  const hash = location.hash;
  return () => id === mounted && hash === location.hash;
}

function memberships(artists) {
  return new Map(artists.flatMap((a) => a.accounts.map((c) => [c.id, a])));
}

function optionRows(accounts, picked = '') {
  const sorted = [...accounts].sort((a, b) => caption(a).localeCompare(caption(b)));
  return sorted.map((c) => `<option value="${esc(c.id)}" ${c.id === picked ? 'selected' : ''}>${esc(caption(c))}</option>`).join('');
}

function accountBadges(accounts) {
  return accounts.map((c) => `<a class="chip" href="${creatorUrl(c.id)}" title="${esc(c.id)}">${esc(platforms[c.service])} · ${esc(accountName(c))}</a>`).join(' ');
}

function pageError(main, active, title, error) {
  if (!active()) return;
  main.innerHTML = `<div class="view"><div class="view-head"><h1>${esc(title)}</h1><a class="btn" href="#/artists">Artists</a></div>
    <section class="panel">${emptyState({ title: 'Could not load artists', hint: error.message })}</section></div>`;
}

export async function mountArtists(main, params) {
  const active = routeGuard();
  try {
    const [artists, creators] = await Promise.all([api('artists'), api('creators')]);
    if (!active()) return;
    const owners = memberships(artists);
    const picked = creators.find((c) => c.id === params.get('creator') && allowed(c));
    const assigned = picked && owners.get(picked.id);
    const available = creators.filter((c) => allowed(c) && !owners.has(c.id));
    const canCreate = available.length > 0 && !assigned;
    const rows = artists.map((a) => `<tr>
        <td><a href="${artistUrl(a.id)}">${esc(a.name)}</a></td>
        <td><div class="row-inline">${accountBadges(a.accounts) || '<span class="muted">No linked accounts</span>'}</div></td>
        ${picked && !assigned ? `<td><button type="button" class="btn sm" data-link="${a.id}">Link account</button></td>` : ''}
      </tr>`).join('');
    main.innerHTML = `<div class="view">
      <div class="view-head"><div><h1>Artists</h1>${picked ? `<p class="lede">${esc(caption(picked))}</p>` : ''}</div>
        <div class="row-inline">${picked ? `<a class="btn" href="${creatorUrl(picked.id)}">Back to account</a>` : ''}
        ${canCreate ? '<button class="btn primary" type="button" data-create>New artist</button>' : ''}</div>
      </div>
      ${assigned ? `<section class="panel"><div class="panel-head"><span>Linked to <a href="${artistUrl(assigned.id)}">${esc(assigned.name)}</a></span>
        <a class="btn sm" href="${artistUrl(assigned.id)}">Manage artist</a></div></section>` : ''}
      ${canCreate ? `<section class="panel" data-create-panel ${artists.length ? 'hidden' : ''}>
        <h2>New artist</h2>
        <form data-new-artist class="row-inline">
          <label>Artist name <span class="field"><input name="name" maxlength="200" value="${esc(picked ? accountName(picked) : '')}" required></span></label>
          <label>Account <select class="select" name="account" required><option value="">Choose an account</option>${optionRows(available, picked?.id)}</select></label>
          <label>Additional account <select class="select" name="second"><option value="">Optional</option>${optionRows(available)}</select></label>
          <button class="btn primary" type="submit">Create artist</button>
        </form>
      </section>` : ''}
      <section class="panel">${rows ? `<div class="table"><table><thead><tr><th>Artist</th><th>Platform accounts</th>${picked && !assigned ? '<th>Action</th>' : ''}</tr></thead><tbody>${rows}</tbody></table></div>`
        : emptyState({ icon: I.link, title: 'No artists yet', hint: available.length ? 'Create an artist and choose its platform accounts.' : 'Add a FANBOX or Patreon creator to get started.' })}</section>
      </div>`;
    const root = main.firstElementChild;
    root.querySelector('[data-create]')?.addEventListener('click', () => {
      const panel = root.querySelector('[data-create-panel]');
      panel.hidden = false;
      panel.querySelector('input').focus();
    });
    root.querySelector('[data-new-artist]')?.addEventListener('submit', async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const data = new FormData(form);
      const button = form.querySelector('button[type="submit"]');
      if (button.disabled) return;
      button.disabled = true;
      const creator_ids = [data.get('account'), data.get('second')].filter(Boolean);
      const result = await attempt(() => api('artists', {
        method: 'POST', body: { name: data.get('name'), creator_ids },
      }), 'Artist created');
      if (result && active()) location.hash = artistUrl(result.id);
      else button.disabled = false;
    });
    root.addEventListener('click', async (event) => {
      const button = event.target.closest('[data-link]');
      if (!button || !picked || button.disabled) return;
      button.disabled = true;
      const result = await attempt(() => api(`artists/${button.dataset.link}/accounts/${encodeURIComponent(picked.id)}`, { method: 'PUT' }), 'Account linked');
      if (result && active()) location.hash = artistUrl(result.id);
      else button.disabled = false;
    });
  } catch (error) {
    pageError(main, active, 'Artists', error);
  }
}

function pageUrl(id, service, offset = 0) {
  const q = new URLSearchParams();
  if (service) q.set('service', service);
  if (offset) q.set('offset', offset);
  return artistUrl(id) + (q.size ? `?${q}` : '');
}

function archiveUrl(accounts) {
  const q = new URLSearchParams();
  for (const c of accounts) q.append('creator', c.id);
  return `#/archive?${q}`;
}

function timelineHTML(artist, service, offset) {
  const filter = [['', 'All platforms'], ...Object.entries(platforms)].map(([key, label]) =>
    `<a class="btn sm ${service === key ? 'primary' : ''}" aria-current="${service === key ? 'true' : 'false'}" href="${pageUrl(artist.id, key)}">${esc(label)}</a>`).join('');
  const rows = artist.posts.map((post) => {
    const date = at(post.published)?.date || '—';
    const url = creatorUrl(post.creator_id) + `?post=${encodeURIComponent(post.post_id)}`;
    return `<tr>
        <td><a href="${url}">${esc(post.title || 'Untitled post')}</a> <span class="mono muted">${esc(post.post_id)}</span></td>
        <td><a href="${creatorUrl(post.creator_id)}" title="${esc(post.creator_id)}">${esc(platforms[post.service])}</a></td>
        <td class="mono">${esc(date)}</td>
      </tr>`;
  }).join('');
  const pagination = artist.total > pageSize || offset > 0
    ? `<div class="row-inline end">
        ${offset ? `<a class="btn sm" href="${pageUrl(artist.id, service, Math.max(0, offset - pageSize))}">Previous</a>` : ''}
        <span class="muted">${rows ? `${offset + 1}–${Math.min(offset + pageSize, artist.total)} of ` : ''}${artist.total.toLocaleString()}</span>
        ${offset + pageSize < artist.total ? `<a class="btn sm" href="${pageUrl(artist.id, service, offset + pageSize)}">Next</a>` : ''}
      </div>` : '';
  return `<section class="panel">
    <div class="panel-head"><h2>Posts</h2><div class="row-inline" role="group" aria-label="Platform filter">${filter}</div></div>
    ${rows ? `<div class="table"><table>
      <thead><tr><th>Post</th><th>Platform</th><th>Published (UTC)</th></tr></thead>
      <tbody>${rows}</tbody></table></div>` : emptyState({
    icon: I.search, title: offset ? 'No posts on this page' : 'No posts to show',
    hint: !artist.accounts.length ? 'Link an account to see its posts here.' : 'Posts appear here after an account is synced.',
  })}
    ${pagination}</section>`;
}

export async function mountArtist(main, artistId, params) {
  const active = routeGuard();
  const service = Object.hasOwn(platforms, params.get('service')) ? params.get('service') : '';
  const requestedOffset = Number(params.get('offset'));
  const offset = Number.isSafeInteger(requestedOffset) && requestedOffset > 0 ? requestedOffset : 0;
  const query = new URLSearchParams({ offset });
  if (service) query.set('service', service);

  async function draw() {
    const [artist, artists, creators] = await Promise.all([
      api(`artists/${encodeURIComponent(artistId)}?${query}`), api('artists'), api('creators'),
    ]);
    if (!active()) return;
    const owners = memberships(artists);
    const available = creators.filter((c) => allowed(c) && !owners.has(c.id));
    const accounts = artist.accounts.map((c) => `<tr>
        <td><a href="${creatorUrl(c.id)}">${esc(accountName(c))}</a></td>
        <td>${esc(platforms[c.service])} <span class="mono muted">${esc(c.user_id)}</span></td>
        <td><button class="btn sm" type="button" data-unlink="${esc(c.id)}">Unlink account</button></td>
      </tr>`).join('');
    main.innerHTML = `<div class="view">
      <div class="view-head"><h1>${esc(artist.name)}</h1><div class="row-inline">
        <a class="btn" href="#/artists">All artists</a>
        ${artist.accounts.length ? `<a class="btn" href="${esc(archiveUrl(artist.accounts))}">Local archive</a>` : ''}</div></div>
      <section class="panel">
        <div class="panel-head"><h2>Platform accounts</h2>
          ${available.length ? `<form class="row-inline" data-add-account><select aria-label="Account to link" class="select" name="account" required>
            <option value="">Choose an account</option>${optionRows(available)}</select>
            <button type="submit" class="btn">Link account</button></form>` : ''}
        </div>
        ${accounts ? `<div class="table"><table><thead><tr><th>Account</th><th>Platform / ID</th><th>Action</th></tr></thead><tbody>${accounts}</tbody></table></div>`
          : '<p class="muted">No linked accounts.</p>'}
      </section>
      ${timelineHTML(artist, service, offset)}
      </div>`;
    const root = main.firstElementChild;
    root.querySelector('[data-add-account]')?.addEventListener('submit', async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const button = form.querySelector('button[type="submit"]');
      const creator = new FormData(form).get('account');
      if (button.disabled) return;
      button.disabled = true;
      const result = await attempt(() => api(`artists/${encodeURIComponent(artistId)}/accounts/${encodeURIComponent(creator)}`, { method: 'PUT' }), 'Account linked');
      if (result && active()) await attempt(draw);
      button.disabled = false;
    });
    root.addEventListener('click', async (event) => {
      const button = event.target.closest('[data-unlink]');
      if (!button || button.disabled) return;
      const creator = artist.accounts.find((c) => c.id === button.dataset.unlink);
      if (!creator) return;
      button.disabled = true;
      const choice = await dialog({
        title: 'Unlink account?',
        body: `Remove ${esc(caption(creator))} from ${esc(artist.name)}. This keeps the account and its posts in Pawchive.`,
        confirm: 'Unlink account',
      });
      if (choice && active()) {
        const result = await attempt(() => api(`artists/${encodeURIComponent(artistId)}/accounts/${encodeURIComponent(creator.id)}`, { method: 'DELETE' }), 'Account unlinked');
        if (result && active()) await attempt(draw);
      }
      button.disabled = false;
    });
  }

  try {
    await draw();
  } catch (error) {
    pageError(main, active, 'Artist', error);
  }
}
