'use strict';

// Full packets are meeting sources. Only supportingGroups can link a page to an item.
function meetingPacket(m,groups) {
  if (!$('freshness').hidden || !recentCheck(indexedAt,2) || !m.agenda || m.status!=='Scheduled' ||
      m.unconfirmed || m.draft || m.archived || m.cityNotice || m.agendaUnavailable) return '';
  if (m.area==='co-city-pueblo' || m.area==='co-city-salida') {
    if (!m.supporting) return '';
    return (groups||supportingGroups(m))[0]?.files[0].url.split('#')[0]||'';
  }
  const p=m.fullPacket;
  if (!p || !recentCheck(p.checkedAt,2) || !Number.isSafeInteger(p.file) || p.file<1 || p.file>=1e9 ||
      !['id','area','date','time','session','source','agenda'].every(k=>p[k] && p[k]===m[k])) return '';
  let url;
  if (m.area==='co-county-el-paso-county') {
    const county='https://www.agendasuite.org/iip/elpaso/';
    if (!m.countySession || m.countyRetained || !day(m.countyChecked) || m.countyChecked!==asOf ||
        m.session!=='Board of County Commissioners' || m.upcoming ||
        !/^https:\/\/www\.agendasuite\.org\/iip\/elpaso\/meeting\/details\/[1-9]\d{0,8}$/.test(m.source) ||
        !/^https:\/\/www\.agendasuite\.org\/iip\/elpaso\/file\/getfile\/[1-9]\d{0,8}$/.test(m.agenda)) return '';
    url=county+'file/getfile/'+p.file;
  } else {
    const portal=({'co-city-manitou-springs':'manitouspringsco','co-county-chaffee-county':'chaffeecoco'})[m.area];
    const event=m.source.match(/\/event\/([1-9]\d{0,8})\//)?.[1];
    const agenda=m.agenda.match(/fileId=([1-9]\d{0,8}),/)?.[1];
    const file=id=>'https://'+portal+'.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+id+',plainText=false)';
    if (!portal || !event || !agenda || !m.agendaItems.length || m.agenda!==file(agenda) ||
        m.source!=='https://'+portal+'.portal.civicclerk.com/event/'+event+'/overview/files') return '';
    url=file(p.file);
  }
  return url===m.agenda?'':url;
}

function currentCityPacket(m,s) {
  const id=x=>Number.isSafeInteger(x) && x>0 && x<1e9;
  const pueblo=m.area==='co-city-pueblo', slug=pueblo?'puebloco':'salidaco';
  const file=pueblo?puebloFile:salidaFile;
  const original=m.agenda.match(/fileId=([1-9]\d{0,8}),/)?.[1];
  if ((!pueblo && m.area!==salidaCouncil) || m.session!==(pueblo?'Council Meeting':'City Council Meeting') ||
      m.agendaUnavailable || m.cityNotice ||
      !id(s.event) || !id(s.currentAgenda) || !id(s.packet) || s.currentAgenda===s.packet ||
      !id(s.pages) || s.pages>750 || !id(s.agendaPages) || s.agendaPages>12 || s.agendaPages>=s.pages ||
      m.source!=='https://'+slug+'.portal.civicclerk.com/event/'+s.event+'/overview/files' ||
      !original || m.agenda!==file(original) || !recentCheck(s.listedAt,2) || !recentCheck(s.checkedAt,pueblo?2:7)) return false;
  // A replacement can appear between the packet and decision checks.
  if (pueblo) return !m.decisionReview || m.decisionReview.files?.Agenda===s.currentAgenda;
  const files=m.salidaReview?.files;
  return !files || (files.Agenda===s.currentAgenda && files['Agenda Packet']===s.packet);
}

