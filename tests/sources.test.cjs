const {test} = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const zlib = require('node:zlib')
const {webcrypto} = require('node:crypto')
const file = name => fs.readFileSync(path.join(__dirname, '..', name))
const parser = file('cloud-apps/launcher/source-client.js').toString()
const sources = vm.runInNewContext('('+parser+')', {URL, TextEncoder, crypto:webcrypto})
const rows = JSON.parse(zlib.inflateSync(file('cloud-apps/launcher/catalog.zlib')))
const source = rows.find(r => r[0] === 'MangaDex' && r[2] === 'en')[3]
const manga_url = 'https://mangadex.org/title/00000000-0000-0000-0000-000000000001'
test('the embedded clients use the same parser and bookmarks gate', () => {
  const ui = file('manga_app.py').toString().match(/_MT_SOURCE_JS\s*=\s*r"""([\s\S]*?)"""/)[1]
  assert.ok(ui.includes(parser))
  assert.ok(file('android/app/src/main/assets/sources.html').toString().includes(ui))
  assert.equal(zlib.inflateSync(file('cloud-apps/launcher/compat-sources.zlib')).toString(),ui.replaceAll('__WEB_HOST__','true'))
  new vm.Script(ui)
  const html=file('cloud-apps/launcher/index.html').toString()
  const script=html.split('<script>')[1].split('</script>')[0]
  new vm.Script(script.replace('/*SOURCE_PARSER*/',()=>parser).replace('/*DIRECTORY*/[]',()=>JSON.stringify(rows)))
})
test('local catalog filters adult sources and makes no network requests', async () => {
  const read = () => assert.fail('network')
  const res = await sources({op:'catalog'},rows,read)
  assert.ok(res.sources.length > 1000 && res.sources.length < rows.length)
  assert.ok(res.sources.every(r=>r[4]!=='NSFW'))
  for (const query of [{op:'batch'},{op:'chapters',manga_url:'https://example.org/'},{op:'pages'}]) {
    await assert.rejects(sources({source,...query},rows,read))
  }
})
test('MangaDex reads all feed pages without requesting images or downloads',async () => {
  const offsets=[]
  const read=async url=>{
    const u=new URL(url)
    assert.equal(u.hostname,'api.mangadex.org')
    assert.ok(u.pathname.endsWith('/feed'))
    assert.equal(u.searchParams.get('translatedLanguage[]'),'en')
    const offset=Number(u.searchParams.get('offset'))
    offsets.push(offset)
    const data=Array.from({length:offset?1:500},(_,i)=>({id:String(offset+i),attributes:{chapter:String(offset+i+1),pages:12}}))
    return JSON.stringify({total:501,data})
  }
  const res=await sources({op:'chapters',manga_url,source},rows,read)
  assert.deepEqual(offsets,[0,500])
  assert.equal(res.chapters.length,501)
  assert.equal(res.latest.number,501)
  assert.equal(res.latest.url,'https://mangadex.org/chapter/500')
  assert.ok(Number.isSafeInteger(res.latest.id))
})

