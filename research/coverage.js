'use strict';

// One status per upcoming meeting. A retained date cannot make an old agenda
// current. A file link alone says nothing about whether the file is final.
const agendaStages={
  ready:'Agenda linked', draft:'Draft agenda', calendar:'Calendar only',
  unconfirmed:'Unconfirmed', canceled:'Canceled'
};
function agendaStage(m) {
  if (m.unconfirmed) return 'unconfirmed';
  if (m.status==='Canceled') return 'canceled';
  if (m.status!=='Scheduled') return 'unconfirmed';
  if (m.draft) return 'draft';
  return /^https:\/\//i.test(m.agenda||'')?'ready':'calendar';
}
function stageBadge(m) {
  const key=agendaStage(m);
  return '<span class="tag stage-'+key+'">'+agendaStages[key]+'</span>';
}
function stageNote(m) {
  const key=agendaStage(m);
  if (key==='unconfirmed') return 'This date could not be rechecked. Confirm it with the jurisdiction before attending.';
  if (key==='canceled') return 'The jurisdiction marked this meeting canceled.';
  if (key==='draft') return 'This agenda is a draft. Items may change.';
  if (m.cityNotice) return 'The city posted this date. Check Legistar for the agenda and any changes.';
  if (m.agendaUnavailable) return 'MeetingWatch could not retrieve the agenda. Check the official source.';
  if (key==='calendar') return 'Only a calendar listing is available here. Check the official source for an agenda.';
  if (!m.agendaItems.length) return 'An agenda is linked. Searchable text is unavailable.';
  return '';
}
function stageCounts(rows) {
  const totals=Object.fromEntries(Object.keys(agendaStages).map(key=>[key,0]));
  for (const m of rows) totals[agendaStage(m)]++;
  return totals;
}
function stageOrder(a,b) {
  const order=Object.keys(agendaStages);
  return order.indexOf(agendaStage(a.m))-order.indexOf(agendaStage(b.m)) ||
    a.m.date.localeCompare(b.m.date);
}
function calendarWarning(ids) {
  const warnings=[];
  for (const id of ids) {
    const check=areas[id].calendarCheck;
    const held=meetings.filter(m=>m.upcoming && m.area===id && agendaStage(m)==='unconfirmed');
    if (!held.length && !['partial','error','not-run'].includes(check)) continue;
    let reason=check==='error'?'Calendar check failed.':check==='not-run'?'Calendar not checked.':'Schedule may be incomplete.';
    let common=held.length && held.every(m=>m.source===held[0].source) && link('Official calendar',held[0].source);
    const checks=areas[id].scheduleChecks;
    if (id==='co-city-colorado-springs' && checks && checks.expanded===null) {
      reason=checks.events===null?'Legistar unavailable.':'Full Legistar calendar unavailable.';
      if (checks.city===0 && checks.mytown===0) reason+=' No matching council dates found on the city calendar or MyTown.';
      common=link('City calendar','https://coloradosprings.gov/calendar')+' · '+
        link('Legistar','https://coloradosprings.legistar.com/Calendar.aspx');
    }
    const count=held.length?'<a href="?period=upcoming&amp;area='+encodeURIComponent(id)+'&amp;stage=unconfirmed">'+
      plural(held.length,'unconfirmed date')+icon('arrow')+'</a>':'';
    warnings.push('<div><span><strong>'+esc(areaName(id))+'</strong> · '+reason+' '+
      (common||'Check the official calendar before attending.')+'</span>'+count+'</div>');
  }
  return warnings.length?'<div class="calendar-warning">'+warnings.join('')+'</div>':'';
}
function archiveNotice() {
  const age=Date.now()-indexedAt;
  return $('freshness').hidden && !(age>=-300000 && age<=2*86400000)?
    '<p class="note">These records may be out of date. Check the official calendar before relying on a listing.</p>':'';
}
function renderStages(s,rows) {
  const panel=$('agenda-stages');
  panel.hidden=s.period!=='upcoming';
  if (panel.hidden) { panel.replaceChildren(); return; }
  const totals=stageCounts(rows.map(x=>x.m));
  const stages=['',...Object.keys(agendaStages).filter(k=>k!=='canceled'||totals[k]||s.stage===k)];
  const ids=cities.filter(id=>(!s.area||s.area===id) && (!s.state||areas[id].state===s.state));
  panel.innerHTML='<div class="stage-options" role="group" aria-label="Filter upcoming meetings by agenda status">'+
    stages.map(key=>{
      const n=key?totals[key]:rows.length;
      const selected=key===s.stage;
      return '<button data-stage="'+key+'" aria-pressed="'+selected+'">'+
        '<b>'+n+'</b><span>'+(agendaStages[key]||'All listings')+'</span></button>';
    }).join('')+'</div>'+archiveNotice()+calendarWarning(ids);
  for (const button of panel.querySelectorAll('button')) button.onclick=()=>{
    const stage=button.dataset.stage;
    update({stage:s.stage===stage?'':stage});
    panel.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
  };
}
function emptySchedule(s) {
  const heading=s.stage==='ready'?'No matching agenda links yet':s.stage==='draft'?'No matching drafts yet':
    s.stage?'No meetings match this status':'No upcoming meetings match';
  return '<div class="empty"><h3>'+heading+'</h3><p>Save this search to see new matches in your watchlist when Research updates. '+
    'A missing listing does not confirm a cancellation.</p><div class="empty-actions">'+
    '<button data-save-upcoming>'+icon('bookmark')+'Save this search</button>'+
    '<a href="?period=upcoming">All upcoming meetings '+icon('arrow')+'</a></div></div>';
}

