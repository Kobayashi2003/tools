const $ = (s) => document.querySelector(s)
const main = $('#main'),
  side = $('#side'),
  preview = $('#preview'),
  dialog = $('#dialog'),
  workspace = $('#workspace')
const esc = (s) =>
  String(s).replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  )
const icon = (name, n = 18) =>
  `<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name]}</svg>`
const plane = `<svg viewBox="0 0 32 32" width="21" height="21" fill="currentColor" aria-hidden="true"><path d="M2 14 28 4q2-1 1.5 2l-4 21q-.5 2-3 1L14 21l10-12L10 19l-8-3q-2-1 0-2"/></svg>`
const btn = (a, i, t, cl = 'ib', n = 18) =>
  `<button class="${cl}" data-a="${a}" title="${t}" aria-label="${t}">${icon(i, n)}</button>`

const pages = ['Search', 'Chat files', 'Downloads', 'Bookmarks']
const nav = ['search', 'folder-closed', 'arrow-down-to-line', 'bookmark']
const tabs = ['All', 'Messages', 'Files', 'Links']
const orders = ['Newest', 'Oldest', 'Largest']
const emptyFilters = () => ({ author: '', start: '', end: '', ext: '', min: '', mode: 'All' })
const emptyQuery = () => ({ ...emptyFilters(), q: '', tab: 'All', sort: 'Newest', chat: '' })
let query = emptyQuery(),
  page = 0,
  jobTab = 0,
  statusData = { jobs: [], chats: [] },
  results = [],
  counts = {},
  target = null,
  neighbors = [],
  selected = new Map(),
  pending = [],
  chats = [],
  syncSelection = new Set()
let requestId = 0,
  contextId = 0,
  debounce,
  timer,
  lastSearch,
  restoreKey,
  restoreScroll = 0
const small = () => matchMedia('(max-width:1100px)').matches
const fileView = () => page === 1 || query.tab === 'Files'
const chat = (id) => statusData.chats.find((c) => c.id === id)
const jobFor = (key) => statusData.jobs.find((j) => j.key === key)
const active = (j) => ['Downloading', 'Queued', 'Paused'].includes(j.status)
const bytes = (n) =>
  !n
    ? 'Unknown'
    : n < 1024
      ? n + ' B'
      : n < 1048576
        ? +(n / 1024).toFixed(1) + ' KB'
        : n < 1073741824
          ? +(n / 1048576).toFixed(1) + ' MB'
          : +(n / 1073741824).toFixed(2) + ' GB'
