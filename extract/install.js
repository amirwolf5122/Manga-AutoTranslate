// Existing tabs don't get declarative content scripts on first install.
// Resume only an explicit, recent setup request on a hosted translator.
// Don't reload the page, start recording, or grant access to library data.
chrome.runtime.onInstalled.addListener(async ({reason}) => {
  if (reason !== 'install' && reason !== 'update') return
  let tabs
  try {
    tabs = await chrome.tabs.query({url: 'https://*.gradio.live/*', discarded: false})
  } catch { return }
  for (const tab of tabs) {
    if (!Number.isInteger(tab.id)) continue
    try {
      const [check] = await chrome.scripting.executeScript({
        target: {tabId: tab.id},
        func: () => {
          const mount = document.getElementById('mt_source_mount')
          const when = Number(mount?.getAttribute('data-mt-addon-request'))
          const age = Date.now() - when
          return when > 0 && age >= 0 && age < 15 * 60 * 1000 &&
            !!document.getElementById('manga_inp_path')
        }
      })
      // Target the same document even if navigation started during the check.
      if (check?.result !== true || !check.documentId) continue
      await chrome.scripting.executeScript({
        target: {tabId: tab.id, documentIds: [check.documentId]},
        files: ['library-page.js']
      })
    } catch { /* A closed or restricted tab can connect on its next load. */ }
  }
})