// Mirror the records the reader can actually open. In particular, don't
// count held approvals or expired links just because they are in the JSON.
function jurisdictionCoverage(id) {
  const rows=meetings.filter(m=>m.area===id);
  const past=rows.filter(m=>!m.upcoming);
  const future=rows.filter(m=>m.upcoming);
  const issues=[...issueIndex.values()].filter(item=>item.area===id);
  const guides=issues.filter(item=>item.guide);
  const voters=Object.keys(people).filter(key=>people[key].area===id);
  const votes=past.reduce((n,m)=>n+voters.reduce((v,key)=>v+(m.votes?.[key]?.length||0),0),0);
  return {id, past:past.length, future:future.length, stages:stageCounts(future),
    from:past.at(-1)?.date, to:past[0]?.date,
    agendas:past.filter(m=>m.agendaItems.length).length,
    minutes:past.filter(m=>m.minutes).length, motions:past.filter(m=>m.motions.length).length,
    officials:voters.length, votes, issues:issues.length, guides,
    topics:rows.reduce((n,m)=>n+(m.featured?.length||0),0),
    decisions:past.reduce((n,m)=>n+verifiedDecisions(m).length,0),
    documents:rows.flatMap(supportingGroups).reduce((n,g)=>n+g.files.length,0),
    hasDecisions:past.some(m=>m.decisionReview?.decisions?.length || m.countyDecisions?.items?.length || m.salidaReview?.items?.length),
    hasFiles:rows.some(m=>m.supporting?.items?.length)};
}

