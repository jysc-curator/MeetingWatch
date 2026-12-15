'use strict';
const $ = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const esc = text => String(text ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = name => '<svg aria-hidden="true"><use href="#' + name + '"/></svg>';
const shortDate = new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});
const stamp = date => shortDate.format(new Date(date+'T00:00:00Z'));
const plural = (count, word) => count.toLocaleString()+' '+word+(count===1?'':'s');
const day = s => /^\d{4}-\d{2}-\d{2}$/.test(s || '') ? s : '';
const perPage = 10;
let meetings = [], cities = [], asOf = '', loaded = false, current, matches;

function link(name, url, symbol='external') {
  if (!url || !/^https:\/\//i.test(url)) return '';
  return '<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(name)+icon(symbol)+'</a>';
}
function sources(m) {
  return '<div class="source-links">'+link('Agenda',m.agenda,'file')+link('Minutes',m.minutes,'file')+
    (m.archive && m.archived ? link('MyTown',m.archive) : '')+
    (!m.agenda || m.unconfirmed || m.status==='Canceled' ? link('Official source',m.source) : '')+'</div>';
}
function plain(value) {
  return String(value).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
    .replace(/[‐‑‒–—−]/g,'-').replace(/[’‘]/g,"'").replace(/\s+/g,' ').trim();
}
function terms(query) {
  const words = [...plain(query).matchAll(/"([^"]+)"|[^"\s]+/g)].map(m=>m[1]||m[0]);
  return [...new Set(words)].filter(Boolean).sort((a,b)=>b.length-a.length);
}
function includesTerm(text,term) {
  if (!/\b\d{4}-\d+$/.test(term)) return text.includes(term);
  // Do not connect Ordinance 2026-1 to Ordinance 2026-19.
  let offset = -1;
  while ((offset=text.indexOf(term,offset+1))!==-1) {
    if (!/\d/.test(text[offset+term.length]||'')) return true;
  }
  return false;
}
// Literal matches only. Neither the query nor source text becomes executable markup.
function marked(text, tokens) {
  if (!tokens.length) return esc(text);
  const folded = plain(text);
  let at=0, html='';
  while (at<text.length) {
    let first=-1, len=0;
    for (const t of tokens) {
      const pos=folded.indexOf(t,at);
      if (pos!==-1 && (first===-1 || pos<first)) { first=pos; len=t.length; }
    }
    if (first===-1) return html+esc(text.slice(at));
    html+=esc(text.slice(at,first))+'<mark>'+esc(text.slice(first,first+len))+'</mark>';
    at=first+len;
  }
  return html;
}
function excerpt(text, tokens, max) {
  if (text.length<=max) return marked(text,tokens);
  const haystack=plain(text);
  const positions=tokens.map(t=>haystack.indexOf(t)).filter(n=>n>=0);
  let start=positions.length ? Math.max(0,Math.min(...positions)-60) : 0;
  if (start) start=Math.max(0,text.lastIndexOf(' ',start)+1);
  let end=Math.min(start+max,text.length);
  if (end<text.length) end=Math.max(start+max-30,text.lastIndexOf(' ',end));
  return (start?'… ':'')+marked(text.slice(start,end),tokens)+(end<text.length?'…':'');
}
function title(m) {
  if (m.city==='El Paso County') return 'El Paso County Commissioners';
  return m.city+' City Council'+(/work session/i.test(m.session)?' · Work session':/special/i.test(m.session)?' · Special meeting':'');
}
function makeIndex(m) {
  const entries=m.agendaItems.map(text=>({type:'agenda',text}));
  for (const [page,text] of m.motions) entries.push({type:'minutes',page,text});
  for (const entry of entries) entry.search=plain(entry.text);
  return {...m, entries, meta:plain([title(m),m.date,m.session,m.status,stamp(m.date)].join(' '))};
}
function read() {
  const p=new URL(location.href).searchParams;
  const mode=p.get('view')==='timeline'?'timeline':'list';
  return {q:(p.get('q')||'').trim().slice(0,160),city:cities.includes(p.get('city'))?p.get('city'):'',
    from:day(p.get('from')),to:day(p.get('to')),mode,
    agendas:p.get('agendas')==='1',minutes:p.get('minutes')==='1',motions:p.get('motions')==='1',
    page:Math.min(99999,Math.max(1,parseInt(p.get('page'),10)||1)),record:p.get('record')||'',
    sort:['asc','desc'].includes(p.get('sort'))?p.get('sort'):mode==='timeline'?'asc':'desc'};
}
function update(change, push=true) {
  if (!loaded) return;
  const state={...current,record:'',page:1,...change};
  const url=new URL(location.href);
  url.search='';
  for (const key of ['q','city','from','to','record']) if (state[key]) url.searchParams.set(key,state[key]);
  for (const key of ['agendas','minutes','motions']) if (state[key]) url.searchParams.set(key,'1');
  if (state.mode==='timeline') url.searchParams.set('view','timeline');
  if (state.sort!==(state.mode==='timeline'?'asc':'desc')) url.searchParams.set('sort',state.sort);
  if (state.page>1) url.searchParams.set('page',state.page);
  history[push?'pushState':'replaceState']({},'',url);
  render();
}
function reset(extra={}) {
  update({q:'',city:'',mode:'list',sort:'desc',from:'',to:'',agendas:false,minutes:false,motions:false,...extra});
}
function search(m, tokens) {
  const s=current;
  if ((s.from && m.date<s.from) || (s.to && m.date>s.to) ||
      (s.agendas && !m.agendaItems.length) || (s.minutes && !m.minutes) ||
      (s.motions && !m.motions.length)) return null;
  const needed=tokens.filter(t=>!m.meta.includes(t));
  const hits=needed.length?m.entries.filter(e=>needed.every(t=>includesTerm(e.search,t))):m.entries;
  if (needed.length && !hits.length) return null;
  return {m,hits,needed};
}
function badges(m) {
  let tags='';
  if (m.status==='Canceled') tags='<span class="tag muted">Canceled</span>';
  else if (m.unconfirmed) tags='<span class="tag muted">Schedule unconfirmed</span>';
  if (m.agendaItems.length) tags+='<span class="tag">Agenda text</span>';
  if (m.motions.length) tags+='<span class="tag motion">Motion excerpts</span>';
  if (!m.entries.length && m.status!=='Canceled') tags+='<span class="tag muted">'+(m.agenda||m.minutes?'Links only':'Schedule only')+'</span>';
  return '<div class="tags">'+tags+'</div>';
}
function story(item, tokens, length) {
  return '<p class="story '+item.type+'"><strong>'+(item.type==='minutes'?'Minutes'+(item.page?' · p. '+item.page:''):'Agenda')+
    '</strong>'+excerpt(item.text,tokens,length)+'</p>';
}
function card({m,hits,needed},tokens) {
  const timeline=current.mode==='timeline';
  const button='data-open="'+m.id+'"';
  const primary=hits.find(e=>e.type==='agenda' && !/^(?:(?:[A-Z]\d+|\d+\.) )?(?:recognition|proclamation|city council minutes|minutes of|approval of minutes|approve .*minutes|pledge of allegiance|staff emergency|changes\/postponements)/i.test(e.text))||hits[0];
  let sample='';
  if (primary) {
    const stage=timeline && needed.length && primary.type==='agenda' &&
      primary.text.match(/\b(first reading|second reading|final reading|public hearing)\b/i);
    if (stage) sample='<span class="stage">Agenda mentions '+esc(stage[0].toLowerCase())+'</span>';
    sample+=story(primary,needed,timeline?490:205);
    const motion=hits.find(e=>e.type==='minutes');
    if (primary!==motion && motion && needed.length) sample+=story(motion,needed,timeline?390:160);
  } else {
    sample='<p class="story">'+(m.status==='Canceled'?'The city marked this meeting canceled.':
      m.agenda||m.minutes?'Searchable excerpts are unavailable. Check the linked documents.':'Only the calendar listing is available for this date.')+'</p>';
  }
  return '<article><div class="meta"><time datetime="'+m.date+'">'+stamp(m.date)+'</time>'+badges(m)+'</div>'+
    '<h3><button '+button+'>'+marked(title(m),tokens)+'</button></h3>'+sample+
    '<div class="bar bottom">'+sources(m)+'<button class="more" '+button+'>'+
    (needed.length && hits.length>1 ? 'View '+hits.length+' matches' : 'View record')+
    icon('arrow')+'</button></div></article>';
}
function cityOptions(found) {
  const options=['',...cities];
  if (!$('cities').children.length) {
    $('cities').innerHTML=options.map(c=>'<label><input type="radio" name="city" value="'+esc(c)+'">'+
      esc(c||'All jurisdictions')+'<span></span></label>').join('');
  }
  for (const input of all('input[name=city]')) {
    input.checked=input.value===current.city;
    input.parentElement.querySelector('span').textContent=input.value?found.filter(x=>x.m.city===input.value).length:found.length;
  }
}
function render() {
  current=read();
  const s=current, tokens=terms(s.q);
  $('query').value=s.q;
  for (const key of ['from','to','sort']) $(key).value=s[key];
  for (const key of ['agendas','minutes','motions']) $(key).checked=s[key];
  for (const btn of all('[data-mode]')) btn.setAttribute('aria-pressed',String(btn.dataset.mode===s.mode));
  const found=meetings.map(m=>search(m,tokens)).filter(Boolean);
  cityOptions(found);
  matches=found.filter(x=>!s.city||x.m.city===s.city);
  if (s.sort==='asc') matches.reverse();
  const n=matches.length, total=Math.max(1,Math.ceil(n/perPage)), timeline=s.mode==='timeline';
  s.page=Math.min(s.page,total);
  const slice=matches.slice((s.page-1)*perPage,s.page*perPage);
  $('count').textContent=plural(n,'meeting');
  $('description').textContent=s.q?'Results for “'+s.q+'”':n?stamp(matches.at(s.sort==='asc'?0:-1).m.date)+' – '+stamp(matches.at(s.sort==='asc'?-1:0).m.date):'No records in this range';
  $('context').innerHTML=timeline && n?'<p class="note">'+(tokens.length?
    'This timeline groups mentions by meeting date. Check the original documents to confirm that items concern the same case. A motion may cover only one step.':
    'Search for a project, topic or ordinance number to narrow this timeline.')+'</p>':'';
  $('results').className=timeline && n?'chronology':'';
  $('results').innerHTML=n?slice.map(x=>card(x,tokens)).join(''):
    '<div class="empty"><h3>'+(s.from && s.to && s.from>s.to?'Check the date range':'No matching meetings')+
    '</h3><p>'+(s.from && s.to && s.from>s.to?'Choose a start date before the end date.':
    'Try fewer words or a wider date range. Some documents have no searchable text.')+'</p><button data-reset>Clear all filters</button></div>';
  $('position').textContent='Page '+s.page+' of '+total;
  $('prev').disabled=s.page===1; $('next').disabled=s.page===total;
  document.querySelector('.pages').hidden=n<=perPage;
  document.title=(s.q?s.q+' · ':'')+(timeline?'Timeline · ':'')+'MeetingWatch Research';
  const record=meetings.find(m=>m.id===s.record);
  if (record) showRecord(record,tokens);
  else if ($('detail').open) $('detail').close();
}
function dialog(html) {
  $('content').innerHTML=html;
  if (!$('detail').open) $('detail').showModal();
  $('detail').scrollTop=0;
}
function showRecord(m,tokens) {
  const matched=search(m,tokens);
  const active=matched?.needed.length?matched.hits:[];
  const entries=active.concat(m.entries.filter(e=>!active.includes(e)));
  let html='<time>'+stamp(m.date)+'</time><h2 id="heading">'+esc(title(m))+'</h2>'+sources(m);
  if (m.agenda && m.source && !m.unconfirmed) html+='<div class="source-links">'+link('Official source',m.source)+'</div>';
  if (m.unconfirmed || m.status==='Canceled') html+='<p class="note">'+(m.unconfirmed?'The schedule could not be reconfirmed.':'The meeting was marked canceled.')+'</p>';
  if (m.archived) html+='<p>Selected evidence comes from an archived MyTown agenda.</p>';
  if (!entries.length) html+='<p class="note">This record has no searchable excerpts. Check the official source for details.</p>';
  else html+='<p class="note">Agendas describe proposals. Motion excerpts may cover procedural votes, amendments or several items together. Verify the surrounding text and final outcome in the original minutes.</p>';
  if (m.minutes && !m.motions.length) html+='<p>Minutes are linked. No motion excerpts are available for this record.</p>';
  if (active.length) html+='<h3>Matching excerpts ('+active.length+')</h3>';
  entries.forEach((e,i)=>{
    if (active.length && i===active.length) html+='<h3>Other excerpts from this meeting</h3>';
    const vote=e.type==='minutes';
    const ref=e.text.match(/\b(?:ordinance|resolution)\s+(?:no\.?\s*)?\d{4}-\d{1,5}\b/i);
    html+='<div class="excerpt '+e.type+'"><div class="bar"><strong>'+(vote?'Minutes · motion':'Agenda · proposal')+'</strong>'+
      (ref?'<button data-trace="'+esc(ref[0])+'">Trace '+esc(ref[0])+' '+icon('arrow')+'</button>':'')+'</div>'+
      marked(e.text,tokens)+(vote && e.page && m.minutes?'<span class="page-link">'+link('PDF p. '+e.page,m.minutes+'#page='+e.page)+'</span>':'')+'</div>';
  });
  dialog(html);
}
function coverage() {
  const rows=cities.map(c=>{
    const group=meetings.filter(m=>m.city===c);
    return '<tr><td>'+esc(c)+'</td><td>'+group.length+'</td><td>'+group.filter(m=>m.agendaItems.length).length+
           '</td><td>'+group.filter(m=>m.motions.length).length+'</td></tr>';
  });
  dialog('<h2 id="heading">Archive coverage</h2><p>Through '+stamp(meetings[0].date)+'. Counts represent past meetings in each collection. Availability varies by date and jurisdiction.</p>'+
    '<table><thead><tr><th>Jurisdiction</th><th>Records</th><th>Agenda text</th><th>Motions</th></tr></thead><tbody>'+rows.join('')+'</tbody></table>'+
    '<p>Search covers selected agenda text, evidence from checked briefings and motion excerpts. A link alone does not make an entire document searchable. Colorado Springs coverage is partial.</p>'+
    '<p>Use quotation marks for an exact phrase. Unquoted terms must appear in the same excerpt or the meeting details. Filters describe which documents a meeting has.</p>'+
    '<p>Timelines show mentions. Read the official documents before connecting events or reporting a decision. A blank result can mean that a file was unavailable or unreadable.</p>'+
    '<p>This public preview runs in your browser. Search terms appear in the shareable URL. Anyone with the link can open it.</p>'+
    link('Archive and research guide','https://github.com/jysc-curator/MeetingWatch/tree/codex/meetingwatch-archive'));
}

