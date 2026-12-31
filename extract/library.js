// Service worker. Only public reader preferences are shared with an approved
// top-level translator. Key transfers are separate, explicit popup actions.
const fields = ['mtV2Library', 'mtV2Read', 'mtV2History', 'mtPinnedSources', 'mtPinnedMeta',
  'mtV2Lang', 'mtV2Status', 'mtV2Sort', 'mtV2Order', 'mt.ui', 'mt.target', 'mt.targetDir', 'mt.promptStyle']
const ready = chrome.storage.local.setAccessLevel({ accessLevel: 'TRUSTED_CONTEXTS' })
const scope = 'readerLibraryV1'
let queue = Promise.resolve()

async function library(msg, sender) {
  await ready
  const popup = sender.url === chrome.runtime.getURL('popup.html') && !sender.tab
  if (!popup && (!sender.tab || sender.frameId !== 0 || sender.origin !== msg.origin)) return null
  const u = new URL(msg.origin)
  if (u.origin !== msg.origin || !(u.protocol === 'https:' ||
      (u.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(u.hostname)))) return null
  const state = (await chrome.storage.local.get(scope))[scope] || { sites: [], data: {}, rev: 0 }
  const linked = state.sites.includes(u.origin)
  const write = () => chrome.storage.local.set({ [scope]: state })
  if (popup) {
    if (msg.op === 'info') return { linked, exists: !!state.rev, fields }
    if (msg.op === 'forget') {
      await chrome.storage.local.remove(scope)
      return { ok: true }
    }
    if (msg.op === 'unlink') {
      state.sites = state.sites.filter(x => x !== u.origin)
      await write()
      return { ok: true }
    }
    if (msg.op === 'load' && !state.rev) return null
    if (!linked && ['save', 'load'].includes(msg.op)) state.sites.push(u.origin)
    if (msg.op === 'load') {
      await write()
      return { data: state.data, rev: state.rev }
    }
  }
  // Only the isolated content script can request this after the user
  // confirms. Opening a translator never grants persistent write access.
  if (!popup && msg.op === 'offer') return { exists: !!state.rev, linked, rev: state.rev }
  if (!popup && msg.op === 'restoreOnce' && state.rev && msg.rev === state.rev) {
    return { fields, data: state.data, rev: state.rev }
  }
  if (!linked && !popup) return null
  if (msg.op === 'read') return { fields, data: state.data, rev: state.rev }
  if (msg.op === 'update' || (popup && msg.op === 'save')) {
    if (!popup && msg.rev !== state.rev) return { stale: true }
    const data = {}
    for (const k of fields) {
      const val = msg.data?.[k]
      if (typeof val === 'string') data[k] = val
    }
    if (!Object.keys(data).length || JSON.stringify(data).length > 3500000) return null
    state.data = msg.op === 'save' ? data : { ...state.data, ...data }
    state.rev++
    await write()
    return { rev: state.rev }
  }
  return null
}
chrome.runtime.onMessage.addListener((msg, sender, respond) => {
  if (msg?.type !== 'MT_LIBRARY') return
  queue = queue.then(() => library(msg, sender)).then(respond, () => respond(null))
  return true
})
