'use strict';

// Construct only official destinations. Never interpolate an attachment URL
// supplied by the county page or trust a topic's position after a refresh.
function supportingGroups(m) {
  const s=m.supporting;
  if (!s || !$('freshness').hidden || !recentCheck(s.checkedAt,2) || m.status!=='Scheduled' ||
      m.unconfirmed || m.draft || m.archived || !m.agenda || s.agenda!==m.agenda || typeof m.source!=='string' ||
      s.record!==m.id || s.date!==m.date || s.source!==m.source || !Array.isArray(s.items)) return [];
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
    if (county) {
      if (!valid(g.item) || !topic || topic.shared || topic.key!==g.topic || entry.topics.length!==1) continue;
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
    if (files.length) groups.push({entry,files,label:g.label,topic,official:county?portal+'agendaitem/details/'+g.item:'',
      path:county?'?period=all&record='+m.id+'&topic='+topic.key:proposalUrl(m,g.label)});
  }
  return groups;
}

function filesFor(m,e) {
  return m.supporting && supportingGroups(m).find(g=>g.entry===(e.original||e) && (!e.topic || g.topic===e.topic));
}
function documentLinks(g) {
  return '<div class="doc-links">'+g.files.map(f=>'<a href="'+esc(f.url)+'" target="_blank" rel="noopener noreferrer">'+
    icon('file')+'<span>'+esc(f.title)+'</span><small>'+esc(f.detail)+'</small>'+icon('external')+'</a>').join('')+'</div>';
}
function supportingPanel(m,e,detail=false) {
  const g=filesFor(m,e);
  if (!g) return '';
  const label='Supporting documents ('+g.files.length+')';
  if (!detail) return '<a class="doc-shortcut" href="'+esc(g.path)+'">'+icon('file')+label+icon('arrow')+'</a>';
  return '<section class="doc-panel"><div class="bar"><b>'+label+'</b>'+
    (g.official?link('County item '+g.label,g.official):'')+'</div>'+documentLinks(g)+
    (g.official?'':'<small>These links open the full packet. If it opens at the beginning, use the page number shown.</small>')+
    '</section>';
}
function renderDocuments(area) {
  document.title='Supporting documents · MeetingWatch Research';
  const sessions=meetings.map(m=>({m,groups:supportingGroups(m)})).filter(s=>s.groups.length);
  const choices=[...new Set(sessions.map(s=>s.m.area))].sort();
  const visible=sessions.filter(s=>!area || s.m.area===area);
  const headings={'e4c519a3f1499321':{'1':'Council liaison appointments'},'bdadd20ba7406a12':{
    '6':'Co-response agreement with Chaffee County',
    '7':'South Ark property transfer · Ordinance 2026-26','9':'First and D housing proposal · Ordinance 2026-28',
    '10':'Police training fund · Resolution 2026-37'}};
  const sections=visible.map(({m,groups})=>'<section class="doc-meeting"><div class="doc-date"><time>'+stamp(m.date)+'</time>'+
    '<h2>'+esc(title(m))+'</h2><a href="?period=all&amp;record='+esc(m.id)+'">Full meeting '+icon('arrow')+'</a></div><div>'+
    groups.map(g=>{
      const decision=proposalDecision(m,g.entry);
      const name=decision?.title || headings[m.id]?.[g.label] || g.topic?.headline || g.entry.text;
      return '<article><div class="topic-label">Item '+esc(g.label)+' · '+(g.official?'County files':'City packet')+'</div>'+
        '<h3><a href="'+esc(g.path)+'">'+esc(name)+icon('arrow')+'</a></h3>'+documentLinks(g)+'</article>';
    }).join('')+'</div></section>').join('');
  $('documents-view').innerHTML='<div class="hero"><div class="wrap"><div class="topic-label">Research · Selected agenda items</div>'+
    '<h1>Supporting documents</h1><p>Open a file or jump to the cited packet page. Select a headline to see the proposal and any verified outcome.</p>'+
    '<div class="doc-filters" aria-label="Filter by jurisdiction">'+['',...choices].map(id=>
      '<a href="?view=documents'+(id?'&amp;area='+encodeURIComponent(id):'')+'"'+(id===area?' aria-current="page"':'')+'>'+
      (id?esc(areas[id].city):'All places')+'</a>').join('')+'</div></div></div>'+
    '<div class="wrap doc-body"><div class="bar"><b>'+plural(visible.reduce((n,s)=>n+s.groups.length,0),'agenda item')+
    '</b><a href="?period=all">Search meetings '+icon('arrow')+'</a></div>'+
    (sections||'<p class="note">No current document links in this selection. Check the original meeting records for attachments.</p>')+
    '<p class="note">Only matched documents appear here. Other materials may be available through the official meeting listing.</p></div>';
}
