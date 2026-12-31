// Injected in the isolated world on opening Sources, for this document only.
// The translator receives parsed public metadata, never a cross-origin response.
;(() => {
  const mount = document.getElementById('mt_source_mount')
  if (self !== top || !mount || !isSecureContext) return null
  delete globalThis.mtMetadataDisabled
  const flag = 'data-mt-local-sources'
  if (globalThis.mtStopMetadata) {
    return true
  }
  const origin = location.origin
  let active = true
  const allowed = new Set(['browse', 'cover', 'brief', 'chapters'])
  async function handle(e) {
    if (e.source !== window || e.origin !== origin || e.data?.type !== 'mtLocalMetadata') return
    const port = e.ports[0], req = e.data.request
    if (!port) return
    try {
      if (!active || !mount.isConnected || !allowed.has(req?.op)) throw Error()
      const row = mtPublicRows.find(x => x[3] === req.source)
      if (!row || JSON.stringify(req).length > 8192) throw Error()
      if (req.op !== 'browse') {
        const u = new URL(req.manga_url)
        const homepage = ['drakecomic.net', 'kaynscans.com'].includes(u.hostname) && u.search === '?ref=homepage_latest'
        const reader = u.hostname === 'assortedscans.com' && /^\/reader\/[^/]+\/?$/.test(u.pathname)
        const webtoon = u.hostname === 'www.webtoons.com' && /^\/en\/[\w-]+\/[\w-]+\/list$/.test(u.pathname) && /^\?title_no=\d+$/.test(u.search)
        const asmo = u.hostname === 'asmotoon.com' && /^\/[a-zA-Z0-9_-]+\/?$/.test(u.pathname)
        if (!webtoon && ((!asmo && !reader && !/^\/(?:mangas?|comics?|title|series|manhwa|manhua|read|webtoons?|webcomics?)\//i.test(u.pathname)) || (u.search && !homepage))) throw Error()
      }
      const result = await sourceMetadata(req, [row], async url => {
        if (!active) throw Error()
        const res = await chrome.runtime.sendMessage({ type:'MT_METADATA', url })
        if (!res?.body) throw Error()
        return res.body
      })
      if (active) port.postMessage({ok:true,result})
    } catch {
      port.postMessage({ok:false})
    } finally {
      port.close()
    }
  }
  globalThis.mtStopMetadata = () => {
    active = false
    removeEventListener('message', handle)
    mount.removeAttribute(flag)
    delete globalThis.mtStopMetadata
    mount.dispatchEvent(new Event('mtLocalChange'))
  }
  addEventListener('message', handle)
  mount.setAttribute(flag, '1')
  mount.dispatchEvent(new Event('mtLocalChange'))
  return true
})()
