'use strict';

// Build only from the loaded public archive. Private watch labels are kept
// separate from every field used to create the editor's copy.
const briefSections={
  changes:'Changes to check', upcoming:'Coming up',
  decisions:'Verified decisions', context:'Recent mentions'
};
function briefShort(value,limit=200) {
  const text=String(value||'').replace(/\s+/g,' ').trim();
  return text.length<=limit?text:text.slice(0,limit).replace(/\s+\S*$/,'').replace(/[,.;:]+$/,'')+'…';
}
function briefSource(label,url,page) {
  if (!/^https:\/\//i.test(url||'')) return null;
  if (!Number.isInteger(page) || page<1) return {label,url};
  return {label:label+' p. '+page,url:url.split('#')[0]+'#page='+page};
}
function briefDecision(m,d) {
  const ballot=decisionBallot(m,d);
  const dissent=ballot?.no.map(id=>people[id].name);
  if (m.area===commissionerArea) {
    const names=group=>group.map(id=>people[id].name).join(', ');
    return {id:m.id+':decision:'+d.number,m,group:'decisions',label:resultLabel(d),headline:d.title,
      body:(d.request?d.request+' ':'')+d.summary+' The county reports this online. Approval of written minutes remains unverified.',
      measure:measureLabel(d)+(d.file?' · '+d.file:''),
      vote:[['Yes',ballot.yes],['No',ballot.no],['Abstained',ballot.abstained],['Recused',ballot.recused],
        ['Absent',ballot.absent]].filter(([,ids])=>ids.length).map(([label,ids])=>label+' — '+names(ids)).join(' · '),
      path:decisionUrl(m,d),sources:countySources(m,d).map(([label,url])=>briefSource(label,url))};
  }
  const sources=d.minutesPages.map(page=>briefSource('Minutes',m.minutes,page));
  if (m.area===salidaCouncil) {
    return {id:m.id+':decision:'+d.number,m,group:'decisions',label:resultLabel(d),
      headline:d.title,body:d.summary,measure:measureLabel(d)+' · Item '+d.item,
      vote:dissent?.length?'Voted No — '+dissent.join(', '):'',path:decisionUrl(m,d),
      sources:[...sources,briefSource('Agenda',salidaFile(m.salidaReview.files.Agenda),d.agendaPages[0])]};
  }
  return {id:m.id+':decision:'+d.number,m,group:'decisions',label:'Approved '+d.yes+'–'+d.no,
    headline:d.title,body:briefShort(d.summary,240),measure:d.measure+' '+d.number+' · Item '+d.item,
    vote:dissent?.length?'Voted No — '+dissent.join(', '):'',
    path:'?view=decisions&record='+m.id+'&decision='+d.number,
    sources:[...sources,...d.agendaPages.map(page=>briefSource('Agenda',puebloFile(m.decisionReview.files.Agenda),page))]};
}
function briefPassage(m,e,topic) {
  if (e?.type==='recap') {
    const r=m.springsRecap;
    return {id:m.id+':recap:'+e.index,m,group:'context',label:'City recap · '+recapAction(e),
      headline:briefShort(e.text,150),body:'Check approved minutes for the full vote and final action.',
      measure:'',vote:'Listed as opposed — '+r.items[e.index].members.map(id=>people[id].name).join(', '),
      path:'?period=all&record='+m.id,sources:[briefSource('At the Dais',r.source)]};
  }
  const motion=e?.type==='minutes', canceled=m.status==='Canceled';
  const page=motion?e.page:topic?.page;
  const source=canceled?null:briefSource(motion?'Minutes':'Agenda',motion?m.minutes:m.agenda,page);
  const label=canceled?'Meeting canceled':m.draft?'Draft agenda':motion?'Motion excerpt':
    !m.agenda?'Schedule only':m.upcoming?'On the agenda':'Past agenda';
  const headline=canceled?m.session:topic?.headline||briefShort(e?.text,150)||m.session;
  const body=canceled?'Check the official calendar for any replacement meeting.':
    motion?'A motion excerpt alone may describe a procedural step. Check the final outcome in the minutes.':
    !m.agenda?'No agenda is linked in this archive. Check the official schedule before planning coverage.':
    !m.upcoming?'The agenda describes a proposal. It does not establish the outcome.':
    briefShort(topic?.why_it_matters||topic?.action)||'Check the agenda for details before the meeting.';
  return {id:m.id+':'+(topic?'topic:'+topic.key:e?'passage:'+m.entries.indexOf(e):'schedule'),
    m,group:canceled?'changes':m.upcoming?'upcoming':'context',label,headline,
    body:body+(m.upcoming && m.timingNote?' '+m.timingNote:''),measure:topic?.agenda_item?'Item '+topic.agenda_item:'',
    path:e?.item?proposalUrl(m,e.item):'?period=all&record='+m.id+(topic?'&topic='+topic.key:''),
    sources:[source||briefSource('Official listing',m.source),
      !motion && !canceled && m.archived?briefSource('MyTown',m.archive):null]};
}

function briefingData() {
  const active=watches.filter(w=>!w.paused);
  const preview=!watches.length && !watchError;
  const items=new Map(), waiting=new Set(), pendingDates=new Set();
  const age=Date.now()-indexedAt;
  const held=!!watchError || !$('freshness').hidden || !(age>=-300000 && age<=2*86400000);
  const add=(lead,w,unread=false,change='')=>{
    if (!lead.sources.some(Boolean)) return;
    if (!items.has(lead.id)) items.set(lead.id,{...lead,names:new Set(),changes:new Set(),unread:false});
    const row=items.get(lead.id);
    if (w) row.names.add(w.name);
    if (unread) row.unread=true;
    if (change) {
      row.changes.add(change);
      row.group='changes';
    }
  };
  function addRecord(found,w,unread,change) {
    const {m,needed,hits}=found;
    if (m.unconfirmed || !['Scheduled','Canceled'].includes(m.status)) return;
    if (m.status==='Canceled' || !hits.length) {
      add(briefPassage(m),w,unread,change);
      return;
    }
    for (const e of hits) {
      const result=proposalDecision(m,e);
      if (result) { add(briefDecision(m,result),w,unread,change); continue; }
      if (e.type==='minutes') {
        // A vote can join a decision only through the existing exact binding.
        const d=verifiedDecisions(m).find(d=>decisionBallot(m,d)?.motion===e.index);
        if (d) { add(briefDecision(m,d),w,unread,change); continue; }
      }
      if (e.topics) {
        for (const topic of e.topics) {
          if (matchesText(topic.search,needed)) add(briefPassage(m,e,topic),w,unread,change);
        }
      } else add(briefPassage(m,e),w,unread,change);
    }
  }
  if (!held && preview) {
    // Give new readers a real, explicitly public example. Never create a watch.
    const future=meetings.filter(m=>m.upcoming && !m.unconfirmed && m.status==='Scheduled').reverse();
    const nearest=future[0], agenda=future.find(m=>m.agenda && m.entries.length);
    for (const m of new Set([nearest,agenda])) {
      if (m) addRecord({m,needed:[],hits:m.entries.slice(0,2)},null,false);
    }
    const past=meetings.find(m=>!m.upcoming && m.entries.some(e=>e.topics));
    if (past) addRecord({m:past,needed:[],hits:past.entries.filter(e=>e.topics).slice(0,2)},null,false);
    for (const lead of meetings.flatMap(m=>verifiedDecisions(m).filter(d=>d.no>0)
      .map(d=>briefDecision(m,d))).slice(0,2)) add(lead);
  }
  if (!held) for (const w of active) {
    if (w.version>indexedAt) { waiting.add(w); continue; }
    const pending=new Set(w.pending);
    if (w.scope.mode==='decisions') {
      if (decisionArea(w.scope)===puebloCouncil && w.scope.decisionDate && meetings.some(m=>m.area==='co-city-pueblo' &&
          m.date===w.scope.decisionDate && m.decisionStatus==='pending')) pendingDates.add(w.scope.decisionDate);
      if (w.scope.record && !verifiedDecisions(meetings.find(m=>m.id===w.scope.record))
        .some(d=>String(d.number)===w.scope.decision)) waiting.add(w);
      for (const row of decisionRows(w).values()) {
        const unread=pending.delete(row.id);
        if (!row.match && !unread) continue;
        const before=unread && w.seen[row.id];
        const changes=before?decisionChanges(before,row).filter(t=>!t.startsWith('No longer matches'))
          .map(t=>t.startsWith('Recorded vote')?people[w.scope.member].name+' · '+t:t):[];
        add(briefDecision(row.m,row.d),w,unread,changes.join(' · '));
      }
    } else {
      const scope=matchScope(w), tokens=terms(scope.q);
      const issue=scope.issue?snapshotIssue(scope):null;
      let background=false;
      for (const m of meetings) {
        if (m.unconfirmed || (!m.upcoming && background && !pending.has(m.id))) continue;
        if (pending.has(m.id) && m.status==='Canceled' && m.source) {
          pending.delete(m.id);
          add(briefPassage(m),w,true,'Meeting marked canceled');
          continue;
        }
        const found=search(m,tokens,scope);
        if (!found) continue;
        const unread=pending.delete(m.id);
        // Ordinary searches track changes to a meeting, not to an individual
        // headline. Only an issue watch has the previous passages to compare.
        const change=unread && issue && w.saved[m.id] && issue[m.id]?
          describeChange(w.saved[m.id],issue[m.id],m.id):
          unread && !m.upcoming?'New or updated meeting match':'';
        if (!m.upcoming && !unread) {
          background=true;
          found.hits=found.hits.slice(0,2);
        }
        addRecord(found,w,unread,change);
      }
    }
    for (const id of pending) waiting.add(id);
  }
  const groups={};
  for (const group of Object.keys(briefSections)) {
    groups[group]=[...items.values()].filter(row=>row.group===group).sort((a,b)=>
      Number(b.unread)-Number(a.unread) ||
      (group==='upcoming'?1:-1)*a.m.date.localeCompare(b.m.date));
  }
  return {groups,preview,held,waiting:waiting.size,pendingDates:[...pendingDates],active:active.length};
}

function briefText(row) {
  const url=new URL(row.path,location.href).href;
  const sources=row.sources.filter(Boolean);
  return [[title(row.m),when(row.m),row.label,row.measure].filter(Boolean).join(' · '),
    row.headline,row.body,row.vote,...row.changes,...sources.map(s=>s.label+' — '+s.url),'MeetingWatch — '+url]
    .filter(Boolean).join('\n');
}

function briefCard(row,index,picked) {
  const kind=row.group==='decisions'?'vote':row.group;
  return '<article class="lead '+kind+'"><div class="meta"><div class="tags">'+
    '<span class="tag">'+esc(row.label)+'</span>'+
    (row.unread?'<span class="tag motion">Watch update</span>':'')+
    '<time>'+esc(when(row.m))+'</time></div>'+
    '<label><input type="checkbox" data-pick="'+index+'" '+(picked?'checked ':'')+
    'aria-label="Include '+esc(row.headline)+'"> Include</label></div>'+
    '<div class="topic-label">'+esc(title(row.m))+(row.measure?' · '+esc(row.measure):'')+'</div>'+
    '<h3><a href="'+esc(row.path)+'" target="_blank" rel="noopener">'+esc(row.headline)+icon('external')+'</a></h3>'+
    '<p>'+esc(row.body)+'</p>'+(row.vote?'<p class="brief-vote">'+esc(row.vote)+'</p>':'')+
    (row.changes.size?'<p class="brief-change">'+esc([...row.changes].join(' · '))+'</p>':'')+
    '<div class="bar"><div class="source-links">'+row.sources.filter(Boolean).map(s=>link(s.label,s.url,'file')).join('')+
    '</div><button data-copy-lead="'+index+'">'+icon('copy-pages')+'Copy lead</button></div>'+
    (row.names.size?'<p class="brief-match">Matched by '+esc([...row.names].join(' · '))+'</p>':'')+'</article>';
}

let briefSelection=null, briefUnread=false;
function renderBriefing() {
  const root=$('briefing-view');
  const {groups,preview,held,waiting,pendingDates,active}=briefingData();
  document.title='Newsroom briefing · MeetingWatch Research';
  const rows=Object.values(groups).flat();
  const updates=rows.filter(r=>r.unread).length;
  if (preview || !updates) briefUnread=false;
  const shown=rows.filter(r=>!briefUnread || r.unread);
  const highlights=Object.values(groups).flatMap(group=>group.filter(r=>!briefUnread || r.unread).slice(0,2))
    .sort((a,b)=>Number(b.unread)-Number(a.unread)).slice(0,6);
  const chosen=briefSelection || new Set(highlights.map(r=>r.id));
  const intro=held?'Briefing unavailable':preview?'Public preview':active+(active===1?' active watch':' active watches');
  const hero='<div class="hero"><div class="wrap"><div class="topic-label">'+intro+' · Archive '+stamp(asOf)+'</div>'+
    '<h1>Newsroom briefing</h1><p>'+(preview?'Explore public records. Save a search or follow a decision to personalize this page.':
      'Review leads from your watchlist. Open a headline to check the record before sharing.')+'</p></div></div>';
  if (held) {
    root.innerHTML=hero+'<div class="wrap brief-body"><p class="note">'+
      esc(watchError||'A current archive is needed to prepare this briefing. Your saved watches are unchanged.')+
      ' <a href="?view=briefing">Try again</a></p></div>';
    return;
  }
  const positions=new Map(rows.map((r,index)=>[r.id,index]));
  const sections=Object.entries(briefSections).map(([key,name])=>{
    const list=groups[key].filter(row=>!briefUnread || row.unread);
    if (!list.length) return '';
    const card=row=>briefCard(row,positions.get(row.id),chosen.has(row.id));
    return '<section class="brief-section" id="brief-'+key+'"><h2>'+name+' <span>'+list.length+'</span></h2>'+
      list.slice(0,3).map(card).join('')+(list.length>3?'<details><summary>Show '+(list.length-3)+
        ' more</summary>'+list.slice(3).map(card).join('')+'</details>':'')+'</section>';
  }).join('');
  root.innerHTML=hero+'<div class="wrap brief-body"><div class="brief-layout">'+
    '<aside class="brief-tools"><h2>'+(preview?'Make it yours':'Your briefing')+'</h2>'+
    '<p>'+(preview?'These examples use real meetings. Save a watch to replace them with your own leads.':
      (updates?plural(updates,'lead')+' with watch updates.':'No unread changes to show.')+
      ' Upcoming meetings and recent matches provide context.')+'</p>'+
    (updates?'<label><input id="brief-unread" type="checkbox" '+(briefUnread?'checked':'')+'> Watch updates only</label>':'')+
    (shown.length?'<button id="copy-brief" class="primary"></button><button id="brief-select"></button>'+
      '<p class="brief-private">Copying leaves alerts unread. Watch names and filters stay private.</p>':'')+
    '<div class="brief-links"><button data-watches>'+icon('bell')+'Open watchlist</button>'+
    '<a href="?period=upcoming">'+icon('search-icon')+'Find meetings</a>'+
    '<a href="?view=decisions">'+icon('list')+'Browse decisions</a></div></aside>'+
    '<div class="brief-feed">'+(waiting?'<p class="note">Some watch updates are waiting for current evidence. Check the watchlist for details.</p>':'')+
    pendingDates.map(date=>'<p class="decision-status"><a href="?view=decisions&amp;date='+encodeURIComponent(date)+
      '">Pueblo · '+stamp(date)+icon('arrow')+'</a>Awaiting published minutes</p>').join('')+
    (sections||'<div class="empty"><h2>No matching leads right now</h2><p>Check your filters or resume a paused watch. New matches appear after the archive refreshes.</p></div>')+
    '</div></div></div>';
  if ($('brief-unread')) $('brief-unread').onchange=e=>{
    briefUnread=e.target.checked; briefSelection=null; renderBriefing(); $('brief-unread')?.focus();
  };
  if (!shown.length) return;
  const picked=()=>shown.filter(r=>chosen.has(r.id));
  const controls=()=>{
    const count=picked().length;
    $('copy-brief').innerHTML=icon('copy-pages')+'Copy briefing ('+count+')';
    $('copy-brief').disabled=!count;
    $('brief-select').textContent=count?'Clear selection':'Select highlights';
  };
  controls();
  for (const box of root.querySelectorAll('[data-pick]')) box.onchange=()=>{
    const id=rows[box.dataset.pick].id;
    if (box.checked) chosen.add(id); else chosen.delete(id);
    briefSelection=chosen;
    controls();
  };
  $('brief-select').onclick=()=>{
    briefSelection=picked().length?new Set():null;
    renderBriefing();
    $('brief-select').focus();
  };
  for (const btn of root.querySelectorAll('[data-copy-lead]')) {
    btn.onclick=()=>copyBrief([rows[btn.dataset.copyLead]],false);
  }
  $('copy-brief').onclick=()=>copyBrief(picked(),true);
}

async function copyBrief(chosen,whole) {
  // An open tab may have outlived the validity of its source checks.
  const currentRows=new Map(Object.values(briefingData().groups).flat().map(row=>[row.id,row]));
  if (!chosen.length || chosen.some(row=>!currentRows.has(row.id) || briefText(row)!==briefText(currentRows.get(row.id)))) {
    renderBriefing();
    dialog('<h2 id="heading">Review the latest briefing</h2><p>A selected source changed or is unavailable. Check the current leads before copying.</p>');
    return;
  }
  const text=(whole?'MeetingWatch · Newsroom briefing · Archive '+stamp(asOf)+'\n\n':'')+chosen.map(briefText).join('\n\n');
  try {
    await navigator.clipboard.writeText(text);
    $('toast').textContent=whole?'Briefing copied':'Lead copied';
    setTimeout(()=>{$('toast').textContent='';},2500);
  } catch {
    dialog('<h2 id="heading">Copy manually</h2><p>Select and copy the text below.</p>'+
      '<textarea readonly id="brief-manual" aria-label="Briefing text"></textarea>');
    $('brief-manual').value=text;
    $('brief-manual').select();
  }
}
