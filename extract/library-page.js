;(() => {
  if (self !== top || !isSecureContext || globalThis.mtLibraryPageActive) return
  globalThis.mtLibraryPageActive = true
  const origin = location.origin
  const send = (op, args = {}) => chrome.runtime.sendMessage({ type: 'MT_LIBRARY', origin, op, ...args })
  let timer, observer
  const isTranslator = () => ['manga_api_keys', 'manga_inp_path', 'mt_source_mount']
    .every(id => document.getElementById(id))
  async function connect() {
    const offer = await send('offer')
    if (!offer?.exists || !isTranslator()) return
    const marker = 'mtLibraryRestoring'
    const reloading = sessionStorage.getItem(marker) === String(offer.rev)
    sessionStorage.removeItem(marker)
    // No page-controlled flag may authorize an import. A reload only
    // resumes synchronization for previously popup-linked origins.
    if (reloading && !offer.linked) return
    if (!reloading) {
      if (document.hidden) {
        await new Promise(resolve => document.addEventListener('visibilitychange', resolve, { once: true }))
      }
      const fa = (localStorage.getItem('mt.ui') || navigator.language || '').startsWith('fa')
      const question = fa
        ? 'نشانک‌ها، سابقهٔ خواندن و تنظیمات افزونه در این مترجم جایگزین شوند؟ کلیدها منتقل نمی‌شوند.'
        : 'Replace bookmarks, reading history and preferences on this translator with your extension data? API keys stay private.'
      if (!isTranslator() || document.hidden || !confirm('Manga AutoExtract\n' + origin + '\n\n' + question)) return
    }
    const info = await send(reloading ? 'read' : 'restoreOnce', { rev: offer.rev })
    if (!info || info.rev !== offer.rev || !isTranslator()) return
    let { fields, rev, data } = info
    let changed = false
    if (!reloading) for (const k of fields) {
      if (typeof data[k] === 'string' && data[k] !== localStorage.getItem(k)) {
        localStorage.setItem(k, data[k])
        changed = true
      }
    }
    if (changed) {
      sessionStorage.setItem(marker, String(rev))
      location.reload()
      return
    }
    if (!offer.linked) return
    const read = () => Object.fromEntries(fields.map(k => [k, localStorage.getItem(k)]))
    let last = read(), pending = false, stopped = false
    async function flush() {
      if (stopped || pending) return
      const current = read()
      const delta = Object.fromEntries(fields.filter(k => current[k] !== null && current[k] !== last[k])
        .map(k => [k, current[k]]))
      if (!Object.keys(delta).length) return
      pending = true
      try {
        const result = await send('update', { rev, data: delta })
        if (!result?.rev) {
          // Another tab has a newer snapshot. Never overwrite it from stale state.
          stopped = true
          clearInterval(timer)
          return
        }
        rev = result.rev
        last = current
      } catch { clearInterval(timer) } finally { pending = false }
    }
    timer = setInterval(flush, 2400)
    addEventListener('pagehide', flush)
    document.addEventListener('visibilitychange', flush)
  }
  function attachSources(mount) {
    mount.setAttribute('data-mt-local-available', '1')
    mount.removeAttribute?.('data-mt-addon-request')
    mount.dispatchEvent(new Event('mtAddonDetected', { bubbles: true }))
    mount.dispatchEvent(new Event('mtLocalChange'))
    // Connect only for this translator document on a real Sources gesture.
    // No sync, key access or import permissions are implied.
    let connecting = false
    mount.addEventListener('click', async e => {
      if (!e.isTrusted || connecting || globalThis.mtMetadataDisabled || globalThis.mtStopMetadata || !mount.isConnected) return
      const root = mount.shadowRoot
      if (!root) return
      const path = e.composedPath()
      const trigger = ['start','gateAccept','mtConnectDevice'].map(id=>root.getElementById(id))
        .find(node=>node && path.includes(node))
      if (!trigger) return
      connecting = true
      mount.setAttribute('data-mt-connecting','1')
      try {
        const ok = await chrome.runtime.sendMessage({type:'MT_CONNECT_DEVICE'})
        if (!ok) throw Error()
      } catch {
        mount.removeAttribute('data-mt-local-sources')
      } finally {
        connecting = false
        mount.removeAttribute('data-mt-connecting')
        mount.dispatchEvent(new Event('mtLocalReady'))
      }
    }, true)
  }
  let attached, offered = false
  function detect() {
    // Gradio may not mount the API key field for free providers.
    const mount = document.getElementById('mt_source_mount')
    if (attached !== mount && mount && document.getElementById('manga_inp_path')) {
      globalThis.mtStopMetadata?.()
      attached = mount
      attachSources(mount)
    }
    if (offered || !isTranslator()) return
    offered = true
    connect().catch(() => {})
  }
  // Recording and the popup may both be idle. Gradio may mount late.
  observer = new MutationObserver(detect)
  observer.observe(document.documentElement, { childList: true, subtree: true })
  detect()
})()