function coverageTable(rows,tools) {
  const fields=tools?
    {topics:'Featured topics',issues:'Numbered issues',guides:'Guides',officials:'Officials',
     votes:'Named votes',decisions:'Verified decisions',documents:'Document links'}:
    {past:'Past meetings',agendas:'Agenda text',minutes:'Minutes links',motions:'Motion excerpts',
     future:'Upcoming',ready:'Agenda linked',draft:'Drafts',calendar:'Calendar only',unconfirmed:'Unconfirmed'};
  if (!tools && rows.some(r=>r.stages.canceled)) fields.canceled='Canceled';
  function cell(r,k) {
    const n=k==='guides'?r.guides.length:r[k]??r.stages[k];
    const label=fields[k];
    const query='?area='+encodeURIComponent(r.id);
    const path={past:query,agendas:query+'&agendas=1',minutes:query+'&minutes=1',motions:query+'&motions=1',
      future:query+'&period=upcoming',topics:query+'&featured=1&period=all',documents:query+'&view=documents',
      decisions:decisionHome(r.id)}[k] || (Object.hasOwn(agendaStages,k)?query+'&period=upcoming&stage='+k:'');
    const name=' aria-label="'+esc(areaName(r.id)+' · '+label+' · '+n)+'"';
    const held=(k==='decisions' && r.hasDecisions)||(k==='documents' && r.hasFiles);
    const content=n===0?(held?'<span class="coverage-held">Held</span>':'<span class="coverage-zero">0</span>'):
      path?'<a href="'+esc(path)+'"'+name+'>'+n.toLocaleString()+'</a>':
      '<button data-metric="'+k+'" data-place="'+esc(r.id)+'"'+name+'>'+n.toLocaleString()+'</button>';
    return '<td class="metric-'+k+'"><span class="metric-label" aria-hidden="true">'+label+'</span>'+content+'</td>';
  }
  const range=r=>!r.from?'No past records':r.from===r.to?stamp(r.from):r.from.slice(0,4)===r.to.slice(0,4)?
    stamp(r.from).split(',')[0]+' – '+stamp(r.to):stamp(r.from)+' – '+stamp(r.to);
  return '<div class="coverage-grid"><table aria-label="'+(tools?'Research tools':'Meeting records')+' by jurisdiction">'+
    '<thead><tr><th scope="col">Jurisdiction</th>'+Object.values(fields).map(k=>'<th scope="col">'+k+'</th>').join('')+
    '</tr></thead><tbody>'+rows.map(r=>'<tr><th scope="row">'+esc(areaName(r.id))+
      '<small>'+range(r)+'</small></th>'+Object.keys(fields).map(k=>cell(r,k)).join('')+'</tr>').join('')+
    '</tbody></table></div>';
}
// These describe the supported sources, never the result of the latest check.
const sourceScope={
  'co-city-alamosa':['Council agendas and signed minutes',
    'Only explicit dissents in signed minutes qualify for profiles. A draft can still change.',
    'Match more signed minutes to their agendas.'],
  'co-county-chaffee-county':['Commission meeting files',
    'The minutes often say “unanimous” without naming voters. Those motions stay searchable without individual votes.',
    'Link packet pages to individual agenda items.'],
  'co-city-colorado-springs':['Legistar and city recaps',
    'Minutes are outside current coverage. City recaps support named dissents, but cannot establish a verified decision.',
    'Confirm council dates and match official minutes.'],
  'co-county-el-paso-county':['Commission agendas and online minutes',
    'A named vote can be clear even when the reported outcome conflicts with the tally. We withhold conflicting results.',
    'Check for separate discussion of items pulled from consent.'],
  'co-city-manitou-springs':['Council meeting files',
    'Only dissents named in the minutes count as individual votes. Full packets can cover several proposals.',
    'Connect individual proposals to packet pages.'],
  'co-city-pueblo':['Council agendas, packets and minutes',
    'Automatic packet page matching covers airport hangar leases. Other items may have only a meeting link.',
    'Resolve conflicting dates in the city’s video index.'],
  'co-city-salida':['Council agendas, packets and minutes',
    'Packet pages and decisions cover selected council business. A first reading does not establish final passage.',
    'Connect more ordinance readings to hearing recordings.'],
  'co-city-trinidad':['City Clerk agendas and minutes',
    'Older meetings often have only minutes here. Named votes include earlier terms. Some minutes formats lack a supported roll call.',
    'Recover older agenda links and match them to the minutes.']
};

