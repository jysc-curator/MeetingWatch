'use strict';

const salidaCouncil='co-city-salida';
const salidaTopicMatches=(topic,label)=>topic.agenda_item===label || topic.agenda_item==='Consent Agenda item '+label;
const salidaLabels={first:'First reading passed',second:'Approved on second reading',amended:'Approved with changes',resolution:'Approved'};
const rentalMotion='moved to approve Ordinance 2026-22 approving Amendment 1 regarding the residency requirement and removing Amendment 2 regarding the active use requirement. The motion was seconded by Council Member Fontanta.';

// Require the named roll call from the motion itself, even for 6–0 votes.
function salidaBallot(m,d) {
  const r=d.rollCall;
  if (!Number.isInteger(r?.motion) || !Array.isArray(r.yes) || !Array.isArray(r.no) ||
      r.yes.length<=r.no.length || r.yes.length+r.no.length!==6 ||
      !m.motions[r.motion] || m.motions[r.motion][0]!==d.minutesPages[0] ||
      m.motions[r.motion][1]!==d.motion || new Set([...r.yes,...r.no]).size!==6) return false;
  const names=ids=>ids.map(id=>'Council Member '+people[id].name.split(' ').at(-1)).join(', ');
  for (const id of [...r.yes,...r.no]) {
    const person=people[id], rows=m.votes?.[id];
    if (person?.area!==salidaCouncil || typeof person.name!=='string' || !salidaMembers.includes(id.slice(salidaCouncil.length+1)) ||
        id!==salidaCouncil+'-'+person.name.toLowerCase().replaceAll(' ','-') || !Array.isArray(rows)) return false;
    const votes=rows.filter(v=>v?.[0]===r.motion);
    if (votes.length!==1 || votes[0][1] !== (r.yes.includes(id)?'Yes':'No')) return false;
  }
  const ending=' Voting Yea: '+names(r.yes)+(r.no.length?' Voting Nay: '+names(r.no):'')+' MOTION PASSED';
  return d.motion.slice(-ending.length).toLowerCase()===ending.toLowerCase();
}

function salidaResult(m,d) {
  const r=m.salidaReview, files=r.files;
  const page=xs=>Array.isArray(xs) && xs.length===1 && Number.isInteger(xs[0]) && xs[0]>0 && xs[0]<=12;
  if (!/^[1-9]\d?$/.test(d?.item) || !['Ordinance','Resolution'].includes(d.measure) ||
      !/^20\d\d-\d{2,3}$/.test(d.ref) || d.ref.slice(0,4)!==m.date.slice(0,4) ||
      !Object.hasOwn(salidaLabels,d.stage) || (d.measure==='Resolution')!==(d.stage==='resolution') ||
      typeof d.proposal!=='string' || typeof d.motion!=='string' || !page(d.agendaPages) || !page(d.minutesPages) ||
      !salidaBallot(m,d)) return;
  const label=d.measure+' '+d.ref, number=label.toLowerCase().replace(' ','-');
  if (r.items.some(x=>x!==d && (x?.item===d.item || x?.rollCall?.motion===d.rollCall.motion ||
      (x?.ref===d.ref && x.measure===d.measure)))) return;
  const prefix=d.item+'. '+label+' ';
  if (!d.proposal.startsWith(prefix) || !d.motion.startsWith('moved to approve '+label)) return;
  const entries=m.entries.filter(e=>e.type==='agenda' && e.text.startsWith(d.item+'. '));
  const recovered=r.event===656 && files.Agenda===1417 && files.Minutes===1431 && !m.agenda &&
    m.date==='2026-09-15' && number==='ordinance-2026-23' && d.item==='8' && !m.agendaItems.length;
  if (!recovered && (entries.length!==1 || entries[0].text!==d.proposal)) return;
  const rental=number==='ordinance-2026-22', first=d.stage==='first', amended=d.stage==='amended';
  const parts=d.motion.split(' Voting Yea:');
  if (parts.length!==2) return;
  const action=parts[0];
  if (rental) {
    const expected=first?[642,'2026-08-04','5',1386,1398,1387]:[643,'2026-09-01','8',1413,1419,1414];
    if ((!first && !amended) || d.rollCall.no.length ||
        [r.event,m.date,d.item,files.Agenda,files.Minutes,files['Agenda Packet']].some((x,i)=>x!==expected[i])) return;
  }
  const hearing=d.proposal.match(/Approve on first reading and set second reading and public hearing for ([A-Z][a-z]+ \d{1,2}, 20\d\d)\.?$/i);
  if (first) {
    if (!hearing || action.replace('set the second','set second').replace(/ Council Member [A-Za-z]+\.$/,'')!==
        'moved to approve '+label+' on first reading and set second reading and public hearing for '+hearing[1]+'. The motion was seconded by') return;
  } else {
    if (d.measure==='Ordinance' && !/Second reading and public hearing\.?$/i.test(d.proposal)) return;
    if (amended ? (!rental || action!==rentalMotion) :
        action.replace(/, [Ss]econded by Council Member [A-Za-z]+\.$/,'')!=='moved to approve '+label) return;
  }
  const subject=d.proposal.slice(prefix.length)
    .replace(/^(?:An Ordinance|A Resolution) of the (?:City Council (?:of|for) the )?City of Salida, Colorado,? /i,'')
    .replace(/\. (?:Approve on first reading.*|Second reading and public hearing|Public Hearing)\.?$/i,'').replace(/\.$/,'');
  const title=rental?'Short-term rental licenses':subject;
  const summary=first?'Council advanced the proposal and set a public hearing for '+hearing[1]+'. Final approval was still pending.':
    amended?'Council kept the stronger proof of Chaffee County residency and dropped the proposed minimum number of rental nights. All six members voted on one motion.':
    d.stage==='second'?'Council approved the ordinance on second reading.':'Council approved the resolution.';
  const e=entries[0];
  if (e && (!e.topics || (e.topics.length===1 && !e.topics[0].shared && salidaTopicMatches(e.topics[0],d.item)))) e.item=d.item;
  return {...d,title,summary,number,yes:d.rollCall.yes.length,no:d.rollCall.no.length};
}

