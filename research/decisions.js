'use strict';
// Only the archive job verifies PDF bytes. Reject old backups and broken record bindings here too.
const reviewedDays=['2026-06-22','2026-06-08'];
const puebloCouncil='co-city-pueblo';
const regionalDecision=area=>area===commissionerArea || area===salidaCouncil;
const decisionArea=s=>regionalDecision(s.area)?s.area:puebloCouncil;
const decisionHome=area=>'?view=decisions'+(regionalDecision(area)?'&area='+area:'');
const decisionUrl=(m,d)=>decisionHome(m.area)+'&record='+m.id+'&decision='+encodeURIComponent(d.number);
const resultLabel=d=>(d.stage?salidaLabels[d.stage]:d.status?countyLabels[d.status]:'Approved')+' '+d.yes+'–'+d.no;
const measureLabel=d=>d.stage?d.measure+' '+d.ref:d.status?'Item '+d.item+' · '+d.reference:d.measure+' '+d.number;
const puebloFile=id=>'https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+id+',plainText=false)';
function decisionDays() {
  return [...new Set([...reviewedDays,...meetings.filter(m=>m.decisionReview || m.decisionStatus)
    .map(m=>m.date)])].sort().reverse();
}
function recentCheck(value,days) {
  const age=Date.now()-(typeof value==='number'?value:Date.parse(value));
  return Number.isFinite(age) && age>=-300000 && age<=days*86400000;
}
function verifiedDecisions(m) {
  if (regionalDecision(m?.area) && m.outcomes?.length) {
    if (m.area===salidaCouncil && (!recentCheck(m.salidaReview?.checkedAt,7) || !recentCheck(m.salidaReview?.listedAt,2))) return [];
    return $('freshness').hidden && recentCheck(indexedAt,2)?m.outcomes:[];
  }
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
  return count?'<a class="decision-path" href="'+esc(decisionHome(m.area))+'&amp;date='+m.date+'">View '+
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
  if (regionalDecision(m.area) && e?.type==='agenda' && e.item)
    return verifiedDecisions(m).find(d=>d.item===e.item && m.entries.includes(e.original||e));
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
  if (regionalDecision(m.area)) {
    if (!d) return '';
    return '<a class="decision-path" href="'+esc(decisionUrl(m,d))+'">Item '+esc(d.item)+' · '+
      esc(resultLabel(d))+' · View votes'+icon('arrow')+'</a>';
  }
  if (!d) {
    if (awaitingMinutes(m)) return detail?'':'<span class="proposal-gap">Awaiting published minutes</span>';
    return '<span class="proposal-gap">No verified outcome linked for '+esc(e.item)+'</span>';
  }
  const url='?view=decisions&amp;record='+m.id+'&amp;decision='+d.number;
  const label=esc(d.measure)+' '+d.number+' · Approved '+esc(d.yes)+'–'+esc(d.no);
  if (!detail) return '<a class="decision-path" href="'+url+'">'+esc(d.item)+' · '+label+icon('arrow')+'</a>';
  return '<section class="proposal-result"><div class="vote-meta"><b>'+label+'</b>'+
    '<a href="'+url+'">View decision and votes'+icon('arrow')+'</a></div>'+
    '<p>'+esc(d.summary)+'</p>'+decisionPages(m,d,false)+
    (puebloFile(m.decisionReview.files.Agenda)!==m.agenda?
      '<small>Page links use the city’s updated agenda. This item matches the original wording.</small>':'')+'</section>';
}
// Use only the exact motion bound by the archive. Recheck every profile and
// its indexed vote before showing any names, even for a unanimous decision.
function decisionBallot(m,d) {
  const r=d.rollCall;
  if (regionalDecision(m.area)) return verifiedDecisions(m).includes(d)?r:null;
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
  return esc(decisionHome(people[id].area))+'&amp;member='+encodeURIComponent(id)+(choice?'&amp;choice='+choice:'');
}
function namedVotes(m,d) {
  const r=decisionBallot(m,d);
  if (!r) return '<p class="check-date">Individual votes could not be linked to this motion. Check the minutes for names.</p>';
  if (m.area===commissionerArea) {
    const group=(key,label)=>!r[key].length?'':'<div class="ballot-row"><strong>'+label+' · '+r[key].length+'</strong><div>'+
      r[key].map(id=>'<a href="'+(['yes','no'].includes(key)?memberDecisions(id):'?member='+encodeURIComponent(id)+'#profile')+'">'+
        esc(people[id].name)+icon('arrow')+'</a>').join('')+'</div></div>';
    return '<section class="ballot county-ballot"><h3>How commissioners voted</h3>'+
      '<p>Votes refer to the motion. Select a commissioner to explore their record.</p>'+
      group('yes','Yes')+group('no','No')+group('abstained','Abstained')+group('recused','Recused')+group('absent','Absent')+'</section>';
  }
  const group=(label,ids)=>'<div class="ballot-row"><strong>'+label+' · '+ids.length+'</strong><div>'+
    (ids.map(id=>'<a href="'+memberDecisions(id)+'" aria-label="'+esc(people[id].name)+' voted '+label+
      '. View verified decisions">'+esc(people[id].name)+icon('arrow')+'</a>').join('')||'None')+'</div></div>';
  return '<section class="ballot"><h3>How council members voted</h3>'+
    '<p>Choose a name to explore that member’s votes on verified decisions.</p>'+
    group('Yes',r.yes)+group('No',r.no)+'</section>';
}
function profileDecisions(member,choice) {
  if (![puebloCouncil,commissionerArea,salidaCouncil].includes(people[member].area)) return '';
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
  if (regionalDecision(m.area))
    return '<a class="decision-path motion-decision" href="'+esc(decisionUrl(m,d))+'">'+
      esc(resultLabel(d))+' · View decision and votes'+icon('arrow')+'</a>';
  return '<a class="decision-path motion-decision" href="?view=decisions&amp;record='+m.id+'&amp;decision='+encodeURIComponent(d.number)+
    '">'+esc(d.measure)+' '+esc(d.number)+' · '+esc(d.title)+icon('arrow')+'</a>';
}
function decisionMatches(m,d,tokens) {
  if (m.area===salidaCouncil) {
    if (tokens.some(t=>(/^20\d\d-\d+$/.test(t) && t!==d.ref) ||
        (tokens.includes('item') && /^\d{1,2}$/.test(t) && t!==d.item))) return false;
    return matchesText(plain([measureLabel(d),d.title,d.summary,d.proposal,resultLabel(d),
      'item',d.item,d.yes+'-'+d.no,m.date,stamp(m.date),title(m)].join(' ')),tokens);
  }
  if (m.area===commissionerArea) {
    if (tokens.some(t=>(/^(?:item )?\d{1,3}\.[a-z]{1,3}(?:\.\d{1,3})?\.?$/.test(t) ||
        /^item \d{1,3}$/.test(t) || (tokens.includes('item') && /^\d{1,3}$/.test(t))) &&
        t.replace(/^item /,'').replace(/\.$/,'')!==d.item)) return false;
    return matchesText(plain([d.subject,d.reference,d.code,d.status,resultLabel(d),'item',d.item,
      m.date,stamp(m.date),title(m)].join(' ')),tokens);
  }
  // Item S1 and items S10–S15 are separate votes.
  if (tokens.some(t=>/^(?:item )?[a-z]\d+$/.test(t) && t.replace(/^item /,'')!==plain(d.item))) return false;
  return matchesText(plain([d.title,d.summary,d.measure,d.number,'item',d.item,'approved',
    d.yes+'-'+d.no,m.date,stamp(m.date),title(m)].join(' ')),tokens);
}
function matchesDecisionFilters(s,m,d,tokens,vote) {
  return (!s.decisionDate || s.decisionDate===m.date) &&
    (!s.member || (vote && (!s.choice || vote===s.choice))) &&
    (!s.split || (d.yes>0 && d.no>0)) && decisionMatches(m,d,tokens);
}
function relatedDecisions(s,tokens) {
  if (!tokens.length || s.member || s.period==='upcoming') return '';
  return [puebloCouncil,commissionerArea,salidaCouncil].map(area=>{
    const list=meetings.filter(m=>m.area===area && search(m,[],s))
      .flatMap(m=>verifiedDecisions(m).filter(d=>decisionMatches(m,d,tokens)));
    if (!list.length) return '';
    return '<a class="decision-path" href="'+esc(decisionHome(area))+'&amp;q='+esc(encodeURIComponent(s.q))+'">'+
      'See matching '+esc(areaName(area))+' decisions ('+list.length+')'+icon('arrow')+'</a>';
  }).join(' ');
}
function decisionPages(m,d,includeVideo=true) {
  const video=includeVideo?decisionRecording(m,d):'';
  if (m.area===commissionerArea) return '<div class="source-links">'+video+countySources(m,d).map(([label,url])=>link(label,url)).join('')+'</div>';
  return '<div class="source-links">'+video+['agenda','minutes'].map(role=>
    d[role+'Pages'].map(n=>link((role==='agenda'?'Agenda':'Minutes')+' p. '+n,
      (role==='minutes'?m.minutes:m.area===salidaCouncil?salidaFile(m.salidaReview.files.Agenda):puebloFile(m.decisionReview.files.Agenda))+'#page='+n,'file')).join('')
  ).join('')+'</div>';
}
function decisionInfo(m,d) {
  if (regionalDecision(m.area)) return '<div class="vote-meta"><span>'+stamp(m.date)+' · '+
    (m.area===salidaCouncil?'Item '+esc(d.item)+' · ':'')+esc(measureLabel(d))+(d.file?' · '+esc(d.file):'')+'</span><b class="tally'+(d.no?' divided':'')+'">'+esc(resultLabel(d))+'</b></div>'+countyCheckLabel(m);
  return '<div class="vote-meta"><span>'+stamp(m.date)+' · Item '+esc(d.item)+' · '+esc(d.measure)+' '+
    esc(d.number)+'</span><b class="tally'+(d.no?' divided':'')+'">Approved '+esc(d.yes)+'–'+esc(d.no)+'</b></div>';
}
function decisionCard(m,d,tokens) {
  const vote=current.member && decisionVote(m,d,current.member);
  const county=m.area===commissionerArea;
  const description=county?d.request:d.summary;
  const groups=county?[['No',d.rollCall.no],['Abstained',d.rollCall.abstained],
    ['Recused',d.rollCall.recused],['Absent',d.rollCall.absent]].filter(([,ids])=>ids.length)
    .map(([label,ids])=>label+' · '+ids.map(id=>people[id].name).join(', ')):[];
  return '<article class="decision-card">'+decisionInfo(m,d)+
    (vote?'<div class="member-vote">'+esc(people[current.member].name)+' voted <b>'+vote+'</b></div>':'')+
    '<h3><button data-open="'+m.id+'" data-decision="'+esc(d.number)+'">'+marked(d.title,tokens)+icon('arrow')+'</button></h3>'+
    (description?'<p>'+marked(description,tokens)+'</p>':'')+
    (county && d.status!=='MOTION CARRIED'?'<p>'+esc(d.summary)+'</p>':'')+
    (groups.length?'<p class="decision-scope">'+esc(groups.join(' · '))+'</p>':'')+
    decisionPages(m,d)+'</article>';
}
function decisionDialog(m,d) {
  if (!d) {
    dialog('<h2 id="heading">Decision unavailable</h2><p class="note">This link no longer has a verified match. Check the original documents for the outcome.</p>'+
      (m?sources(m):'<a href="?area='+decisionArea(current)+'">Browse meeting records</a>'));
    return;
  }
  if (regionalDecision(m.area)) {
    dialog(m.area===salidaCouncil?salidaDetail(m,d):countyDecisionDetail(m,d),true);
    $('watch-decision').onclick=saveDialog;
    decisionWatchStatus();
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
function countyCheckNotice(records,date) {
  if (coverageReport?.version!==1 || !Array.isArray(coverageReport.findings)) return '';
  const ids=new Set(records.filter(m=>m.area===commissionerArea && !m.upcoming &&
    (!date || m.date===date)).map(m=>m.id));
  const missing=new Set(coverageReport.findings.filter(f=>f?.area===commissionerArea &&
    f.kind==='document' && ['incomplete','unmatched','county-vote'].includes(f.code) &&
    ids.has(f.record)).map(f=>f.record));
  if (!missing.size) return '';
  return '<p class="note county-check"><strong>Partial coverage.</strong> We couldn’t verify all records for '+
    plural(missing.size,'county meeting')+(date?' on '+esc(stamp(date)):'')+
    '. A missing result doesn’t mean there was no vote. <a href="?view=coverage">Check coverage</a> or open '+
    countyMinutesSearch()+'.</p>';
}
function renderDecisions(s,tokens) {
  const root=$('decision-view');
  const area=decisionArea(s), county=area===commissionerArea;
  const salida=area===salidaCouncil;
  const heading=salida?'Salida council decisions':county?'El Paso County decisions':'Pueblo council decisions';
  const records=meetings.filter(m=>m.area===area);
  const groups=records.filter(m=>verifiedDecisions(m).length);
  const selected=groups.filter(m=>!s.decisionDate || m.date===s.decisionDate);
  const results=selected.map(m=>({m,items:verifiedDecisions(m).filter(d=>{
    const vote=s.member && decisionVote(m,d,s.member);
    return matchesDecisionFilters(s,m,d,tokens,vote);
  })})).filter(g=>g.items.length);
  const members=Object.keys(people).filter(id=>people[id].area===area)
    .sort((a,b)=>people[a].name.localeCompare(people[b].name));
  const memberOptions=members.map(id=>'<option value="'+esc(id)+'">'+esc(people[id].name)+'</option>').join('');
  const person=s.member && people[s.member];
  const count=results.reduce((total,g)=>total+g.items.length,0);
  const dates=salida?groups.map(m=>m.date).sort().reverse():county?[...new Set(records.filter(m=>m.countyVotes?.length).map(m=>m.date))]:decisionDays();
  if (s.decisionDate && !dates.includes(s.decisionDate)) dates.unshift(s.decisionDate);
  const pending=records.filter(m=>m.decisionStatus==='pending' && $('freshness').hidden);
  const unmatched=records.filter(m=>m.decisionStatus==='unmatched' && $('freshness').hidden);
  const missing=dates.filter(date=>![...groups,...pending,...unmatched].some(m=>m.date===date));
  const options=dates.map(date=>'<option value="'+date+'">'+stamp(date)+'</option>').join('');
  const status=(rows,message)=>rows.filter(m=>!s.decisionDate || m.date===s.decisionDate).map(m=>
    '<p class="decision-status"><a href="?record='+m.id+'">'+stamp(m.date)+icon('arrow')+'</a>'+message+'</p>').join('');
  const limit=regionalDecision(area)?Math.max(1,s.page||1)*30:count;
  let remaining=limit;
  const visible=results.map(({m,items})=>{
    const shown=items.slice(0,remaining);
    remaining-=shown.length;
    return {m,items:shown};
  }).filter(g=>g.items.length);
  document.title=(person?person.name+' · ':'')+heading+' · MeetingWatch Research';
  root.innerHTML='<div class="hero"><div class="wrap"><a href="?period=history">← Meeting search</a>'+
    '<h1>'+heading+'</h1><p>'+(salida?'Follow a proposal from first reading to the final vote. Open a decision to see the motion, names and original pages.':
      county?'See what commissioners voted on, which motions passed and how each person voted.':
      'Newest verified approvals first. Open a decision to share it or check the vote in the city’s minutes.')+'</p></div></div>'+
    '<div class="wrap decision-layout"><form id="decision-filters" role="search">'+
    '<label class="decision-place">Jurisdiction<select id="decision-area"><option value="'+puebloCouncil+'">Pueblo</option>'+
    '<option value="'+commissionerArea+'">El Paso County</option><option value="'+salidaCouncil+'">Salida</option></select></label>'+
    '<label>Search decisions<input id="decision-query" type="search" maxlength="160" placeholder="Topic, item or number" value="'+esc(s.q)+'"></label>'+
    '<label>Meeting date<select id="decision-date"><option value="">All meetings</option>'+options+'</select></label>'+
    '<label>Official<select id="decision-member"><option value="">All officials</option>'+memberOptions+'</select></label>'+
    '<label'+(person?'':' hidden')+'>Recorded vote<select id="decision-choice"><option value="">Yes and No</option><option>Yes</option><option>No</option></select></label>'+
    '<label><input type="checkbox" id="split-votes"'+(s.split?' checked':'')+'>Split votes only</label>'+
    '<button type="submit">Search</button><a href="'+esc(decisionHome(area))+'">Clear filters</a></form>'+
    '<section id="decision-results"><div class="bar"><h2 aria-live="polite">'+plural(count,'decision')+
    '</h2><div class="actions"><button id="watch-decisions" class="primary"></button>'+
    '<button class="copy">'+icon('link')+' Share</button></div></div>'+
    (person?'<div class="decision-person"><b>'+esc(person.name)+(s.choice?' voted '+s.choice:'')+'</b>'+
      '<a href="?area='+area+'&amp;member='+encodeURIComponent(s.member)+
      (regionalDecision(area) && s.choice?'&amp;choice='+s.choice:'')+'#profile">'+(regionalDecision(area) && s.choice?'All '+s.choice+' votes':'All indexed motions')+icon('arrow')+'</a></div>':'')+
    (county?'<p class="decision-scope">Matched county agenda items, online minutes and voting pages. Written minutes may still await approval. A Yes vote supports the motion, including a motion to deny.</p>'+
      countyCheckNotice(records,s.decisionDate)+countyConflicts(selected,s,tokens):
      salida?'<p class="decision-scope">Selected ordinances and resolutions since August 4, 2026. Each reading counts once. A first reading advances a proposal to a hearing. We show votes only when the agenda, motion and all six names match.</p>':
      '<p class="decision-scope">Regular meetings from October 26, 2026 onward, plus two June meetings. Only individually verified approvals are shown. Other items may also have passed.</p>')+
    status(pending,'Awaiting published minutes')+status(unmatched,'Minutes posted · No individual approvals verified')+
    (missing.length?'<p class="note">Verification unavailable for '+missing.map(stamp).join(' and ')+
      '. <a href="?area='+area+'">Check the meeting records</a>.</p>':'')+
    visible.map(({m,items})=>'<div class="decision-group"><div class="bar"><h2>'+stamp(m.date)+(county?' · '+esc(m.countySession):'')+'</h2>'+
      '<a href="?record='+m.id+'">Full meeting '+icon('arrow')+'</a></div>'+
      items.map(d=>decisionCard(m,d,tokens)).join('')+'</div>').join('')+
    (count>limit?'<button id="more-decisions" class="decision-path">Show more decisions · '+limit+' of '+count+icon('arrow')+'</button>':'')+
    (!count && (selected.length || regionalDecision(area))?'<p class="empty">No verified matches in this selection. Try a shorter search or clear the filters.</p>':'')+
    '</section></div>';
  $('decision-results').prepend($('freshness'),$('alert-banner'));
  $('decision-area').value=area;
  $('decision-area').onchange=()=>reset({mode:'decisions',area:$('decision-area').value,decisionDate:'',split:false});
  if ($('more-decisions')) $('more-decisions').onclick=()=>{
    update({page:s.page+1});
    all('.decision-card h3 button')[limit]?.focus();
  };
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
    const meeting=records.find(m=>m.id===s.record);
    decisionDialog(meeting,verifiedDecisions(meeting).find(d=>String(d.number)===s.decision));
  } else if ($('detail').open) $('detail').close();
}