function routing(overrides={}) {
  const ui=file('manga_app.py').toString()
  const js=ui.slice(ui.indexOf('function usableMetadata('),ui.indexOf('function serverCall(payload)'))
  const calls=[]
  const state={
    native:false,window:{},localWeb:true,shellOrigin:'',shellDenied:false,
    webRows:async()=>rows,deviceRead:()=>{},dlg:{open:true},
    revision:1,browsing:true,browseMode:'auto',shellReady:Promise.resolve(),setTimeout,clearTimeout,
    sourceMetadata:async()=>{calls.push('device');throw Error('CORS')},
    serverCall:async()=>{calls.push('server');return {cards:[{}]}},
    ...overrides
  }
  vm.runInNewContext(js,state)
  return {state,calls}
}
test('one failure never sends another title or search straight to the server',async()=>{
  for(const op of ['chapters','browse','brief']){
    const {state,calls}=routing({bookServer:true})
    state.serverCall=async()=>{calls.push('server');return {cards:[{}],chapters:[{}],latest:{}}}
    await state.apiOnce({op,source,q:'a',manga_url:'https://example.org/a'})
    state.sourceMetadata=async()=>{calls.push('device');return {cards:[{}],chapters:[{}],latest:{}}}
    const result=await state.apiOnce({op,source,q:'b',manga_url:'https://example.org/b'})
    assert.deepEqual(calls,['device','server','device'])
    assert.equal(result.via,'device')
  }
})
test('a shorter fallback cannot replace a longer list from this device',async()=>{
  const {state}=routing({sourceMetadata:async()=>({chapters:[{number:8},{number:1}],partial:true}),
    serverCall:async()=>({chapters:[{number:8}]})})
  const result=await state.apiOnce({op:'chapters',source})
  assert.equal(result.chapters.length,2)
  assert.equal(result.via,'device')
  assert.equal(result.partial,true)
})
test('Cloud keeps local results and retries missing entries through the main engine',async()=>{
  const {state,calls}=routing({shellOrigin:'http://127.0.0.1:8080',cloudBrowse:async()=>({cards:[{}]})})
  await state.apiOnce({op:'browse',source})
  assert.deepEqual(calls,[])
  state.cloudBrowse=async()=>({cards:[]})
  await state.apiOnce({op:'browse',source})
  state.cloudBrowse=async()=>{throw Error('offline')}
  await state.apiOnce({op:'browse',source})
  assert.deepEqual(calls,['server','device','server'])
})
test('a failed local lookup cannot trigger unapproved, background or stale server reads',async()=>{
  for(const options of [{browseMode:'device'},{browsing:false},{op:'brief'},{cancel:true}]){
    const {state,calls}=routing(options)
    if(options.cancel)state.sourceMetadata=async()=>{calls.push('device');state.revision++;throw Error('offline')}
    await assert.rejects(state.apiOnce({op:options.op||'chapters',source}))
    assert.deepEqual(calls,['device'])
  }
})
test('incomplete local chapter lists survive an unavailable fallback',async()=>{
  const chapters=[{number:58},{number:1}]
  let tried=false
  const {state}=routing({sourceMetadata:async()=>({chapters}),serverCall:async()=>{tried=true;throw Error('offline')}})
  assert.equal((await state.apiOnce({op:'chapters',source})).chapters,chapters)
  assert.equal(tried,true)
})
test('Comix latest reads public page data when the API fails and excludes unrelated rows',async()=>{
  const query=order=>JSON.stringify(['manga','list',{order}])
  const textContent=JSON.stringify({queries:{
    [query({score:'desc'})]:{items:[{title:'Other',url:'/title/2-other'}]},
    [query({chapter_updated_at:'desc'})]:{items:[{title:'Demo',url:'/title/1-demo',latestChapter:4}]}
  }})
  const content={querySelector:()=>({textContent}),querySelectorAll:()=>[]}
  const document={createElement:()=>({content})}
  const read=vm.runInNewContext('('+parser+')',{document,URL,TextEncoder,crypto:webcrypto})
  const data=await read({op:'browse',latest:true,source:'1'},[['Comix','https://comix.li','en','1']],async()=>'<html/>')
  assert.equal(data.cards.length,1)
  assert.equal(data.cards[0].title,'Demo')
  assert.equal(data.cards[0].last.number,4)
})

