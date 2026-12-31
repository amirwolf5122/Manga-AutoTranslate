const {test} = require('node:test')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const fs = require('node:fs')
const path = require('node:path')
const read = file=>fs.readFileSync(path.join(__dirname,'..',file),'utf8')
const app = read('manga_app.py')
const setup = app.split('_AUTOEXTRACT_INSTALL = r"""')[1].split('"""')[0]

function page(agent,stores={},framed=false) {
  function node(tag) {
    return {tag,style:{},dataset:{},children:[],listeners:{},
      addEventListener(event,fn){this.listeners[event]=fn},
      setAttribute(k,v){this[k]=v},hasAttribute(k){return k in this},
      replaceChildren(...c){this.children=c},append(c){this.children.push(c)}}
  }
  const mount=node('mount'),box=node('box'),document=node('document')
  document.createElement=node
  document.getElementById=id=>id==='mt_source_mount'?mount:box
  const window={};window.top=framed?{}:window
  const copied=[]
  const navigator={userAgent:agent,clipboard:{writeText:async value=>copied.push(value)}}
  vm.runInNewContext(setup.replace('__MT_STORE_IDS__',JSON.stringify(stores)),{window,navigator,document})
  window.__mtAutoExtractPanel?.(box)
  const link=()=>box.children[0]?.children.find(n=>n.tag==='a')
  return {mount,box,document,copied,link}
}

test('ZIP setup copies only on user click and disappears on detection',async()=>{
  for(const [agent,expected] of [['Chrome/142','chrome://extensions/'],['Chrome/142 Edg/141','edge://extensions/']]){
    const p=page(agent)
    const link=p.link()
    assert.match(link.href,/\/extract\/manga-autoextract\.zip$/)
    await link.listeners.click({isTrusted:false})
    assert.equal(p.copied.length,0)
    await link.listeners.click({isTrusted:true})
    assert.deepEqual(p.copied,[expected])
    assert.ok(p.mount['data-mt-addon-request'])
    p.mount.setAttribute('data-mt-local-available','1')
    p.document.listeners.mtAddonDetected()
    assert.equal(p.link(),undefined)
  }
})
test('prefer an available store listing and never offer setup inside Cloud or mobile Chrome',async()=>{
  const stores={chrome:'a'.repeat(32),edge:'b'.repeat(32)}
  const p=page('Chrome/141',stores)
  assert.equal(p.link().href,'https://chromewebstore.google.com/detail/'+stores.chrome)
  await p.link().listeners.click({isTrusted:true})
  assert.equal(p.copied.length,0)
  assert.equal(page('Chrome/141 Edg/141',stores).link().href,'https://microsoftedge.microsoft.com/addons/detail/'+stores.edge)
  assert.equal(page('Chrome/141',stores,true).link(),undefined)
  assert.equal(page('Chrome/141 Android',stores).link(),undefined)
  assert.equal(page('Firefox/141',stores).link(),undefined)
})

test('post-install connects only recent requesting documents and leaves other tabs alone',async()=>{
  let onInstall,queries=0
  const tabs=[1,2,3,4,5].map(id=>({id}))
  const sent=[]
  const chrome={runtime:{onInstalled:{addListener:fn=>onInstall=fn}},
    tabs:{query:async opts=>{assert.equal(opts.url,'https://*.gradio.live/*');queries++;return tabs}},
    scripting:{executeScript:async ({target,func,files})=>{
      const id=target.tabId
      if(files){sent.push([id,target.documentIds[0],...files]);return []}
      if(id===1)throw Error('tab closed')
      const when=id===2?Date.now()-960000:id===3?null:Date.now()
      const document={getElementById:name=>name==='mt_source_mount'?{getAttribute:()=>when}:id!==4}
      const result=vm.runInNewContext('('+func.toString()+')()',{document})
      return [{documentId:'doc'+id,result}]
    }}}
  vm.runInNewContext(read('extract/install.js'),{chrome})
  await onInstall({reason:'chrome_update'})
  assert.equal(queries,0)
  await onInstall({reason:'install'})
  assert.deepEqual(sent,[[5,'doc5','library-page.js']])
})
