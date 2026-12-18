'use strict';
// Only the archive job verifies PDF bytes. Reject old backups and broken record bindings here too.
const reviewedDays=['2026-06-22','2026-06-08'];
const puebloFile=id=>'https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+id+',plainText=false)';
function decisionDays() {
  return [...new Set([...reviewedDays,...meetings.filter(m=>m.decisionReview || m.decisionStatus)
    .map(m=>m.date)])].sort().reverse();
}
function recentCheck(value,days) {
  const age=Date.now()-Date.parse(value);
  return Number.isFinite(age) && age>=-300000 && age<=days*86400000;
}
function verifiedDecisions(m) {
  const r=m?.decisionReview;
  if (!r || m.upcoming || m.status!=='Scheduled' || m.unconfirmed || m.draft || m.minutesDraft ||
      m.area!=='co-city-pueblo' || m.id!==r.record || m.date!==r.day ||
      m.source!=='https://puebloco.portal.civicclerk.com/event/'+r.event+'/overview/files' ||
      !Array.isArray(r.decisions) || !$('freshness').hidden) return [];
  if (!r.files || !Number.isSafeInteger(r.files.Agenda) || !Number.isSafeInteger(r.files.Minutes) ||
      puebloFile(r.files.Minutes)!==m.minutes) return [];
  if (r.automatic) {
    if (m.decisionStatus!=='verified' || m.session!=='Council Meeting' || r.archiveAgenda!==m.agenda ||
        !recentCheck(r.listedAt,2) || !recentCheck(r.checkedAt,7)) return [];
  } else if (!reviewedDays.includes(m.date) || !recentCheck(r.checkedAt,2) || puebloFile(r.files.Agenda)!==m.agenda) return [];
  return r.decisions;
}
function decisionPath(m) {
  const count=verifiedDecisions(m).length;
  return count?'<a class="decision-path" href="?view=decisions&amp;date='+m.date+'">View '+
    plural(count,'verified decision')+icon('arrow')+'</a>':'';
}
// Keep the original archive passage for watch fingerprints. A PDF line can
// contain two separate proposals, even two leases for the same address.
function indexProposals(m,entries,upcoming) {
  if (upcoming || m.area!=='co-city-pueblo' || m.session!=='Council Meeting' ||
      !(m.decisionStatus || m.decisionReview || reviewedDays.includes(m.date))) return entries;
  const heading=/^([A-Z]\d{1,3}) (A Resolution|An Ordinance) /i;
  const parts=entries.flatMap(e=>{
    if (!heading.test(e.text) || e.topics) return [e];
    const texts=e.text.split(/ (?=[A-Z]\d{1,3} (?:A Resolution|An Ordinance) )/i);
    return texts.length===1?[e]:texts.map(text=>({type:'agenda',text,passage:e}));
  });
  const seen=new Map();
  for (const e of parts) {
    const match=e.text.match(heading);
    if (!match) continue;
    const key=match[1].toUpperCase();
    if (seen.has(key)) {
      delete seen.get(key).item;
      continue;
    }
    seen.set(key,e);
    if (!e.topics || (e.topics.length===1 && !e.topics[0].shared && e.topics[0].agenda_item===key)) e.item=key;
  }
  return parts;
}
function proposalDecision(m,e) {
  if (!e?.item || e.type!=='agenda' || m.archived || m.session!=='Council Meeting') return;
  const decisions=verifiedDecisions(m);
  const matches=decisions.filter(d=>d.item===e.item);
  if (matches.length!==1) return;
  const d=matches[0];
  const prefix={Ordinance:'An Ordinance',Resolution:'A Resolution'}[d.measure];
  const pages=xs=>Array.isArray(xs) && xs.length && xs.every(p=>Number.isSafeInteger(p) && p>0);
  if (prefix && e.text.startsWith(e.item+' '+prefix+' ') && d.proposal===e.text &&
      pages(d.agendaPages) && pages(d.minutesPages) && Number.isSafeInteger(d.number) &&
      decisions.filter(x=>x.number===d.number).length===1) return d;
}
function proposalUrl(m,item) {
  return '?period=all&record='+m.id+'&item='+encodeURIComponent(item);
}
function awaitingMinutes(m) {
  const age=Date.now()-indexedAt;
  return m.area==='co-city-pueblo' && m.session==='Council Meeting' && m.decisionStatus==='pending' &&
    !m.minutes && !m.decisionReview && $('freshness').hidden && age>=-300000 && age<=2*86400000 &&
    !m.upcoming && m.status==='Scheduled' && !m.draft && !m.unconfirmed;
}
function proposalOutcome(m,e,detail) {
  if (!e?.item) return '';
  const d=proposalDecision(m,e);
  if (!d) {
    if (awaitingMinutes(m)) return detail?'':'<span class="proposal-gap">Awaiting published minutes</span>';
    return '<span class="proposal-gap">No verified outcome linked for '+esc(e.item)+'</span>';
  }
  const url='?view=decisions&amp;record='+m.id+'&amp;decision='+d.number;
  const label=esc(d.measure)+' '+d.number+' · Approved '+esc(d.yes)+'–'+esc(d.no);
  if (!detail) return '<a class="decision-path" href="'+url+'">'+esc(d.item)+' · '+label+icon('arrow')+'</a>';
  return '<section class="proposal-result"><div class="vote-meta"><b>'+label+'</b>'+
    '<a href="'+url+'">View decision and votes'+icon('arrow')+'</a></div>'+
    '<p>'+esc(d.summary)+'</p>'+decisionPages(m,d)+
    (puebloFile(m.decisionReview.files.Agenda)!==m.agenda?
      '<small>Page links use the city’s updated agenda. This item matches the original wording.</small>':'')+'</section>';
}
// Use only the exact motion bound by the archive. Recheck every profile and
// its indexed vote before showing any names, even for a unanimous decision.
function decisionBallot(m,d) {
  const r=d.rollCall;
  if (!r || !validVotingRecord(m) || !Number.isInteger(r.motion) ||
      !d.minutesPages.includes(m.motions[r.motion]?.[0]) ||
      m.decisionReview.decisions.filter(x=>x.rollCall?.motion===r.motion).length!==1 ||
      !Array.isArray(r.yes) || !Array.isArray(r.no) ||
      r.yes.length!==d.yes || r.no.length!==d.no || d.yes+d.no!==7) return null;
  const ids=[...r.yes,...r.no];
  if (new Set(ids).size!==7) return null;
  for (const id of ids) {
    const person=people[id], rows=m.votes?.[id];
    if (person?.area!==m.area || typeof person.name!=='string' || !Array.isArray(rows) ||
        id!==m.area+'-'+person.name.toLowerCase().replaceAll(' ','-')) return null;
    const votes=rows.filter(([i])=>i===r.motion);
    if (votes.length!==1 || votes[0][1] !== (r.yes.includes(id)?'Yes':'No')) return null;
  }
  return r;
}
function decisionVote(m,d,id) {
  const r=decisionBallot(m,d);
  return r?.yes.includes(id)?'Yes':r?.no.includes(id)?'No':'';
}
function memberDecisions(id,choice='') {
  return '?view=decisions&amp;member='+encodeURIComponent(id)+(choice?'&amp;choice='+choice:'');
}
function namedVotes(m,d) {
  const r=decisionBallot(m,d);
  if (!r) return '<p class="check-date">Individual votes could not be linked to this motion. Check the minutes for names.</p>';
  const group=(label,ids)=>'<div class="ballot-row"><strong>'+label+' · '+ids.length+'</strong><div>'+
    (ids.map(id=>'<a href="'+memberDecisions(id)+'" aria-label="'+esc(people[id].name)+' voted '+label+
      '. View verified decisions">'+esc(people[id].name)+icon('arrow')+'</a>').join('')||'None')+'</div></div>';
  return '<section class="ballot"><h3>How council members voted</h3>'+
    '<p>Choose a name to explore that member’s votes on verified decisions.</p>'+
    group('Yes',r.yes)+group('No',r.no)+'</section>';
}
function profileDecisions(member,choice) {
  if (people[member].area!=='co-city-pueblo') return '';
  const count=meetings.reduce((n,m)=>n+verifiedDecisions(m).filter(d=>{
    const vote=decisionVote(m,d,member);
    return vote && (!choice || vote===choice);
  }).length,0);
  return count?'<a class="decision-path" href="'+memberDecisions(member,choice)+'">Explore '+plural(count,'verified decision')+
    (choice?' where '+esc(people[member].name)+' voted '+choice:'')+icon('arrow')+'</a>':'';
}
function motionDecision(m,entry) {
  if (entry?.type!=='minutes') return '';
  const d=verifiedDecisions(m).find(x=>decisionBallot(m,x)?.motion===entry.index);
  if (!d) return '';
  return '<a class="decision-path motion-decision" href="?view=decisions&amp;record='+m.id+'&amp;decision='+encodeURIComponent(d.number)+
    '">'+esc(d.measure)+' '+esc(d.number)+' · '+esc(d.title)+icon('arrow')+'</a>';
}
function decisionMatches(m,d,tokens) {
  // Item S1 and items S10–S15 are separate votes.
  if (tokens.some(t=>/^(?:item )?[a-z]\d+$/.test(t) && t.replace(/^item /,'')!==plain(d.item))) return false;
  return matchesText(plain([d.title,d.summary,d.measure,d.number,'item',d.item,'approved',
    d.yes+'-'+d.no,m.date,stamp(m.date),title(m)].join(' ')),tokens);
}
function matchesDecisionFilters(s,m,d,tokens,vote) {
  return (!s.decisionDate || s.decisionDate===m.date) &&
    (!s.member || (vote && (!s.choice || vote===s.choice))) &&
    (!s.split || d.no>0) && decisionMatches(m,d,tokens);
}
function relatedDecisions(s,tokens) {
  if (!tokens.length || s.member || s.period==='upcoming') return '';
  const list=meetings.filter(m=>m.decisionReview && search(m,[],s))
    .flatMap(m=>verifiedDecisions(m).filter(d=>decisionMatches(m,d,tokens)));
  if (!list.length) return '';
  return '<a class="decision-path" href="?view=decisions&amp;q='+esc(encodeURIComponent(s.q))+'">'+
    'See matching Pueblo decisions ('+list.length+')'+icon('arrow')+'</a>';
}
function decisionPages(m,d) {
  return '<div class="source-links">'+['agenda','minutes'].map(role=>
    d[role+'Pages'].map(n=>link((role==='agenda'?'Agenda':'Minutes')+' p. '+n,
      (role==='agenda'?puebloFile(m.decisionReview.files.Agenda):m.minutes)+'#page='+n,'file')).join('')
  ).join('')+'</div>';
}
function decisionInfo(m,d) {
  return '<div class="vote-meta"><span>'+stamp(m.date)+' · Item '+esc(d.item)+' · '+esc(d.measure)+' '+
    esc(d.number)+'</span><b class="tally'+(d.no?' divided':'')+'">Approved '+esc(d.yes)+'–'+esc(d.no)+'</b></div>';
}
function decisionCard(m,d,tokens) {
  const vote=current.member && decisionVote(m,d,current.member);
  return '<article class="decision-card">'+decisionInfo(m,d)+
    (vote?'<div class="member-vote">'+esc(people[current.member].name)+' voted <b>'+vote+'</b></div>':'')+
    '<h3><button data-open="'+m.id+'" data-decision="'+esc(d.number)+'">'+marked(d.title,tokens)+icon('arrow')+'</button></h3>'+
    '<p>'+marked(d.summary,tokens)+'</p>'+decisionPages(m,d)+'</article>';
}
function decisionDialog(m,d) {
  if (!d) {
    dialog('<h2 id="heading">Decision unavailable</h2><p class="note">This link no longer has a verified match. Check the original documents for the outcome.</p>'+
      (m?sources(m):'<a href="?area=co-city-pueblo">Browse Pueblo meetings</a>'));
    return;
  }
  const action=d.measure==='Ordinance'?'the ordinance on final presentation':'the resolution';
  const proposal=m.entries.find(e=>e.item===d.item && proposalDecision(m,e)===d);
  dialog('<div class="decision-detail"><p class="topic-label">Pueblo City Council</p>'+decisionInfo(m,d)+
    '<h2 id="heading">'+esc(d.title)+'</h2><p>'+esc(d.summary)+'</p>'+
    '<h3>What the minutes record</h3><p>The motion to approve '+action+' passed with '+esc(d.yes)+
    ' votes in favor and '+esc(d.no)+' against.</p>'+namedVotes(m,d)+'<h3>Check the original documents</h3>'+
    decisionPages(m,d)+'<p class="check-date">City files checked '+stamp(m.decisionReview.checkedAt.slice(0,10))+' (UTC)</p>'+
    (puebloFile(m.decisionReview.files.Agenda)!==m.agenda?'<p>The city lists a different agenda from the original meeting card. The page links above use the city’s latest files.</p>':'')+
    (proposal?supportingPanel(m,proposal,true):'')+
    '<p class="note">This vote establishes council approval. Check later records for changes, payments or completion.</p>'+
    '<div class="actions"><button id="watch-decision" class="primary"></button>'+
    (proposal?'<a class="decision-path back-proposal" href="'+esc(proposalUrl(m,d.item))+'">View agenda item '+esc(d.item)+icon('arrow')+'</a>':
      '<a class="decision-path" href="?record='+m.id+'">Open the full meeting record'+icon('arrow')+'</a>')+'</div></div>',true);
  $('watch-decision').onclick=saveDialog;
  decisionWatchStatus();
}
function renderDecisions(s,tokens) {
  const root=$('decision-view');
  const groups=meetings.filter(m=>verifiedDecisions(m).length);
  const selected=groups.filter(m=>!s.decisionDate || m.date===s.decisionDate);
  const results=selected.map(m=>({m,items:verifiedDecisions(m).filter(d=>{
    const vote=s.member && decisionVote(m,d,s.member);
    return matchesDecisionFilters(s,m,d,tokens,vote);
  })})).filter(g=>g.items.length);
  const members=Object.keys(people).filter(id=>people[id].area==='co-city-pueblo')
    .sort((a,b)=>people[a].name.localeCompare(people[b].name));
  const memberOptions=members.map(id=>'<option value="'+esc(id)+'">'+esc(people[id].name)+'</option>').join('');
  const person=s.member && people[s.member];
  const count=results.reduce((total,g)=>total+g.items.length,0);
  const dates=decisionDays();
  if (s.decisionDate && !dates.includes(s.decisionDate)) dates.unshift(s.decisionDate);
  const pending=meetings.filter(m=>m.decisionStatus==='pending' && $('freshness').hidden);
  const unmatched=meetings.filter(m=>m.decisionStatus==='unmatched' && $('freshness').hidden);
  const missing=dates.filter(date=>![...groups,...pending,...unmatched].some(m=>m.date===date));
  const options=dates.map(date=>'<option value="'+date+'">'+stamp(date)+'</option>').join('');
  const status=(rows,message)=>rows.filter(m=>!s.decisionDate || m.date===s.decisionDate).map(m=>
    '<p class="decision-status"><a href="?record='+m.id+'">'+stamp(m.date)+icon('arrow')+'</a>'+message+'</p>').join('');
  document.title=(person?person.name+' · ':'')+'Pueblo council decisions · MeetingWatch Research';
  root.innerHTML='<div class="hero"><div class="wrap"><a href="./">← Meeting search</a>'+
    '<h1>Pueblo council decisions</h1><p>Newest verified approvals first. Open a decision to share it or check the vote in the city’s minutes.</p></div></div>'+
    '<div class="wrap decision-layout"><form id="decision-filters" role="search">'+
    '<label>Search decisions<input id="decision-query" type="search" maxlength="160" placeholder="Topic, item or number" value="'+esc(s.q)+'"></label>'+
    '<label>Meeting date<select id="decision-date"><option value="">All meetings</option>'+options+'</select></label>'+
    '<label>Official<select id="decision-member"><option value="">All officials</option>'+memberOptions+'</select></label>'+
    '<label'+(person?'':' hidden')+'>Recorded vote<select id="decision-choice"><option value="">Yes and No</option><option>Yes</option><option>No</option></select></label>'+
    '<label><input type="checkbox" id="split-votes"'+(s.split?' checked':'')+'>Split votes only</label>'+
    '<button type="submit">Search</button><a href="?view=decisions">Clear filters</a></form>'+
    '<section id="decision-results"><div class="bar"><h2 aria-live="polite">'+plural(count,'decision')+
    '</h2><div class="actions"><button id="watch-decisions" class="primary"></button>'+
    '<button class="copy">'+icon('link')+' Share</button></div></div>'+
    (person?'<div class="decision-person"><b>'+esc(person.name)+(s.choice?' voted '+s.choice:'')+'</b>'+
      '<a href="?area=co-city-pueblo&amp;member='+encodeURIComponent(s.member)+'#profile">All indexed motions'+icon('arrow')+'</a></div>':'')+
    '<p class="decision-scope">Regular meetings from October 26, 2026 onward, plus two June meetings. Only individually verified approvals are shown. Other items may also have passed.</p>'+
    status(pending,'Awaiting published minutes')+status(unmatched,'Minutes posted · No individual approvals verified')+
    (missing.length?'<p class="note">Verification unavailable for '+missing.map(stamp).join(' and ')+
      '. <a href="?area=co-city-pueblo">Check the meeting records</a>.</p>':'')+
    results.map(({m,items})=>'<div class="decision-group"><div class="bar"><h2>'+stamp(m.date)+'</h2>'+
      '<a href="?record='+m.id+'">Full meeting '+icon('arrow')+'</a></div>'+
      items.map(d=>decisionCard(m,d,tokens)).join('')+'</div>').join('')+
    (!count && selected.length?'<p class="empty">No matches in this selection. Try a shorter search or clear the filters.</p>':'')+
    '</section></div>';
  $('decision-results').prepend($('freshness'),$('alert-banner'));
  $('decision-date').value=s.decisionDate;
  $('decision-member').value=s.member;
  $('decision-choice').value=s.choice;
  const filter=()=>update({q:$('decision-query').value.trim(),decisionDate:$('decision-date').value,
    member:$('decision-member').value,choice:$('decision-member').value===s.member?$('decision-choice').value:'',
    split:$('split-votes').checked});
  $('decision-filters').onsubmit=e=>{e.preventDefault();filter();$('decision-results').scrollIntoView();};
  $('decision-query').oninput=decisionWatchStatus;
  $('watch-decisions').onclick=()=>{
    if ($('decision-query').value.trim()!==s.q) filter();
    saveDialog();
  };
  decisionWatchStatus();
  for (const id of ['decision-date','decision-member','decision-choice','split-votes']) $(id).onchange=()=>{filter();$(id).focus({preventScroll:true});};
  if (s.record || s.decision) {
    const meeting=meetings.find(m=>m.id===s.record && m.area==='co-city-pueblo');
    decisionDialog(meeting,verifiedDecisions(meeting).find(d=>String(d.number)===s.decision));
  } else if ($('detail').open) $('detail').close();
}