test('badges describe the response actually used, including server recovery and local native apps',async()=>{
  const q={op:'browse',source}
  const {state}=routing()
  assert.equal((await state.apiOnce(q)).via,'server')
  assert.equal((await state.apiOnce(q)).via,'server')
  const cloud=routing({shellOrigin:'http://127.0.0.1:8000',cloudBrowse:async()=>({cards:[{}]})})
  assert.equal((await cloud.state.apiOnce(q)).via,'device')
  assert.equal((await routing({native:true}).state.apiOnce(q)).via,'device')
})
test('bookmark server permission is independent of normal browsing permission',async()=>{
  const {state,calls}=routing({browsing:false,bookServer:true})
  const q={op:'brief',source}
  assert.equal((await state.apiOnce(q)).via,'server')
  state.bookServer=false
  await assert.rejects(state.apiOnce(q))
  assert.deepEqual(calls,['device','server','device'])
})
test('bookmark checks advance without losing progress or accepting stale responses, including past 60 entries',async()=>{
  const ui=file('manga_app.py').toString()
  const js=ui.slice(ui.indexOf('var bookJob='),ui.indexOf('function skeleton(',ui.indexOf('var bookJob=')))
  const library=Array.from({length:63},(_,i)=>({k:String(i),src:[null,null,'en',source],c:{id:i,last:{number:8}},read:{number:8}}))
  library[1].status='حذف‌شده'
  let number=9
  const calls=[]
  const state={library,readMap:{},adult:false,dlg:{open:true},revision:1,curHash:'#/library',
    browseMode:'auto',memo:{},save:()=>{},$:()=>null,setTimeout,clearTimeout,
    api:async(op,row,q)=>{
      calls.push(q.manga)
      return {latest:{number},via:'device'}
    }}
  vm.runInNewContext(js,state)
  const check=force=>new Promise(resolve=>state.refreshLibrary(resolve,force))
  await check(false)
  assert.equal(calls.length,62)
  assert.equal(library[1].c.last.number,8)
  const item=library.at(-1)
  assert.equal(item.c.last.number,9)
  assert.ok(item.newAt>0)
  assert.equal(item.via,'device')
  number=10
  await check(true)
  assert.equal(item.c.last.number,10)
  number=6
  await check(true)
  assert.equal(item.read.number,8)
  assert.equal(item.c.last.number,10)
  assert.ok(item.checkFailed)
})
test('one chapter row per release, preferring unlocked copies without losing parts, volumes or decimals',()=>{
  const ui=file('manga_app.py').toString()
  const js=ui.slice(ui.indexOf('function chapterDigits('),ui.indexOf('function series(sid,mid)'))
  const unique=vm.runInNewContext(js+';uniqueChapters',{URL})
  const chapters=[
    {name:'Chapter 07',locked:true,uploaded:999},
    {name:'فصل ۷',uploaded:1},
    {number:'7.0',name:'Chapter 7.0',uploaded:2},
    {number:7.5,name:'Extra'},
    {name:'Vol. 2 Ch. 7'},
    {name:'Chapter 7 Part 2'},
    {name:'Side story',url:'https://demo.test/side/?utm_source=reader'},
    {name:'Side story',url:'https://demo.test/side'},
    {name:'Extra',url:'https://demo.test/extra'},
    {name:'Ch 8',url:'https://demo.test/8'},
    {name:'Translated',url:'https://demo.test/read/chapter-8'}
  ]
  const visible=unique(chapters)
  assert.equal(visible.length,7)
  assert.equal(visible[0].name,'Chapter 7.0')
  assert.equal(visible[0].number,7)
  assert.equal(visible[1].number,7.5)
})
test('extension reads only supported public HTTPS hosts and omits credentials',async()=>{
  let listener
  const runtime={id:'reader',onMessage:{addListener:fn=>{listener=fn}}}
  const calls=[]
  const fetch=async(url,opts)=>{calls.push([url,opts]);return new Response('body')}
  vm.runInNewContext(file('extract/metadata-worker.js').toString(),{chrome:{runtime},fetch,URL,AbortController,setTimeout,clearTimeout,TextDecoder})
  const send=url=>new Promise(reply=>listener({type:'MT_METADATA',url},{id:'reader',frameId:0,tab:{id:5}},reply))
  for(const url of ['http://mangadex.org/','https://user@mangadex.org/','https://mangadex.org:8443/','https://mangadex.org.example.net/','https://127.0.0.1/']){
    assert.equal((await send(url)).body,undefined)
  }
  assert.equal((await send('https://api.mangadex.org/manga')).body,'body')
  assert.equal(calls.length,1)
  assert.equal(calls[0][1].credentials,'omit')
  assert.equal(calls[0][1].redirect,'error')
  assert.ok(file('extract/source-parser.js').toString().includes(parser))
})

