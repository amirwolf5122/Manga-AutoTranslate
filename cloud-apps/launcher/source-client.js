// Shared by the browser and the local Cloud controller. Only metadata is
// requested here. Chapter images are fetched by the translation backend.
async function sourceMetadata(req, catalog, read) {
  const fail=()=>{throw Error('ارتباط با منبع برقرار نشد.')};
  const {op,source,adult}=req;
  if(op==='catalog')return {sources:catalog.filter(r=>adult||r[4]!=='NSFW')};
  const row=catalog.find(r=>r[3]===source);
  if(!row||(!adult&&row[4]==='NSFW')||!['browse','chapters','brief','cover'].includes(op))fail();
  const base=new URL(row[1]),host=base.hostname.replace(/^www\./,'');
  const page=Math.min(500,Math.max(1,parseInt(req.page,10)||1)), q=String(req.q||'').slice(0,150);
  const genre=String(req.genre||''),latest=!!req.latest,lang=row[2];
  const allowed=u=>u.protocol==='https:'&&!u.port&&!u.username&&!u.password;
  function link(raw,cover=false){
    if(!raw)return '';
    try{
      const u=new URL(raw,base);
      if(u.protocol==='http:')u.protocol='https:';
      if(!allowed(u)||(!cover&&u.hostname.replace(/^www\./,'')!==host))return '';
      u.hash='';return u.href
    }catch{return ''}
  }
  const series=link(req.manga_url);
  if(op!=='browse'&&!series)fail();
  const get=async(path,params={})=>{
    const url=new URL(path,base);
    if(url.protocol==='http:')url.protocol='https:';
    if(!allowed(url)||(url.hostname.replace(/^www\./,'')!==host&&!(host==='mangadex.org'&&url.hostname==='api.mangadex.org')))fail();
    for(const [key,v] of Object.entries(params))for(const value of [].concat(v)){
      if(value!=null&&value!=='')url.searchParams.append(key,value);
    }
    return read(url.href,row[3]);
  };
  const json=async(path,params)=>JSON.parse(await get(path,params));
  const cards=[],chapters=[],seen=new Set();
  // Date.parse("0") is January 2000 in Chromium. A missing timestamp,
  // a bare chapter number or a clock must not become a release date.
  const date=v=>{
    const value=String(v??'').trim();
    if(!value)return 0;
    if(/^\d+$/.test(value)){
      const n=Number(value);
      if(n>=946684800&&n<=4102444800)return n*1000;
      return n>=946684800000&&n<=4102444800000?n:0;
    }
    if(/^(?:just now|now|today|moments ago)$/i.test(value))return Date.now();
    if(/^yesterday$/i.test(value))return Date.now()-86400000;
    const rel=value.match(/^(\d+|an?)\s*(mo(?:nth)?s?|m(?:in(?:ute)?s?)?|s(?:ec(?:ond)?s?)?|h(?:ou?rs?|rs?)?|d(?:ays?)?|w(?:eeks?|ks?)?|y(?:ears?|rs?)?)(?:\s+ago)?$/i);
    if(rel){
      const unit=rel[2].toLowerCase();
      const seconds={s:1,m:60,h:3600,d:86400,w:604800,mo:2592000,y:31536000};
      return Date.now()-(/^a/i.test(rel[1])?1:Number(rel[1]))*seconds[unit.startsWith('mo')?'mo':unit[0]]*1000;
    }
    const parts=value.match(/^(\d{1,2})([-./])(\d{1,2})\2(\d{4})$/);
    if(parts){
      const [,x,sep,y,year]=parts;
      const [m,d]=sep==='.'||+x>12?[+y,+x]:[+x,+y];
      const ms=Date.UTC(+year,m-1,d);
      return new Date(ms).getUTCMonth()===m-1&&d>0?ms:0;
    }
    if(!/^(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[T ].*)?|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})$/.test(value))return 0;
    return Date.parse(value)||0;
  };
  function card(raw,title,cover,last=null,nsfw=false){
    const url=link(raw);
    if(!url||!title||seen.has(url)||nsfw&&!adult||cards.length>=100)return;
    seen.add(url);cards.push({url,title:String(title).trim().replace(/^(.{4,})\s+\1$/,'$1').slice(0,220),cover:link(cover,true),last,adult:nsfw})
  }
  function chapter(raw,num,title,uploaded,locked=false){
    const url=link(raw);
    if(!url||seen.has(url))return;
    const n=num!=null&&String(num).trim()!==''&&Number.isFinite(+num)?+num:null;
    seen.add(url);chapters.push({url,number:n,name:String(title||(n==null?'Chapter':'Chapter '+n)).slice(0,240),uploaded:date(uploaded),locked:!!locked});
  }
  async function assignIds(list){
    await Promise.all(list.map(async x=>{
      const text=(op==='browse'?source+'|':'')+x.url;
      const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text)));
      x.id=bytes.slice(0,6).reduce((n,b)=>n*256+b,0)%2000000000+1;
    }))
  }
  let more=false,coverURL='';
  if(host==='mangadex.org'){
    const api='https://api.mangadex.org/',ratings=adult?['safe','suggestive','erotica','pornographic']:['safe','suggestive'];
    const translated=lang==='all'?null:({'es-419':'es-la',fil:'tl','zh-hans':'zh','zh-hant':'zh-hk'}[lang.toLowerCase()]||lang.toLowerCase());
    const image=m=>{
      const f=m.relationships?.find(x=>x.type==='cover_art')?.attributes?.fileName;
      return f?('https://uploads.mangadex.org/covers/'+m.id+'/'+f+'.256.jpg'):'';
    };
    if(op==='browse'){
      // Title metadata can advertise languages for which the feed is empty.
      // Build Latest from releases that have pages in the requested language.
      if(latest&&!q&&!genre){
        const limit=60,offset=(page-1)*limit;
        const d=await json(api+'chapter',{limit,offset,'order[publishAt]':'desc','translatedLanguage[]':translated,
          'includes[]':'manga',includeExternalUrl:0,includeFuturePublishAt:0,'contentRating[]':ratings});
        for(const entry of d.data){
          const a=entry.attributes,m=entry.relationships?.find(x=>x.type==='manga');
          if(!m?.attributes||a.externalUrl||!(a.pages>0))continue;
          const t=m.attributes.title||{},title=t[translated]||t.en||Object.values(t)[0];
          card('/title/'+m.id,title,'',{number:a.chapter==null?null:Number(a.chapter),uploaded:date(a.publishAt),url:link('/chapter/'+entry.id)},
            ['erotica','pornographic'].includes(m.attributes.contentRating));
        }
        if(cards.length){
          const ids=cards.map(c=>c.url.split('/').pop());
          try{
            const covers=await json(api+'manga',{'ids[]':ids,limit:ids.length,'includes[]':'cover_art','contentRating[]':ratings});
            const files=new Map(covers.data.map(m=>[m.id,image(m)]));
            cards.forEach((c,i)=>c.cover=link(files.get(ids[i]),true));
          }catch{/* Cover loading can retry separately. */}
          await assignIds(cards);
          return {cards,more:offset+d.data.length<Math.min(d.total,10000)};
        }
        return {cards:[],more:false};
      }
      const params={limit:24,offset:(page-1)*24,'includes[]':'cover_art','contentRating[]':ratings,'availableTranslatedLanguage[]':translated,hasAvailableChapters:'true',title:q};
      params[latest?'order[latestUploadedChapter]':q?'order[relevance]':'order[followedCount]']='desc';
      if(genre){
        const tags=await json(api+'manga/tag');
        const tag=tags.data.find(t=>t.attributes.name.en.toLowerCase().replace(/ /g,'-')===genre);
        if(!tag)return {genreUnsupported:true,cards:[]};
        params['includedTags[]']=tag.id;
      }
      const d=await json(api+'manga',params);
      more=d.total>params.offset+24;
      for(const m of d.data){
        const a=m.attributes,t=a.title||{};
        card('/title/'+m.id,t[lang]||t.en||Object.values(t)[0],image(m),null,['erotica','pornographic'].includes(a.contentRating));
      }
    }else{
      const id=new URL(series).pathname.match(/^\/title\/([a-f0-9-]{36})/i)?.[1];if(!id)fail();
      if(op==='cover')return {cover:image((await json(api+'manga/'+id,{'includes[]':'cover_art'})).data)};
      for(let offset=0;offset<10000;){
        let d;
        const limit=Math.min(op==='brief'?10:500,10000-offset);
        try{
          d=await json(api+'manga/'+id+'/feed',{limit,offset,'translatedLanguage[]':translated,'order[chapter]':'desc','contentRating[]':ratings,includeExternalUrl:0,includeFuturePublishAt:0});
        }catch(e){
          if(!chapters.length)throw e;
          more=true;break;
        }
        const before=chapters.length;
        for(const c of d.data){
          const a=c.attributes;
          if(a.externalUrl||!(a.pages>0))continue;
          const label=a.chapter==null?(a.title||'Oneshot'):['Chapter '+a.chapter,a.title].filter(Boolean).join(' · ');
          const old=chapters.length;
          chapter('/chapter/'+c.id,a.chapter,label,a.publishAt);
          if(chapters.length>old&&!translated)chapters.at(-1).scanlator=a.translatedLanguage;
        }
        offset+=d.data.length;
        if((op==='brief'&&chapters.length)||offset>=d.total)break;
        if(!d.data.length||offset>=10000||(before&&chapters.length===before)){more=true;break}
      }
    }
  }else{
    // Inert templates never execute scripts or load images from fetched HTML.
    const doc=html=>{const n=document.createElement('template');n.innerHTML=html;return n.content};
    const attr=(n,k)=>n?.getAttribute(k)||'';
    const text=n=>n?.textContent.replace(/\s+/g,' ').trim()||'';
    const num=s=>s?.match(/(?:ch(?:apter)?|episode|ep|cap(?:itulo)?)[\s.:_-]*(\d+(?:\.\d+)?)/i)?.[1]||s?.match(/^\s*(\d+(?:\.\d+)?)\s*$/)?.[1];
    // Match localized chapter URLs only within this work. Read the number
    // before dates, views and other counters are joined into the visible label.
    function localizedNumber(work,target,a){
      const slug=work.split('/').pop();
      if(!slug||work.split('/').length<3)return;
      let part=target.replace(/\/$/,'');
      if(part.startsWith(work+'/'))part=part.slice(work.length+1);
      else{
        part=part.replace(/^\/(?:leer|ler|oku|capitulo|comic-episode)\//i,'/').slice(1);
        if(!part.startsWith(slug+'/')&&!part.startsWith(slug+'-'))return;
        part=part.slice(slug.length+1);
        if(/^\d+(?:\.\d+)?$/.test(part)&&/^\/(?:leer|ler|oku|capitulo)\//i.test(target))return part;
      }
      if(/^leer\/\d+$/.test(part)){
        const heading=text(a).match(/\bcap(?:[ií]tulo)?\.?\s*(\d+(?:\.\d+)?)/i);
        if(heading)return heading[1];
      }
      const decimal=part.match(/^(\d+)-(\d+)-bolum-oku$/);
      if(decimal)return decimal[1]+'.'+decimal[2];
      if(host==='aethonwebcomics.com')part=part.replace(/-sneak-peek$/,'');
      return part.match(/^(?:capitulo\/)?(?:capitulo|cap|bolum|chuong|chap|episode|leer)[-_/](\d+(?:\.\d+)?)(?:-son)?$/i)?.[1]
        ??part.match(/^(\d+(?:\.\d+)?)-bolum(?:-oku)?$/i)?.[1];
    }
    // Adjacent spans can turn "12" and "12 hours ago" into "1212".
    // Keep headings, timestamps and numeric chapter paths separate.
    function chapterInfo(a){
      if(!a)return {};
      const href=link(attr(a,'href'));
      const path=href?new URL(href).pathname:'';
      const exact=path.match(/\/chapter\/(\d+(?:\.\d+)?)\/?$/i)?.[1];
      const time=a.querySelector('time,[datetime],.chapter-release-date,.chapterdate');
      const heading=Array.from(a.querySelectorAll('span,h2,h3,b,strong')).find(x=>!x.children.length&&/^(?:ch(?:apter)?|ep(?:isode)?)\.?\s*#?\s*\d+(?:\.\d+)?$/i.test(text(x)));
      let label=text(heading)||text(a)||attr(a,'title');
      let n=num(label);
      // Some CMS paths contain opaque database IDs. Trust a numeric path
      // only on Asura or when there is direct evidence of a joined date.
      if(exact && (host==='asurascans.com'||host==='asuracomic.net'||(n?.startsWith(exact)&&n!==exact&&/\bago\b/i.test(label)))){
        if(n!==exact||!heading)label='Chapter '+exact;
        n=exact;
      }
      let uploaded=date(attr(time,'datetime'))||date(text(time))||
        date(text(a.querySelector('div:last-child > span:last-child, :scope > span:last-child')));
      if(!uploaded){
        const row=a.closest?.('.wp-manga-chapter,.eph-num,li');
        const box=row?.querySelectorAll?.('a[href]').length===1?row:a;
        for(const node of box.querySelectorAll('time,[datetime],.date,.chapter-release-date,.chapterdate,small,span,p')){
          if(node.children?.length&&!attr(node,'datetime'))continue;
          uploaded=date(attr(node,'datetime'))||date(text(node));
          if(uploaded)break;
        }
      }
      return {label,n:n??num(path),uploaded};
    }
    const src=n=>attr(n,'data-src')||attr(n,'data-lazy-src')||attr(n,'data-original')||attr(n,'src');
    const comix=host==='comix.li'||host==='comix.ws';
    function comixCard(x){
      if(!x?.title||(!x.url&&!x.hid))return;
      const n=x.latestChapter??x.latest_chapter;
      card(x.url||'/title/'+x.hid+'-'+x.slug,x.title,x.poster?.medium||x.poster?.large,n?{number:Number(n.number??n)||null,uploaded:date(x.chapter_updated_at||x.chapterUpdatedAt)}:null,!!x.is_nsfw||['erotica','pornographic'].includes(x.contentRating||x.content_rating));
    }
    if(genre&&!['mangapill.com','weebcentral.com'].includes(host)&&!comix)return {genreUnsupported:true,cards:[]};
    if(comix&&op!=='cover'){
      const genres={action:6,romance:23,comedy:9,drama:11,fantasy:12,adventure:7,isekai:16,'slice-of-life':25,mystery:20,horror:15,psychological:22,'sci-fi':24};
      const hid=series&&new URL(series).pathname.match(/^\/title\/([\w]+)/)?.[1];
      if(genre&&!genres[genre])return {genreUnsupported:true,cards:[]};
      if(op==='browse'||hid){
        try{
          for(let p=op==='browse'?page:1;;p++){
            const params=op==='browse'?{page:p,limit:28,keyword:q,'genres_in[]':genres[genre],[latest?'order[chapter_updated_at]':'order[score]']:q?null:'desc'}:{page:p,limit:100,'order[number]':'desc'};
            const d=(await json('/api/v1/manga'+(op==='browse'?'':'/'+hid+'/chapters'),params)).result;
            for(const x of d.items){
              if(op==='browse'){
                comixCard(x);
              }else chapter(x.url||series.replace(/\/$/,'')+'/'+x.id+'-chapter-'+x.number,x.number,x.name,x.created_at||x.createdAt,x.locked);
            }
            more=p<Number(d.meta?.lastPage||d.meta?.last_page||1);
            if(op==='browse'||op==='brief'||!more||p>=50||!d.items.length)break;
          }
        }catch(err){if(chapters.length)throw err}
      }
    }
    if(op==='browse'&&!cards.length){
      let html;
      if(host==='assortedscans.com')html=await get('/reader/');
      else if(host==='asmotoon.com')html=await get('/',{q});
      else if(host==='mgeko.cc'){
        const d=await json('/browse-comics/data/',{page,q,sort:q?null:latest?'latest':'popular_weekly'});
        html=d.results_html;more=page<d.num_pages;
      }else if(host==='weebcentral.com'&&latest&&!q&&!genre)html=await get('/latest-updates/'+page);
      else if(host==='weebcentral.com')html=await get('/search/data',{limit:24,offset:(page-1)*24,text:q,sort:latest?'Latest Updates':'Popularity',order:'Descending',display_mode:'Minimal Display',included_tag:genre});
      else if(host==='mangapill.com')html=await get(q||genre?'/search':latest?'/chapters':'/mangas/new',{q,genre,page});
      else if(host==='asurascans.com')html=latest&&!q&&page===1?await get('/'):await get('/browse',{page,search:q});
      else if(comix){
        if(genre||page>1)fail();
        html=await get(q?'/browse':'/',{keyword:q});
      }
      else if(host==='webtoons.com'&&!q&&page===1)html=await get('/en/');
      else if(host==='mangafire.to')html=await get(q?'/search':'/',{keyword:q,page:page>1?page:null});
      else html=await get(q?'/':page>1?'/page/'+page+'/':base.href,{s:q,post_type:q?'wp-manga':null});
      let root=doc(html);
      if(host==='asmotoon.com'){
        const anchors=[...root.querySelectorAll('.ru-title a[href]'),...root.querySelectorAll('a[data-slide-card][title][href]')];
        for(const a of anchors){
          const box=a.closest('article')||a,title=attr(a,'title')||text(a);
          if(!title.toLowerCase().includes(q.toLowerCase()))continue;
          const n=num(text(box.querySelector('.ru-ch')));
          card(attr(a,'href'),title,src(box.querySelector('img')),n?{number:+n,uploaded:date(attr(box.querySelector('time'),'datetime'))}:null);
        }
        const items=cards.slice((page-1)*24,page*24);
        await assignIds(items);
        return {cards:items,more:cards.length>page*24};
      }
      if(!comix&&root.querySelector('meta[name="generator"][content^="MangAdventure"],section.series .series-title a[href*="/reader/"]')){
        if(host!=='assortedscans.com')root=doc(await get('/reader/'));
        const works=[];
        for(const box of root.querySelectorAll('section.series')){
          const a=box.querySelector('.series-title a[href]'),title=text(a),url=link(attr(a,'href'));
          if(!url||!/^\/reader\/[^/]+\/?$/.test(new URL(url).pathname)||!title.toLowerCase().includes(q.toLowerCase()))continue;
          const ch=box.querySelector('.series-chapter a[href]'),n=num(text(ch));
          const last=ch?{number:n==null?null:+n,uploaded:date(attr(ch.parentElement.querySelector('time'),'datetime'))}:null;
          works.push([url,title,src(box.querySelector('img.cover')),last]);
        }
        if(latest)works.sort((a,b)=>(b[3]?.uploaded||0)-(a[3]?.uploaded||0));
        for(const item of works.slice((page-1)*24,page*24))card(...item);
        await assignIds(cards);
        return {cards,more:works.length>page*24};
      }
      if(comix){
        // Public home page hydration data. Never load or execute page scripts.
        const initial=root.querySelector('script#initial-data[type="application/json"]');
        if(initial){
          const queries=JSON.parse(initial.textContent)?.queries||{};
          for(const [key,value] of Object.entries(queries)){
            let parts;
            try{parts=JSON.parse(key)}catch{continue}
            const [type,section,args]=parts;
            if(type!=='manga')continue;
            if(q?args?.keyword!==q:latest?args?.order?.chapter_updated_at!=='desc':section!=='top')continue;
            for(const item of (value?.items||value?.data||value||[]))comixCard(item);
            if(cards.length)break;
          }
        }
      }
      for(const a of root.querySelectorAll('a[href]')){
        const href=link(attr(a,'href'));
        if(host==='webtoons.com'){
          if(href&&/^\/en\/[\w-]+\/[\w-]+\/list\?title_no=\d+$/.test(href.slice(base.origin.length))){
            const img=a.querySelector('img');
            card(href,attr(img,'alt')||text(a.querySelector('.subj')),src(img));
          }
          continue;
        }
        if(!href||/\/(?:capitulo|bolum|chuong|chap|leer)[-_/]\d|\/\d+(?:\.\d+)?-bolum\b/i.test(href)||!/(?:mangas?|manhwa|manhua|series?|seri|titles?|projects?|webcomics?|comics?|webtoons?|novel|read|komik|obras?|truyen(?:-tranh)?|books?|detail)\/[^/]+/i.test(href)||/\/(chapter|episode|reader)|-chapter-\d/i.test(href))continue;
        let box=a.closest('article,.bsx,.page-item-detail,.manga-item,.comic-card,.c-tabs-item__content,.uta,li')||a.parentElement;
        if(host==='mangapill.com'){
          if(!/^\/manga\/\d+\//.test(new URL(href).pathname))continue;
          if(!box.querySelector('img')&&box.parentElement?.querySelector('a[href*="/chapters/"] img'))box=box.parentElement;
        }
        const img=a.querySelector('img')||box?.querySelector('img');
        const title=attr(a,'title')||(host==='mangapill.com'?text(a):'')||text(box?.querySelector('.post-title,.comic-card__title,.tt'))||attr(img,'alt').replace(/ cover$/i,'')||text(box?.querySelector('h3,h2'))||text(a);
        if(!title||title.length>280)continue;
        const ch=box?.querySelector('a[href*="chapter"],.chapter,.epxs');
        const {n,uploaded}=chapterInfo(ch);
        card(href,title,src(img),n!=null?{number:+n,url:link(attr(ch,'href')),uploaded:uploaded||date(attr(box?.querySelector('time'),'datetime'))}:null,/\b(nsfw|adult|18\+)\b/i.test(text(box?.querySelector('.rating,.adult,.badge'))));
      }
      more=more||!!root.querySelector('a[rel=next],.pagination .next');
      if(!cards.length&&!q)fail();
    }else if(op!=='browse'&&!chapters.length){
      let path=series;
      if(host==='weebcentral.com'&&op!=='cover'){
        const id=new URL(series).pathname.match(/^\/series\/([\w-]+)/)?.[1];
        if(id)path='/series/'+id+'/full-chapter-list';
      }
      let root=doc(await get(path));
      if(op==='cover')return {cover:link(attr(root.querySelector('meta[property="og:image"]'),'content')||src(root.querySelector('.summary_image img,.thumb img,img.cover')),true)};
      if(host==='asmotoon.com'){
        const list=root.querySelector('#chapters-list[data-series-uid][data-series-slug]');
        if(list){
          const d=await json('/',{_chapters_html:1,series_uid:list.dataset.seriesUid,series_slug:list.dataset.seriesSlug});
          if(!d.success)fail();
          root=doc(d.rows_html||'');
        }
      }
      const seriesPath=new URL(series).pathname.replace(/\/$/,'');
      if(['xcomic.me','xcomic.net','comik.to'].includes(host)&&/^\/title\/[\w-]+$/.test(seriesPath)){
        // A title links to editions, each with its own paginated chapter list.
        const flags={'🇬🇧':'en','🇺🇸':'en','🇦🇺':'en','🇨🇦':'en','🇮🇷':'fa','🇸🇦':'ar','🇪🇬':'ar',
          '🇫🇷':'fr','🇩🇪':'de','🇮🇹':'it','🇵🇱':'pl','🇪🇸':'es','🇲🇽':'es-419','🇦🇷':'es-419',
          '🇵🇹':'pt','🇧🇷':'pt-br','🇷🇺':'ru','🇺🇦':'uk','🇹🇷':'tr','🇮🇩':'id','🇻🇳':'vi',
          '🇹🇭':'th','🇯🇵':'ja','🇰🇷':'ko','🇨🇳':'zh-hans','🇹🇼':'zh-hant','🇭🇰':'zh-hant'};
        const editions=[];
        for(const box of root.querySelectorAll('.border.border-base-300')){
          const a=box.querySelector('a[href*="/source/"]'),url=link(attr(a,'href'));
          if(!url||!/^\/source\/[\w-]+$/.test(new URL(url).pathname))continue;
          const label=text(box),code=flags[label.slice(0,4)];
          const count=Number(label.match(/([\d,]+)\s+chapters?\b/i)?.[1]?.replace(/,/g,'')||0);
          if(lang==='all'||code===lang.toLowerCase()||code?.split('-')[0]===lang)editions.push({url,count});
        }
        if(!editions.length)fail();
        const edition=editions.sort((a,b)=>b.count-a.count)[0];
        let last=1;
        const numbers=new Set();
        for(let i=1;i<=Math.min(last,25);i++){
          let part;
          try{part=doc(await get(edition.url,i===1?{}:{page:i}))}
          catch(e){if(!chapters.length)throw e;more=true;break}
          for(const a of part.querySelectorAll('a[href]')){
            const url=link(attr(a,'href'));if(!url)continue;
            const target=new URL(url);
            if(target.pathname===new URL(edition.url).pathname&&/^\?page=\d+$/.test(target.search)){
              last=Math.max(last,Number(target.searchParams.get('page')));continue;
            }
            if(!/^\/chapter\/[\w-]+$/.test(target.pathname))continue;
            const {n,label,uploaded}=chapterInfo(a);
            if(n!=null)numbers.add(Number(n));
            chapter(url,n,label,uploaded);
          }
          if(op==='brief'&&chapters.length)break;
        }
        if(!chapters.length)fail();
        more=op!=='brief'&&(last>25||numbers.size<edition.count);
      }else{
      // Asura embeds its complete public list separately from the rendered
      // links. Keep the chapter number, title and publication date independent.
      let expected=0;
      if((host==='asurascans.com'||host==='asuracomic.net')&&seriesPath.startsWith('/comics/')){
        for(const node of root.querySelectorAll('astro-island[props]')){
          let props;
          try{props=JSON.parse(attr(node,'props'))}catch{continue}
          const entries=props?.chapters?.[1],slug=props?.seriesSlug?.[1];
          const work=seriesPath.slice('/comics/'.length);
          if(!Array.isArray(entries)||typeof slug!=='string'||!slug||!(work===slug||work.startsWith(slug+'-')))continue;
          expected=Number(props.totalChapters?.[1])||0;
          for(const pair of entries){
            const ch=pair?.[1],raw=String(ch?.number?.[1]??'');
            if(!/^\d+(?:\.\d+)?$/.test(raw))continue;
            const unlock=date(ch.early_access_until?.[1]||'');
            const title=ch.title?.[1];
            chapter(seriesPath+'/chapter/'+raw,raw,'Chapter '+raw+(title?' - '+title:''),
              ch.published_at?.[1]||ch.created_at?.[1]||'',!!ch.is_premium?.[1]||unlock>Date.now());
          }
          break;
        }
      }
      const totals=Array.from(root.querySelectorAll('button,[role=tab]'),el=>
        Number(text(el.querySelector?.('[data-tab-count] [data-rolling-number] .sr-only'))||text(el).match(/^(?:cap[ií]tulos|chapters|bölümler)\s*\(?\s*(\d+)\s*\)?$/i)?.[1]||0));
      if(host==='mgeko.cc'&&op==='chapters'){
        // A series preview only includes recent chapters and the first one.
        const all=link(attr(root.querySelector('a[href*="/all-chapters/"]'),'href'));
        if(all&&new URL(all).pathname===seriesPath+'/all-chapters/'){
          try{
            const full=doc(await get(all));
            if(full.querySelectorAll('a[href*="chapter-"]').length>=root.querySelectorAll('a[href*="chapter-"]').length&&
               full.querySelector('a[href*="chapter-"]'))root=full;
            else more=true;
          }catch{more=true}
        }
      }
      if((host==='mangagoku.com'||host==='saiyanmanga.com')&&
         Array.from(root.querySelectorAll('button')).some(x=>/show all chapters/i.test(text(x))))more=true;
      const pages=new Set([1]);
      let previousSize=-1;
      for(;;){
        const reader=root.querySelector('#series-chapters .chapter > a[href]');
        for(const a of root.querySelectorAll(reader?'#series-chapters .chapter > a[href]':'a[href]')){
          if(host==='asmotoon.com'&&a.hasAttribute('data-ch-label')){
            const label=attr(a,'data-ch-label');
            chapter(attr(a,'href'),num(label),label,attr(a,'data-ch-date'),attr(a,'data-ch-locked')==='1');
            continue;
          }
          const href=link(attr(a,'href'));
          if(reader){
            if(href&&new URL(href).pathname.startsWith(seriesPath+'/')){
              const label=text(a)||attr(a,'title');
              const part=new URL(href).pathname.split('/').filter(Boolean).pop();
              chapter(href,num(part)??num(label),label,attr(a.parentElement.querySelector('time'),'datetime'));
            }
            continue;
          }
          if(!href||href===series||seen.has(href))continue;
          if(host==='mgeko.cc'&&new URL(href).pathname.endsWith('/all-chapters/'))continue;
          if((host==='asurascans.com'||host==='asuracomic.net')&&/^(first|latest|new) chapter$/i.test(text(a)))continue;
          const target=new URL(href).pathname;
          if(host==='webtoons.com'){
            const item=a.closest('li._episodeItem[data-episode-no]');
            const u=new URL(href);
            if(item&&target.endsWith('/viewer')&&u.searchParams.get('title_no')===new URL(series).searchParams.get('title_no')){
              chapter(href,attr(item,'data-episode-no'),text(item.querySelector('.subj')),text(item.querySelector('.date')));
            }
            continue;
          }
          if(host==='flamecomics.xyz'){
            if(target.startsWith(seriesPath+'/')&&a.matches('a[class*="chapterWrapper"]')){
              const {n,label,uploaded}=chapterInfo(a);
              if(n!=null)chapter(href,n,label,uploaded);
            }
            continue;
          }
          if(host==='demonicscans.org'){
            const n=new URL(href).searchParams.get('chapter');
            if(a.matches('.chplinks')&&target==='/chaptered.php'&&/^\d+(?:\.\d+)?$/.test(n)){
              chapter(href,n,'Chapter '+n,chapterInfo(a).uploaded);
            }
            continue;
          }
          if(host==='1manga.co'){
            // The chapter slug often ends in a database ID.
            const n=text(a).match(/^#\s*(\d+(?:\.\d+)?)/)?.[1];
            if(n&&target.startsWith('/chapter/'+seriesPath.split('/').pop()+'/')){
              chapter(href,n,'Chapter '+n,text(a.querySelector('small')));
            }
            continue;
          }
          const localized=localizedNumber(seriesPath,target,a);
          if(localized==null&&!(/\/(chapters?|read|reader|episode)\/|[-_/]ch(?:apter)?[-_./]?\d|\/chapter-|\/episode-/i.test(href)||a.closest('.wp-manga-chapter,.chapter-list,.eplister,#chapterlist,.chapters .chapter-title-rtl,.chapters .chapter-title')))continue;
          const family=seriesPath.match(/^\/(manga|manhwa|series|comic|comics|webtoon|title|novel)\//i)?.[0];
          if(family&&target.startsWith(family)&&/\/(?:chapter|episode|ch)[/-]/i.test(target)&&!target.startsWith(seriesPath+'/'))continue;
          let {n,label,uploaded}=chapterInfo(a);
          n=localized??n;
          if(a.closest('.chapters .chapter-title-rtl,.chapters .chapter-title')){
            if(!target.startsWith(seriesPath+'/'))continue;
            n=n??label.match(/(?:^|\s)(\d+(?:\.\d+)?)$/)?.[1];
          }
          chapter(href,n,label,uploaded,!!a.querySelector('.locked,[data-locked=true]'));
        }
        if(chapters.length===previousSize){more=true;break}
        previousSize=chapters.length;
        // Only follow an explicit next page of this work, never adjacent
        // series, comments, or arbitrary query parameters.
        if(!chapters.length)break;
        const key=host==='manhwaz.cc'?'chapterPage':'page';
        const titleId=host==='webtoons.com'?new URL(series).searchParams.get('title_no'):null;
        let u;
        for(const next of root.querySelectorAll('a[rel~=next][href],.pagination a.next[href],a[href*="?chapterPage="],.paginate a[href]')){
          let candidate;
          try{candidate=new URL(attr(next,'href'),series)}catch{continue}
          if(candidate.origin!==base.origin||candidate.pathname.replace(/\/$/,'')!==seriesPath||candidate.hash)continue;
          const params=new URL(candidate.href).searchParams;
          if(titleId){
            if(params.get('title_no')!==titleId)continue;
            params.delete('title_no');
          }
          if(params.toString()!==key+'='+(pages.size+1))continue;
          u=candidate;break;
        }
        if(!u)break;
        const pageNo=pages.size+1;
        if(pages.size>=25){more=true;break}
        pages.add(pageNo);
        try{root=doc(await get(u.href))}catch{more=true;break}
        if(!root.querySelector('a[href]')){more=true;break}
      }
      if(chapters.length>1&&chapters.length<=3&&Math.abs(chapters[0].number-chapters[1].number)>3)more=true;
      if(expected>chapters.length||totals.some(n=>n>chapters.length))more=true;
      }
    }
  }
  if(op==='browse'){await assignIds(cards);return {cards,more}}
  if(!chapters.length)fail();
  chapters.sort((a,b)=>(b.number??-1)-(a.number??-1)||b.uploaded-a.uploaded);
  if(op==='brief'){
    const [first,last]=[chapters[0],chapters[chapters.length-1]];
    const partial=more||chapters.length<=3&&last.number!=null&&first.number-last.number>3;
    return {latest:first,partial};
  }
  await assignIds(chapters);
  return {chapters,latest:chapters[0],partial:more};
}
