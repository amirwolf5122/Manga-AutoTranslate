
static const wchar_t MT_CHAPTER_JS[] = LR"MTCH((function(){
if (window.top!==window || window.__mtChapters || !/^https?:$/.test(location.protocol)) return;
window.__mtChapters=true;
// Shared by MV3, the desktop webview and both Android readers.
// Only link text and public, same-origin chapter URLs are inspected.
function mtChapterPicker(send, doc = document, download = null) {
  const win = doc.defaultView
  const rows = new Map(), selected = new Set()
  const cap = 30
  let timer, last = win.location.pathname
  const create = tag => doc.createElement(tag)
  const label = /(?:^|\s)(?:ch(?:apter)?s?\.?|ep(?:isode)?\.?|\u0641\u0635\u0644|\u0686\u067e\u062a\u0631|\u0642\u0633\u0645\u062a|\u0628\u062e\u0634|cap[i\u00ed]tulo|\u0433\u043b\u0430\u0432\u0430|\u0e1a\u0e17\u0e17\u0e35\u0e48|\u7b2c)\s*[:#-]?\s*[0-9\u06f0-\u06f9\u0660-\u0669]|[0-9]+\s*[\ud654\u8a71\u8bdd\u56de]/i
  const path = /(?:^|[\/_?&.-])(?:chapters?|chap|ch|episodes?|ep|chapter_id)(?:[\/_=.~-]|\d)|\/(?:read|reader|viewer)\/[^?#]+/i
  function urlOf(a) {
    if (!a || !a.getAttribute('href') || a.getAttribute('href').startsWith('#')) return ''
    try {
      const u = new URL(a.href, win.location.href)
      if (!/^https?:$/.test(u.protocol) || u.origin !== win.location.origin || u.username || u.password ||
          u.href.length > 2048 || /\.(?:png|webp|gif|jpe?g|zip|pdf|cbz)$/i.test(u.pathname)) return ''
      u.hash = ''
      if (u.href === win.location.href.split('#')[0]) return ''
      if (!path.test(u.pathname+u.search) && !label.test((a.textContent || '').slice(0,120)) &&
          !a.matches('.chapter__num,.mchap-row__primary,.wp-manga-chapter a,[data-chapter-id] a,.chapter-list a')) return ''
      return u.href
    } catch (_) { return '' }
  }
  const tray = create('div')
  tray.id = 'mt-chapter-actions'
  tray.style.cssText = 'all:initial!important;position:fixed!important;z-index:2147483646!important;bottom:calc(80px + env(safe-area-inset-bottom))!important;left:50%!important;transform:translateX(-50%)!important;width:max-content!important;max-width:94vw!important'
  const root = tray.attachShadow({mode:'open'})
  root.innerHTML = `<style>
    section{font:13px/1.6 Tahoma,Arial,sans-serif;direction:rtl;color:#eff6ff;background:#121b2c;
      display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:6px;padding:8px;
      border:1px solid #485674;border-radius:20px;box-shadow:0 6px 24px #0006}
    button{font:inherit;border:0;border-radius:12px;padding:8px 11px;color:inherit;background:#283651;cursor:pointer}
    button:hover{filter:brightness(1.2)}button:focus-visible{outline:2px solid #fff}
    #send{font-weight:bold;background:#7de4cf;color:#102334}strong{padding:0 6px;white-space:nowrap}
    @media(max-width:500px){section{gap:4px;padding:7px}button{padding:8px;font-size:12px}strong{padding:0 3px}#more{font-size:11px}}
    output{width:100%;text-align:center;color:#b9c9e8;font-size:12px}
  </style><section><strong aria-live="polite"></strong><button id="send">\u0627\u0631\u0633\u0627\u0644 \u0628\u0647 \u0645\u062a\u0631\u062c\u0645</button>
    <button id="device">\u062f\u0631\u06cc\u0627\u0641\u062a \u0628\u0627 \u062f\u0633\u062a\u06af\u0627\u0647</button><button id="copy">\u06a9\u067e\u06cc</button><button id="more">\u0647\u0645\u0647</button>
    <button id="reset" aria-label="\u0644\u063a\u0648 \u0627\u0646\u062a\u062e\u0627\u0628\u200c\u0647\u0627">\u2715</button><output></output></section>`
  const $ = sel => root.querySelector(sel)
  const message = s => { $('output').textContent = s }
  // Only entered after an explicit device-download click. A same-origin frame
  // lets the original site's reader do its normal lazy loading.
  let running = false, stop = false, frame
  // Remain in the user's browser. No session data or verification answers are read.
  const viewer = create('div')
  viewer.style.cssText = 'all:initial!important;position:fixed!important;inset:0!important;z-index:2147483647!important;background:#0f172a!important;display:flex!important;flex-direction:column!important'
  const controls = create('div')
  controls.style.cssText='display:flex;align-items:center;gap:10px;direction:rtl;padding:10px;color:#fff;font:13px/1.7 Tahoma,Arial,sans-serif'
  const hint=create('span')
  hint.style.flex='1'
  const quit=create('button')
  quit.type='button'; quit.textContent='\u062a\u0648\u0642\u0641'
  quit.style.cssText='background:#402331;color:#ffc8d0;border:0;border-radius:12px;padding:10px 14px;cursor:pointer'
  quit.onclick=()=>{stop=true; frame?.remove(); viewer.remove()}
  controls.append(hint,quit);viewer.append(controls)
  async function localRead(url, status) {
    const sleep = ms => new Promise(resolve=>win.setTimeout(resolve,ms))
    frame = create('iframe')
    frame.title = '\u0628\u0627\u0631\u06af\u06cc\u0631\u06cc \u0641\u0635\u0644 \u0627\u0646\u062a\u062e\u0627\u0628\u200c\u0634\u062f\u0647'
    frame.style.cssText='display:block!important;position:static!important;flex:1!important;border:none!important;width:100%!important;min-height:0!important;background:white!important'
    frame.src = url
    hint.textContent=status+' \u2022 \u0627\u06af\u0631 \u0633\u0627\u06cc\u062a \u062a\u0623\u06cc\u06cc\u062f \u062e\u0648\u0627\u0633\u062a\u060c \u0647\u0645\u06cc\u0646\u200c\u062c\u0627 \u0627\u0646\u062c\u0627\u0645 \u062f\u0647\u06cc\u062f.'
    viewer.append(frame)
    doc.body.append(viewer)
    let end = Date.now()+120000
    function guard() {
      if (stop || !frame.isConnected || Date.now()>end) throw Error()
    }
    const reader='.rpage-page,.reader-page,.reading-content img,#readerarea img,.chapter-pages img,.reader-container img,img[alt^="Page "]'
    let d
    async function waitForReader(){
      const started=Date.now()
      end=started+300000
      while(true){
        guard()
        const current=frame.contentDocument
        if(current && current.URL!=='about:blank' && new URL(current.URL).origin===win.location.origin){
          if(current.querySelector(reader)||[...current.querySelectorAll('main img,article img')].some(pic=>pic.naturalWidth>=260&&pic.naturalHeight>=180)){
            d=current;end=Date.now()+120000
            hint.textContent=status+' \u2022 \u062f\u0631 \u062d\u0627\u0644 \u062f\u0631\u06cc\u0627\u0641\u062a \u062a\u0635\u0648\u06cc\u0631\u0647\u0627'
            return
          }
        }else if(Date.now()-started>12000)throw Error()
        if(Date.now()-started>2500)hint.textContent=status+' \u2022 \u0645\u0646\u062a\u0638\u0631 \u0646\u0645\u0627\u06cc\u0634 \u0641\u0635\u0644\u2026 \u0647\u0631 \u0628\u0627\u0631 \u06a9\u0647 \u0633\u0627\u06cc\u062a \u062a\u0623\u06cc\u06cc\u062f \u062e\u0648\u0627\u0633\u062a\u060c \u062f\u0631 \u0647\u0645\u06cc\u0646 \u067e\u0646\u062c\u0631\u0647 \u0627\u0646\u062c\u0627\u0645 \u062f\u0647\u06cc\u062f.'
        await sleep(300)
      }
    }
    await waitForReader()
    await sleep(450)
    // A second challenge may navigate the frame even during page collection.
    while (true) {
      guard()
      if(frame.contentDocument!==d)await waitForReader()
      const cards=d.querySelectorAll('.rpage-page,.reader-page')
      const expected=Math.max(cards.length,d.querySelectorAll('[aria-label^="Go to page "],.reader-swiper .swiper-slide:not(:last-child)').length)
      const urls = new Map()
      const collect = () => {
        guard()
        if(frame.contentDocument!==d)return false
        const pics=[...d.images].filter(el=>!el.closest('nav,aside,header,footer,.ad,.ads'))
        const main=pics.filter(el=>el.closest('.rpage-page,.reader-page,.reading-content,.reader-area,.chapter-pages,#readerarea,.chapter-content,.page-break,.reader-container,[data-page]') || /^page\s*\d+/i.test(el.alt))
        for(const img of main.length ? main : pics) {
          const src=img.currentSrc || img.src
          if(!/^https?:/i.test(src) || urls.has(src) || /logo|avatar|spinner|loading|banner|cover|placeholder/i.test(img.className+' '+img.alt)) continue
          if (!main.length && (img.naturalWidth<260 || img.naturalHeight<180)) continue
          if (img.naturalWidth && img.naturalWidth<80) continue
          urls.set(src, Number(img.closest('[data-page]')?.dataset.page || img.alt.match(/^page\s*(\d+)/i)?.[1]) || urls.size+1)
        }
        if (urls.size>600) throw Error()
        hint.textContent=status+' \u2022 '+urls.size.toLocaleString('fa-IR')+' \u062a\u0635\u0648\u06cc\u0631 \u2022 \u0627\u06af\u0631 \u062a\u0623\u06cc\u06cc\u062f \u062e\u0648\u0627\u0633\u062a\u060c \u0647\u0645\u06cc\u0646\u200c\u062c\u0627 \u0627\u0646\u062c\u0627\u0645 \u062f\u0647\u06cc\u062f.'
        return true
      }
      if(!collect())continue
      if (cards.length) {
        for(let i=0;i<cards.length;i+=3) {
          const card=cards[Math.min(i+1,cards.length-1)]
          const scroller = card.closest('.rpage-main')
          if(scroller && scroller.scrollHeight>scroller.clientHeight) scroller.scrollTop=card.offsetTop
          else d.defaultView.scrollTo(0,card.getBoundingClientRect().top+d.defaultView.scrollY-200)
          await sleep(195)
          if(!collect())break
        }
      } else {
        let stable=0
        while(stable<5) {
          const w=d.defaultView
          w.scrollBy(0,w.innerHeight*.88)
          await sleep(200)
          if(!collect())break
          stable=w.scrollY+w.innerHeight>=d.documentElement.scrollHeight-4 ? stable+1 : 0
        }
      }
      if(frame.contentDocument!==d)continue
      for (let i=0;i<10 && (!urls.size || urls.size<expected); i++) { await sleep(280); if(!collect())break }
      if(frame.contentDocument!==d)continue
      if (!urls.size || urls.size<expected) throw Error()
      return [...urls.keys()].sort((a,b)=>urls.get(a)-urls.get(b))
    }
  }
  $('#device').hidden = !download
  $('#device').onclick = async ev => {
    if (!ev.isTrusted || running || !selected.size || !download) return
    const list=[...selected]
    if (!win.confirm('\u0627\u06cc\u0646 \u0631\u0648\u0634 \u062a\u0635\u0627\u0648\u06cc\u0631 \u0631\u0627 \u0628\u0627 \u0627\u06cc\u0646\u062a\u0631\u0646\u062a \u062f\u0633\u062a\u06af\u0627\u0647 \u0645\u06cc\u200c\u06af\u06cc\u0631\u062f. \u0627\u062f\u0627\u0645\u0647 \u0645\u06cc\u200c\u062f\u0647\u06cc\u062f\u061f')) return
    running=true; stop=false
    const chapters=[]
    try {
      for(let i=0;i<list.length;i++) {
        const status='\u062f\u0631\u06cc\u0627\u0641\u062a \u0641\u0635\u0644 '+(i+1)+' \u0627\u0632 '+list.length
        message(status)
        const images=await localRead(list[i],status)
        frame.remove();viewer.remove()
        chapters.push({url:list[i],images})
      }
      if (stop) return
      message('\u0622\u0645\u0627\u062f\u0647\u200c\u0633\u0627\u0632\u06cc \u062a\u0635\u0627\u0648\u06cc\u0631\u2026')
      await download(chapters)
      message('\u062a\u0635\u0627\u0648\u06cc\u0631 \u0628\u0647 \u0628\u062e\u0634 \u062f\u0631\u06cc\u0627\u0641\u062a \u0645\u0646\u062a\u0642\u0644 \u0634\u062f\u0646\u062f')
    } catch (_) {
      message(stop?'\u062f\u0631\u06cc\u0627\u0641\u062a \u0645\u062a\u0648\u0642\u0641 \u0634\u062f.':'\u0641\u0635\u0644 \u06a9\u0627\u0645\u0644 \u062f\u0631 \u062f\u0633\u062a\u0631\u0633 \u0646\u0628\u0648\u062f. \u0635\u0641\u062d\u0647\u0654 \u0641\u0635\u0644 \u0631\u0627 \u0645\u0633\u062a\u0642\u06cc\u0645 \u0628\u0627\u0632 \u06a9\u0646\u06cc\u062f \u0648 \u00ab\u0636\u0628\u0637\u00bb \u0631\u0627 \u0628\u0632\u0646\u06cc\u062f.')
    } finally { running=false; frame?.remove();viewer.remove() }
  }
  function paint() {
    const list = [...selected]
    for (const {key,button} of rows.values()) {
      const n = list.indexOf(key)+1
      button.textContent = n ? '\u2713 '+n.toLocaleString('fa-IR') : '\u0627\u0646\u062a\u062e\u0627\u0628'
      button.setAttribute('aria-pressed',String(!!n))
    }
    if (!list.length) { tray.remove(); return }
    $('strong').textContent = list.length.toLocaleString('fa-IR')+' \u0641\u0635\u0644'
    message('\u0628\u0647 \u062a\u0631\u062a\u06cc\u0628 \u0627\u0646\u062a\u062e\u0627\u0628 \u2022 \u0641\u0642\u0637 \u0644\u06cc\u0646\u06a9 \u0641\u0635\u0644 \u0641\u0631\u0633\u062a\u0627\u062f\u0647 \u0645\u06cc\u200c\u0634\u0648\u062f')
    if (!tray.isConnected) doc.body.append(tray)
  }
  function add(a,key) {
    const host = create('span')
    host.className = 'mt-chapter-pick'
    host.style.cssText='all:initial!important;display:inline-flex!important;flex:0 0 auto!important;vertical-align:middle!important;margin:2px 6px!important;position:relative!important;z-index:2!important'
    const shadow = host.attachShadow({mode:'open'})
    shadow.innerHTML = `<style>
      button{direction:rtl;min-width:55px;min-height:32px;padding:4px 8px;border-radius:11px;
      border:1px solid #587798;color:#f1f6ff;background:#1a2c46;font:bold 12px Tahoma,Arial,sans-serif;cursor:pointer;
      touch-action:manipulation;white-space:nowrap}
      button:hover,button:focus-visible{outline:2px solid #65dcca}button[aria-pressed=true]{background:#86e9d7;color:#092332;border-color:#86e9d7}
    </style><button type="button"></button>`
    const button = shadow.querySelector('button')
    button.setAttribute('aria-label','\u0627\u0646\u062a\u062e\u0627\u0628 '+(a.innerText||a.title||key).trim().slice(0,90))
    button.onclick = ev => {
      ev.preventDefault(); ev.stopPropagation()
      if (running) return
      if (selected.has(key)) selected.delete(key)
      else if (selected.size >= cap) return message('\u062d\u062f\u0627\u06a9\u062b\u0631 \u06f3\u06f0 \u0641\u0635\u0644 \u062f\u0631 \u0647\u0631 \u0646\u0648\u0628\u062a')
      else selected.add(key)
      paint()
    }
    for (const e of ['mousedown','pointerdown','touchstart']) host.addEventListener(e,ev=>ev.stopPropagation())
    const meta = a.matches('.mchap-row__primary') && a.parentNode.querySelector('.mchap-row__secondary')
    if (meta) meta.prepend(host)
    else a.after(host)
    rows.set(a,{host,key,button})
  }
  function scan() {
    if (!doc.body) return
    let changed = false
    const here = win.location.pathname
    if (last!==here) {
      const base = s => s.replace(/\/page\/\d+\/?$/i,'').replace(/\/$/,'')
      if (base(here)!==base(last)) selected.clear()
      last = here; changed = true
    }
    for (const [a,row] of rows) {
      if (!a.isConnected || !row.host.isConnected || urlOf(a)!==row.key) {
        row.host.remove(); rows.delete(a); changed=true
      }
    }
    for (const a of doc.links) {
      if (rows.has(a) || a.tagName!=='A') continue
      const key=urlOf(a)
      if (key) { add(a,key); changed=true }
    }
    if (changed) paint()
  }
  $('#reset').onclick = () => { stop=true; frame?.remove(); viewer.remove(); selected.clear(); paint() }
  $('#more').onclick = () => {
    if (running) return
    const keys = [...new Set([...rows.values()].filter(r=>r.host.getClientRects().length).map(r=>r.key))]
    for (const k of keys) { if (selected.size===cap) break; selected.add(k) }
    paint()
    if (keys.some(k=>!selected.has(k))) message('\u062a\u0627 \u06f3\u06f0 \u0641\u0635\u0644 \u062f\u0631 \u0627\u06cc\u0646 \u0646\u0648\u0628\u062a \u0627\u0646\u062a\u062e\u0627\u0628 \u0634\u062f')
  }
  $('#copy').onclick = async () => {
    const text = [...selected].join('\n')
    try { await win.navigator.clipboard.writeText(text); message('\u0644\u06cc\u0646\u06a9\u200c\u0647\u0627 \u06a9\u067e\u06cc \u0634\u062f\u0646\u062f') }
    catch (_) { win.prompt('\u06a9\u067e\u06cc \u0644\u06cc\u0646\u06a9 \u0641\u0635\u0644\u200c\u0647\u0627',text) }
  }
  $('#send').onclick = async ev => {
    if (running || !ev.isTrusted || !selected.size) return
    try { await send([...selected]); message('\u0644\u06cc\u0646\u06a9\u200c\u0647\u0627 \u0628\u0647 \u0645\u062a\u0631\u062c\u0645 \u0645\u0646\u062a\u0642\u0644 \u0634\u062f\u0646\u062f') }
    catch (_) { message('\u0627\u0631\u0633\u0627\u0644 \u0627\u0646\u062c\u0627\u0645 \u0646\u0634\u062f. \u0644\u06cc\u0646\u06a9\u200c\u0647\u0627 \u0631\u0627 \u06a9\u067e\u06cc \u06a9\u0646\u06cc\u062f.') }
  }
  const observer = new win.MutationObserver(() => {
    if (!timer) timer = win.setTimeout(()=>{timer=0;scan()},180)
  })
  observer.observe(doc.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['href']})
  scan()
  return () => { stop=true; frame?.remove(); viewer.remove(); observer.disconnect(); win.clearTimeout(timer); tray.remove()
    for (const r of rows.values()) r.host.remove()
    rows.clear(); selected.clear()
  }
}

function attach(){ mtChapterPicker(links=>{chrome.webview.postMessage('MTCHAPTER '+JSON.stringify(links))},document,chapters=>{
 const links=chapters.flatMap(c=>c.images)
 if(links.length>400 || JSON.stringify(links).length>300000) throw Error()
 chrome.webview.postMessage(JSON.stringify(links))
}) }
if (document.readyState==='loading') document.addEventListener('DOMContentLoaded',attach,{once:true})
else attach()
})()
)MTCH";