// Count distinct jumps in the reviewed sections that survived this archive refresh.
function recordingLinks(guides) {
  const links=new Map(), fragment=document.createElement('template');
  for (const item of guides) {
    const g=item.guide;
    fragment.innerHTML=[...g.topics.map(t=>t.body),g.rollCall,g.questions,...g.steps.map(s=>s.source)].join('');
    for (const a of fragment.content.querySelectorAll('a[href]')) {
      const url=new URL(a.href);
      if ((url.hostname==='www.youtube.com' && /^\d+s$/.test(url.searchParams.get('t'))) ||
          (url.hostname==='pueblo.granicus.com' && /^\d+$/.test(url.searchParams.get('entrytime'))))
        links.set(a.href,{item,label:a.textContent});
    }
  }
  return links;
}
function packetList(id) {
  return meetings.filter(m=>m.area===id).map(m=>({m,url:meetingPacket(m)})).filter(x=>x.url);
}
function sourceDialog(key,id) {
  const packets=key==='packets';
  let html='<h2 id="heading">'+esc(areaName(id))+(packets?' · Full packets':' · Video timestamps')+'</h2>';
  if (packets) {
    html+='<p>Each PDF covers the meeting. Open the record for the agenda and any item-specific sources.</p>';
    for (const {m,url} of packetList(id)) {
      html+='<div class="packet-line"><a href="?period=all&amp;record='+m.id+'">'+esc(when(m))+
        '<small>'+esc(m.countySession||m.session)+'</small></a>'+link('Full packet',url,'file')+'</div>';
    }
  } else {
    html+='<p>These links come from reviewed guides. A group vote covers several items together.</p>';
    const guides=jurisdictionCoverage(id).guides, links=recordingLinks(guides);
    for (const guide of guides) {
      const jumps=[...links].filter(([,v])=>v.item===guide);
      if (jumps.length) html+='<h3><a href="?area='+encodeURIComponent(id)+'&amp;issue='+encodeURIComponent(guide.slug)+'">'+
        esc(guide.guide.title)+icon('arrow')+'</a></h3><div class="source-links">'+
        jumps.map(([url,v])=>link(v.label,url)).join('')+'</div>';
    }
  }
  dialog(html);
}
function sourceGaps(rows) {
  function card(r) {
    const query='?area='+encodeURIComponent(r.id);
    const local=meetings.filter(m=>m.area===r.id);
    const past=local.filter(m=>!m.upcoming);
    const videos=past.map(recordingFor).filter(Boolean);
    const sample=past.find(m=>m.source && m.status==='Scheduled' && !m.unconfirmed);
    const [source,scope,next]=sourceScope[r.id]||['Meeting records','Coverage varies by record.','Check the official listing.'];
    const notices=[];
    const check=areas[r.id].calendarCheck;
    const stage=(key,label)=>'<a href="'+query+'&amp;period=upcoming&amp;stage='+key+'">'+label+'</a>';
    if (['error','partial','not-run'].includes(check) || r.stages.unconfirmed)
      notices.push((check==='error'?'Calendar check failed':check==='not-run'?'Calendar not checked':'Schedule incomplete')+
        (r.stages.unconfirmed?' · '+stage('unconfirmed',plural(r.stages.unconfirmed,'unconfirmed date')):''));
    if (r.stages.calendar) notices.push(stage('calendar',r.stages.calendar+' calendar only')+' · no agenda link here');
    if (r.stages.draft) notices.push(stage('draft',plural(r.stages.draft,'draft agenda'))+' · awaiting final copy');
    if (coverageReport?.version===1 && Array.isArray(coverageReport.findings)) {
      const missing=[];
      for (const f of coverageReport.findings) {
        if (f?.area!==r.id || typeof f.text!=='string') continue;
        if (f.kind==='calendar' && f.code==='empty') notices.push(esc(f.text));
        const m=local.find(m=>m.id===f.record);
        if (!m) continue;
        const detail='<a href="?period=all&amp;record='+m.id+'">'+stamp(m.date)+'</a> · '+esc(f.text);
        if (f.kind==='document') notices.push(detail);
        if (f.kind==='minutes') missing.push(detail);
      }
      if (missing.length) notices.push('<details><summary>'+plural(missing.length,'minutes gap')+
        ' · 30+ days</summary>'+missing.map(line=>'<p>'+line+'</p>').join('')+'</details>');
    }
    const agendas=past.filter(m=>m.agenda).length;
    const drafts=past.filter(m=>m.minutesDraft && m.minutes).length;
    if (drafts) notices.push(plural(drafts,'draft minutes link')+' · awaiting final copy');
    if ((r.hasDecisions && !r.decisions) || (r.hasFiles && !r.documents))
      notices.push('Some results or files are held until current checks pass.');
    const metric=(n,label,action)=>{
      const text=n.toLocaleString()+' '+(n===1 && !label.startsWith('with ')?label.replace(/s$/,''):label);
      if (!n) return '<span>'+text+'</span>';
      if (action.startsWith('?')) return '<a href="'+esc(action)+'">'+text+'</a>';
      return '<button data-metric="'+action+'" data-place="'+esc(r.id)+'">'+text+'</button>';
    };
    return '<article class="source-card" id="source-'+esc(r.id)+'"><header><h2><a href="'+query+'">'+esc(areaName(r.id))+icon('arrow')+'</a></h2>'+
      '<span>'+source+'</span></header>'+
      '<div class="source-counts">'+
      metric(r.past,'past meetings',query)+metric(r.topics,'featured topics',query+'&period=all&featured=1')+
      metric(r.agendas,'with agenda text',query+'&agendas=1')+metric(r.minutes,'with minutes',query+'&minutes=1')+
      metric(r.motions,'with motions',query+'&motions=1')+metric(r.votes,'named votes','votes')+
      metric(r.decisions,'verified decisions',decisionHome(r.id))+metric(r.documents,'item links',query+'&view=documents')+
      metric(packetList(r.id).length,'full packets','packets')+metric(r.guides.length,'guides','guides')+
      metric(r.officials,'officials','officials')+metric(videos.length,'recordings',query+'&view=recordings')+
      metric(videos.reduce((n,v)=>n+v.points.length,0),'video markers',query+'&view=recordings')+
      metric(recordingLinks(r.guides).size,'guide timestamps','recordings')+
      '</div><div class="source-scope"><p>'+plural(agendas,'past agenda link')+'. '+scope+'</p>'+
      (sample?link('Official source · '+stamp(sample.date),sample.source):'')+'</div>'+
      (notices.length?'<ul>'+notices.map(n=>'<li>'+n+'</li>').join('')+'</ul>':'')+
      '<p class="source-next"><b>Next priority</b> '+next+'</p></article>';
  }
  return '<p class="coverage-note">Open a count to explore the evidence. Agenda text, minutes and motions count past meetings. '+
    'A full packet covers the meeting. Item links point to individual files or pages. Video markers come from publishers. Guide timestamps are reviewed separately and may overlap. '+
    'Zero means no matching records here. The jurisdiction may publish more.</p>'+
    '<div class="source-grid">'+rows.map(card).join('')+'</div>';
}