const when = (r, options) => new Date(r.sent * 1000).toLocaleString('en-US', options)
const date = (r) => when(r, { month: 'short', day: 'numeric' })
const time = (r) => when(r, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const portraits = new Map()
const portrait = (size, src) => `<img class="avatar" width="${size}" height="${size}" alt="" src="${src}">`
const pendingPortraits = new Map()
let portraitWorkers = 0
async function fetchPortraits() {
  if (portraitWorkers >= 2) return
  portraitWorkers++
  try {
    while (pendingPortraits.size) {
      const peer = pendingPortraits.keys().next().value
      if (portraits.has(peer)) break
      portraits.set(peer, '')
      pendingPortraits.delete(peer)
      try {
        const { image } = await api('avatar', { peer })
        if (!image) continue
        const url = 'data:image/jpeg;base64,' + image
        portraits.set(peer, url)
        for (const el of document.querySelectorAll(`[data-peer="${peer}"]`)) {
          avatarObserver.unobserve(el)
          el.outerHTML = portrait(el.getAttribute('width'), url)
        }
      } catch {
        /* Keep the fallback when a profile is unavailable. */
      }
    }
  } finally {
    portraitWorkers--
  }
}
const avatarObserver = new IntersectionObserver((entries) => {
  for (const { target, isIntersecting } of entries) {
    if (!isIntersecting) continue
    avatarObserver.unobserve(target)
    const peer = target.dataset.peer
    if (!portraits.has(peer)) pendingPortraits.set(peer, true)
  }
  fetchPortraits()
  fetchPortraits()
})
function observeAvatars(root) {
  for (const el of root.querySelectorAll('[data-peer]:not([data-watched])')) {
    el.dataset.watched = '1'
    avatarObserver.observe(el)
  }
}
function monogram(name, size, id) {
  const peer = String(id)
  const tone = Math.abs(Number(id) || 0) % 6
  const letter = name.match(/[\p{L}\p{N}]/u)?.[0]?.toUpperCase()
  const live = statusData.mode === 'Connected' && (peer === 'me' || /^-?\d+$/.test(peer))
  const src = live && portraits.get(peer)
  if (src) return portrait(size, src)
  const attr = live ? `data-peer="${peer}"` : ''
  if (!letter)
    return `<svg ${attr} class="avatar c${tone}" width="${size}" height="${size}" viewBox="-8 -8 40 40" aria-hidden="true"><circle cx="12" cy="12" r="20" fill="currentColor" opacity=".13"/><g stroke="currentColor" fill="none" stroke-width="2">${icons['user-round']}</g></svg>`
  return `<svg ${attr} class="avatar monogram c${tone}" width="${size}" height="${size}" viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="20" fill="currentColor" opacity=".13"/><text x="20" y="26" text-anchor="middle" font-size="17" font-weight="600" fill="currentColor">${esc(letter)}</text></svg>`
}
const groupIcon = (id, size) =>
  statusData.mode !== 'Demo'
    ? monogram(chat(id)?.title || '?', size, id)
    : avatar(
        Math.max(
          0,
          statusData.chats.findIndex((c) => c.id === id),
        ),
        size,
      )
const menu = () => btn('menu', 'menu', 'Open navigation', 'ib menu', 22)
const opts = (list, current) =>
  list.map((v) => `<option ${v === current ? 'selected' : ''}>${esc(v)}</option>`).join('')

const total = () => counts[query.tab] || 0
const fmt = (n) => n.toLocaleString('en-US')
let grid = false,
  loadingMore = null,
  listId = 0,
  restoreCount = 0
const hasMore = () => listId === requestId && results.length < total() && page !== 2
const galleryMode = () => page === 1 && grid
function typeFilters() {
  const choices = ['All files', ...Object.keys(categories)]
  return `<div class="facets">${choices.map((name, i) => `<button data-a="type:${i}" aria-pressed="${query.ext === (categories[name] || '')}">${icon(['files', 'image', 'film', 'file-text', 'archive'][i], 16)}${name}</button>`).join('')}</div>`
}
function gridTile(r) {
  return `<article class="tile" tabindex="0" data-a="pick:${r.key}"><div class="art">${kindOf(r) ? cover(r) : fileIcon(r)}${check(r)}</div>
 <div class="caption"><div><strong title="${esc(r.file)}">${highlight(r.file)}</strong><small>${bytes(r.size)} · ${date(r)}</small></div>${download(r)}</div></article>`
}
function renderRows(rows) {
  return rows.map(galleryMode() ? gridTile : page === 1 ? tableRow : row).join('')
}
function layoutList() {
  const list = $('#list')
  list.classList.toggle('gallery', galleryMode() && !!results.length)
  list.innerHTML = results.length
    ? (page === 1 && !grid ? tableHead : '') + renderRows(results)
    : emptyState()
  observeCovers(list)
  observeAvatars(main)
  list.onscroll = checkScroll
}
function checkScroll() {
  const list = $('#list')
  if (!list || page === 2) return
  $('#toTop').hidden = list.scrollTop < list.clientHeight
  if (hasMore() && list.scrollHeight - list.scrollTop < list.clientHeight + 550) loadMore().catch(fail)
}
function loadMore() {
  if (!hasMore()) return
  if (loadingMore) return loadingMore
  const id = requestId,
    list = $('#list')
  list.setAttribute('aria-busy', 'true')
  loadingMore = api('search', { ...query, offset: results.length })
    .then((data) => {
      if (id !== requestId) return
      const keys = new Set(results.map((r) => r.key))
      const extra = data.rows.filter((r) => !keys.has(r.key))
      counts = data.counts
      if (!extra.length) {
        counts[query.tab] = results.length
        return
      }
      results.push(...extra)
      list.insertAdjacentHTML('beforeend', renderRows(extra))
      observeCovers(list)
      observeAvatars(list)
      batch()
      requestAnimationFrame(checkScroll)
    })
    .finally(() => {
      if (listId === id) {
        loadingMore = null
        list.removeAttribute('aria-busy')
      }
    })
  return loadingMore
}
const normal = (s) => s.normalize('NFKC').toLowerCase()
function toast(text) {
  $('#toast').textContent = text
  $('#toast').classList.add('on')
  clearTimeout(timer)
  timer = setTimeout(() => $('#toast').classList.remove('on'), 3500)
}
function fail(error) {
  const box = $('#error')
  if (dialog.open && box) box.textContent = error.message
  else toast(error.message)
}
async function api(action, data = {}) {
  const res = await fetch('api/' + action, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-TeleFind': '1' },
    body: JSON.stringify(data),
  })
  if (!res.headers.get('content-type')?.includes('application/json'))
    throw new Error('Could not reach TeleFind. Restart the local server.')
  const body = await res.json()
  if (!res.ok) throw new Error(body.error)
  return body
}
function highlight(text) {
  const q = normal(query.q.trim())
  if (!q) return esc(text)
  const words = query.mode === 'Phrase' ? [q] : q.split(/\s+/)
  const normalized = normal(text),
    hits = new Uint8Array(normalized.length)
  for (const word of words) {
    for (let i = normalized.indexOf(word); i >= 0; i = normalized.indexOf(word, i + word.length))
      hits.fill(1, i, i + word.length)
  }
  let html = '',
    offset = 0,
    on = 0
  for (const ch of text) {
    const match = hits[offset] || 0
    if (match !== on) html += match ? '<mark>' : '</mark>'
    on = match
    offset += normal(ch).length
    html += esc(ch)
  }
  return html + (on ? '</mark>' : '')
}
function refreshAppearance() {
  const toggle = $('#themeToggle')
  if (toggle) {
    toggle.title = appearance.dark ? 'Switch to light mode' : 'Switch to dark mode'
    toggle.setAttribute('aria-label', toggle.title)
    toggle.innerHTML = appearance.dark
      ? icon('sun', 19)
      : '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20.8 13.4A9 9 0 0 1 10.6 3.2a9 9 0 1 0 10.2 10.2Z"/></svg>'
  }
  for (const option of dialog.querySelectorAll('input[name="appearance"]')) {
    option.checked = option.value === appearance.preference
  }
}
document.addEventListener('appearancechange', refreshAppearance)
function drawSide() {
  const { jobs, chats, mode, busy } = statusData
  const scroll = $('.groups')?.scrollTop || 0
  side.innerHTML = `<div class="brand"><span>${plane}</span>TeleFind<button class="ib" id="themeToggle" data-a="theme"></button></div>
 <nav>${pages.map((p, i) => `<button data-a="page:${i}" class="${i === page ? 'active' : ''}">${icon(nav[i], 20)}${p}${i === 2 ? `<b id="count">${jobs.filter(active).length || ''}</b>` : ''}</button>`).join('')}</nav>
 <div class="sub">Indexed chats${btn('chats', 'search', 'Find a chat', 'ib', 16)}</div>
 <div class="groups">${chats.map((c) => `<button data-a="chat:${c.id}" class="${query.chat === c.id && page !== 2 ? 'active' : ''}" title="${esc(c.title)}">${groupIcon(c.id, 30)}<span>${esc(c.title)}</span></button>`).join('')}</div>
 <button class="sync" data-a="settings">${icon('cloud')}${busy ? 'Sync in progress' : mode === 'Connected' ? 'Sync chats' : 'Connection & sync'}</button>
 <div class="user">${mode === 'Demo' ? face(0, 36) : monogram('', 36, 'me')}<div><strong>${mode === 'Demo' ? 'Demo workspace' : 'Local workspace'}</strong><small><i></i>${mode === 'Demo' ? 'Sample data' : mode}</small></div>${btn('settings', 'settings', 'Settings & sync', 'ib', 19)}</div>`
  $('.groups').scrollTop = scroll
  observeAvatars(side)
  refreshAppearance()
}
function modal(title, body, action = '', label = 'Confirm') {
  dialog.innerHTML = `<header><h3>${esc(title)}</h3>${btn('dismiss', 'x', 'Close')}</header><div class="inner">${body}<p id="error" role="alert"></p></div>${action ? `<footer>${action === 'apply' ? '<button class="text" data-a="reset">Reset</button>' : ''}<button class="outline" data-a="dismiss">Cancel</button><button class="primary" data-a="${action}">${label}</button></footer>` : ''}`
  if (!dialog.open) dialog.showModal()
}
function connectionInfo() {
  const s = statusData
  const onboarding = s.canSignIn
    ? `<p>Sign in with your phone number and the code Telegram sends you. Then choose the chats you want to index.</p>
       <button class="primary" data-a="signin">Sign in to Telegram</button>`
    : `<p>Set <code>TELEGRAM_API_ID</code> and <code>TELEGRAM_API_HASH</code> in <code>.env</code>, then restart TeleFind. Use a pair from <a href="https://my.telegram.org/apps" target="_blank" rel="noreferrer">Telegram API development tools</a>.</p>`
  const body =
    s.mode === 'Demo'
      ? 'Demo mode uses local examples. Downloaded samples are real files in a separate folder.'
      : s.mode === 'Offline'
        ? 'Search is available offline. Restart in connected mode to sync or download.'
        : s.mode === 'Connected'
          ? 'Choose which chats to index. Files are only saved when you request a download.'
          : ''
  const guide =
    s.mode === 'Demo'
      ? `<details class="connectGuide"><summary>Connect my Telegram account</summary><p>Run <code>.\\stop.ps1</code> and then <code>.\\start.ps1</code> in the TeleFind folder. The connected workspace opens on port 21000.</p></details>`
      : ''
  return `${body ? `<p>${body}</p>` : onboarding}${guide}<p class="hint">Download directory</p><code>${esc(s.root)}</code><p class="hint">${esc(s.notice)}</p>`
}
function signIn(step = 'phone', attempt = '', error = '') {
  const steps = {
    phone: [
      'Phone number',
      'Use your international number, including the country code.',
      'Send code',
      '<input id="loginField" name="phone" type="tel" autocomplete="tel" placeholder="+1 555 123 4567" required>',
    ],
    code: [
      'Verification code',
      'Enter the login code Telegram sent you. Check your Telegram app first.',
      'Verify code',
      '<input id="loginField" name="code" inputmode="numeric" autocomplete="one-time-code" required>',
    ],
    password: [
      'Two-step verification password',
      'Enter the password you set for Telegram two-step verification.',
      'Sign in',
      '<input id="loginField" name="password" type="password" autocomplete="current-password" required>',
    ],
    resume: [
      '',
      'This computer has an authorized Telegram session. Continue to open its workspace.',
      'Use saved session',
      '',
    ],
  }
  const [label, hint, button, input] = steps[step]
  modal(
    'Sign in to Telegram',
    `
    <form id="signinForm" data-step="${step}" data-attempt="${esc(attempt)}">
      <p>${hint}</p>
      ${input ? `<label class="field" for="loginField">${label}</label>${input}` : ''}
      <div class="signinActions">
        ${step === 'phone' ? '' : '<button class="outline" type="button" data-a="restartSignin">Start over</button>'}
        <button class="primary" type="submit">${button}</button>
      </div>
    </form>`,
  )
  $('#error').textContent = error
  const field = $('#loginField') || $('#signinForm [type="submit"]')
  field.focus()
}
async function submitSignIn(form) {
  if (form.dataset.pending) return
  form.dataset.pending = '1'
  const data = Object.fromEntries(new FormData(form))
  const buttons = dialog.querySelectorAll('button')
  buttons.forEach((button) => (button.disabled = true))
  $('#error').textContent = ''
  try {
    const result = await api('login-' + form.dataset.step, { ...data, attempt: form.dataset.attempt })
    if (result.step === 'connected') {
      form.dataset.attempt = ''
      dialog.close()
      await update()
      await draw()
      toast('Signed in to Telegram')
    } else {
      signIn(result.step, result.attempt, result.error)
    }
  } finally {
    form.dataset.pending = ''
    buttons.forEach((button) => (button.disabled = false))
  }
}
async function cancelSignIn(restart) {
  const form = $('#signinForm')
  if (!form || form.dataset.pending) return
  const attempt = form.dataset.attempt
  if (attempt) {
    form.dataset.pending = '1'
    try {
      await api('login-cancel', { attempt })
    } finally {
      form.dataset.pending = ''
    }
  }
  if (restart) signIn()
  else dialog.close()
}
dialog.addEventListener('submit', (event) => {
  if (event.target.id === 'filters') {
    event.preventDefault()
    $('[data-a="apply"]').click()
    return
  }
  if (event.target.id !== 'signinForm') return
  event.preventDefault()
  submitSignIn(event.target).catch(fail)
})
dialog.addEventListener('cancel', (event) => {
  if (!$('#signinForm')) return
  event.preventDefault()
  cancelSignIn(false).catch(fail)
})
function openSettings() {
  modal(
    'Settings',
    `<fieldset class="appearance"><legend>Appearance</legend><div>
     ${appearance.choices.map((mode) => `<label><input type="radio" name="appearance" value="${mode}" ${mode === appearance.preference ? 'checked' : ''}><span>${mode[0].toUpperCase() + mode.slice(1)}</span></label>`).join('')}
    </div></fieldset><h4>Connection & sync</h4>${connectionInfo()}`,
    statusData.busy ? 'stopSync' : statusData.mode === 'Connected' ? 'dialogs' : '',
    statusData.busy ? 'Stop sync' : 'Choose chats',
  )
}
function chatList(sync, filter = '') {
  const list = sync ? chats : statusData.chats
  $('#chatlist').innerHTML =
    list
      .filter((c) => normal(c.title).includes(normal(filter)))
      .map((c) =>
        sync
          ? `<label class="tick"><input type="checkbox" data-sync="${c.id}" ${syncSelection.has(c.id) ? 'checked' : ''}>${esc(c.title)} <small>${esc(c.kind)} · ${c.id}</small></label>`
          : `<button data-a="chat:${c.id}">${groupIcon(c.id, 26)}${esc(c.title)}</button>`,
      )
      .join('') || '<p class="hint">No matching chats.</p>'
  observeAvatars(dialog)
}
async function syncPicker() {
  modal('Sync chats', 'Loading Telegram conversations…')
  chats = (await api('dialogs')).chats
  if (!dialog.open) return
  syncSelection = new Set()
  if (query.chat) syncSelection.add(query.chat)
  modal(
    'Sync chats',
    `<label class="field">History per chat<select id="range"><option value="500">Next 500 messages</option><option value="5000">Next 5,000 messages</option><option value="0">All remaining history</option><option value="-1">Re-scan all history, including edits and deletions</option></select></label>
 <p class="hint">New messages are added first. Partial syncs continue from the last saved position.</p>
 <input id="syncq" placeholder="Find chats" aria-label="Find chats"><div id="chatlist"></div>`,
    'sync',
    'Start sync',
  )
  chatList(true)
}
function filterKeys() {
  return Object.keys(emptyFilters()).filter(
    (k) =>
      query[k] !== emptyFilters()[k] &&
      !(fileView() && k === 'ext' && Object.values(categories).includes(query.ext)),
  )
}
function filterValues() {
  return filterKeys().map((k) => (k === 'min' ? '≥ ' + query.min + ' MB' : query[k]))
}
function filters() {
  modal(
    'Search filters',
    `<form id="filters" class="form">
 <label>Match<select name="mode">${opts(['All', 'Phrase', 'Any'], query.mode)}</select></label>
 <label>Sender name<input name="author" value="${esc(query.author)}" placeholder="Any sender"></label>
 <label>From<input type="date" name="start" value="${query.start}"></label>
 <label>Through<input type="date" name="end" value="${query.end}"></label>
 <label>File extensions<input name="ext" value="${esc(query.ext)}" placeholder="pdf, zip, mp4"></label>
 <label>Minimum size (MB)<input type="number" name="min" value="${query.min}" min="0" step="any" placeholder="Any size"></label><button type="submit" hidden>Apply filters</button></form>
 <p class="hint">Separate terms with spaces. Phrase matches them in order without gaps. File filters switch to Files.</p>`,
    'apply',
    'Apply filters',
  )
}
function sortMenu() {
  return `<div class="select ordering">${icon('arrow-down-wide-narrow', 16)}${query.sort}${icon('chevron-down', 14)}<select id="sort" aria-label="Sort by">${opts(orders, query.sort)}</select></div>`
}
function scopeMenu() {
  const current = chat(query.chat)
  return `<div class="select scope">${page === 1 && current ? groupIcon(current.id, 26) : ''}<span>${esc(current?.title || 'All chats')}</span>${icon('chevron-down', 14)}<select id="scope" aria-label="Search scope"><option value="">All chats</option>${statusData.chats.map((c) => `<option value="${c.id}" ${c.id === query.chat ? 'selected' : ''}>${esc(c.title)}</option>`).join('')}</select></div>`
}
async function draw() {
  clearTimeout(debounce)
  requestId++
  closeContext()
  drawSide()
  workspace.classList.toggle('wide', page === 1 || page === 2)
  if (page === 2) return drawJobs()
  const attached = page === 1
  main.innerHTML = `${attached ? `<div class="pagehead">${menu()}<h2>Chat files</h2>${scopeMenu()}<div class="layoutSwitch">${btn('list', 'list', 'List view')}${btn('grid', 'layout-grid', 'Grid view')}</div></div>` : ''}
 <div class="tools">${attached ? '' : menu()}<div class="search">${icon('search', 20)}${attached ? '' : scopeMenu()}
 <input id="q" aria-label="Search" autocomplete="off" maxlength="1000" placeholder="${attached ? 'Search filenames and captions' : 'Search messages, files and links'}" value="${esc(query.q)}">${btn('clear', 'circle-x', 'Clear search', 'ib', 17)}<kbd>Ctrl K</kbd></div>
 <button class="outline filter" data-a="filter" aria-label="Filters">${icon('sliders-horizontal')}Filters${filterValues().length ? ' (' + filterValues().length + ')' : ''}</button></div>
 <div id="bar"></div><div id="list"></div><div id="bottom"></div>${btn('top', 'arrow-up', 'Back to top', 'ib toTop')}`
  $('.toTop').id = 'toTop'
  $('#toTop').hidden = true
  updateSwitch()
  await refresh()
}
function updateSwitch() {
  for (const b of document.querySelectorAll('.layoutSwitch button'))
    b.setAttribute('aria-pressed', String((b.dataset.a === 'grid') === grid))
}
async function refresh() {
  const id = ++requestId
  query.limit = 40
  query.stars = page === 3
  $('.search .ib').hidden = !query.q
  const data = await api('search', query)
  if (id !== requestId) return
  results = data.rows
  counts = data.counts
  listId = id
  loadingMore = null
  const count = restoreCount
  restoreCount = 0
  while (results.length < count && hasMore()) {
    const data = await api('search', { ...query, offset: results.length, limit: 100 })
    if (id !== requestId) return
    if (!data.rows.length) break
    results.push(...data.rows)
  }
  const conditions = filterValues()
  const partial = statusData.chats.some((c) => !c.complete && (!query.chat || c.id === query.chat))
  $('#bar').innerHTML =
    `${partial ? '<button data-a="settings" class="coverage">Partial history · Sync more messages</button>' : ''}
 ${conditions.length ? `<div class="conditions">${conditions.map((x, i) => `<button class="chip" data-a="removeFilter:${i}">${esc(x)}${icon('x', 13)}</button>`).join('')}<button data-a="reset">Reset filters</button></div>` : ''}
 ${page === 1 ? '' : `<div class="tabs">${tabs.map((t) => `<button data-a="tab:${t}" class="${query.tab === t ? 'active' : ''}">${t}<span>${fmt(counts[t] || 0)}</span></button>`).join('')}${sortMenu()}</div>`}
 ${fileView() ? typeFilters() : ''}${fileView() && results.length ? '<div id="batch"></div>' : ''}`
  const list = $('#list')
  layoutList()
  const activeType = $('.facets [aria-pressed=true]')
  if (activeType) activeType.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  requestAnimationFrame(checkScroll)
  list.scrollTop = restoreScroll
  restoreScroll = 0
  batch()
  const restored = results.find((r) => r.key === restoreKey)
  restoreKey = null
  if (!small() && page !== 1 && results.length) await showContext((restored || results[0]).key, false)
  else closeContext()
  if (
    !results.length &&
    query.mode === 'All' &&
    Intl.Segmenter &&
    /[\p{Script=Han}]/u.test(query.q) &&
    !/\s/.test(query.q)
  ) {
    const parts = Array.from(new Intl.Segmenter('zh', { granularity: 'word' }).segment(query.q))
      .filter((s) => s.isWordLike)
      .map((s) => s.segment)
    if (parts.length > 1) {
      const q = parts.join(' '),
        alternative = await api('search', { ...query, q, limit: 1 })
      if (id === requestId && alternative.rows.length)
        $('#suggest').innerHTML =
          `<button class="primary" data-a="split" data-query="${esc(q)}">Search for “${esc(q)}” (${alternative.counts[query.tab]})</button>`
    }
  }
}
function emptyState() {
  if (!statusData.chats.length)
    return `<div class="welcome">${icon('search', 38)}<h2>${statusData.mode === 'Setup' ? 'Connect your Telegram account' : 'Choose chats to search'}</h2>${connectionInfo()}${statusData.mode === 'Connected' ? '<button class="primary" data-a="dialogs">Choose chats</button>' : ''}</div>`
  return `<div class="empty">${icon('search-x', 38)}<strong>${page === 3 ? 'No matching bookmarks' : 'No results found'}</strong><p>Try fewer words or check your sync coverage.</p><div id="suggest"></div><button class="outline" data-a="resetAll">Clear search conditions</button></div>`
}
function fileIcon(r) {
  const ext =
    r.ext
      .slice(0, 4)
      .toUpperCase()
      .replace(/[^A-Z0-9]/g, '') || 'FILE'
  return `<span class="paper ${ext}">${ext}</span>`
}
function download(r) {
  const j = jobFor(r.key)
  if (r.locked) return btn('locked', 'lock-keyhole', 'Saving restricted')
  return btn(
    'down:' + r.key,
    j?.status === 'Completed' ? 'circle-check' : j && active(j) ? 'clock-3' : 'download',
    j && active(j) ? 'View downloads' : 'Download file',
    'ib dl',
  )
}
function attachment(r) {
  if (!r.file) return ''
  if (kindOf(r))
    return `<div class="file mediaFile">${cover(r)}<button class="mediaName" data-a="view:${r.key}"><strong title="${esc(r.file)}">${highlight(r.file)}</strong><small>${kindOf(r) === 'video' ? 'Video' : 'Photo'} · ${bytes(r.size)}</small></button>${download(r)}</div>`
  return `<div class="file">${fileIcon(r)}<div><strong title="${esc(r.file)}">${highlight(r.file)}</strong><small>${bytes(r.size)}</small></div>${download(r)}</div>`
}
function check(r) {
  return `<input type="checkbox" data-pick="${r.key}" aria-label="Select ${esc(r.file)}" ${r.locked ? 'disabled' : ''} ${selected.has(r.key) ? 'checked' : ''}>`
}
function row(r) {
  return `<article class="result" tabindex="0" data-a="pick:${r.key}">${fileView() ? check(r) : ''}${groupIcon(r.chat, 40)}
 <div class="content"><div class="title"><strong>${esc(r.title)}</strong><span>${esc(r.author)}</span>${r.star ? icon('bookmark', 14) : ''}<time>${date(r)} · ${time(r)}</time></div>
 ${r.body ? `<p>${highlight(r.body)}</p>` : ''}${attachment(r)}${r.link ? `<div class="link">${icon('link-2', 16)}${highlight(r.link)}</div>` : ''}</div></article>`
}

