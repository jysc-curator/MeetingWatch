'use strict';
// Local document formats differ. A new source must have its numbering rules
// reviewed before any of its excerpts can be joined automatically.
const issueFormats = new Map([
  ['co-city-salida', /^(ordinance|resolution) (\d{4}-\d{1,4})$/],
  ['co-city-manitou-springs', /^(ordinance|resolution) (\d{4})$/],
  ['co-city-alamosa', /^(ordinance|resolution) (\d{1,3}-\d{4})$/],
  ['co-city-colorado-springs', /^(ordinance|resolution) (\d{2,3}-\d{2})$/],
  ['co-county-el-paso-county', /^(ordinance) (\d{2}-\d{2})$/],
  // County boards reuse resolution numbers, even on the same day.
  ['co-county-chaffee-county', /^(ordinance) (\d{4}-\d{2})$/],
  ['co-city-pueblo', /^(project) (\d{2}-\d{3})$/]
]);
let issueIndex=new Map();
function issueReference(area,text) {
  const format=issueFormats.get(area);
  if (!format) return '';
  const value=plain(text);
  if (area==='co-city-pueblo') {
    const ids=new Set([...value.matchAll(/\bproject (?:no\.? |number |# ?)(\d{2}-\d{3})(?![\w-]|\.\d)/g)].map(m=>m[1]));
    return ids.size===1?'project-'+[...ids][0]:'';
  }
  // Accept the subject of an item or motion. Exclude incidental references
  // such as a later mention of an ordinance being repealed.
  const match=value.match(/\b(ordinance|resolution) (?:no\.? ?|number |# ?)?(\d+(?:-\d+)?)(?![\w-]|\.\d)/);
  if (!match || !format.test(match[1]+' '+match[2])) return '';
  const prefix=value.slice(0,match.index)
    .replace(/^(?:\d+[.)]|[a-z]\)|[a-z]\d+\.?)\s*/,'')
    .replace(/^(?:(?:commissioner|chair|councilor|mayor(?: pro tem)?) [\w'-]+ )?moved (?:to|that) /,'')
    .replace(/\b(?:the|a|an|on|for|of|at|and|to|first|second|final|1st|2nd|reading|public|hearing|introduction|introduce|consider|consideration|approve|approval|adopt|adoption|pass|passage|deny|table|postpone|amend|adopting|approving|ordinances?)\b/g,'')
    .replace(/[\s,&:().-]/g,'');
  if (prefix) return '';
  const tail=value.slice(match.index+match[0].length);
  if (/(?:\b(?:and|or|through)\b|,)\s*(?:ordinance|resolution)\s+(?:no\.?\s*)?\d/i.test(tail)) return '';
  if ((match[1]==='ordinance' && /^\s*,?\s*a resolution\b/.test(tail)) ||
      (match[1]==='resolution' && /^\s*,?\s*an ordinance\b/.test(tail))) return '';
  return match[1]+'-'+match[2];
}
// Some Salida agendas reused an exact number for unrelated matters. Strip
// formulaic headings and require supporting subject words across agenda dates.
// A short roll call can still cite the full reference without repeating a title.
function conflictingTitles(item) {
  if (item.area!=='co-city-salida' || item.events.length===1) return false;
  const common=new Set(('ordinance resolution council reading public hearing colorado salida first second '+
    'approving adopting municipal section city county with that from this amending amendment chapter').split(' '));
  const subjects=item.events.map(({hits})=>{
    const titles=hits.filter(e=>e.type==='agenda').map(e=>e.search);
    if (!titles.length) return null;
    return new Set((titles.join(' ').match(/[a-z]{4,}/g)||[]).filter(word=>!common.has(word)));
  }).filter(Boolean);
  return subjects.length>1 && subjects.some(words=>![...words].some(word=>subjects[0].has(word)));
}
function issueName(slug) {
  return slug[0].toUpperCase()+slug.slice(1).replace('-',' ');
}
function buildIssues(records) {
  const result=new Map();
  for (const m of records) {
    const local=new Map();
    for (const e of m.entries) {
      if (!(e.type==='agenda'?m.agenda:m.minutes)) continue;
      e.issue=issueReference(m.area,e.text);
      if (!e.issue) continue;
      if (!local.has(e.issue)) local.set(e.issue,[]);
      local.get(e.issue).push(e);
    }
    for (const [slug,hits] of local) {
      const key=m.area+'/'+slug;
      if (!result.has(key)) result.set(key,{slug,area:m.area,name:issueName(slug),events:[]});
      result.get(key).events.push({m,hits});
    }
  }
  for (const [key,item] of result) {
    if (conflictingTitles(item)) {
      result.delete(key);
      for (const row of item.events) for (const hit of row.hits) hit.issue='';
      continue;
    }
    item.events.sort((a,b)=>a.m.date.localeCompare(b.m.date));
    const texts=item.events.flatMap(row=>row.hits);
    item.subject=(texts.find(e=>e.type==='agenda')||texts[0]).text.replace(/^(?:\d+\.|[A-Z]\d+)\s+/,'');
    item.search=plain([item.name,areaName(item.area),...texts.map(e=>e.text)].join(' '));
  }
  // The comparisons still work if the optional pilot script is unavailable.
  if (typeof reviewedGuide==='function') for (const item of result.values()) {
    item.guide=reviewedGuide(item,result);
    if (item.guide) item.search+=' '+plain(item.guide.title+' '+item.guide.summary);
  }
  return result;
}
function issueScope(area,issue) {
  return {area,issue,period:'all',q:'',state:'',member:'',choice:'',mode:'timeline',sort:'asc',
    from:'',to:'',agendas:false,minutes:false,motions:false};
}
function issueLink(area,slug,label,topic='') {
  const guide=issueIndex.get(area+'/'+slug)?.guide;
  if (guide && !label) label='Understand '+issueName(slug);
  return '<button class="issue-link" data-area="'+esc(area)+'" data-issue="'+esc(slug)+'"'+
    (topic?' data-guide="'+esc(topic)+'"':'')+'>'+
    esc(label||'Track '+issueName(slug))+icon('arrow')+'</button>';
}
function browseIssues(place) {
  dialog('<h2 id="heading">Browse issues</h2>'+
    '<p>Find numbered ordinances, resolutions and Pueblo projects. We match the issuing jurisdiction, type and number. Some sources reuse identifiers or lack readable text, so this list is partial.</p>'+
    '<input id="issue-find" type="search" aria-label="Find an issue" placeholder="Search by number, place or topic…" maxlength="160">'+
    '<div class="bar directory-filters"><select id="issue-area" aria-label="Issue jurisdiction"><option value="">All jurisdictions</option>'+
    cities.filter(id=>[...issueIndex.values()].some(item=>item.area===id)).map(id=>'<option value="'+esc(id)+'">'+esc(areaName(id))+'</option>').join('')+
    '</select><label><input type="checkbox" id="recurring" checked> Multiple meetings</label></div>'+
    '<p id="issue-total" role="status"></p><div id="issue-directory"></div>');
  const sorted=[...issueIndex.values()].sort((a,b)=>b.events.at(-1).m.date.localeCompare(a.events.at(-1).m.date)||a.name.localeCompare(b.name));
  let limit=20;
  function list() {
    const words=terms($('issue-find').value);
    const results=sorted.filter(item=>(!$('recurring').checked || item.events.length>1) &&
      (!$('issue-area').value || $('issue-area').value===item.area) && words.every(t=>includesTerm(item.search,t)));
    $('issue-total').textContent=plural(results.length,'issue');
    $('issue-directory').innerHTML=results.slice(0,limit).map(item=>
      '<button class="directory-row" data-area="'+esc(item.area)+'" data-issue="'+esc(item.slug)+'">'+
      '<span class="bar"><b>'+esc(item.name)+'</b>'+icon('arrow')+'</span>'+
      '<small>'+esc(areaName(item.area))+' · '+plural(item.events.length,'meeting')+' · Latest '+stamp(item.events.at(-1).m.date)+'</small>'+
      '<span>'+(item.guide?icon('book')+' '+esc(item.guide.title)+' · Explained':excerpt(item.subject,words,145))+'</span></button>').join('')+
      (results.length>limit?'<button class="primary" id="more-issues">Show more issues</button>':'')+
      (!results.length?'<p class="note">Try a shorter term or include single meetings. For unnumbered topics, use the main search and save a watchlist.</p>':'');
    if ($('more-issues')) $('more-issues').onclick=()=>{limit+=20;list();};
  }
  for (const id of ['issue-find','issue-area','recurring']) $(id).oninput=()=>{limit=20;list();};
  if (typeof place==='string') {
    $('issue-area').value=place;
    $('recurring').checked=false;
  }
  list();
  $('issue-find').focus();
}

// Separate a proposal to schedule a hearing from evidence of a recorded motion.
// A motion can concern one procedural step. Never infer enactment or attendance.
function issueStage(e) {
  const text=plain(e.text);
  const labels=[];
  const minutes=e.type==='minutes';
  if (/\b(?:first|1st) reading\b/.test(text)) labels.push('First reading');
  const schedules=/\b(?:set|schedule|scheduling|setting|scheduled|reschedule|continue)\b.{0,65}\b(?:hearing|reading)\b/.test(text);
  if (/\b(?:second|2nd) reading\b/.test(text) && !schedules) labels.push('Second reading');
  if (/\bfinal reading\b/.test(text) && !schedules) labels.push('Final reading');
  if (/\bpublic hearing\b/.test(text)) {
    labels.push(schedules?'Hearing date proposed':minutes?'Hearing mentioned':'Public hearing listed');
  }
  if (/\b(?:change order|contract amendment)\b/.test(text)) labels.push('Contract change mentioned');
  if (minutes) {
    const result=text.match(/\bmotion (passed|carried|failed|defeated)\b/);
    labels.push(result?'Motion '+result[1]:'Motion recorded');
    if (result && /^(?:passed|carried)$/.test(result[1]) && schedules && !/\b(?:not|cancel|deny|defer|table|postpone)\b/.test(text)) {
      const i=labels.indexOf('Hearing date proposed');
      if (i>=0) labels[i]='Motion to set hearing';
    }
  }
  return labels.length?labels:[minutes?'Motion':'Agenda item'];
}
function money(text) {
  return [...new Set(text.match(/\$\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:million|billion|thousand)\b)?/gi)||[])];
}
function mentionedDates(text) {
  return [...new Set(text.match(/\b(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.? \d{1,2}(?:st|nd|rd|th)?(?:,? \d{4})?|\d{1,2}\/\d{1,2}\/\d{2,4}|\d{4}-\d{2}-\d{2})\b/gi)||[])];
}
// Word-level longest common subsequence. Cap the matrix when comparing
// unusually long passages and still show both original texts in full.
function changedWords(a,b) {
  const parts=s=>s.match(/\s+|\$\s*\d[\d,]*(?:\.\d+)?|[\p{L}\p{N}]+(?:[-'’][\p{L}\p{N}]+)*|[^\s]/gu)||[];
  const x=parts(a), y=parts(b);
  if (x.length*y.length>400000) return [esc(a),esc(b)];
  const cols=y.length+1, grid=new Uint16Array((x.length+1)*cols);
  for (let i=x.length-1;i>=0;i--) for (let j=y.length-1;j>=0;j--) {
    const k=i*cols+j;
    grid[k]=x[i]===y[j]?1+grid[k+cols+1]:Math.max(grid[k+cols],grid[k+1]);
  }
  let i=0,j=0,old='',now='';
  const mark=(tag,t)=>t.trim()?'<'+tag+'>'+esc(t)+'</'+tag+'>':esc(t);
  while (i<x.length || j<y.length) {
    const k=i*cols+j;
    if (i<x.length && j<y.length && x[i]===y[j]) {
      old+=esc(x[i++]); now+=esc(y[j++]);
    } else if (j===y.length || (i<x.length && grid[k+cols]>=grid[k+1])) old+=mark('del',x[i++]);
    else now+=mark('ins',y[j++]);
  }
  return [old,now];
}

function issueSource(m,e) {
  if (e.type==='minutes') return link('Minutes'+(e.page?' · p. '+e.page:''),m.minutes+(e.page?'#page='+e.page:''),'file');
  return link(m.draft?'Draft agenda':'Agenda',m.agenda,'file')+(m.archived?link('MyTown',m.archive):'');
}
function issueBadges(m) {
  return (m.status==='Canceled'?'<span class="tag muted">Canceled</span>':
    m.unconfirmed?'<span class="tag muted">Schedule unconfirmed</span>':
    m.upcoming?'<span class="tag">Scheduled</span>':'')+(m.draft?'<span class="tag motion">Draft</span>':'');
}
function subjectLine(item) {
  const source=item.subject.replace(/^(?:first|second) reading (?:and public hearing )?of /i,'')
    .replace(/^(?:ordinance|resolution) (?:no\.? )?\d+(?:-\d+)?[,.\s]*/i,'');
  return excerpt(source,[],220);
}
function issueEvent({m,hits},step) {
  return '<article class="event" id="event-'+m.id+'"><div class="bar"><h3>'+esc(when(m))+'</h3>'+
    '<div class="tags">'+(step && !step.motion?'<span class="tag">'+esc(step.stage)+'</span>':issueBadges(m))+'</div></div>'+
    hits.map(e=>'<div class="evidence"><div class="bar"><strong>'+esc(step && e.type==='minutes'?
      step.stage+' · '+step.result:issueStage(e).join(' · '))+'</strong>'+
      '<span class="source-links">'+issueSource(m,e)+'</span></div><p>'+esc(e.text)+'</p>'+itemRecording(m,e)+
      (m.area===salidaCouncil && e.type==='agenda'?supportingPanel(m,e):'')+'</div>').join('')+
    '<button data-open="'+m.id+'">Full meeting record '+icon('arrow')+'</button></article>';
}
function comparePanels(left,right,revision=false) {
  const sides=[left,right];
  const texts=sides.map(s=>s?.e?.text||'');
  const diff=changedWords(...texts);
  const stages=sides.map(s=>s?.e?issueStage(s.e):[]);
  const amounts=texts.map(money), dates=texts.map(mentionedDates);
  const same=texts[0]===texts[1];
  const note=revision?'These are excerpts saved in this browser. A source link may now show a newer file.':
    (amounts.some(v=>v.length)?'Amounts can cover separate actions, including different contracts or transfers.':'Check the source links for the full context of each action.');
  const facts=(values,label,i)=>!values[0].length&&!values[1].length?'':'<p class="fact"><b>'+label+'</b> '+
    (values[i].map(x=>values[1-i].includes(x)?esc(x):'<mark>'+esc(x)+'</mark>').join(' · ')||'None in excerpt')+'</p>';
  const panels=sides.map((s,i)=>{
    const name=(revision?['Previously saved','Latest index']:['Earlier meeting','Later meeting'])[i];
    const start='<section class="side"><span class="eyebrow">'+name+'</span>';
    if (!s) return start+'<p>No matching passage in this snapshot.</p></section>';
    const {m,e}=s;
    return start+'<h3>'+esc(when(m))+'</h3>'+issueBadges(m)+
      (e?'<div class="source-links">'+issueSource(m,e)+'</div><p class="step">'+esc(stages[i].join(' · '))+'</p>'+
      facts(amounts,'Amounts',i)+facts(dates,'Dates in text',i)+'<p class="passage">'+diff[i]+'</p>':
      '<p>No matching passage is available. Check the original meeting.</p>'+sources(m))+'</section>';
  });
  return '<div class="comparison-intro">'+(same?'The excerpt wording is unchanged. ':
    '<del>Earlier wording</del> and <ins>later wording</ins> show text differences. ')+note+'</div>'+
    '<div class="comparison">'+panels.join('')+'</div>';
}
function renderComparison(events) {
  const choices=events.flatMap(({m,hits},event)=>hits.map((e,i)=>({
    m,e,event,key:m.id+'-'+textHash(e.type+e.text),
    label:stamp(m.date)+' · '+(e.type==='agenda'?'Agenda':'Minutes')+
      (hits.filter(hit=>hit.type===e.type).length>1?' · '+(i+1):'')
  })));
  const a=$('earlier'),b=$('later');
  const option=(row,i)=>'<option value="'+i+'">'+esc(row.label)+'</option>';
  // Default to the same evidence type in the latest two meetings where possible.
  const last=events.length-1;
  const end=choices.findIndex(x=>x.event===last && choices.some(y=>y.event===last-1 && y.e.type===x.e.type));
  const latest=end>=0?end:choices.findIndex(x=>x.event===last);
  const start=choices.findIndex(x=>x.event===last-1 && x.e.type===choices[latest].e.type);
  a.innerHTML=choices.map((x,i)=>x.event!==last?option(x,i):'').join('');
  a.value=String(start>=0?start:choices.findIndex(x=>x.event===last-1));
  function updateRight(preferred) {
    b.innerHTML=choices.map((x,i)=>x.event>choices[+a.value].event?option(x,i):'').join('');
    if ([...b.options].some(o=>o.value===String(preferred))) b.value=String(preferred);
  }
  function compare(changed=false,warning='') {
    const left=choices[+a.value],right=choices[+b.value];
    if (changed) {
      const url=new URL(location.href);
      current.compare=left.key+'.'+right.key;
      url.searchParams.set('compare',current.compare);
      history.replaceState({},'',url);
    }
    $('comparison-body').innerHTML=warning+comparePanels(left,right);
  }
  updateRight(latest);
  a.onchange=()=>{updateRight(b.value);compare(true);};
  b.onchange=()=>compare(true);
  let warning='';
  if (current.compare) {
    const [left,right]=current.compare.split('.').map(key=>choices.findIndex(row=>row.key===key));
    if (left>=0 && right>=0 && choices[left].event<choices[right].event) {
      a.value=String(left);
      updateRight(right);
    } else {
      warning='<p class="note">The linked excerpts changed or are unavailable. Showing the latest pair instead.</p>';
    }
  }
  compare(false,warning);
}
function renderIssue(s) {
  const item=issueIndex.get(s.area+'/'+s.issue);
  const root=$('issue-view');
  document.title=(item?item.name+' · '+areaName(item.area):'Issue')+' · MeetingWatch Research';
  const back='<div class="issue-nav bar"><a href="?period=history">← Search meetings</a><button data-browse>Browse issues '+icon('arrow')+'</button></div>';
  if (!item) {
    root.innerHTML='<div class="wrap">'+back+'<p class="note">This reference has no matching excerpts in the current index. Check the original source or return to search.</p></div>';
    return;
  }
  const events=item.events, count=events.length;
  const guide=item.guide, final=guide?.steps.at(-1);
  const controls='<button class="primary" id="follow">'+icon('bell')+' Follow issue</button>'+
    '<button class="copy">'+icon('link')+' Share</button>';
  root.innerHTML='<div class="issue-hero"><div class="wrap">'+back+
    '<div class="eyebrow">'+esc(areaName(item.area))+' · '+plural(count,'meeting')+
    (guide?' · '+esc(guide.title):'')+'</div>'+
    '<div class="bar"><h1>'+esc(item.name)+'</h1><div class="actions">'+controls+'</div></div>'+
    '<p>'+(guide?'<strong>'+esc(final.result)+' · '+stamp(final.date)+'</strong> '+esc(guide.summary):subjectLine(item))+'</p></div></div>'+
    '<div class="wrap issue-layout"><div id="issue-warning"></div><div id="issue-alert"></div>'+
    (item.area===salidaCouncil?salidaSteps(s.issue):'')+
    (guide?renderGuide(item):s.guide?'<p class="note">The linked explanation is unavailable for these records. Check the sources below.</p>':'')+
    (count>1?'<section class="compare-box"><div class="bar"><h2>'+(guide?'Compare meeting excerpts':'What changed')+'</h2><div class="selectors">'+
      '<label>From <select id="earlier"></select></label><label>To <select id="later"></select></label></div></div>'+
      '<div id="comparison-body" aria-live="polite"></div></section>':
      '<p class="note">One matching meeting so far. Follow this issue for new records and edits to its existing excerpts.</p>')+
    '<section class="issue-history"><div><h2>Issue timeline</h2>'+
    '<p>Grouped by jurisdiction, type and exact number. Only indexed excerpts with a source link are included.</p>'+
    '<p>'+(guide?esc(guide.timeline):
      events.some(row=>row.hits.some(e=>e.type==='minutes'))?
      'A motion can address just one step. Verify hearings, amendments and final outcomes in the full minutes.':
      'Outcome unknown. These agenda excerpts describe proposals. No matching motion is indexed for this reference.')+'</p></div>'+
    '<div class="chronology">'+events.map(event=>issueEvent(event,guide?.steps.find(step=>step.id===event.m.id))).join('')+'</div></section></div>';
  if (guide) bindGuide();
  if (count>1) renderComparison(events);
  $('follow').onclick=()=>followIssue(item);
  issueWatchStatus();
}
function issueWatchStatus() {
  if (!current?.issue || !$('follow')) return;
  const watch=watches.find(w=>w.scope.issue===current.issue && w.scope.area===current.area);
  $('follow').innerHTML=icon('bell')+(watch?(watch.paused?'Alerts paused':'Following'):'Follow issue');
  $('issue-alert').innerHTML=watch?.pending.length?'<button class="note" data-watches>'+icon('bell')+
    ' Review '+plural(watch.pending.length,'update')+' to this issue '+icon('arrow')+'</button>':'';
}
function bindIssues() {
  $('browse-issues').onclick=browseIssues;
  document.addEventListener('click',e=>{
    const btn=e.target.closest('button');
    if (!btn) return;
    const d=btn.dataset;
    if ('browse' in d) browseIssues();
    if (d.issue) {
      reset({...issueScope(d.area,d.issue),guide:d.guide||''});
      jump();
    }
  });
}