test('device mode never forwards metadata or failed covers, and still sends downloads',async()=>{
  const {state,calls}=routing({browseMode:'device',shellOrigin:'http://127.0.0.1:8137',
    cloudBrowse:async()=>{throw Error('offline')}})
  for(const op of ['catalog','browse','cover','brief','chapters']){
    await assert.rejects(state.apiOnce({source,op}))
  }
  state.browseMode='auto'
  await assert.rejects(state.apiOnce({source,op:'cover'}))
  assert.equal(calls.includes('server'),false)
  await state.apiOnce({source,op:'batch'})
  assert.equal(calls.filter(x=>x==='server').length,1)
})

test('the extension connects only to the requesting translator document',async()=>{
  let listener
  const runtime={id:'reader',onMessage:{addListener:fn=>{listener=fn}}}
  const injections=[]
  const scripting={executeScript:async opts=>{injections.push(opts);return [{result:true}]}}
  vm.runInNewContext(file('extract/metadata-worker.js').toString(),{chrome:{runtime,scripting}})
  const msg={type:'MT_CONNECT_DEVICE'}
  const sender={id:'reader',frameId:0,tab:{id:123},documentId:'alpha',url:'https://demo.example/'}
  for(const bad of [{documentId:null},{frameId:1},{id:'other'},{url:'http://demo.example'}]){
    assert.equal(listener(msg,{...sender,...bad},()=>assert.fail()),undefined)
  }
  assert.equal(await new Promise(resolve=>listener(msg,sender,resolve)),true)
  assert.equal(injections.length,1)
  assert.equal(injections[0].target.tabId,123)
  assert.deepEqual([...injections[0].target.documentIds],['alpha'])
})

test('Cloud reconnects after a missed hello and invalidates browser-only cache on late reply',async()=>{
  const ui=file('manga_app.py').toString()
  const js=ui.slice(ui.indexOf('var shellOrigin='),ui.indexOf('function cloudBrowse('))
  let listener,retry,expire,renders=0
  const messages=[]
  const parent={postMessage:d=>messages.push(d.type)}
  const ctx={
    native:false,window:{parent,addEventListener:(_,fn)=>listener=fn},
    mount:{addEventListener(){}},location:{hostname:'demo.gradio.live'},
    store:(name,fallback)=>name==='mtSourceMode'?'server':fallback,
    setInterval:fn=>{retry=fn},setTimeout:fn=>{expire=fn},clearTimeout(){},clearInterval(){},
    memo:{old:true},bookRetry:new Map(),dlg:{open:true},busy:false,pendingRoute:'',
    route:()=>renders++
  }
  vm.runInNewContext(js,ctx)
  assert.equal(ctx.browseMode,'device')
  retry()
  assert.deepEqual(messages,['mtSourceHello','mtSourceHello'])
  expire()
  await ctx.shellReady
  const reply={source:parent,origin:'http://127.0.0.1:8080',data:{type:'mtSourceHost',allowed:true}}
  listener({...reply,origin:'https://unrelated.example'})
  listener({...reply,source:{}})
  assert.equal(ctx.shellOrigin,'')
  listener(reply)
  listener(reply)
  assert.equal(ctx.shellOrigin,reply.origin)
  assert.equal(ctx.browseMode,'auto')
  assert.equal(ctx.memo.old,undefined)
  assert.equal(renders,1)
})

test('Asura reads the chapter path and upload age separately in cards, details and bookmark checks', async()=>{
  const base='https://asurascans.com',work=base+'/comics/demo'
  const node=(attrs={},textContent='',extra={})=>({getAttribute:k=>attrs[k],textContent,querySelector:()=>null,querySelectorAll:()=>[],closest:()=>null,...extra})
  const heading=node({},'Chapter 12',{children:[]}),age=node({},'12 hours ago')
  const chapter=node({href:work+'/chapter/12'},'Chapter 1212 hours ago',{
    querySelectorAll:()=>[heading],querySelector:q=>q.includes('span:last-child')?age:null})
  const box=node({},'',{querySelector:q=>q.startsWith('a[href')?chapter:null})
  const card=node({href:work,title:'Demo'},'Demo',{closest:()=>box})
  const root=node({},'',{querySelectorAll:()=>[card,chapter]})
  const run=vm.runInNewContext('('+parser+')',{URL,TextEncoder,crypto:webcrypto,document:{createElement:()=>({content:root})}})
  for(const op of ['browse','brief','chapters']){
    const data=await run({op,source:'1',latest:true,manga_url:work},[['Asura Scans',base,'en','1','SAFE']],async()=>'')
    const last=op==='browse'?data.cards[0].last:data.latest
    assert.equal(last.number,12)
    assert.equal(last.url,work+'/chapter/12')
    assert.equal(Math.round((Date.now()-last.uploaded)/3600000),12)
    if(op!=='browse')assert.equal(last.name,'Chapter 12')
  }
})