function packetTopicMatches(m,t,label) {
  return m.area===salidaCouncil?salidaTopicMatches(t,label):t.agenda_item===label;
}
function cityDocumentGroup(m,s,g) {
  const pueblo=m.area==='co-city-pueblo';
  const label=pueblo?/^[A-Z][1-9]\d{0,2}$/:/^[1-9]\d?$/;
  if (!label.test(g.label) || !Number.isInteger(g.agendaPage) ||
      g.agendaPage<1 || g.agendaPage>s.agendaPages || !Number.isInteger(g.start) || !Number.isInteger(g.end) ||
      g.start<=s.agendaPages || g.end>s.pages || g.start>g.end ||
      (m.upcoming?m.featured?.filter(t=>packetTopicMatches(m,t,g.label)).length!==1:
        m.agendaItems.filter(t=>t.startsWith(g.label+(pueblo?' ':'. '))).length!==1) ||
      s.items.some(x=>x && x!==g && x.start<=g.end && x.end>=g.start)) return false;
  return g.files[0]?.page===g.start && g.files.every((f,i)=>Number.isInteger(f?.page) &&
    f.page>=g.start && f.page<=g.end && (i===0 || f.page>g.files[i-1].page));
}

// Construct only official destinations. Never interpolate an attachment URL
// supplied by the county page or trust a topic's position after a refresh.
function supportingGroups(m) {
  const s=m.supporting;
  if (!s || !$('freshness').hidden || m.status!=='Scheduled' ||
      m.unconfirmed || m.draft || m.archived || !m.agenda || s.agenda!==m.agenda || typeof m.source!=='string' ||
      s.record!==m.id || s.date!==m.date || s.source!==m.source || !Array.isArray(s.items)) return [];
  const automatic=Object.hasOwn(s,'currentAgenda') || Object.hasOwn(s,'listedAt');
  if (!(automatic?currentCityPacket(m,s):recentCheck(s.checkedAt,2))) return [];
  const agendaFile=m.area===salidaCouncil?salidaFile:puebloFile;
  const county=m.area==='co-county-el-paso-county';
  const slug=({'co-city-pueblo':'puebloco','co-city-salida':'salidaco'})[m.area];
  const valid=n=>Number.isSafeInteger(n) && n>0 && n<1e9;
  const portal='https://www.agendasuite.org/iip/elpaso/';
  if (county) {
    if (!/^https:\/\/www\.agendasuite\.org\/iip\/elpaso\/meeting\/details\/\d+$/.test(m.source) || s.packet) return [];
  } else if (!slug || !valid(s.packet) || !m.source.startsWith('https://'+slug+'.portal.civicclerk.com/event/')) return [];
  const groups=[];
  for (const g of s.items) {
    if (!g || !Number.isInteger(g.position) || !g.passage || m.agendaItems[g.position]!==g.passage ||
        !Array.isArray(g.files) || !g.files.length || !/^[A-Z]?\d{1,3}(?:\.[a-z]{1,3})?(?:\.\d{1,3})?$/.test(g.label) ||
        s.items.filter(x=>x?.position===g.position || x?.label===g.label).length!==1) continue;
    const entries=m.entries.filter(e=>e.type==='agenda' && e.text===g.passage);
    if (entries.length!==1) continue;
    const entry=entries[0], topic=entry.topics?.[0];
    if (automatic && (!cityDocumentGroup(m,s,g) || (topic && !packetTopicMatches(m,topic,g.label)))) continue;
    if (county) {
      if (!valid(g.item) || !topic || topic.shared || topic.key!==g.topic || entry.topics.length!==1) continue;
    } else if (automatic && m.upcoming) {
      if (!topic || topic.shared || topic.key!==g.topic || entry.topics.length!==1) continue;
    } else if (!entry.text.startsWith(g.label+(slug==='salidaco'?'. ':' ')) ||
        (topic && (topic.shared || entry.topics.length!==1 || topic.passage!==g.passage))) continue;
    const files=[];
    for (const f of g.files) {
      if (!f || typeof f.title!=='string' || !f.title.trim() || f.title.length>160) continue;
      if (county && valid(f.file)) {
        files.push({title:f.title,url:portal+'file/getfile/'+f.file,detail:'PDF'+(f.size?' · '+f.size:'')});
      } else if (!county && valid(f.page)) {
        const base='https://'+slug+'.api.civicclerk.com/v1/Meetings/GetMeetingFileStream';
        files.push({title:f.title,url:base+'(fileId='+s.packet+',plainText=false)#page='+f.page,detail:'Packet p. '+f.page});
      }
    }
    if (files.length && (!automatic || files.length===g.files.length)) groups.push({entry,files,label:g.label,topic,
      agenda:automatic?agendaFile(s.currentAgenda)+'#page='+g.agendaPage:'',
      revised:automatic && m.agenda!==agendaFile(s.currentAgenda),
      official:county?portal+'agendaitem/details/'+g.item:'',
      path:county?'?period=all&record='+m.id+'&topic='+topic.key:proposalUrl(m,g.label)});
  }
  return groups;
}

