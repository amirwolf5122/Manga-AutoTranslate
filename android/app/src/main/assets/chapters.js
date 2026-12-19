(function(){
if (window.top!==window || window.__mtChapters || !/^https?:$/.test(location.protocol)) return;
window.__mtChapters=true;


function mtChapterPicker(send, doc = document, download = null) {
  const win = doc.defaultView
  const rows = new Map(), selected = new Set()
  const cap = 30
  let timer, last = win.location.pathname
  const create = tag => doc.createElement(tag)
  const label = /(?:^|\s)(?:ch(?:apter)?s?\.?|ep(?:isode)?\.?|فصل|چپتر|قسمت|بخش|cap[ií]tulo|глава|บทที่|第)\s*[:#-]?\s*[0-9۰-۹٠-٩]|[0-9]+\s*[화話话回]/i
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
  </style><section><strong aria-live="polite"></strong><button id="send">ارسال به مترجم</button>
    <button id="device">دریافت با دستگاه</button><button id="copy">کپی</button><button id="more">همه</button>
    <button id="reset" aria-label="لغو انتخاب‌ها">✕</button><output></output></section>`
  const $ = sel => root.querySelector(sel)
  const message = s => { $('output').textContent = s }


  let running = false, stop = false, frame

  const viewer = create('div')
  viewer.style.cssText = 'all:initial!important;position:fixed!important;inset:0!important;z-index:2147483647!important;background:#0f172a!important;display:flex!important;flex-direction:column!important'
  const controls = create('div')
  controls.style.cssText='display:flex;align-items:center;gap:10px;direction:rtl;padding:10px;color:#fff;font:13px/1.7 Tahoma,Arial,sans-serif'
  const hint=create('span')
  hint.style.flex='1'
  const quit=create('button')
  quit.type='button'; quit.textContent='توقف'
  quit.style.cssText='background:#402331;color:#ffc8d0;border:0;border-radius:12px;padding:10px 14px;cursor:pointer'
  quit.onclick=()=>{stop=true; frame?.remove(); viewer.remove()}
  controls.append(hint,quit);viewer.append(controls)
  async function localRead(url, status) {
    const sleep = ms => new Promise(resolve=>win.setTimeout(resolve,ms))
    frame = create('iframe')
    frame.title = 'بارگیری فصل انتخاب‌شده'
    frame.style.cssText='display:block!important;position:static!important;flex:1!important;border:none!important;width:100%!important;min-height:0!important;background:white!important'
    frame.src = url
    hint.textContent=status+' • اگر سایت تأیید خواست، همین‌جا انجام دهید.'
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
            hint.textContent=status+' • در حال دریافت تصویرها'
            return
          }
        }else if(Date.now()-started>12000)throw Error()
        if(Date.now()-started>2500)hint.textContent=status+' • منتظر نمایش فصل… هر بار که سایت تأیید خواست، در همین پنجره انجام دهید.'
        await sleep(300)
      }
    }
    await waitForReader()
    await sleep(450)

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
        hint.textContent=status+' • '+urls.size.toLocaleString('fa-IR')+' تصویر • اگر تأیید خواست، همین‌جا انجام دهید.'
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
    if (!win.confirm('این روش تصاویر را با اینترنت دستگاه می‌گیرد. ادامه می‌دهید؟')) return
    running=true; stop=false
    const chapters=[]
    try {
      for(let i=0;i<list.length;i++) {
        const status='دریافت فصل '+(i+1)+' از '+list.length
        message(status)
        const images=await localRead(list[i],status)
        frame.remove();viewer.remove()
        chapters.push({url:list[i],images})
      }
      if (stop) return
      message('آماده‌سازی تصاویر…')
      await download(chapters)
      message('تصاویر به بخش دریافت منتقل شدند')
    } catch (_) {
      message(stop?'دریافت متوقف شد.':'فصل کامل در دسترس نبود. صفحهٔ فصل را مستقیم باز کنید و «ضبط» را بزنید.')
    } finally { running=false; frame?.remove();viewer.remove() }
  }
  function paint() {
    const list = [...selected]
    for (const {key,button} of rows.values()) {
      const n = list.indexOf(key)+1
      button.textContent = n ? '✓ '+n.toLocaleString('fa-IR') : 'انتخاب'
      button.setAttribute('aria-pressed',String(!!n))
    }
    if (!list.length) { tray.remove(); return }
    $('strong').textContent = list.length.toLocaleString('fa-IR')+' فصل'
    message('به ترتیب انتخاب • فقط لینک فصل فرستاده می‌شود')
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
    button.setAttribute('aria-label','انتخاب '+(a.innerText||a.title||key).trim().slice(0,90))
    button.onclick = ev => {
      ev.preventDefault(); ev.stopPropagation()
      if (running) return
      if (selected.has(key)) selected.delete(key)
      else if (selected.size >= cap) return message('حداکثر ۳۰ فصل در هر نوبت')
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
    if (keys.some(k=>!selected.has(k))) message('تا ۳۰ فصل در این نوبت انتخاب شد')
  }
  $('#copy').onclick = async () => {
    const text = [...selected].join('\n')
    try { await win.navigator.clipboard.writeText(text); message('لینک‌ها کپی شدند') }
    catch (_) { win.prompt('کپی لینک فصل‌ها',text) }
  }
  $('#send').onclick = async ev => {
    if (running || !ev.isTrusted || !selected.size) return
    try { await send([...selected]); message('لینک‌ها به مترجم منتقل شدند') }
    catch (_) { message('ارسال انجام نشد. لینک‌ها را کپی کنید.') }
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

function attach(){ mtChapterPicker(links=>{alert('MTCHAPTER '+JSON.stringify(links))},document,chapters=>{
 const links=chapters.flatMap(c=>c.images)
 if(links.length>400 || JSON.stringify(links).length>300000) throw Error()
 alert('MTPAGES '+JSON.stringify(links))
}) }
if (document.readyState==='loading') document.addEventListener('DOMContentLoaded',attach,{once:true})
else attach()
})()
