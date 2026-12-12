// Resolve the theme before the stylesheet loads so reloads start with the right canvas.
const appearance = (() => {
  const storageKey = 'telefind.appearance'
  const system = matchMedia('(prefers-color-scheme: dark)')
  const choices = ['system', 'light', 'dark']
  let preference = 'system'

  function apply(value) {
    preference = choices.includes(value) ? value : 'system'
    const dark = preference === 'system' ? system.matches : preference === 'dark'
    const root = document.documentElement
    if (root.dataset.theme) {
      root.classList.add('themeChange')
      requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove('themeChange')))
    }
    root.dataset.theme = dark ? 'dark' : 'light'
    document.dispatchEvent(new Event('appearancechange'))
  }

  function select(value) {
    apply(value)
    try {
      localStorage.setItem(storageKey, preference)
    } catch {
      // Storage may be disabled. The chosen theme still works in this tab.
    }
  }

  try {
    apply(localStorage.getItem(storageKey))
  } catch {
    apply('system')
  }
  system.addEventListener('change', () => {
    if (preference === 'system') apply(preference)
  })
  window.addEventListener('storage', (event) => {
    if (event.key === storageKey || event.key === null) apply(event.newValue)
  })
  return {
    select,
    choices,
    get preference() {
      return preference
    },
    get dark() {
      return document.documentElement.dataset.theme === 'dark'
    },
  }
})()
