// Only the built-in adapters below may read through the extension. Never
// accept destinations supplied by an online extension index or a WebView.
const hosts = new Set(['api.mangadex.org', 'mangadex.org', 'mangapill.com', 'comix.li',
  'mangafire.to', 'weebcentral.com', 'asurascans.com', 'xcomic.me', 'www.mgeko.cc',
  'asmotoon.com', 'asterscans.com', 'assortedscans.com', '1manga.co', 'achymanga.online', 'aethonwebcomics.com',
  'drakecomic.net', 'kaynscans.com', 'www.anzmanga25.com',
  'flamecomics.xyz', 'demonicscans.org', 'hivetoons.org', 'www.mangagoku.com',
  'www.saiyanmanga.com', 'www.mangaread.org', 'manhuaus.com', 'manhuatop.org',
  'manhuaplus.com', 'manhwareads.com', 'manhwatop.com', 'manhwaus.net',
  'rizzfables.com', 'manhwaz.cc', 'vortexscans.org', 'www.webtoon.xyz',
  'www.webtoons.com'])
let active = 0

async function readMetadata(raw) {
  const u = new URL(raw)
  if (u.protocol !== 'https:' || !hosts.has(u.hostname) || u.port || u.username ||
      u.password || raw.length > 3072 || active >= 10) throw Error()
  active++
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 15000)
  try {
    const r = await fetch(u.href, {
      headers:u.hostname==='weebcentral.com'?{'HX-Request':'true'}:{},
      credentials:'omit', referrerPolicy:'no-referrer', redirect:'error', cache:'no-cache',
      signal:controller.signal
    })
    if (!r.ok || !/^(?:text\/(?:plain|html)|application\/(?:json|xhtml\+xml))\b/i.test(r.headers.get('content-type'))) throw Error()
    const reader = r.body.getReader(), decoder = new TextDecoder()
    let body = '', bytes = 0
    for (;;) {
      const chunk = await reader.read()
      if (chunk.done) return {body:body+decoder.decode()}
      bytes += chunk.value.byteLength
      if (bytes > 6*1024*1024) { await reader.cancel(); throw Error() }
      body += decoder.decode(chunk.value, {stream:true})
    }
  } finally {
    clearTimeout(timer)
    active--
  }
}
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (sender.id !== chrome.runtime.id || !sender.tab || sender.frameId !== 0) return
  if (msg?.type === 'MT_CONNECT_DEVICE') {
    if (!sender.documentId || !sender.url?.startsWith('https://')) return
    chrome.scripting.executeScript({
      target:{tabId:sender.tab.id,documentIds:[sender.documentId]}, files:['source-parser.js','metadata.js']
    }).then(results=>reply(results[0]?.result===true),()=>reply(false))
    return true
  }
  if (msg?.type !== 'MT_METADATA') return
  readMetadata(msg.url).then(reply, () => reply({}))
  return true
})