test('repair stale Asura bookmark numbers without changing other sources or valid progress',()=>{
  const ui=file('manga_app.py').toString()
  const fix=ui.slice(ui.indexOf('function repairAsuraNumbers()'),ui.indexOf('function readBetter('))
  const url='https://asurascans.com/comics/demo/chapter/12'
  const library=[{c:{last:{number:1212,url}},read:{number:12,url}},{c:{last:{number:1212,url:url.replace('asurascans.com','example.org')}}}]
  const readMap={k:{number:1212,url}},saved=[]
  const run=vm.runInNewContext(fix+';repairAsuraNumbers',{library,history:[],readMap,save:k=>saved.push(k)})
  run();run()
  assert.equal(library[0].c.last.number,12)
  assert.equal(readMap.k.number,12)
  assert.equal(library[0].read.number,12)
  assert.equal(library[1].c.last.number,1212)
  assert.equal(saved.length,3)
})

test('same chapter number can contain multiple named parts',()=>{
  const ui=file('manga_app.py').toString()
  const fn=vm.runInNewContext(ui.slice(ui.indexOf('function chapterDigits('),ui.indexOf('function series(sid,mid)'))+';uniqueChapters',{URL})
  for(const [a,b] of [['A','B'],['上','下'],['前編','後編'],['상','하']]){
    assert.equal(fn([a,b].map((p,i)=>({name:'Chapter 8 '+p,number:8,url:'https://demo.test/read/'+i}))).length,2)
  }
})

test('localized chapter URLs keep decimals and exclude other works and timestamps',async()=>{
  const links=[
    ['/series/demo/1178-1-bolum-oku','1178.1 · 12 saat'],
    ['/series/demo/bolum/18','Oku'],
    ['/series/demo/leer/30522/','Leer cap. 10.2'],
    ['/capitulo/demo-capitulo-9/','Capítulo 9'],
    ['/series/other/capitulo-8','Capítulo 8'],
    ['/series/demo/chuong-7','7'],
    ['/series/demo/capitulo-0','Capítulo 0']
  ].map(([url,textContent])=>({textContent,getAttribute:k=>k==='href'?url:null,
    querySelector:()=>null,querySelectorAll:()=>[],closest:()=>null}))
  const content={querySelector:()=>null,querySelectorAll:s=>s==='a[href]'?links:
    s==='button,[role=tab]'?[{textContent:'Capítulos 232'}]:[]}
  const document={createElement:()=>({content})}
  const read=vm.runInNewContext('('+parser+')',{document,URL,TextEncoder,crypto:webcrypto})
  const data=await read({op:'chapters',manga_url:'https://demo.test/series/demo',source:'1'},[['Demo','https://demo.test','en','1']],async()=>'')
  assert.deepEqual(Array.from(data.chapters,c=>c.number),[1178.1,18,10.2,9,7,0])
  assert.equal(data.partial,true)
})
test('bundled extension includes the three additional reader hosts',()=>{
  const state={}
  vm.runInNewContext(file('extract/source-parser.js').toString(),state)
  for(const host of ['kaynscans.com','drakecomic.net','www.anzmanga25.com']){
    assert.ok(state.mtPublicRows.some(row=>row[1]==='https://'+host))
    assert.ok(file('extract/metadata-worker.js').toString().includes("'"+host+"'"))
  }
})
test('the extension keeps partial chapters when the browser blocks direct access',async()=>{
  const {MessageChannel}=require('node:worker_threads')
  const window={document:{getElementById:()=>({hasAttribute:()=>true})},
    postMessage:(_,origin,[port])=>{
      port.postMessage({ok:true,result:{chapters:[{number:8}],partial:true}})
      port.close()
    }}
  const {state,calls}=routing({window,location:{origin:'https://demo.test'},MessageChannel,browseMode:'device'})
  const result=await state.apiOnce({op:'chapters',source})
  assert.equal(result.chapters[0].number,8)
  assert.equal(result.partial,true)
  assert.equal(result.via,'device')
  assert.deepEqual(calls,['device'])
})

