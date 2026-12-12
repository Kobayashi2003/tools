const viewer = document.querySelector('#viewer')
const categories = {
  Photos: 'jpg,jpeg,png,webp,avif,gif',
  Videos: 'mp4,m4v,mov,webm,mkv,ogv',
  Documents: 'pdf,txt,doc,docx,xls,xlsx,ppt,pptx,md,csv,epub',
  Archives: 'zip,rar,7z,tar,gz,bz2',
}
const mediaTypes = new Map()
for (const [name, kind] of [
  ['Photos', 'image'],
  ['Videos', 'video'],
])
  for (const ext of categories[name].split(',')) mediaTypes.set(ext, kind)
const kindOf = (r) => r && !r.locked && r.size && statusData.mode !== 'Offline' && mediaTypes.get(r.ext)
const mediaPath = (r) => 'media/' + encodeURIComponent(r.key) + '/' + encodeURIComponent(r.media)
function cover(r) {
  const video = kindOf(r) === 'video'
  return `<button class="cover ${video ? 'movie' : 'still'}" data-a="view:${r.key}" aria-label="${video ? 'Play video' : 'View photo'}" title="${video ? 'Play video' : 'View photo'}"><img alt="" data-thumb="${r.key}" hidden><span>${icon(video ? 'play' : 'image', 20)}</span></button>`
}

// Request only stripped previews for visible rows. Keep a small in-memory working set.
const thumbs = new Map(),
  visibleCovers = new Set()
let thumbTimer,
  fetching = false
const observer = new IntersectionObserver((entries) => {
  for (const { target, isIntersecting } of entries) {
    if (isIntersecting) visibleCovers.add(target.firstElementChild)
    else visibleCovers.delete(target.firstElementChild)
  }
  clearTimeout(thumbTimer)
  thumbTimer = setTimeout(fetchThumbs, 180)
})
function observeCovers(root) {
  for (const img of root.querySelectorAll('[data-thumb]:not([data-bound])')) {
    img.dataset.bound = '1'
    if (statusData.mode === 'Demo') displayThumb(img, 'assets/kyoto.jpg')
    else observer.observe(img.parentElement)
  }
  for (const img of visibleCovers) if (!img.isConnected) visibleCovers.delete(img)
}
function displayThumb(img, src) {
  if (src) {
    img.src = src
    img.hidden = false
  }
  observer.unobserve(img.parentElement)
  visibleCovers.delete(img)
}
async function fetchThumbs() {
  if (fetching) return
  const keys = new Set()
  for (const img of visibleCovers) {
    const key = img.dataset.thumb
    if (!img.isConnected) visibleCovers.delete(img)
    else if (thumbs.has(key)) displayThumb(img, thumbs.get(key))
    else if (keys.size < 40) keys.add(key)
  }
  if (!keys.size) return
  fetching = true
  try {
    const data = await api('thumbnails', { keys: [...keys] })
    for (const key of keys) {
      thumbs.set(key, data[key] ? 'data:image/jpeg;base64,' + data[key] : '')
      if (thumbs.size > 240) thumbs.delete(thumbs.keys().next().value)
    }
  } catch {
    for (const img of visibleCovers) if (keys.has(img.dataset.thumb)) displayThumb(img, '')
  } finally {
    fetching = false
    if (visibleCovers.size) thumbTimer = setTimeout(fetchThumbs, 100)
  }
}

let showing, sequence
function releaseMedia() {
  const v = viewer.querySelector('video')
  if (v) {
    v.pause()
    v.removeAttribute('src')
    v.load()
  }
  viewer.replaceChildren()
}
function openMedia(key, items) {
  const item = items.find((x) => x.key === key)
  if (!kindOf(item)) return
  releaseMedia()
  sequence = items
  showing = item
  const video = kindOf(item) === 'video',
    gallery = sequence.filter(kindOf),
    index = gallery.indexOf(item)
  viewer.innerHTML = `<header><div><strong>${esc(item.file)}</strong><small>${bytes(item.size)} · ${date(item)} · ${time(item)}</small></div>
 ${items === results ? btn('showSource', 'message-circle', 'Show message') : ''}${video ? '' : btn('zoom', 'zoom-in', 'Toggle zoom')}${download(item)}${btn('exitViewer', 'x', 'Close viewer', 'ib', 22)}</header>
 <div class="stage">${video ? '<video controls playsinline preload="auto"></video>' : '<img data-a="zoom" alt="">'}</div>
 <div class="loading" role="status">Loading ${video ? 'video' : 'photo'}…</div>
 <footer>${btn('backMedia', 'chevron-left', 'Previous media')}<span>${index + 1} / ${gallery.length}</span>${btn('nextMedia', 'chevron-right', 'Next media')}</footer>`
  viewer.querySelector('[data-a="backMedia"]').disabled = index === 0
  viewer.querySelector('[data-a="nextMedia"]').disabled =
    index === gallery.length - 1 && !(items === results && hasMore())
  if (!viewer.open) viewer.showModal()
  viewer.querySelector('[data-a="exitViewer"]').focus()
  const status = viewer.querySelector('.loading'),
    el = viewer.querySelector('img,video')
  const ready = () => {
    if (!el.error) status.hidden = true
  }
  el.addEventListener('error', () => {
    if (!el.isConnected) return
    el.hidden = true
    status.hidden = false
    status.className = 'unavailable'
    status.innerHTML = `Preview unavailable. Retry or download the file to open it locally.<button class="outline" data-a="retryView">${icon('refresh-cw', 16)}Retry</button>`
  })
  if (video) {
    el.onloadeddata = ready
    el.onplaying = ready
    el.oncanplay = ready
    el.onseeked = ready
    el.onwaiting = () => {
      if (!el.error) status.hidden = false
    }
  } else {
    el.alt = item.file
    el.onload = ready
  }
  el.src = mediaPath(item)
  if (video) el.play().catch(() => {})
}
async function moveMedia(delta) {
  const from = showing
  const previousLimit = sequence.length
  let next = sequence.indexOf(from) + delta
  while (next >= 0) {
    if (next >= sequence.length) {
      if (sequence !== results || !hasMore() || sequence.length > previousLimit) break
      await loadMore()
      if (!viewer.open || showing !== from || next >= sequence.length) break
    }
    if (kindOf(sequence[next])) return openMedia(sequence[next].key, sequence)
    next += delta
  }
  if (viewer.open && showing === from && delta > 0) {
    viewer.querySelector('[data-a="nextMedia"]').disabled = true
    viewer.querySelector('footer span').textContent = 'No more media in these results'
  }
}
function toggleZoom() {
  const stage = viewer.querySelector('.stage')
  const zoom = stage.classList.toggle('zoom')
  viewer.querySelector('[data-a="zoom"]').innerHTML = icon(zoom ? 'zoom-out' : 'zoom-in')
  if (zoom) {
    stage.scrollLeft = (stage.scrollWidth - stage.clientWidth) / 2
    stage.scrollTop = (stage.scrollHeight - stage.clientHeight) / 2
  }
}
viewer.addEventListener('close', () => {
  releaseMedia()
  showing = sequence = null
})
viewer.addEventListener('keydown', (e) => {
  if (e.target.matches('video')) return
  if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
    e.preventDefault()
    moveMedia(e.key === 'ArrowRight' ? 1 : -1).catch(fail)
  }
})
viewer.addEventListener('click', (e) => {
  if (e.target === viewer || e.target.classList.contains('stage')) viewer.close()
})