function filesFor(m,e) {
  return m.supporting && supportingGroups(m).find(g=>g.entry===(e.original||e) && (!e.topic || g.topic===e.topic));
}
function documentLinks(g) {
  const sections=new Map();
  for (const f of g.files) {
    const building=f.title.match(/^(?:Lease template|Proposed edits|Template exhibit A|Edits exhibit A) · (\d{3} Skyway Street)$/)?.[1] || '';
    if (!sections.has(building)) sections.set(building,[]);
    sections.get(building).push(f);
  }
  return [...sections].map(([building,files])=>'<div class="doc-links">'+
    (building?'<div class="topic-label">'+esc(building)+'</div>':'')+
    files.map(f=>'<a href="'+esc(f.url)+'" target="_blank" rel="noopener noreferrer">'+
    icon('file')+'<span>'+esc(building?f.title.split(' · ')[0]:f.title)+'</span><small>'+esc(f.detail)+'</small>'+icon('external')+'</a>').join('')+'</div>').join('');
}

// Keep a later, signed tally separate from the roll call in the earlier minutes.
function packetContext(m,g) {
  if (m.area!=='co-city-pueblo') return g.agenda?'<small>These are proposal materials. Council can change the wording before voting.</small>':'';
  if (!g.agenda) return '';
  const templates=g.entry.text.includes('Hangar Lease Agreement templates');
  const note='<small>Packet materials do not establish that a lease was signed.</small>';
  if (!templates || !g.entry.text.includes('430 and 449 Skyway Street') ||
      !['5107421b845ffa09/N12','172d5997ac201232/R11','e7c31b498d70e074/S1'].includes(m.id+'/'+g.label)) return note;
  const dec=meetings.find(x=>x.id==='e7c31b498d70e074' && x.area===m.area && x.date==='2026-12-14' &&
    !x.upcoming && x.supporting?.packet===7486);
  const follow=dec && supportingGroups(dec).find(x=>x.label==='S1' && x.agenda &&
    x.entry.text.includes('430 and 449 Skyway Street'));
  const tally=follow?.files.find(f=>f.url===puebloFile(7486)+'#page=345');
  const veto=follow?.files.find(f=>f.url===puebloFile(7486)+'#page=346');
  if (!tally || !veto) return note;
  const nov=meetings.find(x=>x.id==='172d5997ac201232' && x.area===m.area && x.date==='2026-11-23');
  const vote=nov && verifiedDecisions(nov).find(d=>d.number===11323 && d.item==='R11');
  const earlier=vote && nov!==m?'<a href="'+esc(decisionUrl(nov,vote))+'">November 23 roll call</a>':'November 23 roll call';
  return '<div class="packet-update"><b>Ordinance 11323</b> · After the '+link('mayor’s veto',veto.url)+
    ', council '+link('readopted it 6–1 on December 14',tally.url)+
    '. The signed page gives a tally only. The '+earlier+' covers the earlier vote.</div>'+note;
}
function supportingPanel(m,e,detail=false) {
  const g=filesFor(m,e);
  if (!g) return '';
  const label='Supporting documents ('+g.files.length+')';
  if (!detail) return '<a class="doc-shortcut" href="'+esc(g.path)+'">'+icon('file')+label+icon('arrow')+'</a>';
  return '<section class="doc-panel"><div class="bar"><b>'+label+'</b>'+
    (g.official?link('County item '+g.label,g.official):g.agenda?link(g.revised?'Updated agenda':'Agenda item '+g.label,g.agenda):'')+'</div>'+
    packetContext(m,g)+documentLinks(g)+
    (g.official?'':'<small>These links open the full packet. If it opens at the beginning, use the page number shown.</small>')+
    '</section>';
}