test('Asura parses the public chapter list, preserving dates and locks separately',async()=>{
  const base='https://asurascans.com',work=base+'/comics/test-abc123'
  const props={seriesSlug:[0,'test'],totalChapters:[0,3],chapters:[1,
    [12,11.5,1].map(n=>[0,{number:[0,n],published_at:[0,'2026-11-22T01:02:03Z'],is_premium:[0,n===12]}])]}
  const node=p=>({getAttribute:()=>JSON.stringify(p)})
  const content={querySelector:()=>null,querySelectorAll:s=>s==='astro-island[props]'?
    [node({...props,seriesSlug:[0,'another']}),node(props)]:[]}
  const run=vm.runInNewContext('('+parser+')',{URL,TextEncoder,crypto:webcrypto,document:{createElement:()=>({content})}})
  const d=await run({op:'chapters',manga_url:work,source:'1'},[['Asura Scans',base,'en','1']],async()=>'')
  assert.deepEqual(Array.from(d.chapters,c=>c.number),[12,11.5,1])
  assert.equal(d.latest.name,'Chapter 12')
  assert.equal(d.latest.uploaded,Date.parse('2026-11-22T01:02:03Z'))
  assert.equal(d.latest.locked,true)
  assert.equal(d.chapters[1].locked,false)
  assert.equal(d.partial,false)
})
test('chapter ages handle seconds and milliseconds and reject bogus epochs',()=>{
  const ui=file('manga_app.py').toString()
  const ago=vm.runInNewContext(ui.slice(ui.indexOf('function ago(ms)'),ui.indexOf('function chNo(c)'))+';ago',{fa:String})
  const seconds=Math.floor(Date.now()/1000)-7200
  assert.equal(ago(seconds),'2 ساعت پیش')
  assert.equal(ago(seconds*1000),ago(seconds))
  assert.equal(ago(2026),'')
})
test('Cloud tries a bookmarked series locally and falls back only in Auto',async()=>{
  for(const browseMode of ['device','auto']){
    const {state,calls}=routing({browsing:false,curHash:'#/series/1/3',shellOrigin:'http://127.0.0.1:8000',
      browseMode,cloudBrowse:async()=>{calls.push('cloud');throw Error('offline')}})
    const result=state.apiOnce({op:'chapters',source})
    if(browseMode==='device')await assert.rejects(result)
    else assert.equal((await result).via,'server')
    assert.deepEqual(calls,browseMode==='auto'?['cloud','device','server']:['cloud','device'])
  }
})
test('offscreen shelves wait for scrolling, cap simultaneous requests and drop stale work',async()=>{
  const ui=file('manga_app.py').toString()
  const start=ui.indexOf('var shelfObserver=')
  let trigger
  const state={revision:1,dlg:{open:true},browsing:true,IntersectionObserver:class{
    constructor(cb){trigger=cb} observe(){} unobserve(){}
  }}
  const enqueue=vm.runInNewContext(ui.slice(start,ui.indexOf('function home()',start))+';shelfQueue({})',state)
  const nodes=Array.from({length:6},()=>({isConnected:true}))
  const pending=[]
  nodes.forEach(n=>enqueue(n,()=>new Promise(res=>pending.push(res))))
  await new Promise(setImmediate)
  assert.equal(pending.length,2)
  trigger(nodes.map(target=>({target,isIntersecting:true})))
  await new Promise(setImmediate)
  assert.equal(pending.length,3)
  pending[0]()
  await new Promise(setImmediate)
  assert.equal(pending.length,4)
  state.revision++
  pending.forEach(f=>f())
  await new Promise(setImmediate)
  assert.equal(pending.length,4)
})

