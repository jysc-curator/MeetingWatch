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
function openCoverageMetric(key,id) {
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
function renderCoverage(tools) {
  document.title='Coverage by jurisdiction · MeetingWatch Research';
  const rows=cities.map(jurisdictionCoverage);
  const past=rows.reduce((sum,r)=>sum+r.past,0), future=meetings.length-past;
  const view=$('coverage-view');
  view.innerHTML='<div class="hero"><div class="wrap"><div class="topic-label">Research · '+stamp(asOf)+'</div>'+
    '<h1>Coverage by jurisdiction</h1><p>Compare what you can search and verify in '+plural(cities.length,'jurisdiction')+'.</p>'+
    '<div class="coverage-totals"><a href="?period=history">'+plural(past,'past meeting')+icon('arrow')+'</a>'+
    '<a href="?period=upcoming">'+future+' upcoming listings'+icon('arrow')+'</a></div></div></div>'+
    '<div class="wrap coverage-body">'+archiveNotice()+calendarWarning(cities)+(tools?'':collectionChecks())+
    '<div class="coverage-tabs" aria-label="Compare coverage"><a href="?view=coverage"'+(!tools?' aria-current="page"':'')+'>Meeting records</a>'+
    '<a href="?view=coverage&amp;show=tools"'+(tools?' aria-current="page"':'')+'>Research tools</a></div>'+
    '<p class="coverage-note">'+(tools?'Named votes count individual choices, including procedural motions. Trinidad includes earlier terms. Chaffee County excludes unnamed unanimous votes. Manitou Springs and Alamosa include named dissents only. Colorado Springs counts only dissents named in city recaps. Those summaries do not establish verified decisions.':
    'The date range and first four counts cover past meetings. Upcoming listings are grouped by agenda status.')+
    ' Select a number to explore. Zero means no matching records are shown here.</p>'+
    coverageTable(rows,tools)+
    '<div class="coverage-help">'+(tools?
      '<section><h2>Decisions and votes</h2><p>Officials counts include verified seats even when we have no individual votes for that person. A vote can concern a procedural motion or amendment. Verified decisions require a separate match to the outcome.</p></section>'+
      '<section><h2>Topics and documents</h2><p>Featured topics explain proposals. Guides cover selected issues. Document links include individual files and pages within packets. “Held” means records are hidden until they pass current checks or the live archive returns.</p></section>':
      '<section><h2>What you can search</h2><p>Agenda text and motion excerpts cover selected passages. Alamosa links use the city’s Signed Minutes label. For county records missing here, open '+countyMinutesSearch()+' and check Minutes.</p></section>'+
      '<section><h2>Reading the schedule</h2><p>A linked agenda may change. Calendar only means we have a date without an agenda link. Unconfirmed dates could not be rechecked. A missing date does not establish a cancellation.</p></section>')+
    '</div><details><summary>Search tips and sources</summary><p>Use quotation marks for an exact phrase. Terms must appear in the same topic, excerpt or meeting details. Timelines show mentions. Verify decisions in the official documents. Shared links include your search terms.</p>'+
    link('Archive and research guide','https://github.com/jysc-curator/MeetingWatch/tree/codex/meetingwatch-archive')+'</details></div>';
  for (const btn of view.querySelectorAll('[data-metric]')) btn.onclick=()=>openCoverageMetric(btn.dataset.metric,btn.dataset.place);
}
