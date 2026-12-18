'use strict';
// A county vote ID is the stable link key. County decision numbers are optional.
const countyPortal='https://www.agendasuite.org/iip/elpaso/';
const countyLabels={
  'MOTION CARRIED':'Motion passed',
  'MOTION CARRIED TO DENY':'Request denied',
  'MOTION DENIED':'Motion failed'
};
function countyMeaning(d) {
  if (d.status==='MOTION CARRIED TO DENY')
    return 'The motion to deny passed. A Yes vote supported denial. A No vote opposed denial.';
  if (d.status==='MOTION DENIED')
    return 'The motion failed. This result alone does not settle the underlying request.';
  return 'The board passed the motion on this item. Check the full record for conditions, amendments or later steps.';
}
function countySources(m,d) {
  return [['Agenda item',countyPortal+'agendaitem/details/'+d.itemId],
    ['Online minutes',m.minutes],['Voting details',countyPortal+'voting/details/'+d.vote]];
}
function countyDescription(subject) {
  // Keep the applicant's description distinct from the board's action.
  const zoning=subject.match(/^MAP AMENDMENT \(REZONING\) - (.+?) REZONE TO ([A-Z0-9-]+) - A request by (.+?) for approval of a Map Amendment \(Rezoning\) of ([\d.]+) acres from ([A-Z0-9.-]+) \(([^()]+)\) to \2 \(([^()]+)\)\. The property is located at the (.{1,140}?)\. /);
  if (zoning) {
    const [,project,target,applicant,acres,from,oldUse,newUse,location]=zoning;
    const name=project.replace(/\b([A-Z])([A-Z]{2,})\b/g,(_,a,b)=>a+b.toLowerCase());
    return {title:name+' · '+acres+' acres to '+target,
      request:applicant+' requested a change from '+from+' ('+oldUse+') to '+target+' ('+newUse+
        ') for '+acres+' acres at the '+location+'.'};
  }
  const text=subject.split(' - A request by ')[0];
  return {title:briefShort(text,145).replace(/^MAP AMENDMENT \(REZONING\) - /,'Rezoning · '),
    request:text!==subject?briefShort(subject.slice(text.length+3),195):''};
}
function countyDecisions(m) {
  const r=m.countyDecisions;
  if (!r || m.area!==commissionerArea || !m.votes || m.upcoming || m.archived || m.minutesDraft ||
      m.session!=='Board of County Commissioners' || !validCountyVotes(m) ||
      r.record!==m.id || r.date!==m.date || r.time!==m.time || r.session!==m.countySession ||
      r.checked!==m.countyChecked || r.checked<=m.date || r.source!==m.source || r.agenda!==m.agenda ||
      !/^https:\/\/www\.agendasuite\.org\/iip\/elpaso\/file\/getfile\/[1-9]\d{0,8}$/.test(m.agenda) ||
      !Array.isArray(r.items) || r.items.length>m.motions.length) return [];
  const ids=commissioners(), valid=id=>Number.isSafeInteger(id)&&id>0&&id<1e9;
  const output=[];
  for (const d of r.items) {
    if (!d || !valid(d.vote) || !valid(d.itemId) || !/^\d{1,6}\/\d{4}$/.test(d.reference) ||
        !/^\d{1,3}(?:\.(?:[a-z]{1,3}|\d{1,3})){0,2}$/.test(d.item) ||
        !Object.hasOwn(countyLabels,d.status) || typeof d.subject!=='string' || !d.subject ||
        d.code!==m.countyNumbers?.[d.vote] || (d.code!==undefined && !/^\d{2}-\d{1,5}$/.test(d.code)) ||
        r.items.some(x=>x!==d && (x?.vote===d.vote || x?.item===d.item || x?.itemId===d.itemId || x?.reference===d.reference))) continue;
    const call=m.countyRollCalls[d.vote];
    if (!call || call.choices!==d.choices ||
        m.motions[call.index]?.[1]!==d.item+'. '+d.subject+' '+d.status) continue;
    const [yes,no]=call.tally;
    if ((d.status==='MOTION DENIED'?no:yes)<3) continue;
    const group=c=>ids.filter((_,i)=>call.choices[i]===c);
    const rollCall={motion:call.index,yes:group('Y'),no:group('N'),abstained:group('S'),recused:group('R'),absent:group('A')};
    const parcels=[...d.subject.matchAll(/\(Parcel No\. (\d{10})\)/g)];
    const parcel=m.countySession==='Land use' && parcels.length===1?parcels[0][1]:'';
    const file=d.subject.match(/\(([A-Z]{1,6}-\d\d-\d{3})\)$/)?.[1]||'';
    output.push({...d,number:d.vote,measure:'County item',...countyDescription(d.subject),summary:countyMeaning(d),
      parcel,file,yes,no,rollCall,checked:call.checked});
  }
  return output;
}
// The portal matched the full agenda and minutes. Link a shorter PDF passage
// only when both the item label and the actual wording can be checked.
function indexCountyProposals(m) {
  if (!m.outcomes?.length) return;
  const proposals=m.entries.filter(e=>e.type==='agenda');
  for (const d of m.outcomes) {
    const matches=proposals.filter(e=>{
      const topic=e.topics?.[0];
      if (topic && (e.topics.length!==1 || topic.shared || topic.agenda_item!==d.item)) return false;
      if (!topic && !e.text.startsWith(d.item+'. ')) return false;
      const body=e.text.replace(new RegExp('^'+d.item.replaceAll('.','\\.')+'\\. '),'');
      const variants=[d.subject];
      const cut=d.subject.indexOf(' - A request by ');
      if (cut>0) variants.push(d.subject.slice(cut+3));
      return variants.some(value=>value===body ||
        (body.startsWith(value+' (') && /^ \([^()]{1,160}\)$/.test(body.slice(value.length))) ||
        (body.length>=120 && body.endsWith('…') && value.startsWith(body.slice(0,-1))));
    });
    if (matches.length===1) matches[0].item=d.item;
  }
}
function countyConflicts(records,s,tokens) {
  // Report a disagreement as a source check, never as an alert or a verified decision.
  return records.flatMap(m=>m.motions.map(([,text],i)=>{
    const call=m.countyRollCalls?.[m.countyVotes[i]];
    if (!call || !m.votes || !matchesText(plain(text),tokens) || (s.split && !call.tally[1])) return '';
    if (s.member && !m.votes[s.member]?.some(([index,v])=>index===i && (!s.choice || v===s.choice))) return '';
    const [yes,no]=call.tally;
    const failed=text.endsWith(' MOTION DENIED');
    if (failed?yes<=no:no<=yes) return '';
    const label=text.split(' ')[0].slice(0,-1);
    return '<p class="decision-status"><a href="?record='+m.id+'&amp;item='+encodeURIComponent(label)+'">'+
      stamp(m.date)+' · Item '+esc(label)+icon('arrow')+'</a>Outcome withheld. The county marks the motion '+
      (failed?'denied':'carried')+' but lists '+yes+' for and '+no+' against. Check the record.</p>';
  })).join('');
}
function countyDecisionDetail(m,d) {
  const proposal=m.entries.find(e=>e.type==='agenda' && e.item===d.item);
  const related=d.parcel?meetings.filter(other=>other.area===commissionerArea)
    .flatMap(other=>verifiedDecisions(other).filter(row=>row.parcel===d.parcel && row.vote!==d.vote)
      .map(row=>'<a href="'+decisionUrl(other,row)+'">'+stamp(other.date)+' · Item '+esc(row.item)+
        (row.file?' · '+esc(row.file):'')+' · '+esc(resultLabel(row))+icon('arrow')+
        '<br>'+esc(row.title)+'</a>')):[];
  const body=d.title===d.subject?'':'<details class="county-request"><summary>Full agenda wording</summary><p>'+esc(d.subject)+'</p></details>';
  return '<div class="decision-detail"><p class="topic-label">El Paso County · '+esc(m.countySession)+'</p>'+
    decisionInfo(m,d)+'<h2 id="heading">'+esc(d.title)+'</h2>'+(d.request?'<p>'+esc(d.request)+'</p>':'')+'<p>'+esc(d.summary)+'</p>'+
    '<p class="check-date">County record · '+esc(d.status)+(d.code?' · Decision '+esc(d.code):'')+'</p>'+
    body+namedVotes(m,d)+'<h3>Check the original records</h3>'+decisionPages(m,d)+
    '<p class="check-date">County agenda and online minutes checked '+stamp(m.countyChecked)+
    '. Voting page checked '+stamp(d.checked)+'. Approval of written minutes has not been verified.</p>'+
    (proposal?supportingPanel(m,proposal,true):'')+
    (related.length?'<section class="parcel-links"><h3>Other votes on parcel '+esc(d.parcel)+'</h3>'+
      '<p>Compare the case numbers. Different requests can cover the same land.</p>'+related.join('')+'</section>':'')+
    '<div class="actions"><button id="watch-decision" class="primary"></button>'+
    '<a class="decision-path back-proposal" href="'+esc(proposalUrl(m,d.item))+'">View item '+esc(d.item)+
    ' in the meeting'+icon('arrow')+'</a></div></div>';
}