function openCoverageMetric(key,id) {
  if (key==='packets'||key==='recordings') return sourceDialog(key,id);
  if (key==='officials'||key==='votes') return officials(id);
  if (key==='issues') return browseIssues(id);
  if (key==='guides') {
    const guides=jurisdictionCoverage(id).guides;
    dialog('<h2 id="heading">'+esc(areaName(id))+' guides</h2>'+guides.map(item=>
      '<a class="coverage-guide" href="?area='+encodeURIComponent(id)+'&amp;issue='+encodeURIComponent(item.slug)+'">'+
      esc(item.guide.title)+icon('arrow')+'</a>').join(''));
  }
}
function countyMinutesSearch() {
  return link('El Paso County Document Search','https://www.agendasuite.org/iip/elpaso/search');
}
function collectionChecks() {
  if (coverageReport?.version!==1 || !Array.isArray(coverageReport.findings))
    return '<p class="coverage-note">Collection checks are unavailable for this copy of the archive.</p>';
  const byId=new Map(meetings.map(m=>[m.id,m]));
  const groups={calendar:'Calendar changes',document:'Verification gaps',deadline:'Review deadlines',
    minutes:'Meetings without a final minutes link'};
  const entries=coverageReport.findings.filter(f=>f && Object.hasOwn(groups,f.kind) &&
    typeof f.text==='string' && cities.includes(f.area) && (!f.record || byId.get(f.record)?.area===f.area));
  const counts=Object.keys(groups).map(key=>entries.filter(f=>f.kind===key).length);
  const bands={30:'30–59 days',60:'60–89 days',90:'90–180 days'};
  function line(f) {
    const m=byId.get(f.record);
    const where=esc(areaName(f.area));
    const label=m?'<a href="?period=all&amp;record='+m.id+'">'+where+' · '+stamp(m.date)+'</a>':
      f.kind==='calendar'?'<a href="?period=upcoming&amp;area='+encodeURIComponent(f.area)+'">'+where+'</a>':where;
    return '<li><strong>'+label+'</strong><span>'+esc(f.text)+'</span>'+
      (m?.source?link('Source',m.source):'')+'</li>';
  }
  function section(key,title,rows) {
    if (!rows.length) return '';
    const list=items=>'<ul>'+items.map(line).join('')+'</ul>';
    const body=key==='minutes'?Object.entries(bands).map(([band,label])=>{
      const items=rows.filter(f=>f.band===Number(band));
      return items.length?'<h4>'+label+' · '+items.length+'</h4>'+list(items):'';
    }).join(''):list(rows);
    return '<section><h3>'+title+'</h3>'+body+'</section>';
  }
  const stale=Date.now()-indexedAt>36*3600000;
  return '<details id="collection-checks"><summary>'+(stale?'Older collection checks':'Collection checks')+
    '<span>'+[plural(counts[0],'calendar flag'),plural(counts[1],'verification gap'),
      plural(counts[2],'deadline'),plural(counts[3],'minutes gap')+' (30+ days)'].join(' · ')+'</span></summary>'+
    '<p>As of '+stamp(asOf)+'. '+(stale?'The feed is over 36 hours old. Check official sources for updates. ':'')+
    'Days are counted from the scheduled date. A missing link cannot tell us whether a meeting took place or minutes were published elsewhere.</p>'+
    '<p>Minutes checks cover the last 180 days, excluding work sessions, informal sessions, unconfirmed dates, draft agendas and cancellations. '+
    'Colorado Springs minutes are not monitored. Failed or unmatched lookups appear under verification gaps.</p>'+
    Object.entries(groups).map(([key,title])=>section(key,title,entries.filter(f=>f.kind===key))).join('')+'</details>';
}
function renderCoverage(tools,gaps) {
  document.title='Coverage by jurisdiction · MeetingWatch Research';
  const rows=cities.map(jurisdictionCoverage);
  const past=rows.reduce((sum,r)=>sum+r.past,0), future=meetings.length-past;
  const view=$('coverage-view');
  view.innerHTML='<div class="hero"><div class="wrap"><div class="topic-label">Research · '+stamp(asOf)+'</div>'+
    '<h1>Coverage by jurisdiction</h1><p>Compare what you can search and verify in '+plural(cities.length,'jurisdiction')+'.</p>'+
    '<div class="coverage-totals"><a href="?period=history">'+plural(past,'past meeting')+icon('arrow')+'</a>'+
    '<a href="?period=upcoming">'+future+' upcoming listings'+icon('arrow')+'</a>'+
    '<a href="?view=recordings">Recordings'+icon('play')+'</a>'+
    '<a href="?view=places">Explore places'+icon('map')+'</a></div></div></div>'+
    '<div class="wrap coverage-body">'+archiveNotice()+calendarWarning(cities)+(tools||gaps?'':collectionChecks())+
    '<div class="coverage-tabs" aria-label="Compare coverage"><a href="?view=coverage"'+(!tools&&!gaps?' aria-current="page"':'')+'>Meeting records</a>'+
    '<a href="?view=coverage&amp;show=tools"'+(tools?' aria-current="page"':'')+'>Research tools</a>'+
    '<a href="?view=coverage&amp;show=gaps"'+(gaps?' aria-current="page"':'')+'>Sources &amp; gaps</a></div>'+
    (gaps?sourceGaps(rows):
    '<p class="coverage-note">'+(tools?'Named votes count individual choices, including procedural motions. Trinidad includes earlier terms. Chaffee County excludes unnamed unanimous votes. Manitou Springs and Alamosa include named dissents only. Colorado Springs counts only dissents named in city recaps. Those summaries do not establish verified decisions.':
    'The date range and first four counts cover past meetings. Upcoming listings are grouped by agenda status.')+
    ' Select a number to explore. Zero means no matching records are shown here.</p>'+
    coverageTable(rows,tools)+
    '<div class="coverage-help">'+(tools?
      '<section><h2>Decisions and votes</h2><p>Officials counts include verified seats even when we have no individual votes for that person. A vote can concern a procedural motion or amendment. Verified decisions require a separate match to the outcome.</p></section>'+
      '<section><h2>Topics and documents</h2><p>Featured topics explain proposals. Guides cover selected issues. Document links include individual files and pages within packets. “Held” means records are hidden until they pass current checks or the live archive returns.</p></section>':
      '<section><h2>What you can search</h2><p>Agenda text and motion excerpts cover selected passages. Alamosa links use the city’s Signed Minutes label. For county records missing here, open '+countyMinutesSearch()+' and check Minutes.</p></section>'+
      '<section><h2>Reading the schedule</h2><p>A linked agenda may change. Calendar only means we have a date without an agenda link. Unconfirmed dates could not be rechecked. A missing date does not establish a cancellation.</p></section>')+
    '</div>')+'<details><summary>Search tips and sources</summary><p>Use quotation marks for an exact phrase. Terms must appear in the same topic, excerpt or meeting details. Timelines show mentions. Verify decisions in the official documents. Shared links include your search terms.</p>'+
    link('Archive and research guide','https://github.com/jysc-curator/MeetingWatch/tree/codex/meetingwatch-archive')+'</details></div>';
  for (const btn of view.querySelectorAll('[data-metric]')) btn.onclick=()=>openCoverageMetric(btn.dataset.metric,btn.dataset.place);
}
