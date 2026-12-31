;(() => {
  const el = id => document.getElementById(id)
  // Only the extension popup accesses this store. The device key is non-exportable.
  async function vault(mode, value) {
    const db = await new Promise((resolve, reject) => {
      const req = indexedDB.open('mtTranslation', 1)
      req.onupgradeneeded = () => req.result.createObjectStore('local')
      req.onerror = () => reject(req.error)
      req.onsuccess = () => resolve(req.result)
    })
    try {
      let record
      if (mode === 'save') {
        const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt','decrypt'])
        const iv = crypto.getRandomValues(new Uint8Array(12))
        const data = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(value))
        record = { key, iv, data }
      }
      const result = await new Promise((resolve, reject) => {
        const tx = db.transaction('local', mode === 'load' ? 'readonly' : 'readwrite')
        const store = tx.objectStore('local')
        const req = mode === 'save' ? store.put(record, 'key') : mode === 'load' ? store.get('key') : store.clear()
        tx.oncomplete = () => resolve(req.result)
        tx.onabort = () => reject(tx.error)
      })
      if (mode === 'load' && result) {
        const bytes = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: result.iv }, result.key, result.data)
        return new TextDecoder().decode(bytes)
      }
    } finally { db.close() }
  }
  // Executed in the extension's isolated world, bound to the exact document
  // inspected when the popup opened. Never copy a session ID or entire form.
  function transfer(op, origin, fields, data) {
    if (location.origin !== origin || !isSecureContext || self !== top ||
        !['manga_api_keys','manga_inp_path','mt_source_mount'].every(id => document.getElementById(id))) return null
    if (op === 'check') return true
    if (op === 'save') return Object.fromEntries(fields.map(k => [k,localStorage.getItem(k)]))
    if (op === 'load') {
      for (const k of fields) if (typeof data[k] === 'string') localStorage.setItem(k, data[k])
    } else if (op === 'saveKey') {
      const form = JSON.parse(localStorage.getItem('manga_autotranslate_form_v2') || '{}') || {}
      const k = JSON.parse(localStorage.getItem('manga_keys_v1') || '{}')?.k || ''
      return { k, prov:form.prov || '' }
    } else if (op === 'loadKey') {
      const { k, prov } = data, ts = Date.now()
      const name = 'manga_autotranslate_form_v2'
      const form = JSON.parse(localStorage.getItem(name) || '{}') || {}
      if (prov && form.prov && form.prov !== prov) return false
      if (prov) form.prov = prov
      localStorage.setItem('manga_keys_v1', JSON.stringify({ k, ts }))
      localStorage.setItem(name, JSON.stringify({ ...form, keys:k, ts }))
    }
    if (op === 'reload') setTimeout(() => location.reload(), 100)
    return true
  }
  async function show() {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
    const origin = new URL(tab.url).origin
    const target = { tabId:tab.id, frameIds:[0] }
    const run = async (op, fields = [], data = null) => {
      const [r] = await chrome.scripting.executeScript({ target, func:transfer, args:[op, origin, fields, data] })
      if (r?.result == null) throw Error()
      return r
    }
    const { documentId } = await run('check')
    if (!documentId) return
    delete target.frameIds
    target.documentIds = [documentId]
    const send = (op, data) => chrome.runtime.sendMessage({ type:'MT_LIBRARY', op, origin, data })
    const info = await send('info')
    if (!info) return
    el('shelf').hidden = false
    el('origin').textContent = origin
    el('info').textContent = info.linked ? 'متصل به کتابخانهٔ محلی' : 'فقط مترجم‌های مورد اعتمادتان را متصل کنید.'
    el('loadData').disabled = !info.exists
    el('unlink').disabled = !info.linked
    function bind(id, fn) {
      el(id).onclick = async () => {
        try {
          el(id).disabled = true
          el('feedback').textContent = await fn() || ''
        } catch { el('feedback').textContent = 'عملیات انجام نشد. صفحه و فضای ذخیره‌سازی را بررسی کنید.' }
        finally { el(id).disabled = false }
      }
    }
    const label = on => { el('localMetadata').textContent = on ? 'خاموش کردن مرور محلی منابع' : 'مرور منابع با اینترنت این دستگاه' }
    const [status] = await chrome.scripting.executeScript({ target, func:() => !!globalThis.mtStopMetadata })
    let enabled = status.result
    label(enabled)
    bind('localMetadata', async () => {
      if (enabled) {
        await chrome.scripting.executeScript({target,func:()=>{
          globalThis.mtMetadataDisabled = true
          globalThis.mtStopMetadata?.()
        }})
        enabled = false
        label(false)
        return 'تا زمان بارگذاری دوبارهٔ صفحه غیرفعال شد.'
      }
      const [injected] = await chrome.scripting.executeScript({ target, files:['source-parser.js','metadata.js'] })
      if (typeof injected.result !== 'boolean') throw Error()
      enabled = injected.result
      label(enabled)
      return enabled ? 'فعال شد. منابع را دوباره باز کنید.' : 'غیرفعال شد.'
    })
    bind('saveData', async () => {
      if (info.exists && !confirm('نسخهٔ محلی با داده‌های این صفحه جایگزین شود؟')) return
      const { result } = await run('save', info.fields)
      if (!(await send('save', result))?.rev) return 'داده‌ای ذخیره نشد.'
      await run('reload')
      return 'ذخیره شد.'
    })
    bind('loadData', async () => {
      if (!confirm('داده‌های کتابخانه در این سایت جایگزین و صفحه تازه شود؟\n'+origin)) return
      const result = await send('load')
      if (!result?.data) throw Error()
      await run('load', info.fields, result.data)
      await run('reload')
      return 'بازیابی شد.'
    })
    bind('saveKey', async () => {
      if (!confirm('کلید ترجمهٔ ذخیره‌شده در این سایت در افزونه ذخیره و جایگزین شود؟\n'+origin)) return
      const { result } = await run('saveKey')
      if (typeof result.k !== 'string' || !result.k.trim()) return 'کلید ذخیره‌شده‌ای در این مترجم نیست.'
      await vault('save', JSON.stringify(result))
      return 'کلید روی این دستگاه ذخیره شد.'
    })
    bind('loadKey', async () => {
      if (!confirm('این سایت و سرور مترجم به کلید ترجمه دسترسی خواهند داشت. ادامه می‌دهید؟\n'+origin)) return
      const key = await vault('load')
      if (!key) return 'ابتدا کلید را ذخیره کنید.'
      if (!(await run('loadKey', [], JSON.parse(key))).result) return 'اول سرویس ترجمهٔ یکسان را در هر دو صفحه انتخاب کنید.'
      await run('reload')
      return 'کلید منتقل شد.'
    })
    bind('unlink', async () => {
      await send('unlink')
      el('info').textContent = 'اتصال قطع شد.'
    })
    bind('forget', async () => {
      if (!confirm('داده‌ها و کلید ذخیره‌شده در افزونه حذف شوند؟ نسخهٔ سایت‌ها باقی می‌ماند.')) return
      await vault('clear')
      await send('forget')
      window.close()
    })
  }
  show().catch(() => {})
})()
