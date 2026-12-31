(function () {
  'use strict'
  if (window.__mtHook) return
  window.__mtHook = 1

  const net = []
  const netSeen = new Set()
  const blobs = new Map()
  const canvasHashes = new Set()
  const canvasPending = new WeakSet()
  let blobBytes = 0

  // Capture native un-tampered methods before site protection scripts (e.g. Bilibili) overwrite them
  const _nativeCreateObjectURL = URL.createObjectURL.bind(URL)
  const _nativeToDataURL = HTMLCanvasElement.prototype.toDataURL
  const _nativeToBlob = HTMLCanvasElement.prototype.toBlob
  const _nativeGetImageData = CanvasRenderingContext2D.prototype.getImageData
  const _nativeDrawImage = CanvasRenderingContext2D.prototype.drawImage

  let _cleanWin = null
  function getCleanWin() {
    try {
      if (_cleanWin && _cleanWin.HTMLCanvasElement) return _cleanWin
    } catch (err) {}
    try {
      const parent = document.head || document.documentElement || document.body
      if (!parent) return null
      const ifr = document.createElement('iframe')
      ifr.style.cssText = 'position:fixed;left:-9999px;top:-9999px;width:1px;height:1px;opacity:0;pointer-events:none'
      ifr.setAttribute('aria-hidden', 'true')
      parent.appendChild(ifr)
      if (ifr.contentWindow && ifr.contentWindow.HTMLCanvasElement) {
        _cleanWin = ifr.contentWindow
        return _cleanWin
      }
      ifr.remove()
    } catch (err) {}
    return null
  }

  function cleanCreateObjectURL(b) {
    try {
      if (URL.createObjectURL && URL.createObjectURL.toString().indexOf('[native code]') >= 0) {
        return URL.createObjectURL(b)
      }
    } catch (err) {}
    try {
      const cw = getCleanWin()
      if (cw && cw.URL && cw.URL.createObjectURL) return cw.URL.createObjectURL(b)
    } catch (err) {}
    return _nativeCreateObjectURL(b)
  }

  function cleanDrawImage(ctx, ...args) {
    try {
      const cw = getCleanWin()
      if (cw && cw.CanvasRenderingContext2D) {
        return cw.CanvasRenderingContext2D.prototype.drawImage.apply(ctx, args)
      }
    } catch (err) {}
    return _nativeDrawImage.apply(ctx, args)
  }

  function cleanGetImageData(ctx, sx, sy, sw, sh) {
    try {
      const cw = getCleanWin()
      if (cw && cw.CanvasRenderingContext2D) {
        return cw.CanvasRenderingContext2D.prototype.getImageData.call(ctx, sx, sy, sw, sh)
      }
    } catch (err) {}
    return _nativeGetImageData.call(ctx, sx, sy, sw, sh)
  }

  function cleanToDataURL(cv, type, quality) {
    try {
      const cw = getCleanWin()
      if (cw && cw.HTMLCanvasElement) {
        return cw.HTMLCanvasElement.prototype.toDataURL.call(cv, type, quality)
      }
    } catch (err) {}
    return _nativeToDataURL.call(cv, type, quality)
  }

  function cleanToBlob(cv, cb, type, quality) {
    try {
      const cw = getCleanWin()
      if (cw && cw.HTMLCanvasElement) {
        return cw.HTMLCanvasElement.prototype.toBlob.call(cv, cb, type, quality)
      }
    } catch (err) {}
    return _nativeToBlob.call(cv, cb, type, quality)
  }

  function clean(u) {
    try { return String(u).split('#')[0] } catch (err) { return '' }
  }

  function pushNet(u) {
    try {
      if (!u) return
      const s = clean(u)
      if (!/^https?:/i.test(s)) return
      if (netSeen.has(s)) return
      netSeen.add(s)
      net.push(s)
      while (net.length > 600) {
        const old = net.shift()
        netSeen.delete(old)
      }
    } catch (err) {}
  }

  function pushBlob(url, blob, mimeHint) {
    try {
      const k = clean(url)
      if (!k || blobs.has(k)) return
      const t = mimeHint || blob.type || ''
      blobs.set(k, { blob: blob, type: t, size: blob.size || 0 })
      blobBytes += blob.size || 0
      while (blobBytes > 240000000 && blobs.size > 1) {
        const first = blobs.keys().next().value
        const e = blobs.get(first)
        blobBytes -= (e && e.size) || 0
        blobs.delete(first)
      }
    } catch (err) {}
  }

  function sniffMime(u8) {
    if (!u8 || u8.length < 12) return ''
    if (u8[0] === 0xFF && u8[1] === 0xD8 && u8[2] === 0xFF) return 'image/jpeg'
    if (u8[0] === 0x89 && u8[1] === 0x50 && u8[2] === 0x4E && u8[3] === 0x47) return 'image/png'
    if (u8[0] === 0x52 && u8[1] === 0x49 && u8[2] === 0x46 && u8[8] === 0x57 && u8[9] === 0x45 && u8[10] === 0x42 && u8[11] === 0x50) return 'image/webp'
    if (u8[4] === 0x66 && u8[5] === 0x74 && u8[6] === 0x79 && u8[7] === 0x70) {
      const brand = String.fromCharCode(u8[8], u8[9], u8[10], u8[11]).toLowerCase()
      if (brand === 'avif' || brand === 'avis' || brand === 'heic' || brand === 'mif1') return 'image/' + (brand.startsWith('he') ? 'heic' : 'avif')
    }
    if (u8[0] === 0x42 && u8[1] === 0x4D) return 'image/bmp'
    if (u8[0] === 0x00 && u8[1] === 0x00 && u8[2] === 0x00 && u8[3] === 0x0C && u8[8] === 0x6A && u8[9] === 0x50) return 'image/jp2'
    return ''
  }

  const origCreate = URL.createObjectURL
  URL.createObjectURL = function (b) {
    const u = origCreate.apply(URL, arguments)
    try {
      if (b instanceof Blob && (b.size || 0) > 12000) {
        const tp = String(b.type || '').trim()
        if (/^image\//i.test(tp) && !/^image\/gif/i.test(tp)) {
          pushBlob(u, b, tp)
        } else if (!tp || /^(?:application|binary)\/octet-stream$/i.test(tp)) {
          b.slice(0, 16).arrayBuffer().then(function (ab) {
            const mime = sniffMime(new Uint8Array(ab))
            if (mime) {
              const typed = new Blob([b], { type: mime })
              pushBlob(u, typed, mime)
            }
          }).catch(function () {})
        }
      }
    } catch (err) {}
    return u
  }

  const origFetch = window.fetch
  if (origFetch) {
    window.fetch = function () {
      const p = origFetch.apply(window, arguments)
      p.then(function (r) {
        try {
          const ct = (r.headers && r.headers.get('content-type')) || ''
          if (/^image\//i.test(ct) && r.url) pushNet(r.url)
        } catch (err) {}
      }).catch(function () {})
      return p
    }
  }

  let probeCanvas = null
  let probeCtx = null
  function ensureProbe() {
    if (!probeCanvas) {
      probeCanvas = document.createElement('canvas')
      probeCanvas.width = 16
      probeCanvas.height = 16
      probeCanvas.__mtInternal = 1
      probeCtx = probeCanvas.getContext('2d', { willReadFrequently: true })
    }
    return probeCtx
  }

  function fingerprintCanvas(cv) {
    try {
      const w = cv.width | 0
      const h = cv.height | 0
      if (w < 250 || h < 250) return ''
      const ctx = ensureProbe()
      if (!ctx) return ''
      ctx.clearRect(0, 0, 16, 16)
      cleanDrawImage(ctx, cv, 0, 0, 16, 16)
      const data = cleanGetImageData(ctx, 0, 0, 16, 16).data
      let h1 = 2166136261 >>> 0
      let h2 = 5381 >>> 0
      let minL = 255, maxL = 0, nonZeroAlpha = 0
      for (let i = 0; i < data.length; i += 4) {
        const r = data[i], g = data[i + 1], b = data[i + 2], a = data[i + 3]
        if (a > 10) nonZeroAlpha++
        const lum = (r * 3 + g * 6 + b) >> 3
        if (lum < minL) minL = lum
        if (lum > maxL) maxL = lum
        h1 = Math.imul(h1 ^ r ^ (g << 8) ^ (b << 16), 16777619) >>> 0
        h2 = (((h2 << 5) + h2) ^ (r + g * 3 + b * 7 + a * 11)) >>> 0
      }
      if (nonZeroAlpha < 8 || (maxL - minL) < 6) return ''
      return w + 'x' + h + ':' + h1.toString(36) + ':' + h2.toString(36)
    } catch (err) {
      return ''
    }
  }

  function canvasToBlobPromise(cv) {
    return new Promise(function (resolve) {
      try {
        cleanToBlob(cv, function (b) {
          if (b && b.size > 4096) { resolve(b); return }
          try {
            const du = cleanToDataURL(cv, 'image/jpeg', 0.93)
            if (du && du.indexOf('data:image/') === 0) {
              const idx = du.indexOf(',')
              const bin = atob(du.slice(idx + 1))
              const u8 = new Uint8Array(bin.length)
              for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i)
              resolve(new Blob([u8], { type: 'image/jpeg' }))
              return
            }
          } catch (e2) {}
          resolve(null)
        }, 'image/jpeg', 0.93)
      } catch (err) {
        try {
          const du = cleanToDataURL(cv, 'image/jpeg', 0.93)
          if (du && du.indexOf('data:image/') === 0) {
            const idx = du.indexOf(',')
            const bin = atob(du.slice(idx + 1))
            const u8 = new Uint8Array(bin.length)
            for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i)
            resolve(new Blob([u8], { type: 'image/jpeg' }))
            return
          }
        } catch (e2) {}
        resolve(null)
      }
    })
  }

  function collectCanvasNodes(root, out) {
    try {
      const list = root.querySelectorAll('canvas')
      for (let i = 0; i < list.length; i++) {
        const cv = list[i]
        if (cv.__mtInternal) continue
        if (cv.closest && cv.closest('#manga-autoextract')) continue
        out.push(cv)
      }
    } catch (err) {}
  }

  let scanRunning = false
  async function scanCanvases() {
    if (scanRunning) return 0
    scanRunning = true
    let added = 0
    try {
      const list = []
      collectCanvasNodes(document, list)
      try {
        const frames = document.querySelectorAll('iframe')
        for (let i = 0; i < frames.length; i++) {
          try {
            if (frames[i].contentDocument) collectCanvasNodes(frames[i].contentDocument, list)
          } catch (e) {}
        }
      } catch (e) {}
      for (let i = 0; i < list.length; i++) {
        const cv = list[i]
        if ((cv.width | 0) < 250 || (cv.height | 0) < 250) continue
        if (canvasPending.has(cv)) continue
        const fp = fingerprintCanvas(cv)
        if (!fp || canvasHashes.has(fp)) continue
        canvasPending.add(cv)
        try {
          const blob = await canvasToBlobPromise(cv)
          if (blob && blob.size > 4096) {
            const fp2 = fingerprintCanvas(cv) || fp
            if (!canvasHashes.has(fp2)) {
              canvasHashes.add(fp)
              canvasHashes.add(fp2)
              const url = cleanCreateObjectURL(blob)
              pushBlob(url, blob, blob.type || 'image/jpeg')
              added++
            }
          }
        } finally {
          canvasPending.delete(cv)
        }
      }
    } catch (err) {}
    scanRunning = false
    return added
  }

  // Lightweight background canvas watcher for single/double-page canvas readers (e.g. Bilibili PC)
  try {
    let canvasScanTimer = null
    const scheduleCanvasScan = function (delay) {
      if (canvasScanTimer) return
      canvasScanTimer = setTimeout(function () {
        canvasScanTimer = null
        scanCanvases()
      }, delay || 350)
    }
    const startWatch = function () {
      if (!document.documentElement) return
      try {
        const obs = new MutationObserver(function () {
          if (document.querySelector('canvas')) scheduleCanvasScan(450)
        })
        obs.observe(document.documentElement, { subtree: true, childList: true })
      } catch (err) {}
      setInterval(function () {
        if (document.querySelector('canvas')) scanCanvases()
      }, 900)
    }
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', startWatch, { once: true })
    } else {
      startWatch()
    }
  } catch (err) {}

  window.addEventListener('message', function (ev) {
    if (ev.source !== window) return
    const d = ev.data
    if (!d || !d.MT_CMD) return
    if (d.MT_CMD === 'ping') {
      window.postMessage({ MT_EV: 'pong', netCount: net.length, blobCount: blobs.size }, '*')
    }
    if (d.MT_CMD === 'net') {
      window.postMessage({ MT_EV: 'net', urls: net.slice() }, '*')
    }
    if (d.MT_CMD === 'scanCanvases') {
      scanCanvases().then(function (added) {
        window.postMessage({ MT_EV: 'scanCanvases', added: added, blobCount: blobs.size }, '*')
      })
    }
    if (d.MT_CMD === 'blobKeys') {
      scanCanvases().then(function () {
        const keys = []
        for (const [k, v] of blobs) keys.push({ url: k, type: v.type, size: v.size })
        window.postMessage({ MT_EV: 'blobKeys', keys: keys }, '*')
      })
    }
    if (d.MT_CMD === 'pullBlobs') {
      const urls = d.urls || []
      for (const u of urls) {
        const e = blobs.get(clean(u))
        if (!e) {
          window.postMessage({ MT_EV: 'blobData', url: u, err: 'missing' }, '*')
          continue
        }
        e.blob.arrayBuffer().then(function (buf) {
          window.postMessage({ MT_EV: 'blobData', url: u, type: e.type, buf: buf }, '*', [buf])
        }).catch(function (err) {
          window.postMessage({ MT_EV: 'blobData', url: u, err: String(err) }, '*')
        })
      }
    }
    if (d.MT_CMD === 'pageFetch') {
      const url = String(d.url || '')
      let cross = true
      try { cross = new URL(url, location.href).origin !== location.origin } catch (err) {}
      const postErr = function (e) {
        window.postMessage({ MT_EV: 'pageFetch', url: url, err: String(e) }, '*')
      }
      const attempt = function (cred, canRetry) {
        fetch(url, { credentials: cred, referrerPolicy: 'unsafe-url' }).then(async function (r) {
          if (!r.ok) {
            if (canRetry) { attempt('include', false); return }
            postErr('http ' + r.status)
            return
          }
          const buf = await r.arrayBuffer()
          window.postMessage({ MT_EV: 'pageFetch', url: url, buf: buf, ct: r.headers.get('content-type') || '' }, '*', [buf])
        }).catch(function (err) {
          if (canRetry) { attempt('include', false); return }
          postErr(err)
        })
      }
      attempt(cross ? 'omit' : 'include', cross)
    }
    if (d.MT_CMD === 'clear') {
      net.length = 0
      netSeen.clear()
      blobs.clear()
      canvasHashes.clear()
      blobBytes = 0
    }
  })
})()