const tableHead =
  '<div class="tr thead"><span></span><span>Filename</span><span>Size</span><span>Sender</span><span>Sent</span><span>Status</span></div>'
function tableRow(r) {
  return `<div class="tr" tabindex="0" data-a="pick:${r.key}">${check(r)}<div class="filename">${kindOf(r) ? cover(r) : fileIcon(r)}<div><strong title="${esc(r.file)}">${highlight(r.file)}</strong><small>${highlight(r.body)}</small></div></div><span>${bytes(r.size)}</span><span title="${esc(r.author)}">${esc(r.author)}</span><span>${date(r)} · ${time(r)}</span><span>${r.locked ? 'Restricted' : jobFor(r.key)?.status || 'Ready'}</span>${download(r)}</div>`
}
function batch() {
  if (!$('#bottom')) return
  const visible = results.filter((r) => !r.locked),
    n = visible.filter((r) => selected.has(r.key)).length
  if ($('#batch')) {
    $('#batch').innerHTML =
      `<label><input id="loadedcheck" type="checkbox" ${n && n === visible.length ? 'checked' : ''} ${visible.length ? '' : 'disabled'}>Select loaded</label><button class="text" data-a="all">Select all</button><span class="muted">${fmt(counts.Files)} files</span>${page === 1 ? sortMenu() : ''}<button data-a="batch" class="primary" ${selected.size ? '' : 'disabled'}>${icon('download', 16)}Download${selected.size ? ' (' + selected.size + ')' : ''}</button>`
    $('#loadedcheck').indeterminate = !!n && n < visible.length
    document.querySelectorAll('[data-pick]').forEach((el) => (el.checked = selected.has(el.dataset.pick)))
  }

  $('#bottom').innerHTML = selected.size
    ? `<div class="selection">${fmt(selected.size)} selected · ${bytes([...selected.values()].reduce((sum, x) => sum + x.size, 0))}<button class="text" data-a="none">Clear selection</button></div>`
    : ''
}
function closeContext() {
  contextId++
  target = null
  workspace.classList.remove('open')
  preview.innerHTML = ''
  $('.chosen')?.classList.remove('chosen')
}
async function showContext(key, scroll = true) {
  const id = ++contextId
  const data = await api('context', { key })
  if (id !== contextId) return
  neighbors = data.rows
  target = neighbors.find((r) => r.key === key)
  if (!target) {
    closeContext()
    return
  }
  const r = target,
    at = results.findIndex((m) => m.key === key)
  workspace.classList.add('open')
  document
    .querySelectorAll('.result,.tr,.tile')
    .forEach((el) => el.classList.toggle('chosen', el.dataset.a === 'pick:' + key))
  if (scroll) $('.chosen')?.scrollIntoView({ block: 'nearest' })
  let lastDate = ''
  const messages = neighbors
    .map((m) => {
      const focus = m.key === key
      const d = when(m, { month: 'long', day: 'numeric', year: 'numeric' })
      const day = d !== lastDate ? `<div class="day">${d}</div>` : ''
      lastDate = d
      const p = Math.abs(Number(m.sender) || 0) % 6
      const featured = kindOf(m) && (focus || statusData.mode === 'Demo')
      return `${day}<div class="message ${focus ? 'target' : ''}">${statusData.mode === 'Demo' ? face(p) : monogram(m.author, 32, m.sender)}<div class="bubble"><div class="sender c${p}">${esc(m.author)}<time>${time(m)}</time></div>
   ${featured ? `<div class="inlinePreview">${cover(m)}</div>` : ''}<span class="messageText">${focus ? highlight(m.body) : esc(m.body)}</span>${featured ? `<div class="inlineInfo"><button data-a="view:${m.key}" title="${esc(m.file)}">${highlight(m.file)}</button><span>${bytes(m.size)}</span>${download(m)}</div>` : attachment(m)}
   ${m.link && !m.body.includes(m.link) ? `<div class="link">${highlight(m.link)}</div>` : ''}</div></div>`
    })
    .join('')
  preview.innerHTML = `<header>${groupIcon(r.chat, 37)}<div class="chatname"><strong title="${esc(r.title)}">${esc(r.title)}</strong><small>${at >= 0 ? 'Result ' + fmt(at + 1) + ' of ' + fmt(total()) : 'Message context'}</small></div><div class="arrows">${page === 1 ? '' : btn('filesHere', 'folder-closed', 'All files in this chat')}${btn('up', 'chevron-up', 'Previous result')}${btn('below', 'chevron-down', 'Next result')}</div>${btn('close', 'x', 'Close context', 'ib', 20)}</header>
 <div class="thread">${messages}</div><button class="returnMatch" data-a="returnMatch" hidden>${icon('map-pin', 15)}Back to match</button>
 <footer>${btn('star', 'bookmark', r.star ? 'Remove bookmark' : 'Bookmark', r.star ? 'ib saved' : 'ib', 20)}${r.locked ? '' : btn('copy', 'copy', 'Copy message', 'ib', 20)}
 ${r.url ? `<a class="primary" href="${esc(r.url)}" target="_blank" rel="noreferrer">${plane}Open in Telegram</a>` : `<button class="primary" data-a="details">${plane}${statusData.mode === 'Demo' ? 'Open in Telegram' : 'Message details'}</button>`}</footer>`
  observeAvatars(preview)
  observeCovers(preview)
  $('[data-a="up"]').disabled = at <= 0
  $('[data-a="below"]').disabled = at === results.length - 1 && !hasMore()
  const thread = $('.thread'),
    focus = $('.target')
  const jump = $('.returnMatch')
  thread.onscroll = () => {
    const y = focus.offsetTop - thread.scrollTop
    jump.hidden = y + focus.offsetHeight > 0 && y < thread.clientHeight
  }
  const day = [...thread.querySelectorAll('.day')].filter((d) => d.offsetTop < focus.offsetTop).at(-1)
  const dayStart = Math.max(0, (day?.offsetTop || 0) - 18)
  thread.scrollTop =
    focus.offsetTop + focus.offsetHeight - dayStart < thread.clientHeight - 30
      ? dayStart
      : focus.offsetTop - Math.max(10, (thread.clientHeight - focus.offsetHeight) / 2)
}
async function step(delta) {
  const at = results.findIndex((r) => r.key === target?.key)
  const next = at < 0 ? 0 : at + delta
  if (next === results.length && hasMore()) await loadMore()
  if (results[next]) return showContext(results[next].key)
}
async function plan(picks) {
  const data = await api('plan', { picks })
  pending = picks
  if (!data.count)
    return modal(
      'No new files',
      'These items are already tracked or unavailable. Retry failed or canceled tasks in Downloads.',
      'queue',
      'View downloads',
    )
  modal(
    'Confirm download',
    `<div class="summary">${icon('folder-down', 30)}<div><strong>${data.count} new file${data.count === 1 ? '' : 's'} · ${bytes(data.size)}</strong><small>${picks.length} selected · ${data.skipped} existing or unavailable</small></div></div>
 <div class="manifest">${data.entries.map((r) => `<div><span>${esc(r.file)}</span><small>${bytes(r.size)}</small></div>`).join('')}${data.count > 50 ? `and ${data.count - 50} more` : ''}</div>
 <p class="hint">Save to</p><code>${esc(statusData.root)}</code>
 <label class="tick"><input id="bychat" type="checkbox" checked>Create a folder for each chat</label>
 <p class="hint">Same names get a numeric suffix.${statusData.mode === 'Demo' ? ' Demo files will be saved to disk.' : ''}</p>`,
    'enqueue',
    'Add to downloads',
  )
}
function drawJobs() {
  const jobs = statusData.jobs
  const buckets = [
    jobs.filter(active),
    ...['Completed', 'Failed', 'Canceled'].map((s) => jobs.filter((j) => j.status === s)),
  ]
  const list = buckets[jobTab],
    scroll = $('#list')?.scrollTop || 0
  main.innerHTML = `<div class="pagehead">${menu()}<h2>Downloads</h2><small>${esc(statusData.root)}</small></div>
 <div class="tabs">${['Active', 'Completed', 'Failed', 'Canceled'].map((v, i) => `<button class="${i === jobTab ? 'active' : ''}" data-a="jobs:${i}">${v}<span>${buckets[i].length}</span></button>`).join('')}</div>
 ${!jobTab && list.length ? `<div class="jobTools"><span>Up to 3 simultaneous downloads</span><button data-a="resume" class="outline">Resume all</button><button data-a="pause" class="outline">Pause all</button></div>` : ''}
 <div id="list">${
   list
     .map((j) => {
       const pct = j.size ? Math.min(100, Math.floor((j.done * 100) / j.size)) : 0
       return `<div class="job">${fileIcon({ ext: j.file.split('.').pop() })}<div><strong>${esc(j.file)}</strong><small>${esc(j.title)} · ${bytes(j.size)} · ${esc(j.status)} ${esc(j.error)}</small>${active(j) ? `<progress value="${pct}" max="100"></progress>` : ''}</div>
  ${active(j) ? `<span>${pct}%</span>${j.status === 'Paused' ? btn('resume:' + j.key, 'play', 'Resume') : btn('pause:' + j.key, 'pause', 'Pause')}${btn('cancel:' + j.key, 'x', 'Cancel download')}` : jobTab === 1 ? btn('folder:' + j.key, 'folder-open', 'Show in folder') : `<button class="outline" data-a="resume:${j.key}">Retry</button>`}</div>`
     })
     .join('') || '<div class="empty">No downloads in this list.</div>'
 }</div>`
  $('#list').scrollTop = scroll
}
async function navigate(next, scope) {
  if (page === 0 && next !== 0)
    lastSearch = { query: { ...query }, key: target?.key, count: results.length, top: $('#list').scrollTop }
  const previous = page
  page = next
  jobTab = 0
  selected.clear()
  if (page === 0 && previous !== 0 && lastSearch && scope === undefined) {
    query = { ...lastSearch.query }
    restoreKey = lastSearch.key
    restoreScroll = lastSearch.top
    restoreCount = lastSearch.count
  } else if (page === 0 && previous === 0) {
    query.chat = scope || ''
  } else {
    const old = query.chat
    query = emptyQuery()
    query.chat = scope ?? (page === 1 ? old || statusData.chats[0]?.id || '' : '')
    if (page === 1) query.tab = 'Files'
  }
  await draw()
}
async function update() {
  statusData = await api('status')
}
async function poll() {
  try {
    const old = statusData
    await update()
    if (old.busy !== statusData.busy || old.chats.length !== statusData.chats.length) {
      drawSide()
      if (!statusData.busy && page !== 2 && !selected.size) await draw()
      if (!statusData.busy && statusData.notice) toast(statusData.notice)
    }
    if (statusData.busy && $('.sync')) $('.sync').textContent = statusData.notice || 'Syncing…'
    if ($('#count')) $('#count').textContent = statusData.jobs.filter(active).length || ''
    if (page === 2 && JSON.stringify(old.jobs) !== JSON.stringify(statusData.jobs)) drawJobs()
  } catch (error) {
    fail(error)
  }
  setTimeout(poll, statusData.busy || statusData.jobs.some(active) ? 1200 : 5000)
}
function hideMenu() {
  side.classList.remove('show')
  $('#shade').hidden = true
}
function resetPage() {
  selected.clear()
  return draw()
}
async function action(event) {
  if (event.target === $('#shade')) {
    hideMenu()
    return
  }
  if (event.target.closest('input,select,label,option')) return
  const el = event.target.closest('[data-a]')
  if (!el) return
  const [a, ...parts] = el.dataset.a.split(':'),
    key = parts.join(':')
  if (a === 'theme') {
    appearance.select(appearance.dark ? 'light' : 'dark')
    return
  }
  if (a === 'menu') {
    side.classList.add('show')
    $('#shade').hidden = false
    return
  }
  hideMenu()
  switch (a) {
    case 'dismiss':
      if ($('#signinForm')) await cancelSignIn(false)
      else dialog.close()
      break
    case 'signin':
      signIn()
      break
    case 'restartSignin':
      await cancelSignIn(true)
      break
    case 'settings':
      openSettings()
      break
    case 'dialogs':
      await syncPicker()
      break
    case 'sync':
      await api('sync', { ids: [...syncSelection], limit: $('#range').value })
      statusData.busy = true
      dialog.close()
      drawSide()
      toast('Sync started')
      break
    case 'stopSync':
      await api('stop-sync')
      dialog.close()
      await update()
      await draw()
      break
    case 'chats':
      modal('Find a chat', '<input id="chatq" placeholder="Chat name" autofocus><div id="chatlist"></div>')
      chatList(false)
      break
    case 'page':
      await navigate(+key)
      break
    case 'chat':
      dialog.close()
      await navigate(page === 1 ? 1 : 0, key)
      break
    case 'list':
    case 'grid':
      grid = a === 'grid'
      updateSwitch()
      layoutList()
      checkScroll()
      break
    case 'top':
      $('#list').scrollTop = 0
      break
    case 'removeFilter': {
      const k = filterKeys()[+key]
      query[k] = emptyFilters()[k]
      await resetPage()
      break
    }
    case 'type':
      if (el.getAttribute('aria-pressed') === 'true') return
      query.ext = Object.values(categories)[Number(key) - 1] || ''
      await resetPage()
      break
    case 'tab':
      if (key === query.tab) return
      if (key !== 'Files' && fileView()) {
        query.ext = ''
        query.min = ''
      }
      query.tab = key
      await resetPage()
      break
    case 'filter':
      filters()
      break
    case 'apply': {
      const form = $('#filters')
      if (!form.reportValidity()) return
      const data = Object.fromEntries(new FormData(form))
      if (data.start && data.end && data.start > data.end)
        throw new Error('End date must be on or after the start date.')
      data.ext = data.ext.replace(/[\s.]/g, '').toLowerCase()
      Object.assign(query, data)
      if (data.ext || data.min) query.tab = 'Files'
      dialog.close()
      await resetPage()
      break
    }
    case 'resetAll':
      query.q = ''
      if (page !== 1) {
        query.chat = ''
        query.tab = 'All'
      }
    case 'reset':
      dialog.close()
      Object.assign(query, emptyFilters())
      await resetPage()
      break
    case 'clear':
      query.q = ''
      await resetPage()
      $('#q').focus()
      break
    case 'split':
      query.q = el.dataset.query
      await resetPage()
      break
    case 'pick':
      await showContext(key)
      break
    case 'up':
      await step(-1)
      break
    case 'below':
      await step(1)
      break
    case 'filesHere':
      await navigate(1, target.chat)
      break
    case 'returnMatch':
      $('.target').scrollIntoView({ block: 'center' })
      break
    case 'showSource': {
      const key = showing.key
      viewer.close()
      await showContext(key)
      break
    }
    case 'close':
      closeContext()
      break
    case 'view':
      openMedia(key, el.closest('#preview') ? neighbors : results)
      break
    case 'zoom':
      toggleZoom()
      break
    case 'exitViewer':
      viewer.close()
      break
    case 'backMedia':
      await moveMedia(-1)
      break
    case 'nextMedia':
      await moveMedia(1)
      break
    case 'retryView':
      openMedia(showing.key, sequence)
      break
    case 'details':
      modal(
        'Message details',
        `<p>${esc(target.title)} · ${date(target)} ${time(target)}</p><p>Message ID ${target.mid}</p><p class="hint">${statusData.mode === 'Demo' ? 'Demo conversations have no Telegram links.' : 'No reliable Telegram link is available for this chat.'}</p>`,
      )
      break
    case 'copy':
      await navigator.clipboard.writeText([target.body, target.file, target.link].filter(Boolean).join('\n'))
      toast('Message copied')
      break
    case 'star': {
      const key = target.key,
        value = !target.star
      await api('star', { key, value })
      restoreScroll = $('#list').scrollTop
      restoreKey = key
      restoreCount = results.length
      await refresh()
      if (small() && results.some((r) => r.key === key)) await showContext(key)
      toast(value ? 'Bookmark saved' : 'Bookmark removed')
      break
    }
    case 'all': {
      const id = requestId
      const { keys } = await api('select', query)
      if (id !== requestId) return
      selected = new Map(keys.map(([key, size, media]) => [key, { size, media }]))
      batch()
      break
    }
    case 'none':
      selected.clear()
      batch()
      break
    case 'locked':
      toast('Saving is restricted by the source.')
      break
    case 'down': {
      if (viewer.open) viewer.close()
      const j = jobFor(key)
      if (j && j.status !== 'Completed') {
        await navigate(2)
        jobTab = j.status === 'Failed' ? 2 : j.status === 'Canceled' ? 3 : 0
        drawJobs()
        break
      }
      const r = [...results, ...neighbors].find((r) => r.key === key)
      await plan([[key, r.media]])
      break
    }
    case 'batch':
      await plan([...selected].map(([k, v]) => [k, v.media]))
      break
    case 'enqueue': {
      const added = await api('enqueue', { picks: pending, group: $('#bychat').checked })
      toast(added.count + ' added to downloads')
      dialog.close()
      await update()
      await navigate(2)
      break
    }
    case 'queue':
      dialog.close()
      await navigate(2)
      break
    case 'jobs':
      jobTab = +key
      drawJobs()
      break
    case 'folder':
      toast((await api('folder', { key })).path)
      break
    case 'pause':
    case 'resume':
    case 'cancel':
      await api('control', { action: a, key })
      await update()
      if (a === 'resume') jobTab = 0
      drawJobs()
      break
  }
}
document.addEventListener('click', (e) => action(e).catch(fail))
document.addEventListener('input', (e) => {
  const el = e.target
  if (el.id === 'chatq' || el.id === 'syncq') chatList(el.id === 'syncq', el.value)
  if (el.id === 'q' && !e.isComposing) {
    clearTimeout(debounce)
    requestId++
    contextId++
    query.q = el.value
    selected.clear()
    debounce = setTimeout(() => refresh().catch(fail), 180)
  }
})
document.addEventListener('change', (e) => {
  const el = e.target
  if (el.name === 'appearance') appearance.select(el.value)
  if (el.id === 'sort') {
    query.sort = el.value
    refresh().catch(fail)
  }
  if (el.id === 'scope') {
    query.chat = el.value
    resetPage().catch(fail)
  }
  if (el.dataset.sync) el.checked ? syncSelection.add(el.dataset.sync) : syncSelection.delete(el.dataset.sync)
  if (el.id === 'loadedcheck' || el.dataset.pick) {
    for (const r of results)
      if (!r.locked && (!el.dataset.pick || el.dataset.pick === r.key)) {
        if (el.checked) selected.set(r.key, r)
        else selected.delete(r.key)
      }
    batch()
  }
})
document.addEventListener('keydown', (e) => {
  if (dialog.open || viewer.open || e.isComposing) return
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    if (small() || page === 1) closeContext()
    if (page === 2)
      navigate(0)
        .then(() => $('#q').select())
        .catch(fail)
    else $('#q').select()
    return
  }
  if (e.key === 'Escape') {
    if (side.classList.contains('show')) hideMenu()
    else closeContext()
    return
  }
  if (e.target.id === 'q' && e.key === 'Enter') {
    clearTimeout(debounce)
    refresh().catch(fail)
    e.target.blur()
    return
  }
  if (e.target.closest('input,select,option') || page === 2) return
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    step(e.key === 'ArrowDown' ? 1 : -1).catch(fail)
  }
  if (e.key === 'Enter' && e.target.matches('article,.tr')) e.target.click()
})
matchMedia('(max-width:1100px)').addEventListener('change', (e) => {
  if (e.matches) closeContext()
})
async function start() {
  await update()
  if (statusData.mode === 'Demo') query.q = 'Kyoto'
  await draw()
  setTimeout(poll, 1500)
}
start().catch((e) => {
  main.innerHTML = `<div class="empty"><strong>TeleFind could not start</strong>${esc(e.message)}<p>Start the local server with <code>uv run python -m app</code>.</p></div>`
})
