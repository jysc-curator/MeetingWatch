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
  if (!r || m.upcoming || m.status!=='Scheduled' || m.unconfirmed || m.draft ||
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
function decisionMatches(m,d,tokens) {
  // Item S1 and items S10–S15 are separate votes.
  if (tokens.some(t=>/^(?:item )?[a-z]\d+$/.test(t) && t.replace(/^item /,'')!==plain(d.item))) return false;
  return matchesText(plain([d.title,d.summary,d.measure,d.number,'item',d.item,'approved',
    d.yes+'-'+d.no,m.date,stamp(m.date),title(m)].join(' ')),tokens);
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
  return '<article class="decision-card">'+decisionInfo(m,d)+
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
  dialog('<div class="decision-detail"><p class="topic-label">Pueblo City Council</p>'+decisionInfo(m,d)+
    '<h2 id="heading">'+esc(d.title)+'</h2><p>'+esc(d.summary)+'</p>'+
    '<h3>What the minutes record</h3><p>The motion to approve '+action+' passed with '+esc(d.yes)+
    ' votes in favor and '+esc(d.no)+' against.</p><h3>Check the original documents</h3>'+
    decisionPages(m,d)+'<p class="check-date">City files checked '+stamp(m.decisionReview.checkedAt.slice(0,10))+' (UTC)</p>'+
    (puebloFile(m.decisionReview.files.Agenda)!==m.agenda?'<p>The city lists a different agenda from the original meeting card. The page links above use the city’s latest files.</p>':'')+
    '<p class="note">This vote establishes council approval. Check later records for changes, payments or completion.</p>'+
    '<a class="decision-path" href="?record='+m.id+'">Open the full meeting record'+icon('arrow')+'</a></div>',true);
}
function renderDecisions(s,tokens) {
  const root=$('decision-view');
  const groups=meetings.filter(m=>verifiedDecisions(m).length);
  const selected=groups.filter(m=>!s.decisionDate || m.date===s.decisionDate);
  const results=selected.map(m=>({m,items:verifiedDecisions(m).filter(d=>
    (!s.split || d.no>0) && decisionMatches(m,d,tokens))})).filter(g=>g.items.length);
  const count=results.reduce((total,g)=>total+g.items.length,0);
  const dates=decisionDays();
  const pending=meetings.filter(m=>m.decisionStatus==='pending' && $('freshness').hidden);
  const unmatched=meetings.filter(m=>m.decisionStatus==='unmatched' && $('freshness').hidden);
  const missing=dates.filter(date=>![...groups,...pending,...unmatched].some(m=>m.date===date));
  const options=dates.map(date=>'<option value="'+date+'">'+stamp(date)+'</option>').join('');
  const status=(rows,message)=>rows.filter(m=>!s.decisionDate || m.date===s.decisionDate).map(m=>
    '<p class="decision-status"><a href="?record='+m.id+'">'+stamp(m.date)+icon('arrow')+'</a>'+message+'</p>').join('');
  document.title='Pueblo council decisions · MeetingWatch Research';
  root.innerHTML='<div class="hero"><div class="wrap"><a href="./">← Meeting search</a>'+
    '<h1>Pueblo council decisions</h1><p>Newest verified approvals first. Open a decision to share it or check the vote in the city’s minutes.</p></div></div>'+
    '<div class="wrap decision-layout"><form id="decision-filters" role="search">'+
    '<label>Search decisions<input id="decision-query" type="search" maxlength="160" placeholder="Topic, item or number" value="'+esc(s.q)+'"></label>'+
    '<label>Meeting date<select id="decision-date"><option value="">All meetings</option>'+options+'</select></label>'+
    '<label><input type="checkbox" id="split-votes"'+(s.split?' checked':'')+'>Split votes only</label>'+
    '<button type="submit">Search</button><a href="?view=decisions">Clear filters</a></form>'+
    '<section id="decision-results"><div class="bar"><h2 aria-live="polite">'+plural(count,'decision')+
    '</h2><button class="copy">'+icon('link')+' Share</button></div>'+
    '<p class="decision-scope">Regular meetings from October 26, 2026 onward, plus two June meetings. Only individually verified approvals are shown. Other items may also have passed.</p>'+
    status(pending,'Awaiting published minutes')+status(unmatched,'Minutes posted · No individual approvals verified')+
    (missing.length?'<p class="note">Verification unavailable for '+missing.map(stamp).join(' and ')+
      '. <a href="?area=co-city-pueblo">Check the meeting records</a>.</p>':'')+
    results.map(({m,items})=>'<div class="decision-group"><div class="bar"><h2>'+stamp(m.date)+'</h2>'+
      '<a href="?record='+m.id+'">Full meeting '+icon('arrow')+'</a></div>'+
      items.map(d=>decisionCard(m,d,tokens)).join('')+'</div>').join('')+
    (!count && selected.length?'<p class="empty">No matches in this selection. Try a shorter search or clear the filters.</p>':'')+
    '</section></div>';
  $('decision-results').prepend($('freshness'));
  $('decision-date').value=s.decisionDate;
  const filter=()=>update({q:$('decision-query').value.trim(),decisionDate:$('decision-date').value,
    split:$('split-votes').checked});
  $('decision-filters').onsubmit=e=>{e.preventDefault();filter();$('decision-results').scrollIntoView();};
  for (const id of ['decision-date','split-votes']) $(id).onchange=()=>{filter();$(id).focus({preventScroll:true});};
  if (s.record || s.decision) {
    const meeting=meetings.find(m=>m.id===s.record && m.area==='co-city-pueblo');
    decisionDialog(meeting,verifiedDecisions(meeting).find(d=>String(d.number)===s.decision));
  } else if ($('detail').open) $('detail').close();
}