test('MangaDex Latest uses chapters with pages and resolves the API language code',async()=>{
  for(const [lang,code] of Object.entries({'pt-BR':'pt-br','es-419':'es-la','zh-Hans':'zh','zh-Hant':'zh-hk',fil:'tl'})){
    const row=['MangaDex','https://mangadex.org',lang,'1','SAFE']
    const read=async url=>{
      const u=new URL(url)
      if(u.pathname==='/manga')return JSON.stringify({data:[]})
      assert.equal(u.pathname,'/chapter')
      assert.equal(u.searchParams.get('translatedLanguage[]'),code)
      const title={type:'manga',id:'book',attributes:{title:{en:'Demo'},lastChapter:'2026'}}
      return JSON.stringify({total:2,data:[0,12].map(pages=>({id:'c'+pages,attributes:{chapter:pages?'41':'42',pages},
        relationships:[title]}))})
    }
    const result=await sources({op:'browse',source:'1',latest:true},[row],read)
    assert.equal(result.cards.length,1)
    assert.equal(result.cards[0].last.number,41)
  }
})
test('MangaDex retains a partial feed after a later page fails',async()=>{
  let n=0
  const result=await sources({source,op:'chapters',manga_url},rows,async()=>{
    if(n++)throw Error('offline')
    return JSON.stringify({total:2,data:[{id:'one',attributes:{chapter:1,pages:30}}]})
  })
  assert.equal(result.partial,true)
  assert.equal(result.chapters.length,1)
})
test('XCOMIC follows the selected edition and reads its next page',async()=>{
  const base='https://xcomic.me'
  const node=(href,textContent='')=>({textContent,getAttribute:k=>k==='href'?href:'',querySelector:()=>null,querySelectorAll:()=>[]})
  const card=(url,label)=>({textContent:label,querySelector:()=>node(url)})
  const pages=[
    [card('/source/wrong','🇫🇷 Demo 98 chapters'),card('/source/right','🇬🇧 Demo 2 chapters')],
    [node('/chapter/two','Chapter 2'),node('/source/right?page=2'),node('/source/wrong?page=3')],
    [node('/chapter/one','Chapter 1')]
  ]
  const document={createElement:()=>({content:{querySelectorAll:()=>pages.shift()}})}
  const run=vm.runInNewContext('('+parser+')',{document,URL,TextEncoder,crypto:webcrypto})
  const paths=[]
  const result=await run({source:'x',op:'chapters',manga_url:base+'/title/test'},[['XCOMIC',base,'en','x']],async u=>{paths.push(u);return ''})
  assert.deepEqual(paths,[base+'/title/test',base+'/source/right',base+'/source/right?page=2'])
  assert.deepEqual(Array.from(result.chapters,ch=>ch.number),[2,1])
  assert.equal(result.partial,false)
})

test('web auto tries the browser first, then extension, then the server only on failure',async()=>{
  for(const first of ['browser','extension','server']){
    const calls=[],result={cards:[{}]}
    const window={document:{getElementById:()=>({hasAttribute:name=>name==='data-mt-local-sources'})},
      postMessage:(_,origin,[port])=>{
        calls.push('extension')
        port.postMessage({ok:first==='extension',result})
        port.close()
      }}
    const {state}=routing({window,location:{origin:'https://demo.test'},MessageChannel,
      sourceMetadata:async()=>{calls.push('browser');if(first==='browser')return result;throw Error('CORS')},
      serverCall:async()=>{calls.push('server');return result}})
    const answer=await state.apiOnce({op:'browse',source})
    assert.equal(answer.via,first==='server'?'server':'device')
    const order=['browser','extension','server']
    assert.deepEqual(calls,order.slice(0,order.indexOf(first)+1))
  }
})

test('missing dates, chapter numbers and clocks never turn into January 2000',()=>{
  const now=Date.now()
  const date=vm.runInNewContext(parser.slice(parser.indexOf('  const date='),parser.indexOf('  function card('))+';date')
  for(const x of [undefined,null,0,'0','22','12:00','Chapter 22'])assert.equal(date(x),0)
  for(const x of ['22 hours ago','22h','22 hrs','22 hr ago'])assert.ok(Math.abs((now-date(x))/3600000-22)<0.001)
  for(const x of ['12-29-2026','29.12.2026','2026-12-29'])assert.equal(date(x),Date.UTC(2026,11,29))
})
