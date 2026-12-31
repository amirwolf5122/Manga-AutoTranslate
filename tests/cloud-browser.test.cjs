const test = require('node:test')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const fs = require('node:fs')
const path = require('node:path')
const html = fs.readFileSync(path.join(__dirname,'../cloud-apps/launcher/index.html'),'utf8')
const script = html.slice(html.indexOf('async function readOnDevice('),html.indexOf('/*SOURCE_PARSER*/')) + html.slice(html.indexOf('const winReader='),html.indexOf('async function poll()'))

test('Windows opens the original site, validates the frame and returns only approved links', async () => {
  let receive, fromReader
  const actions=[], sent=[]
  const frame={contentWindow:{postMessage:(data,origin)=>sent.push([data,origin])}}
  const dest={URL:'https://demo.gradio.live',Proof:'key'}
  const webview={postMessage:s=>actions.push(s),addEventListener:(_,fn)=>{fromReader=fn}}
  const ctx={window:{chrome:{webview}}, URL,frame, DIRECT:-2, active:0,statusData:{android:false},
    currentEndpoint:()=>dest, $:()=>({hidden:false}), t:s=>s, confirm:()=>true,
    addEventListener:(type,fn)=>{if(type==='message')receive=fn},
    warn:()=>assert.fail('unexpected bridge failure')}
  vm.runInNewContext(script,ctx)
  const send=(data,origin=dest.URL)=>receive({source:frame.contentWindow,origin,data})
  const request={type:'mtOpenSite',url:'https://asurascans-com.translate.goog/comics/overgeared-c987e2a8/chapter/353?lang=en&_x_tr_sl=auto'}
  await send(request,'https://other.example')
  assert.deepEqual(actions,[])
  await send({type:'mtShellPing'})
  assert.equal(sent[0][0].nativeBrowser,true)
  await send(request)
  assert.deepEqual(actions.slice(1),['open https://asurascans.com/comics/overgeared-c987e2a8/chapter/353?lang=en'])
  assert.equal(ctx.originalSite('https://my--site-com.translate.goog/test'),'https://my-site.com/test')
  assert.throws(()=>ctx.originalSite('https://user@example.com/'))
  fromReader({data:'MTCHAPTER ["javascript:alert(1)"]'})
  assert.equal(sent.length,1)
  fromReader({data:'MTCHAPTER ["https://reader.example/1","https://reader.example/2"]'})
  assert.equal(sent[1][0].links,'https://reader.example/1\nhttps://reader.example/2')
  assert.equal(sent[1][1],dest.URL)
  assert.equal(actions.at(-1),'close')
  ctx.frame={}
  fromReader({data:'MTCHAPTER ["https://reader.example/3"]'})
  assert.equal(sent.length,2)
})

test('Windows verification link is independent of the clipboard and login polling', async () => {
  const url = 'https://github.com/login/device'
  assert.ok(html.includes('id="deviceLink" href="'+url+'" dir="ltr" target="_blank" rel="noopener noreferrer">'+url+'</a>'))
  const nodes = {}
  let opened=0, selected=''
  const $ = id=>nodes[id]??={textContent:''}
  const ctx = {$, t:key=>key, statusData:{windows:true},navigator:{},
    getSelection:()=>({selectAllChildren:node=>{selected=node.textContent}})}
  vm.runInNewContext(html.slice(html.indexOf('async function copyCode()'),html.indexOf('function clock()')),ctx)
  $('deviceLink').click=()=>{$('deviceLink').onclick({preventDefault:()=>assert.fail()});opened++}
  ctx.renderDevice({Busy:'login'})
  assert.equal($('device').hidden,false)
  assert.equal($('codeRow').hidden,true)
  const pending={Busy:'login',Code:'ABCD-1234'}
  ctx.renderDevice(pending)
  assert.equal($('codeRow').hidden,false)
  $('deviceLink').click()
  assert.equal(selected,'')
  $('confirm').onclick()
  assert.equal(opened,2)
  assert.equal(selected,pending.Code)
  ctx.navigator.clipboard={writeText:v=>assert.equal(v,pending.Code)}
  await $('copyCode').onclick()
  ctx.renderDevice(pending)
  assert.equal($('copyCode').textContent,'copied')
  assert.equal(opened,2)
  ctx.renderDevice({Name:'other'})
  assert.equal($('device').hidden,true)
  assert.equal($('code').textContent,'')
})