function packetOutcome(m,g,decision) {
  if (!g.agenda) return '';
  if (decision) return '<a class="decision-path" href="'+esc(decisionUrl(m,decision))+'">'+
    esc(resultLabel(decision))+' · View motion and votes'+icon('arrow')+'</a>';
  const slug=g.entry.issue;
  const guide=slug && issueIndex.get(m.area+'/'+slug)?.guide;
  if (guide?.steps?.some(step=>step.id===m.id) && guide.topics?.some(t=>t.id==='decision'))
    return '<a class="decision-path" href="?area='+m.area+'&amp;issue='+esc(slug)+
      '&amp;guide=decision">What did council vote on?'+icon('arrow')+'</a>';
  return '';
}
function renderDocuments(area) {
  document.title='Supporting documents · MeetingWatch Research';
  const sessions=meetings.map(m=>({m,groups:supportingGroups(m)})).filter(s=>s.groups.length);
  const choices=[...new Set(sessions.map(s=>s.m.area))].sort();
  const visible=sessions.filter(s=>!area || s.m.area===area);
  const headings={'e7c31b498d70e074':{'S1':'430 and 449 Skyway Street · Ordinance 11323','N2':'Ground lease · 313 Skyway Street'},
    '5107421b845ffa09':{'N12':'Proposed leases · 430 and 449 Skyway Street','N16':'Proposed lease · Hangar 109'},
    'e4c519a3f1499321':{'1':'Council liaison appointments'},'bdadd20ba7406a12':{
    '6':'Co-response agreement with Chaffee County',
    '7':'South Ark property transfer · Ordinance 2026-26','9':'First and D housing proposal · Ordinance 2026-28',
    '10':'Police training fund · Resolution 2026-37'}};
  const sections=visible.map(({m,groups})=>'<section class="doc-meeting"><div class="doc-date"><time>'+stamp(m.date)+'</time>'+
    '<h2>'+esc(title(m))+'</h2><a href="?period=all&amp;record='+esc(m.id)+'">Full meeting '+icon('arrow')+'</a></div><div>'+
    groups.map(g=>{
      const decision=proposalDecision(m,g.entry);
      const name=decision?.title || headings[m.id]?.[g.label] || g.topic?.headline || g.entry.text;
      const ref=g.agenda && g.entry.text.match(/^\d+\. ((?:Ordinance|Resolution) \d{4}-\d+)/)?.[1];
      const pueblo=m.area==='co-city-pueblo';
      return '<article><div class="topic-label">Item '+esc(g.label)+' · '+(g.official?'County files':g.agenda && !pueblo?'Proposal materials':'City packet')+
        (ref && !name.includes(ref)?' · '+esc(ref):'')+'</div>'+
        '<h3><a href="'+esc(g.path)+'">'+esc(name)+icon('arrow')+'</a></h3>'+packetOutcome(m,g,decision)+
        (pueblo?packetContext(m,g):'')+
        (g.revised?'<div class="source-links">'+link('Updated city agenda',g.agenda)+'</div>':'')+documentLinks(g)+'</article>';
    }).join('')+'</div></section>').join('');
  $('documents-view').innerHTML='<div class="hero"><div class="wrap"><div class="topic-label">Research · Selected agenda items</div>'+
    '<h1>Supporting documents</h1><p>Open the cited packet page or select a headline for the full proposal. Check the motion and votes to see what happened.</p>'+
    '<div class="doc-filters" aria-label="Filter by jurisdiction">'+['',...choices].map(id=>
      '<a href="?view=documents'+(id?'&amp;area='+encodeURIComponent(id):'')+'"'+(id===area?' aria-current="page"':'')+'>'+
      (id?esc(areas[id].city):'All places')+'</a>').join('')+'</div></div></div>'+
    '<div class="wrap doc-body"><div class="bar"><b>'+plural(visible.reduce((n,s)=>n+s.groups.length,0),'agenda item')+
    '</b><a href="?period=all">Search meetings '+icon('arrow')+'</a></div>'+
    (sections||'<p class="note">No current document links in this selection. Check the original meeting records for attachments.</p>')+
    '<p class="note">Only matched documents appear here. Other materials may be available through the official meeting listing.</p></div>';
}