function jump() {
  $('main-results').scrollIntoView({block:'start'});
}
function toggleFilters(open) {
  $('filters').classList.toggle('open',open);
  $('mobile').setAttribute('aria-expanded',String(open));
}
function dismiss() {
  if (current.record) update({page:current.page},false);
  else $('detail').close();
}
function bind() {
  $('finder').onsubmit=e=>{
    e.preventDefault();
    update({q:$('query').value.trim()});
  };
  $('query').oninput=()=>{ if (!$('query').value && current.q) update({q:''}); };
  $('filters').onchange=e=>{
    const el=e.target;
    const q=$('query').value.trim();
    if (el.name==='city') update({city:el.value,q});
    else update({[el.id]:el.type==='checkbox'?el.checked:el.value,q});
  };
  $('sort').onchange=()=>update({sort:$('sort').value});
  $('mobile').onclick=()=>toggleFilters(!$('filters').classList.contains('open'));
  $('apply').onclick=()=>{toggleFilters(false);jump();};
  $('reset').onclick=()=>reset();
  $('coverage').onclick=coverage;
  $('next').onclick=()=>{update({page:current.page+1});jump();};
  $('prev').onclick=()=>{update({page:current.page-1});jump();};
  $('close').onclick=dismiss;
  $('detail').oncancel=e=>{e.preventDefault();dismiss();};
  $('detail').onclick=e=>{if(e.target===$('detail') && e.clientX<$('detail').getBoundingClientRect().left) dismiss();};
  document.addEventListener('click',async e=>{
    const btn=e.target.closest('button');
    if (!btn) return;
    const d=btn.dataset;
    if (d.mode && d.mode!==current.mode) update({mode:d.mode,sort:d.mode==='timeline'?'asc':'desc',q:$('query').value.trim()});
    if (d.term) reset({q:d.term,city:d.city||'',mode:'timeline',sort:'asc'});
    if ('reset' in d) reset();
    if (d.open) update({record:d.open,page:current.page});
    if (d.trace) {
      const m=meetings.find(x=>x.id===current.record);
      reset({q:d.trace,city:m.city,mode:'timeline',sort:'asc'});
      window.scrollTo(0,0);
    }
    if (btn.classList.contains('copy')) {
      try {
        await navigator.clipboard.writeText(location.href);
        if (btn.dataset.copied) return;
        btn.dataset.copied='yes';
        const saved=btn.innerHTML;
        btn.textContent='Copied!';
        setTimeout(()=>{btn.innerHTML=saved;delete btn.dataset.copied;},1600);
      } catch { window.prompt('Copy this link',location.href); }
    }
  });
  window.addEventListener('popstate',render);
}

async function init() {
  for (const path of ['records.json','https://raw.githubusercontent.com/jysc-curator/MeetingWatch/codex/meetingwatch-archive/research.json']) {
    try {
      const response=await fetch(path,{cache:'no-cache',referrerPolicy:'no-referrer'});
      if (!response.ok) continue;
      const payload=await response.json();
      if (payload.schema!==1 || !payload.meetings?.length) continue;
      meetings=payload.meetings.map(makeIndex);
      if (!meetings.every(m=>day(m.date) && /^[0-9a-f]{16}$/.test(m.id))) continue;
      asOf=payload.asOf;
      loaded=true;
      break;
    } catch { /* Try the separate archive branch if the bundled copy is unavailable. */ }
  }
  if (!loaded) {
    $('count').textContent='Archive unavailable';
    $('results').innerHTML='<p class="note">The archive could not load. <a href="">Retry</a> or <a href="../">visit live meetings</a>.</p>';
    return;
  }
  cities=[...new Set(meetings.map(m=>m.city))].sort();
  $('asof').textContent='· Indexed '+stamp(asOf);
  bind();
  render();
}
init();