test('Cloud sends selected HTTPS image links in reading order only after consent', () => {
  let receive, fromReader, approve=false
  const actions=[], sent=[]
  const frame={contentWindow:{postMessage:(data,origin)=>sent.push([data,origin])}}
  const dest={URL:'https://demo.gradio.live',Proof:'key'}
  const webview={postMessage:s=>actions.push(s),addEventListener:(_,fn)=>{fromReader=fn}}
  const ctx={window:{chrome:{webview}}, URL,frame, DIRECT:-2, active:0,statusData:{android:false},
    currentEndpoint:()=>dest, $:()=>({hidden:false}), t:s=>s, confirm:()=>approve,
    addEventListener:(type,fn)=>{if(type==='message')receive=fn},
    warn:()=>assert.fail('unexpected bridge failure')}
  vm.runInNewContext(script,ctx)
  receive({source:frame.contentWindow,origin:dest.URL,data:{type:'mtOpenSite',url:'https://reader.example/1'}})
  const data=JSON.stringify(['https://images.example/2.jpg','https://images.example/10.jpg'])
  fromReader({data})
  assert.equal(sent.length,0)
  approve=true
  fromReader({data:'["https://user:password@images.example/1"]'})
  assert.equal(sent.length,0)
  fromReader({data})
  assert.equal(sent[0][0].links,JSON.parse(data).join('\n'))
  assert.equal(sent[0][1],dest.URL)
  assert.equal(sent[0][0].proof,dest.Proof)
  assert.equal(actions.at(-1),'close')
})

test('local source access is independent of sharing the Cloud profile and bound to the frame',async()=>{
  const sent=[],reads=[]
  const dest={URL:'https://demo.gradio.live',Proof:'key',share:false,sources:true}
  const frame={contentWindow:{postMessage:(data,origin)=>sent.push([data,origin])}}
  let receive
  const ctx={window:{},URL,frame,DIRECT:-2,active:-2,statusData:{android:false},localSources:[],currentEndpoint:()=>dest,
    addEventListener:(type,fn)=>{if(type==='message')receive=fn},
    api:async op=>{reads.push(op);return '[]'},
    sourceMetadata:async(req,rows,read)=>{await read('https://mangadex.org/','id');return {cards:[{}]}}}
  vm.runInNewContext(script,ctx)
  const replies=[]
  const send=(data,origin=dest.URL)=>receive({source:frame.contentWindow,origin,data,ports:[{
    postMessage:result=>replies.push(result.ok),close(){}
  }]})
  const request={type:'mtSourceQuery',request:{op:'browse'}}
  await send({type:'mtSourceHello'})
  assert.equal(sent[0][0].allowed,true)
  await send(request,'https://different.example')
  await send(request)
  dest.share=true
  dest.sources=false
  await send(request)
  assert.deepEqual(reads,['sourceRead'])
  assert.deepEqual(replies,[true,false])
})

test('Android tries its own reader first, then the on-device controller', async()=>{
  const read=html.slice(html.indexOf('async function readOnDevice('),html.indexOf('/*SOURCE_PARSER*/'))
  const calls=[]
  const ctx={statusData:{android:true},secret:'local',api:async op=>{calls.push(op);return 'controller'},
    fetch:async(path,opts)=>{
      assert.equal(path,'/device-source?url=https%3A%2F%2Fasmotoon.com%2F')
      assert.equal(opts.headers['X-Cloud'],'local')
      assert.equal(opts.credentials,'omit')
      calls.push('android')
      return {ok:calls.length===1,text:async()=>'native'}
    }}
  vm.runInNewContext(read,ctx)
  assert.equal(await ctx.readOnDevice('https://asmotoon.com/','1'),'native')
  assert.equal(await ctx.readOnDevice('https://asmotoon.com/','1'),'controller')
  assert.deepEqual(calls,['android','android','sourceRead'])
})