function salidaDecisions(m) {
  const r=m.salidaReview;
  const id=x=>Number.isSafeInteger(x) && x>0;
  if (!r || m.area!==salidaCouncil || m.status!=='Scheduled' || m.session!=='City Council Meeting' ||
      m.date<'2026-08-04' || m.date>'2027-10-31' || m.draft || m.unconfirmed || !validVotingRecord(m) ||
      !id(r.event) || !id(r.files?.Agenda) || !id(r.files.Minutes) || r.files.Minutes===r.files.Agenda ||
      m.source!=='https://salidaco.portal.civicclerk.com/event/'+r.event+'/overview/files' ||
      r.record!==m.id || r.day!==m.date || r.archiveAgenda!==m.agenda || salidaFile(r.files.Minutes)!==m.minutes ||
      !Array.isArray(r.items) || !recentCheck(r.listedAt,2) || !recentCheck(r.checkedAt,7)) return [];
  return r.items.map(d=>salidaResult(m,d)).filter(Boolean);
}

function salidaSteps(slug,exclude) {
  return meetings.filter(m=>m.area===salidaCouncil && m!==exclude).flatMap(m=>
    verifiedDecisions(m).filter(d=>d.number===slug).map(d=>({m,d}))).sort((a,b)=>a.m.date.localeCompare(b.m.date))
    .map(({m,d})=>'<a class="decision-path" href="'+esc(decisionUrl(m,d))+'"><span>'+stamp(m.date)+' · '+
      esc(resultLabel(d)).replace('–','&#8288;–&#8288;')+'</span>'+icon('arrow')+'</a>').join(' ');
}

function rentalContext(m,d,panel='') {
  const packet=salidaFile(m.salidaReview.files['Agenda Packet'])+'#page=';
  if (d.stage==='first') return '<h3>What was still open</h3><p>The proposal covered proof of residency and a minimum number of rental nights. This vote scheduled a hearing on both changes.</p>'+
    (panel || link('First-reading packet pp. 33–34',packet+33,'file'));
  return '<section class="rental-changes"><h3>What changed for applicants?</h3>'+
    '<p><strong>Kept · Proof of residency.</strong> Staff described a change from two of four proofs to identification, voter or vehicle registration and tax records showing a primary residence. Staff said this covered new licenses and renewals outside the Mixed-Use Downtown, Highway and Central districts.</p>'+
    '<p><strong>Removed · Annual rental minimum.</strong> The draft introduction said 10 nights. The staff memo and proposed rule said 12. Council removed the entire active-use amendment, so this vote imposed neither minimum.</p>'+
    (panel || '<div class="source-links">'+link('Staff memo p. 49',packet+49,'file')+link('Draft introduction p. 55',packet+55,'file')+
    link('Proposed wording p. 56',packet+56,'file')+'</div>')+'<p class="check-date">The minutes record one vote on both changes. They give no separate tally for either amendment.</p></section>';
}

function salidaDetail(m,d) {
  const steps=salidaSteps(d.number,m), proposal=m.entries.find(e=>e.item===d.item);
  const panel=proposal?supportingPanel(m,proposal,true):'';
  return '<div class="decision-detail"><p class="topic-label">Salida City Council</p>'+decisionInfo(m,d)+
    '<h2 id="heading">'+esc(d.title)+'</h2><p>'+esc(d.summary)+'</p>'+decisionPages(m,d)+
    (steps?'<h3>Other reading</h3>'+steps:'')+
    (d.number==='ordinance-2026-22'?rentalContext(m,d,panel):'')+
    namedVotes(m,d)+'<h3>Motion and roll call</h3><p>'+esc(d.motion)+'</p>'+
    '<h3>On the agenda</h3><p>'+esc(d.proposal)+'</p>'+
    (d.number==='ordinance-2026-22'?'':panel)+
    (m.agenda!==salidaFile(m.salidaReview.files.Agenda)?'<p class="check-date">The agenda link uses the city’s current PDF for this meeting.</p>':'')+
    '<p class="check-date">City files checked '+stamp(m.salidaReview.checkedAt.slice(0,10))+' (UTC). Check the signed text and later changes for current rules.</p>'+
    '<div class="actions"><button id="watch-decision" class="primary"></button>'+
    (proposal?'<a class="decision-path back-proposal" href="'+esc(proposalUrl(m,d.item))+'">View agenda item '+esc(d.item)+icon('arrow')+'</a>':'')+
    (issueIndex.has(m.area+'/'+d.number)?'<a class="decision-path" href="?area='+m.area+'&amp;issue='+d.number+'">Issue timeline'+icon('arrow')+'</a>':'')+
    '</div></div>';
}
