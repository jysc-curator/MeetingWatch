'use strict';
const $ = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const esc = text => String(text ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = name => '<svg aria-hidden="true"><use href="#' + name + '"/></svg>';
const shortDate = new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});
const stamp = date => shortDate.format(new Date(date+'T00:00:00Z'));
const plural = (count, word) => count.toLocaleString()+' '+word+(count===1?'':'s');
const day = s => /^\d{4}-\d{2}-\d{2}$/.test(s || '') && Number.isFinite(Date.parse(s)) &&
  new Date(s).toISOString().slice(0,10)===s ? s : '';
const perPage = 10;
let areas={}, people={}, states=[], indexedAt=0, coverageReport;
let meetings = [], cities = [], asOf = '', loaded = false, current, matches;

function link(name, url, symbol='external') {
  if (!url || !/^https:\/\//i.test(url)) return '';
  return '<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(name)+icon(symbol)+'</a>';
}
function trinidadClerk() {
  return link('Trinidad City Clerk','https://www.trinidad.co.gov/services/city_clerk/index.php');
}
function countyCheckLabel(m) {
  return m.area===commissionerArea && m.countyRetained && day(m.countyChecked)?
    '<span class="check-date">Recheck unavailable · Last checked '+esc(stamp(m.countyChecked))+'</span>':'';
}
function sources(m) {
  return '<div class="source-links">'+link('Agenda',m.agenda,'file')+link('Full packet',meetingPacket(m),'file')+
    fullRecording(m)+link('City recap',m.springsRecap?.source)+
    link(m.minutesDraft?'Draft minutes':m.countySession?'County minutes':m.trinidadChecked?'Council minutes':m.signedMinutes?'Signed minutes':'Minutes',m.minutes,'file')+
    (m.archive && m.archived ? link('MyTown',m.archive) : '')+
    (!m.agenda || m.unconfirmed || m.status==='Canceled' ? link('Official source',m.source) : '')+countyCheckLabel(m)+'</div>';
}
function plain(value) {
  return String(value).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
    .replace(/[‐‑‒–—−]/g,'-').replace(/[’‘]/g,"'").replace(/\s+/g,' ').trim();
}
function terms(query) {
  const words = [...plain(query).matchAll(/"([^"]+)"|[^"\s]+/g)].map(m=>m[1]||m[0]);
  return [...new Set(words)].filter(Boolean).sort((a,b)=>b.length-a.length);
}
function includesTerm(text,term) {
  if (term==='faa') return /\bfaa\b/.test(text);
  if (!/\b\d{4}-\d+$/.test(term)) return text.includes(term);
  // Do not connect Ordinance 2026-1 to Ordinance 2026-19.
  let offset = -1;
  while ((offset=text.indexOf(term,offset+1))!==-1) {
    if (!/\d/.test(text[offset+term.length]||'')) return true;
  }
  return false;
}
// Literal matches only. Neither the query nor source text becomes executable markup.
function marked(text, tokens) {
  if (!tokens.length) return esc(text);
  const folded = plain(text);
  let at=0, html='';
  while (at<text.length) {
    let first=-1, len=0;
    for (const t of tokens) {
      const pos=folded.indexOf(t,at);
      if (pos!==-1 && (first===-1 || pos<first)) { first=pos; len=t.length; }
    }
    if (first===-1) return html+esc(text.slice(at));
    html+=esc(text.slice(at,first))+'<mark>'+esc(text.slice(first,first+len))+'</mark>';
    at=first+len;
  }
  return html;
}
function excerpt(text, tokens, max) {
  if (text.length<=max) return marked(text,tokens);
  const haystack=plain(text);
  const positions=tokens.map(t=>haystack.indexOf(t)).filter(n=>n>=0);
  let start=positions.length ? Math.max(0,Math.min(...positions)-60) : 0;
  if (start) start=Math.max(0,text.lastIndexOf(' ',start)+1);
  let end=Math.min(start+max,text.length);
  if (end<text.length) end=Math.max(start+max-30,text.lastIndexOf(' ',end));
  return (start?'… ':'')+marked(text.slice(start,end),tokens)+(end<text.length?'…':'');
}
function areaName(id) {
  const a=areas[id];
  return a ? a.city+(states.length>1?', '+a.state:'') : '';
}
function legacyCity(city) {
  return cities.find(id=>areas[id].state==='CO' && areas[id].city===city)||'';
}
function title(m) {
  return areaName(m.area)+(areas[m.area].kind==='county'?' Commissioners':' City Council')+
    (m.countySession && m.countySession!=='Board'?' · '+m.countySession:'')+
    (/work session/i.test(m.session)?' · Work session':/special/i.test(m.session)?' · Special meeting':'');
}
function when(m) {
  const zone=areas[m.area].zone;
  const suffix=zone==='America/Denver'?'MT':zone==='America/Chicago'?'CT':'local';
  return stamp(m.date)+(m.time?' · '+m.time+' '+suffix:'');
}
function discoveryText(text,t) {
  const value=t?plain([text,t.agenda_item,t.headline,t.action,t.why_it_matters].join(' ')):plain(text);
  if (/\bfederal aviation administration\b/.test(value)) return value+' faa';
  if (/\bfaa\b/.test(value)) return value+' federal aviation administration';
  return value;
}
const commissionerArea='co-county-el-paso-county';
const chaffeeArea='co-county-chaffee-county';
const manitouArea='co-city-manitou-springs';
const alamosaArea='co-city-alamosa';
const springsArea='co-city-colorado-springs';
const springsIndex='https://coloradosprings.gov/city-council-meetings';
const dissentAreas=[manitouArea,alamosaArea,springsArea];
const dissentRecord=m=>m.area===alamosaArea?m.alamosaDissents:m.manitouDissents;
const trinidadArea='co-city-trinidad';
function validTrinidadVotes(m) {
  const check=m.trinidadVotes, roster=Object.keys(people).filter(id=>people[id].area===trinidadArea);
  if (!check || m.draft || m.unconfirmed || m.status!=='Scheduled' || !day(m.date) ||
      m.session!=='City Council Regular Meeting' || !day(m.trinidadChecked) || m.trinidadChecked<=m.date ||
      check.record!==m.id || check.day!==m.date || check.checked!==m.trinidadChecked ||
      m.source!=='https://www.trinidad.co.gov/government/agendas___minutes/'+m.date.slice(0,4)+'.php' ||
      check.minutes!==m.minutes || !/^https:\/\/cms2\.revize\.com\/revize\/trinidadco\/[^?#]+\.pdf(?:\?t=\d+)?$/i.test(m.minutes) ||
      roster.length!==7 || !Array.isArray(check.items) || !check.items.length) return false;
  const expected=new Map(), positions=new Set();
  for (const item of check.items) {
    const i=item?.index;
    if (!Number.isInteger(i) || positions.has(i) || !Number.isInteger(item.page) || item.page<1 ||
        ![item.page,item.page+1].includes(item.endPage) || m.motions[i]?.[0]!==item.page ||
        typeof item.quote!=='string' || item.quote!==m.motions[i][1] ||
        !Array.isArray(item.yes) || !Array.isArray(item.no) || !item.no.length || !item.linked) return false;
    positions.add(i);
    const names=[...item.yes,...item.no];
    if (new Set(names).size!==names.length) return false;
    if (item.yes.length) {
      const groups=item.quote.match(/\b(?:Aye|AYE) [–-] (.+?)(?:;| \[…\])? (?:Nay|NAY) [–-] ([A-Za-z, '–-]+)(?:\.|$)/);
      const surnames=s=>s.match(/\b[A-Z][a-zA-Z'-]*\b/g)||[];
      if (names.length!==7 || !groups || JSON.stringify(surnames(groups[1]))!==JSON.stringify(item.yes) ||
          JSON.stringify(surnames(groups[2]))!==JSON.stringify(item.no)) return false;
    } else if (names.length!==1 || item.quote.match(/except (?:for )?(?:Councilmember|Mayor) (\w+) who cast a dissenting vote\./)?.[1]!==item.no[0]) return false;
    const linked=Object.entries(item.linked);
    if (!linked.length) return false;
    for (const [last,id] of linked) {
      if (!names.includes(last) || !roster.includes(id) || people[id].name.split(' ').at(-1)!==last ||
          !day(people[id].voteFrom) || !day(people[id].voteThrough) ||
          m.date<people[id].voteFrom || m.date>people[id].voteThrough) return false;
      if (!expected.has(id)) expected.set(id,[]);
      expected.get(id).push([i,item.yes.includes(last)?'Yes':'No']);
    }
  }
  return Object.keys(m.votes).length===expected.size && [...expected].every(([id,v])=>
    JSON.stringify(m.votes[id])===JSON.stringify(v));
}
function validChaffeeVotes(m) {
  const check=m.chaffeeRollCalls, roster=commissioners(chaffeeArea);
  if (!check || m.draft || m.unconfirmed || m.status!=='Scheduled' || !day(m.date) ||
      !/\b(?:BOCC|Board of (?:County )?Commissioners)\b/.test(m.session) ||
      /work session|cancel|joint|special|draft/i.test(m.session) ||
      check.record!==m.id || check.day!==m.date || !day(check.checked) || check.checked<=m.date ||
      check.minutes!==m.minutes || check.source!==m.source ||
      !/^https:\/\/chaffeecoco\.portal\.civicclerk\.com\/event\/[1-9]\d*\/overview\/files$/.test(m.source) ||
      !/^https:\/\/chaffeecoco\.api\.civicclerk\.com\/v1\/Meetings\/GetMeetingFileStream\(fileId=[1-9]\d*,plainText=false\)$/.test(m.minutes) ||
      roster.length!==3 || !roster.every((id,i)=>people[id].district===i+1 && day(people[id].voteFrom) &&
        day(people[id].voteThrough) && people[id].voteFrom<=m.date && people[id].voteThrough>=m.date) ||
      !Array.isArray(check.items) || !check.items.length) return false;
  const seen=new Set(), expected=roster.map(()=>[]);
  for (const item of check.items) {
    const i=item?.index;
    if (!Number.isInteger(i) || seen.has(i) || !Number.isInteger(item.page) || item.page<1 ||
        ![item.page,item.page+1].includes(item.endPage) || m.motions[i]?.[0]!==item.page ||
        typeof item.quote!=='string' || m.motions[i][1]!==item.quote) return false;
    seen.add(i);
    // Check the named result against the excerpt itself, including who did not vote.
    const result=item.quote.match(/The motion carried with Commissioners (\w+) and (\w+) voting FOR the motion and Commissioner (\w+) voting AGAINST the motion\.$/);
    const failed=item.quote.match(/Commissioners (\w+) and (\w+) voted FOR the motion\. Commissioner (\w+) voted AGAINST the motion\. The motion did not pass because any decision is required to be unanimous\.$/);
    const other=item.quote.match(/The motion carried unanimously with Commissioners (\w+) and (\w+) voting FOR the motion\. Commissioner (\w+) did not vote because [^.]+\.$/);
    const names=(result||failed||other)?.slice(1);
    if (!names || new Set(names).size!==3 || item.outcome!==(result?'carried':failed?'failed':'nonvoter')) return false;
    const codes=roster.map(id=>['Y','Y',other?'X':'N'][names.indexOf(people[id].name.split(' ').at(-1))]);
    if (codes.includes(undefined) || item.choices!==codes.join('')) return false;
    codes.forEach((c,k)=>{ if (c!=='X') expected[k].push([i,c==='Y'?'Yes':'No']); });
  }
  return Object.keys(m.votes).every(id=>roster.includes(id)) && roster.every((id,k)=>
    JSON.stringify(m.votes[id]||[])===JSON.stringify(expected[k]));
}
function validDissents(m) {
  const check=dissentRecord(m), roster=Object.keys(people).filter(id=>people[id].area===m.area);
  if (m.area===alamosaArea) {
    if (m.signedMinutes!==true || m.session!=='City Council Regular Meeting' ||
        !/^https:\/\/cityofalamosa\.community\.diligentoneplatform\.com\/Portal\/MeetingInformation\.aspx\?Org=Cal&[Ii]d=[1-9]\d{0,8}$/.test(m.source) ||
        !/^https:\/\/cityofalamosa\.community\.diligentoneplatform\.com\/document\/[1-9]\d{0,11}\/\?lastModified=\d{18}$/.test(m.minutes)) return false;
  } else if (!/^https:\/\/manitouspringsco\.portal\.civicclerk\.com\/event\/[1-9]\d*\/overview\/files$/.test(m.source) ||
      !/^https:\/\/manitouspringsco\.api\.civicclerk\.com\/v1\/Meetings\/GetMeetingFileStream\(fileId=[1-9]\d*,plainText=false\)$/.test(m.minutes)) return false;
  if (!check || m.draft || m.unconfirmed || m.status!=='Scheduled' || !day(m.date) ||
      !['City Council Regular Meeting','City Council Special Meeting'].includes(m.session) ||
      check.record!==m.id || check.day!==m.date || !day(check.checked) || check.checked<=m.date ||
      check.minutes!==m.minutes || check.source!==m.source ||
      roster.length!==7 || !roster.every(id=>day(people[id].voteFrom) && day(people[id].voteThrough) &&
        people[id].voteFrom<=m.date && people[id].voteThrough>=m.date) ||
      !Array.isArray(check.items) || !check.items.length) return false;
  const expected=new Map(), seen=new Set();
  for (const item of check.items) {
    const i=item?.index, ids=item?.members;
    if (!Number.isInteger(i) || seen.has(i) || !Number.isInteger(item.page) || item.page<1 ||
        m.motions[i]?.[0]!==item.page || !item.quote || m.motions[i][1]!==item.quote ||
        !Array.isArray(ids) || ![1,2].includes(ids.length) || new Set(ids).size!==ids.length ||
        !ids.every(id=>roster.includes(id))) return false;
    if (m.area===alamosaArea) {
      const name=typeof item.quote==='string' && item.quote.match(/Carried [2-6] to 1 with Councilor ([A-Z][a-z]+(?: [A-Z][a-z]+)?) casting the no vote\.$/)?.[1];
      const possible=roster.filter(id=>[people[id].name,people[id].name.split(' ').at(-1)].includes(name));
      if (!name || ids.length!==1 || possible.length!==1 || possible[0]!==ids[0] ||
          ![item.page,item.page+1].includes(item.endPage)) return false;
    }
    seen.add(i);
    for (const id of ids) {
      if (!expected.has(id)) expected.set(id,[]);
      expected.get(id).push([i,'No']);
    }
  }
  return Object.keys(m.votes).length===expected.size && [...expected].every(([id,rows])=>
    JSON.stringify(m.votes[id])===JSON.stringify(rows));
}
function commissioners(area=commissionerArea) {
  return Object.keys(people).filter(id=>people[id].area===area)
    .sort((a,b)=>people[a].district-people[b].district);
}
function validCountyVotes(m) {
  const ids=commissioners(), calls=m.countyRollCalls;
  if (!calls || !day(m.date) || m.date<'2026-01-01' || m.draft || m.unconfirmed ||
      m.status!=='Scheduled' || !['Board','Land use'].includes(m.countySession) ||
      !/^https:\/\/www\.agendasuite\.org\/iip\/elpaso\/meeting\/details\/[1-9]\d*$/.test(m.source) ||
      m.minutes!==m.source+'#minutes' || !day(m.countyChecked) || m.countyChecked<m.date ||
      ids.length!==5 || !ids.every((id,i)=>people[id].district===i+1 &&
        day(people[id].voteThrough) && m.date<=people[id].voteThrough)) return false;
  const expected=ids.map(()=>[]);
  for (const [key,call] of Object.entries(calls)) {
    const pos=call?.index;
    if (!Number.isInteger(pos) || !m.motions[pos] || !Number.isSafeInteger(m.countyVotes?.[pos]) ||
        String(m.countyVotes[pos])!==key || m.countyVotes.indexOf(Number(key))!==m.countyVotes.lastIndexOf(Number(key)) ||
        !day(call.checked) || call.checked<m.date || call.checked>m.countyChecked ||
        !/^[YNSRA]{5}$/.test(call.choices) || !['Y','N','S'].every((c,i)=>
          call.tally?.[i]===call.choices.split(c).length-1)) return false;
    ids.forEach((id,i)=>{
      const code=call.choices[i];
      if (code==='Y'||code==='N') expected[i].push([pos,code==='Y'?'Yes':'No']);
    });
  }
  return Object.keys(m.votes).every(id=>ids.includes(id)) && ids.every((id,i)=>
    JSON.stringify(expected[i].sort((a,b)=>a[0]-b[0]))===JSON.stringify(m.votes[id]||[]));
}
// Keep the recap evidence separate from minutes and roll calls in the archive.
// Build profile choices only from members explicitly listed under Opposed.
function springsVotes(m) {
  const r=m.springsRecap;
  if (!r || m.area!==springsArea || m.session!=='City Council Meeting' || m.status!=='Scheduled' ||
      m.upcoming || m.draft || m.unconfirmed || m.minutes || m.minutesDraft || m.motions.length ||
      !day(m.date) || m.date<'2026-07-27' || m.date>'2027-04-05' || r.record!==m.id || r.day!==m.date ||
      day(r.checked)<=m.date || !m.agenda || r.agenda!==m.agenda || !Array.isArray(r.items) || !r.items.length ||
      !/^https:\/\/myemail\.constantcontact\.com\/At-the-Dais-RECAP---[A-Za-z0-9-]+\.html\?soid=1142057477326&aid=[\w-]+$/.test(r.source) ||
      !/^https:\/\/coloradosprings\.legistar\.com\/View\.ashx\?M=A&ID=\d+&GUID=[0-9A-F]{8}(?:-[0-9A-F]{4}){3}-[0-9A-F]{12}$/.test(r.regular)) return;
  const [year,month]=m.date.split('-');
  const pdf='https://legistar2.granicus.com/coloradosprings/meetings/'+year+'/'+Number(month)+'/';
  if (m.agenda!==r.regular && !(m.agenda.startsWith(pdf) &&
      m.agenda.slice(pdf.length).match(/^\d+_A_City_Council_(\d\d-\d\d-\d\d)_Regular_Meeting(?:_Agenda)?\.pdf$/)?.[1]===m.date.slice(2))) return;
  const roster=Object.keys(people).filter(id=>people[id].area===springsArea);
  const names=new Map(roster.map(id=>[people[id].name.split(' ').at(-1),id]));
  if (roster.length!==9 || names.size!==9 || roster.some(id=>
    !day(people[id].voteFrom) || people[id].voteFrom>m.date || day(people[id].voteThrough)<m.date)) return;
  const votes={}, seen=new Set();
  for (const [index,item] of r.items.entries()) {
    if (typeof item?.text!=='string' || item.text.split('Opposed:').length!==2 || seen.has(item.text)) return;
    seen.add(item.text);
    const result=item.text.match(/ \((?:Approve|Approved(?: as Amended)?|Ordinance as Amended Approved|Postponed to [A-Z][a-z]+ \d{1,2}(?:st|nd|rd|th)|Motion to delay approval of minutes to \d{1,2}\/\d{1,2}\/\d\d City Council Regular Meeting Approved) ([1-8])-([1-4]); Opposed: ([A-Za-z, -]+?)(?:; Excused: ([A-Za-z, -]+))?\)$/);
    if (!result) return;
    const no=result[3].split(', '), listed=no.concat(result[4]?.split(', ')||[]);
    if (+result[1]<=+result[2] || +result[2]!==no.length || +result[1]+listed.length!==9 ||
        listed.some(name=>!names.has(name)) || new Set(listed).size!==listed.length ||
        JSON.stringify(item.members)!==JSON.stringify(no.map(name=>names.get(name)))) return;
    for (const id of item.members) (votes[id]??=[]).push([index,'No']);
  }
  return votes;
}
function validVotingRecord(m) {
  if (m.area===springsArea) return false;
  if (m.minutesDraft || m.upcoming) return false;
  if (m.area===commissionerArea) return validCountyVotes(m);
  if (m.area===chaffeeArea) return validChaffeeVotes(m);
  if (m.area===trinidadArea) return validTrinidadVotes(m);
  if (dissentAreas.includes(m.area)) return validDissents(m);
  if (m.date?.startsWith('2026-')) return true;
  const check=m.voteCheck;
  if (!check || !day(m.date) || !m.date.startsWith('2027-') || m.status!=='Scheduled' ||
      m.draft || m.unconfirmed || !m.minutes || check.minutes!==m.minutes ||
      check.day!==m.date || !day(check.through) || m.date>check.through) return false;
  const ids=Object.keys(m.votes||{});
  return ids.length>0 && ids.every(id=>people[id]?.area===m.area &&
    people[id].voteThrough===check.through && people[id].termEndYear>=2027);
}
function makeIndex(m,upcoming) {
  if (m.springsRecap || m.area===springsArea) {
    const votes=upcoming?undefined:springsVotes(m);
    m={...m,votes,springsRecap:votes?m.springsRecap:undefined};
  } else if (m.votes && (upcoming || !validVotingRecord(m))) m={...m,votes:undefined};
  let entries=m.agendaItems.map(text=>({type:'agenda',text}));
  if (m.status==='Scheduled' && !m.unconfirmed && !m.draft && Array.isArray(m.featured)) {
    for (const topic of m.featured) {
      let entry=entries[topic?.position];
      if (!entry || !Number.isInteger(topic.position) || !/^[0-9a-f]{16}$/.test(topic.key) ||
          typeof topic.headline!=='string' || !topic.headline ||
          (topic.passage!==undefined && (entry.text!==topic.passage ||
            m.agendaItems.filter(text=>text===topic.passage).length!==1))) continue;
      // An agenda can repeat a passage that the historical index stores only once.
      const shared=m.featured.some(t=>t!==topic && t?.key===topic.key);
      if (shared && entry.topics) entry=entries.find(e=>!e.topics && e.text===entry.text)||entry;
      const key=shared?topic.key+'-'+textHash(JSON.stringify([topic.agenda_item,topic.headline])):topic.key;
      (entry.topics??=[]).push({...topic,key,shared,search:discoveryText(entry.text,topic)});
    }
  }
  entries=indexProposals(m,entries,upcoming);
  m.motions.forEach(([page,text],index)=>entries.push({type:'minutes',page,text,index}));
  m.springsRecap?.items.forEach(({text},index)=>entries.push({type:'recap',text,index}));
  for (const entry of entries) {
    // Exact issue matching and change detection use the original passage only.
    entry.search=plain(entry.text);
    if (!entry.topics) entry.discovery=(entry.item?'item ':'')+discoveryText(entry.text);
    const caption=trinidadCall(m,entry)?.title;
    if (caption) entry.discovery+=' '+plain(caption);
  }
  const featured=entries.flatMap(e=>e.topics||[]);
  const indexed={...m, featured:featured.length?featured:undefined, upcoming, entries,
    meta:plain([title(m),m.date,m.session,m.status,stamp(m.date)].join(' '))};
  if (m.area===commissionerArea) {
    indexed.outcomes=countyDecisions(indexed);
    indexCountyProposals(indexed);
  } else if (m.area===salidaCouncil) indexed.outcomes=salidaDecisions(indexed);
  return indexed;
}
function matchesText(text,needed) {
  return needed.every(t=>includesTerm(text,t));
}
function displayEntries(entries) {
  // Keep one original passage per watchlist or issue hit. Expand headlines only for readers.
  return entries.flatMap(e=>e.topics?e.topics.map(topic=>({...e,topic,original:e})):[e]);
}
function defaultSort(s) {
  if (s.mode==='list' && s.period==='upcoming') return 'stage';
  return s.mode==='timeline'||s.period==='upcoming'?'asc':'desc';
}
function read() {
  const p=new URL(location.href).searchParams;
  if (p.has('issue')) {
    return {...issueScope(p.get('area')||'',p.get('issue')||'unknown'),page:1,
      record:p.get('record')||'',compare:p.get('compare')||'',guide:p.get('guide')||''};
  }
  if (p.get('view')==='briefing') return {mode:'briefing',q:'',period:'history'};
  if (p.get('view')==='places') return placeScope(p);
  if (p.get('view')==='recordings') return {mode:'coverage',videos:true,period:'history',
    area:cities.includes(p.get('area'))?p.get('area'):'',q:(p.get('q')||'').slice(0,120)};
  if (p.get('view')==='coverage') return {mode:'coverage',tools:p.get('show')==='tools',gaps:p.get('show')==='gaps',q:'',period:'history'};
  if (p.get('view')==='documents') return {mode:'documents',period:'history',q:'',
    area:cities.includes(p.get('area'))?p.get('area'):''};
  const mode=['timeline','decisions'].includes(p.get('view'))?p.get('view'):'list';
  // Older searches, profiles and records omitted the historical period.
  // Only an unfiltered landing (including tracking tags) defaults to Upcoming.
  const legacy=['view','q','area','city','state','member','choice','from','to','record','page','sort',
    'agendas','minutes','motions','featured'].some(key=>p.has(key));
  const requested=p.get('period');
  const defaultUpcoming=p.get('view')==='upcoming' || !legacy;
  const period=requested===null?(defaultUpcoming?'upcoming':'history'):
    ['upcoming','all'].includes(requested)?requested:'history';
  const state=states.includes(p.get('state'))?p.get('state'):'';
  const area=cities.includes(p.get('area'))?p.get('area'):legacyCity(p.get('city'));
  const member=Object.hasOwn(people,p.get('member')) && (mode!=='decisions' ||
    people[p.get('member')].area===decisionArea({area}))?p.get('member'):'';
  return {q:(p.get('q')||'').trim().slice(0,160),area:!state||areas[area]?.state===state?area:'',
    from:day(p.get('from')),to:day(p.get('to')),mode,period,state,member,
    choice:member && !dissentAreas.includes(people[member].area) && ['Yes','No'].includes(p.get('choice'))?p.get('choice'):'',
    agendas:p.get('agendas')==='1',minutes:p.get('minutes')==='1',motions:p.get('motions')==='1',
    featured:p.get('featured')==='1',
    stage:period==='upcoming' && Object.hasOwn(agendaStages,p.get('stage'))?p.get('stage'):'',
    page:Math.min(99999,Math.max(1,parseInt(p.get('page'),10)||1)),record:p.get('record')||'',
    topic:p.get('topic')||'',item:p.get('item')||'',
    ...(mode==='decisions'?{decision:p.get('decision')||'',split:p.get('split')==='1',
      decisionDate:day(p.get('date'))}:{}),
    sort:['asc','desc'].includes(p.get('sort'))?p.get('sort'):defaultSort({mode,period})};
}
function update(change, push=true) {
  if (!loaded) return;
  const state={...current,record:'',topic:'',item:'',decision:'',page:1,...change};
  const url=new URL(location.href);
  url.search='';
  for (const key of ['q','area','issue','state','member','choice','from','to','record']) if (state[key]) url.searchParams.set(key,state[key]);
  if (state.record && state.topic) url.searchParams.set('topic',state.topic);
  if (state.record && state.item) url.searchParams.set('item',state.item);
  if (state.issue && state.compare) url.searchParams.set('compare',state.compare);
  if (state.issue && state.guide) url.searchParams.set('guide',state.guide);
  for (const key of ['agendas','minutes','motions','featured']) if (state[key]) url.searchParams.set(key,'1');
  if (!state.issue && state.mode!=='decisions') url.searchParams.set('period',state.period);
  if (state.period==='upcoming' && state.stage) url.searchParams.set('stage',state.stage);
  if (!state.issue && state.mode==='timeline') url.searchParams.set('view','timeline');
  if (!state.issue && state.mode==='briefing') url.searchParams.set('view','briefing');
  if (!state.issue && state.mode==='decisions') {
    url.searchParams.set('view','decisions');
    if (state.decisionDate) url.searchParams.set('date',state.decisionDate);
    if (state.split) url.searchParams.set('split','1');
    if (state.record && state.decision) url.searchParams.set('decision',state.decision);
  }
  if (state.sort!==defaultSort(state)) url.searchParams.set('sort',state.sort);
  if (state.page>1) url.searchParams.set('page',state.page);
  history[push?'pushState':'replaceState'](history.state,'',url);
  render();
}
function reset(extra={}) {
  update({q:'',area:'',issue:'',compare:'',guide:'',state:'',period:'history',member:'',choice:'',mode:'list',sort:'desc',from:'',to:'',agendas:false,minutes:false,motions:false,featured:false,...extra});
}
function search(m, tokens, s=current) {
  if ((s.period!=='all' && m.upcoming!==(s.period==='upcoming')) ||
      (s.stage && agendaStage(m)!==s.stage) ||
      (s.state && areas[m.area].state!==s.state) || (s.area && m.area!==s.area) ||
      (s.from && m.date<s.from) || (s.to && m.date>s.to) ||
      (s.agendas && !m.agendaItems.length) || (s.minutes && !m.minutes) ||
      (s.motions && !m.motions.length) || (s.featured && !m.featured?.length)) return null;
  const needed=tokens.filter(t=>!includesTerm(m.meta,t));
  let hits=m.entries;
  if (s.issue) {
    hits=hits.filter(e=>e.issue===s.issue);
    if (!hits.length) return null;
  }
  if (s.member) {
    const votes=new Map(m.votes?.[s.member]);
    hits=hits.filter(e=>votes.has(e.index) && (!s.choice || s.choice===votes.get(e.index)));
    if (!hits.length) return null;
  }
  if (needed.length) {
    hits=hits.filter(e=>{
      if (e.item && needed.some(t=>/^(?:item )?[a-z]\d+$/.test(t) && t.replace(/^item /,'')!==plain(e.item))) return false;
      return e.topics?e.topics.some(t=>matchesText(t.search,needed)):matchesText(e.discovery,needed);
    });
    if (!hits.length) return null;
  }
  return {m,hits,needed};
}
function voteLabel(m,entry) {
  const id=current.member;
  const vote=m.votes?.[id]?.find(([i])=>i===entry.index);
  if (vote && dissentAreas.includes(m.area)) return ' · '+esc(people[id].name)+' dissented';
  return vote?' · '+esc(people[id].name)+' voted '+vote[1]:'';
}
function recapAction(entry) {
  if (/\((?:Postponed to|Motion to delay)/.test(entry.text)) return 'Postponement only';
  if (/1st Reading only to set the public hearing date/i.test(entry.text)) return 'Setting a hearing date only';
  if (/\((?:Ordinance as Amended Approved|Approved as Amended)/.test(entry.text)) return 'As amended';
  return 'Recorded action';
}
function recapLabel(m,e) {
  return 'City recap · '+recapAction(e)+voteLabel(m,e);
}
function dissentLinks(m,entry) {
  if (entry.type==='recap') {
    const r=m.springsRecap;
    return '<div class="dissent-links"><b>Opposed</b> · '+
      r.items[entry.index].members.map(id=>'<a href="?member='+encodeURIComponent(id)+'#profile">'+esc(people[id].name)+'</a>').join(', ')+
      '<br>'+link('At the Dais · Regular Meeting',r.source)+' · Checked '+stamp(r.checked)+'</div>';
  }
  if (entry.type!=='minutes' || !dissentAreas.includes(m.area) || !m.votes) return '';
  const item=dissentRecord(m).items.find(row=>row.index===entry.index);
  if (!item) return '';
  const next=m.area===alamosaArea && item.endPage>item.page?
    '<span class="page-link">'+link('Vote on p. '+item.endPage,m.minutes+'#page='+item.endPage)+'</span>':'';
  return next+'<div class="dissent-links"><b>Named dissent'+(item.members.length>1?'s':'')+'</b> · '+
    item.members.map(id=>'<a href="?member='+encodeURIComponent(id)+'#profile">'+esc(people[id].name)+'</a>').join(', ')+
    '<br>'+(m.area===alamosaArea && /on first reading/i.test(item.quote)?
      'This vote concerned first reading. Check the later hearing for final action.':
      'Only the members the minutes name as opposed are listed.')+'</div>';
}
function badges(m) {
  if (m.upcoming) return '<div class="tags">'+stageBadge(m)+'</div>';
  let tags='';
  if (m.status==='Canceled') tags='<span class="tag muted">Canceled</span>';
  else if (m.unconfirmed) tags='<span class="tag muted">Schedule unconfirmed</span>';
  if (m.draft) tags+='<span class="tag motion">Draft agenda</span>';
  if (m.agendaItems.length) tags+='<span class="tag">Agenda text</span>';
  if (m.motions.length) tags+='<span class="tag motion">Motion excerpts</span>';
  if (m.springsRecap) tags+='<span class="tag">City recap</span>';
  if (!m.entries.length && m.status!=='Canceled') tags+='<span class="tag muted">'+(m.agenda||m.minutes?'Links only':'Schedule only')+'</span>';
  return '<div class="tags">'+tags+'</div>';
}
function trinidadCall(m,item) {
  if (m.area===trinidadArea && m.votes && item.type==='minutes')
    return m.trinidadVotes.items.find(row=>row.index===item.index);
}
function trinidadPanel(m,item) {
  const call=trinidadCall(m,item);
  if (!call) return '';
  const name=last=>{
    const id=call.linked[last];
    return id?'<a href="?member='+encodeURIComponent(id)+'#profile">'+esc(people[id].name)+'</a>':esc(last);
  };
  const group=(choice,names)=>'<div><b>'+choice+'</b><span>'+names.map(name).join(', ')+'</span></div>';
  const next=call.endPage!==call.page?'<span class="page-link">'+link('PDF p. '+call.endPage,m.minutes+'#page='+call.endPage)+'</span>':'';
  return next+'<div class="county-call trinidad-call"><b>'+(call.yes.length?'Council roll call':'Named dissent')+'</b>'+
    (call.yes.length?group('Yes',call.yes):'')+group('No',call.no)+
    (call.note?'<small>'+esc(call.note)+'</small>':'')+
    '<small>'+(call.yes.length?'Names follow the minutes. Links open current profiles.':
      'The minutes identify the dissenter. No other votes are assigned.')+'</small></div>';
}
function chaffeeCall(m,item) {
  if (m.area===chaffeeArea && m.votes && item.type==='minutes')
    return m.chaffeeRollCalls.items.find(row=>row.index===item.index);
}
function chaffeePanel(m,item) {
  const call=chaffeeCall(m,item);
  if (!call) return '';
  const roster=commissioners(chaffeeArea);
  const groups=[['Y','Yes'],['N','No'],['X','Did not vote']].map(([code,label])=>{
    const ids=roster.filter((id,k)=>call.choices[k]===code);
    return ids.length?'<div><b>'+label+'</b><span>'+ids.map(id=>'<a href="?member='+encodeURIComponent(id)+
      '#profile">'+esc(people[id].name)+'</a>').join(', ')+'</span></div>':'';
  }).join('');
  const end=call.endPage!==call.page?'<span class="page-link">'+link('PDF p. '+call.endPage,m.minutes+'#page='+call.endPage)+'</span>':'';
  return end+'<div class="county-call chaffee-call"><b>Commissioner votes</b>'+groups+
    '<small>Checked '+stamp(m.chaffeeRollCalls.checked)+'. These choices apply only to this motion.</small></div>';
}
function countyResult(m,item) {
  const council=trinidadCall(m,item);
  if (council) return council.yes.length?' · '+council.yes.length+' yes, '+council.no.length+' no':' · Carried with dissent';
  const call=chaffeeCall(m,item);
  if (call) return call.outcome==='failed'?' · Failed · 2 yes, 1 no · Unanimity required':
    call.outcome==='nonvoter'?' · Carried 2–0 · One did not vote':' · Carried 2–1';
  if (m.area===chaffeeArea && item.type==='minutes' && /The motion carried unanimously\.$/.test(item.text))
    return ' · Carried unanimously';
  if (item.type!=='minutes' || !m.countyVotes?.[item.index]) return '';
  const status=item.text.match(/MOTION (?:CARRIED TO DENY|CARRIED|DENIED)$/);
  return status?' · M'+status[0].slice(1).toLowerCase():'';
}
function countyVoteLink(m,item) {
  const id=m.countyVotes?.[item.index];
  if (item.type!=='minutes' || !Number.isSafeInteger(id) || id<1) return '';
  const source='<span class="page-link">'+link('Voting details','https://www.agendasuite.org/iip/elpaso/voting/details/'+id)+'</span>';
  const call=m.area===commissionerArea && m.votes && m.countyRollCalls?.[id];
  if (!call || call.index!==item.index) return source;
  const groups={Y:'Yes',N:'No',S:'Abstained',R:'Recused',A:'Absent'};
  const roster=commissioners();
  const names=Object.entries(groups).map(([key,label])=>{
    const members=roster.filter((_,i)=>call.choices[i]===key);
    if (!members.length) return '';
    return '<div><b>'+label+'</b><span>'+members.map(k=>'<a href="?member='+encodeURIComponent(k)+
      '#profile">'+esc(people[k].name)+'</a>').join(', ')+'</span></div>';
  }).join('');
  const caveat=item.text.endsWith('MOTION DENIED') && call.tally[0]>call.tally[1]?
    '<p class="county-caution">The county lists more votes for than against and marks this motion denied. Check the full record before reporting the outcome.</p>':
    item.text.endsWith('MOTION CARRIED TO DENY')?
    '<p class="county-caution">This motion was to deny the request. A Yes vote supported denial.</p>':'';
  return source+caveat+'<details class="county-call"><summary>Commissioner votes · '+call.tally[0]+' yes · '+
    call.tally[1]+' no</summary>'+names+'<small>Checked '+stamp(call.checked)+
    '. These votes concern the motion as presented.</small></details>';
}
function story(m,item, tokens, length) {
  const title=(chaffeeCall(m,item)||trinidadCall(m,item))?.title;
  return '<p class="story '+item.type+'"><strong>'+(item.type==='recap'?recapLabel(m,item):
    item.type==='minutes'?'Minutes'+(item.page?' · p. '+item.page:'')+voteLabel(m,item)+countyResult(m,item):'Agenda')+
    '</strong>'+(title && (!tokens.length || m.area===trinidadArea)?marked(title,tokens):excerpt(item.text,tokens,length))+'</p>';
}
function contextLink(m,entry,detail=false) {
  const decision=itemRecording(m,entry)+motionDecision(m,entry)+proposalOutcome(m,entry,detail);
  if (!entry?.issue || entry.issue===current.issue) return decision;
  const item=issueIndex.get(m.area+'/'+entry.issue);
  if (item?.guide?.indexedVotes && current.member && entry.type==='minutes') return decision+guideVote(item,m,current.member);
  return decision+issueLink(m.area,entry.issue);
}
function timing(m) {
  return m.upcoming && m.timingNote?'<p class="timing">'+esc(m.timingNote)+'</p>':'';
}
function cardBriefing(m) {
  const b=m.cardBriefing;
  if (!b || m.status!=='Scheduled' || m.unconfirmed || m.draft ||
      !m.featured?.length || m.featured.length!==b.topics) return '';
  const overview=typeof b.overview==='string'?b.overview.trim():'';
  const routine=Array.isArray(b.routine)?b.routine.filter(t=>typeof t==='string' && t.trim()):[];
  if (!overview && !routine.length) return '';
  const label=[overview && 'Agenda overview',routine.length && plural(routine.length,'routine item')].filter(Boolean).join(' · ');
  return '<details class="card-briefing"><summary>'+esc(label)+'</summary>'+
    (!m.upcoming?'<small>From the original agenda briefing. Check the minutes for recorded actions.</small>':'')+
    (overview?'<p>'+esc(overview)+'</p>':'')+
    (routine.length?'<b>Routine items</b><ul>'+routine.map(t=>'<li>'+esc(t)+'</li>').join('')+'</ul>':'')+
    '</details>';
}
function topicSummary(t,tokens,detail=false) {
  const facts=detail && Array.isArray(t.keyFacts)?t.keyFacts.filter(f=>typeof f==='string' && f.trim()):[];
  return (detail && t.action?'<p>'+marked(t.action,tokens)+'</p>':'')+
    (t.why_it_matters?'<p class="impact"><b>Why it matters</b> '+marked(t.why_it_matters,tokens)+'</p>':'')+
    (facts.length?'<div class="agenda-facts"><b>Key facts from the agenda</b><ul>'+
      facts.map(f=>'<li>'+esc(f)+'</li>').join('')+'</ul></div>':'');
}
// A suggested keyword search within one jurisdiction, never an inferred issue or vote.
function suggestedPhrase(e) {
  return e.text.match(/\b(?:[A-Z][a-z]+ ){1,4}(?:Airport|Park|Creek|Road|Street|Avenue|Bridge|Trail|Center|School)\b/)?.[0] ||
    (/\bfederal aviation administration\b/i.test(e.text)?'FAA':'');
}
function topicPath(m,e) {
  const phrase=suggestedPhrase(e);
  if (e.issue || e.item || !phrase) return contextLink(m,e);
  return '<button class="issue-link" data-mentions="'+esc(phrase)+'" data-area="'+esc(m.area)+'">'+
    'Find mentions of '+esc(phrase)+icon('arrow')+'</button>';
}
function topicList(m,entries,tokens) {
  const count=m.featured.length;
  const label=entries.length===count?plural(count,'featured topic'):entries.length+' of '+count+' featured topics';
  return '<div class="featured"><div class="topic-label">'+label+(m.upcoming?' · On the agenda':' · Past agenda')+'</div><ul>'+
    entries.map(e=>{
      const t=e.topic;
      return '<li><button data-open="'+m.id+'" data-topic="'+t.key+'">'+
        (t.agenda_item?'<span class="item-number">'+esc(t.agenda_item)+'</span>':'')+
        '<span>'+marked(t.headline,tokens)+'</span>'+icon('arrow')+'</button>'+
        topicSummary(t,tokens)+itemRecording(m,e)+supportingPanel(m,e)+topicPath(m,e)+'</li>';
    }).join('')+'</ul></div>';
}
function card({m,hits,needed},tokens) {
  const timeline=current.mode==='timeline';
  const button='data-open="'+m.id+'"';
  const primary=hits.find(e=>e.type==='agenda' && !/^(?:(?:[A-Z]\d+|\d+\.) )?(?:recognition|proclamation|city council minutes|minutes of|approval of minutes|approve .*minutes|pledge of allegiance|staff emergency|changes\/postponements)/i.test(e.text))||hits[0];
  const featured=displayEntries(hits).filter(e=>e.topic && matchesText(e.topic.search,needed));
  let sample='';
  if (featured.length) {
    sample=cardBriefing(m)+topicList(m,featured,needed);
    const motion=hits.find(e=>e.type==='minutes');
    if (motion && needed.length) sample+=story(m,motion,needed,timeline?390:160)+itemRecording(m,motion);
  } else if (m.upcoming && !m.featured && hits.length>1 && !m.unconfirmed && m.status==='Scheduled') {
    // Earlier snapshots and regional calendars may have passages without briefings.
    sample=hits.slice(0,5).map(e=>story(m,e,needed,205)+contextLink(m,e)).join('');
    if (hits.length>5) sample+='<p>Open the record for '+(hits.length-5)+' more excerpts.</p>';
  } else if (primary) {
    const stage=timeline && needed.length && primary.type==='agenda' &&
      primary.text.match(/\b(first reading|second reading|final reading|public hearing)\b/i);
    if (stage) sample='<span class="stage">Agenda mentions '+esc(stage[0].toLowerCase())+'</span>';
    sample+=story(m,primary,needed,timeline?490:205)+supportingPanel(m,primary)+contextLink(m,primary);
    const motion=hits.find(e=>e.type==='minutes');
    if (primary!==motion && motion && needed.length) sample+=story(m,motion,needed,timeline?390:160)+itemRecording(m,motion);
  } else if (m.upcoming) {
    const note=stageNote(m);
    if (note && (m.agenda || m.agendaUnavailable || m.status==='Canceled')) sample='<p class="story">'+esc(note)+'</p>';
  } else {
    sample='<p class="story">'+(m.status==='Canceled'?'The jurisdiction marked this meeting canceled.':
      m.agenda||m.minutes?'Searchable excerpts are unavailable. Check the linked documents.':'Only the calendar listing is available for this date.')+'</p>';
  }
  const recap=hits.find(e=>e.type==='recap');
  if (recap && needed.length && primary!==recap) sample+=story(m,recap,needed,timeline?390:205);
  const cls=m.upcoming?' class="upcoming-card '+(!sample?'schedule-row ':'')+'status-'+agendaStage(m)+'"':'';
  return '<article'+cls+'><div class="meta"><time datetime="'+m.date+'">'+esc(when(m))+'</time>'+badges(m)+'</div>'+
    '<h3><button '+button+'>'+marked(title(m),tokens)+'</button></h3>'+timing(m)+decisionPath(m)+sample+
    '<div class="bar bottom">'+sources(m)+'<button class="more" '+button+'>'+
    (featured.length && featured.length<m.featured.length?'View all '+m.featured.length+' topics':
      recap && current.member && hits.length>1?'View '+hits.length+' dissents':
      needed.length && hits.length>1 ? 'View '+hits.length+' matches' : 'View record')+
    icon('arrow')+'</button></div></article>';
}
function cityOptions(found) {
  const options=['',...cities.filter(id=>!current.state||areas[id].state===current.state)];
  const html=options.map(c=>'<label><input type="radio" name="city" value="'+esc(c)+'">'+
      esc(areaName(c)||'All jurisdictions')+'<span></span></label>').join('');
  if ($('cities').dataset.options!==html) {
    $('cities').innerHTML=html;
    $('cities').dataset.options=html;
  }
  for (const input of all('input[name=city]')) {
    input.checked=input.value===current.area;
    input.parentElement.querySelector('span').textContent=input.value?found.filter(x=>x.m.area===input.value).length:found.length;
  }
}
function office(person) {
  if (person.area===springsArea && person.appointed) return esc(person.seat)+' · Appointed until the April 2027 election';
  if (person.area===alamosaArea) return esc(person.seat)+' · Expected term end '+esc(person.termEndYear);
  if (person.area===trinidadArea) return esc(person.seat)+' · Term ends at the first meeting in January '+esc(person.termEndYear);
  if (person.area===manitouArea && day(person.termEnd))
    return esc(person.seat)+' · Term ends '+stamp(person.termEnd);
  if ([commissionerArea,chaffeeArea].includes(person.area) && day(person.transition))
    return esc(person.seat)+' · Term change '+stamp(person.transition);
  return person.seat && person.termEndYear ? esc(person.seat)+' · Term ends '+esc(person.termEndYear) : '';
}
function officials(place) {
  let html='<h2 id="heading">Officials and voting records</h2><p>Choose an official to see their seat, recorded votes and sources.</p>';
  for (const area of cities) {
    if (typeof place==='string' && area!==place) continue;
    const county=area===commissionerArea || area===chaffeeArea;
    const ids=county?commissioners(area):Object.keys(people).filter(id=>people[id].area===area)
      .sort((a,b)=>dissentAreas.includes(area) || area===trinidadArea?people[a].order-people[b].order:people[a].name.localeCompare(people[b].name));
    if (!ids.length) continue;
    html+='<h3>'+esc(areaName(area))+(county?' Commissioners':' City Council')+'</h3>';
    if (area===chaffeeArea) html+='<p class="note">Only named votes count. Most county motions record a unanimous result without naming each voter.</p>';
    if (area===trinidadArea) html+='<p class="note">Current seats and selected historical votes. Earlier terms are included where the minutes identify the member. Missing votes do not mean someone was absent.</p>';
    if (area===commissionerArea) html+='<p class="note">Roster checked '+stamp(people[ids[0]].rosterAsOf)+
      '. See Districts 1 and 5 for the January 2027 transition.</p>';
    if (area===springsArea) html+='<p class="note">Only dissents named in the city’s At the Dais recaps appear here. These summaries cover selected actions and cannot show a member’s overall voting pattern.</p>';
    else if (dissentAreas.includes(area)) html+='<p class="note">Named dissents only. The minutes often give just a tally, so these counts cannot show a member’s overall voting pattern.</p>';
    for (const id of ids) {
      const count=meetings.reduce((n,m)=>n+(m.votes?.[id]?.length||0),0);
      const seat=office(people[id]);
      const label=dissentAreas.includes(area)?(count?plural(count,'dissent'):'None indexed'):
        area===trinidadArea && !count?'None indexed':plural(count,'vote');
      html+='<button class="person" data-member="'+esc(id)+'"><b>'+esc(people[id].name)+
        (seat?'<small>'+seat+'</small>':'')+'</b><span>'+label+'</span>'+icon('arrow')+'</button>';
    }
  }
  dialog(html+'<p class="note">Only individually documented votes appear here. Missing votes do not indicate absence or abstention. Always verify the full motion and outcome in the minutes.</p>');
}
function trinidadInfo(person) {
  const latest=meetings.find(m=>m.area===trinidadArea && m.trinidadChecked && m.minutes);
  const phrase=(person.seat==='Mayor'?'Mayor ':'Councilmember ')+person.name.split(' ').at(-1);
  const mentions=meetings.some(m=>m.area===trinidadArea && m.motions.some(([,q])=>q.includes(phrase)));
  return '<p>Trinidad City Council · '+office(person)+'</p>'+
    '<p>Current term began January '+esc(person.termStartYear)+' · Roster checked '+stamp(person.rosterAsOf)+'</p>'+
    '<p>'+link('City directory',person.councilSource)+' · '+
    link(person.termStartYear===2026?'2026 incoming agenda':'2024 oath minutes',person.termSource+'#page=1')+
    (person.earlierSource?' · '+link('2020 oath minutes',person.earlierSource+'#page=1'):'')+'</p>'+
    '<p class="handoff">'+(latest?'The latest Trinidad minutes in Research are from '+stamp(latest.date)+'. ':'')+
    (latest && Number(latest.date.slice(0,4))<person.termStartYear?'This term began after those minutes.':
      (person.earlierSource?'Totals include named votes from earlier service. ':'')+
      'Making or seconding a motion does not establish how someone voted.')+'</p>'+
    '<p>'+(mentions?'<a href="?area='+trinidadArea+'&amp;motions=1&amp;q='+encodeURIComponent('"'+phrase+'"')+
      '">Search mentions of “'+esc(phrase)+'” '+icon('arrow')+'</a> · ':'')+
    '<a href="?area='+trinidadArea+'&amp;agendas=1">Browse Trinidad agendas '+icon('arrow')+'</a></p>';
}
function springsProfile(person,count) {
  const recaps=meetings.filter(m=>m.springsRecap);
  return '<div class="person-card"><div class="bar"><h2>'+esc(person.name)+'</h2><button data-member="">Clear official</button></div>'+
    '<p>Colorado Springs City Council · '+office(person)+'</p>'+
    '<p>'+link('City profile',person.seatSource)+' · '+link('Council directory',person.councilSource)+' · '+
    link(person.appointed?'April 2026 oath':person.termStartYear+' election results',person.termSource)+' · '+
    link('Find your district','https://coloradosprings.gov/CityCouncilDistricts')+'</p>'+
    '<p class="handoff"><b>'+(count?plural(count,'named dissent'):'No named dissents indexed')+'</b>'+
    (recaps.length?' · Coverage from '+stamp(recaps.at(-1).date)+' to '+stamp(recaps[0].date):'')+
    '. We count only members listed as opposed in the city’s '+link('At the Dais recaps',springsIndex)+
    '. These summaries omit many votes. Opposing a delay or hearing date says nothing about support for the proposal itself. Check approved minutes for final action.</p>'+
    '<p>Roster checked '+stamp(person.rosterAsOf)+'. District 2 and all three at-large seats are on the '+
    link('April 6, 2027 ballot','https://coloradosprings.gov/voterinfo')+'. We hold votes after '+stamp(person.voteThrough)+
    ' until we verify the new roster.</p></div>';
}
function alamosaProfile(person,count) {
  const last=person.name.split(' ').at(-1);
  const phrase=last==='Vigil'?person.name:last;
  const search='?area='+alamosaArea+'&amp;motions=1&amp;q='+encodeURIComponent('"'+phrase+'"');
  const minutes=meetings.filter(m=>m.area===alamosaArea && m.minutes && m.signedMinutes && !m.minutesDraft);
  const roll=minutes.find(m=>m.date==='2026-09-02');
  const mentioned=minutes.some(m=>m.motions.some(([,q])=>q.includes(phrase)));
  return '<div class="person-card"><div class="bar"><h2>'+esc(person.name)+'</h2><button data-member="">Clear official</button></div>'+
    '<p>Alamosa City Council · '+office(person)+'</p>'+
    '<p>'+link('City profile and committees',person.seatSource)+' · '+link('Council directory',person.councilSource)+
    ' · '+link(person.termStartYear+' oath agenda',person.termSource)+
    (roll?' · '+link('Sep 2 roll call',roll.minutes+'#page=1'):'')+'</p>'+
    '<p class="handoff"><b>'+(count?plural(count,'named dissent'):'No named dissents indexed')+'</b> · '+
    'Only a No vote explicitly attributed to a member in signed minutes counts. A unanimous result or a motion someone made or seconded cannot establish their individual vote.</p>'+
    '<p>Roster checked '+stamp(person.rosterAsOf)+'. Term years follow the regular four-year cycle. We check regular meetings from '+
    stamp(person.voteFrom)+' through '+stamp(person.voteThrough)+' before the next roster review.</p>'+
    '<p>'+(mentioned?'<a href="'+search+'">Search motion mentions of “'+esc(phrase)+'” '+icon('arrow')+'</a> · ':'')+
    '<a href="?area='+alamosaArea+'&amp;minutes=1">Browse signed minutes '+icon('arrow')+'</a></p></div>';
}
function manitouProfile(person,count) {
  const search='?area='+manitouArea+'&amp;motions=1&amp;q='+encodeURIComponent(person.name.split(' ').at(-1));
  return '<div class="person-card"><div class="bar"><h2>'+esc(person.name)+'</h2><button data-member="">Clear official</button></div>'+
    '<p>Manitou Springs City Council · '+office(person)+'</p>'+
    '<p>'+link('City directory',person.councilSource)+' · '+link('Oath of office, p. 3',person.oathSource+'#page=3')+'</p>'+
    '<p class="handoff"><b>'+(count?plural(count,'named dissent'):'No named dissents indexed')+'</b> · '+
    'The minutes often give only a tally. A missing name tells us nothing about how someone voted. '+
    'A dissent on a motion to postpone, for example, tells us only how that member voted on the delay.</p>'+
    '<p>Roster checked '+stamp(person.rosterAsOf)+'. We check minutes for meetings from '+stamp(person.voteFrom)+
    ' through '+stamp(person.voteThrough)+'. Later meetings require a new roster check.</p>'+
    '<p><a href="'+search+'">Search motion excerpts for “'+esc(person.name.split(' ').at(-1))+'” '+icon('arrow')+'</a>'+
    ' · Includes mentions such as making or seconding a motion.</p></div>';
}
function chaffeeInfo(person) {
  const surname=person.name.split(' ').at(-1);
  const search='?area='+chaffeeArea+'&amp;motions=1&amp;q='+encodeURIComponent('"Commissioner '+surname+'"');
  const other=meetings.filter(m=>m.area===chaffeeArea && m.votes &&
    m.chaffeeRollCalls.items.some(item=>item.choices[person.district-1]==='X'));
  return '<p>Chaffee County Commissioner · '+esc(person.seat)+' · Elected countywide</p>'+
    '<p>Regular term began '+stamp(person.termStart)+' · Next term starts '+stamp(person.transition)+'</p>'+
    '<p>'+link('County directory',person.directory)+' · '+link('Organizational meeting',person.termSource)+'</p>'+
    (person.electionSource?'<p class="handoff">P. T. Wood won reelection for District 3. '+link('Official results',person.electionSource)+'</p>':'')+
    '<p>Roster checked '+stamp(person.rosterAsOf)+'. Meetings after '+stamp(person.voteThrough)+' require a new roster check.</p>'+
    '<p><a href="'+search+'">Search mentions of “Commissioner '+esc(surname)+'” '+icon('arrow')+'</a>'+
    ' · Includes making or seconding a motion.</p>'+
    (other.length?'<p class="handoff"><b>Did not vote</b> · '+other.map(m=>'<a href="?area='+chaffeeArea+
      '&amp;q=did%20not%20vote&amp;record='+m.id+'">'+stamp(m.date)+'</a>').join(', ')+'. Excluded from vote totals.</p>':'');
}
function commissionerInfo(person) {
  if (person.area===chaffeeArea) return chaffeeInfo(person);
  const result='https://epc-assets.elpasoco.com/wp-content/uploads/sites/5/Final-Official-2026-General-Results.pdf#page=8';
  const clerk='https://clerkandrecorder.elpasoco.com/final-official-results-for-2026-general-election/';
  return '<p>El Paso County Commissioner · '+esc(person.seat)+'</p>'+
    '<p>Sworn in '+stamp(person.sworn)+' · Next regular term starts '+stamp(person.transition)+'</p>'+
    '<p>'+link('District profile',person.districtSource)+' · '+link('County directory','https://www.elpasoco.com/elected-officials/')+'</p>'+
    (person.elected?'<p class="handoff"><b>2026 election</b> · '+esc(person.elected)+' won this seat. '+
      link('County clerk',clerk)+' · '+link('Results PDF, p. 8',result)+'</p>':'')+
    '<p>Roster checked '+stamp(person.rosterAsOf)+'. For meetings after '+stamp(person.voteThrough)+
    ', names require a new roster check. Earlier votes stay with the commissioner who cast them.</p>';
}
function profile() {
  const {member,choice}=current;
  if (!member) { $('profile').innerHTML=''; return; }
  const person=people[member];
  const rows=meetings.filter(m=>m.votes?.[member]);
  if (dissentAreas.includes(person.area)) {
    const renderProfile=person.area===springsArea?springsProfile:person.area===alamosaArea?alamosaProfile:manitouProfile;
    $('profile').innerHTML=renderProfile(person,rows.reduce((n,m)=>n+m.votes[member].length,0));
    return;
  }
  const county=person.area===commissionerArea || person.area===chaffeeArea;
  const trinidad=person.area===trinidadArea;
  if (!rows.length && !county && !trinidad) {
    $('profile').innerHTML='<p class="note">No verified votes are available for this official. <button data-member="">Clear official</button></p>';
    return;
  }
  const votes=rows.flatMap(m=>m.votes[member]);
  const buttons=['','Yes','No'].map(value=>'<button data-choice="'+value+'" aria-pressed="'+(choice===value)+'">'+
    (value||'All')+' · '+votes.filter(([,v])=>!value||v===value).length+'</button>').join('');
  const example=!current.q && matches.flatMap(row=>row.hits)
    .map(e=>e.issue && issueIndex.get(person.area+'/'+e.issue)).find(item=>item?.guide?.indexedVotes);
  const supplemental=!current.q && !choice && !current.from && !current.to && current.period==='history' &&
    [...issueIndex.values()].find(item=>!item.guide?.indexedVotes && item.guide?.members.includes(member));
  $('profile').innerHTML='<div class="person-card"><div class="bar"><h2>'+esc(person.name)+'</h2><button data-member="">Clear official</button></div>'+
    (trinidad?trinidadInfo(person):county?commissionerInfo(person):'<p>'+esc(areaName(person.area))+' City Council'+(office(person)?' · '+office(person):'')+'</p>')+
    (person.councilSource && !trinidad?'<p>'+link('City directory',person.councilSource)+
      (day(person.attendanceDay) && person.attendanceSource?' · '+
        link('Attendance on '+stamp(person.attendanceDay),person.attendanceSource+'#page=1'):'')+'</p>':'')+
    (rows.length?'<p>Recorded votes · '+stamp(rows.at(-1).date)+' – '+stamp(rows[0].date)+'</p>'+
    '<div class="switch" role="group" aria-label="Recorded vote">'+buttons+'</div>':trinidad?'<p>No named votes indexed for this member.</p>':'<p>No verified votes available for this official.</p>')+
    (trinidad?(rows.length?'<p>Only named choices count. For a named dissent, the majority stays unassigned.</p>':''):
    person.area===chaffeeArea?'<p>Only explicit Yes and No votes count. Most minutes report a unanimous result without naming voters. These totals cannot show an overall voting pattern.</p>':
    county?'<p>Totals include only named Yes and No votes on indexed motions. Open a meeting and expand Commissioner votes to check all five names, including absences and abstentions. A Yes on a motion to deny supports denial.</p>':
    '<p>Totals cover all indexed roll calls for this official. Search within the motions below. A vote on an amendment may differ from the final decision.</p>')+
    (!county && !trinidad && person.voteThrough?'<p>For 2027 meetings through '+esc(stamp(person.voteThrough))+
      ', we match each named vote to the attendance list. Later meetings require a new roster check.</p>':'')+
    profileDecisions(member,choice)+
    (example?guideProfile(example,member,'Explore both votes on '+example.name+' · '+example.guide.title):'')+
    (supplemental?'<div>'+issueLink(supplemental.area,supplemental.slug,
      'Also reviewed · '+supplemental.guide.title+' (outside these totals)','votes')+'</div>':'')+'</div>';
}
function featuredSummary(s,rows) {
  if (s.mode!=='list' || s.member || s.q) return '';
  const count=rows.reduce((n,{m})=>n+(m.featured?.length||0),0);
  if (!count && !s.featured && (s.period!=='upcoming' || !rows.length)) return '';
  const text=count?plural(count,'featured agenda topic'):'No featured topics in this selection';
  let action;
  if (s.featured) {
    action='<button data-toggle-featured>Clear topic filter '+icon('x-icon')+'</button>';
  } else if (count) {
    action='<button data-toggle-featured>Show featured meetings '+icon('arrow')+'</button>';
  } else {
    const history=meetings.some(m=>!m.upcoming && m.featured && (!s.area || s.area===m.area));
    action=history?'<a href="?featured=1'+(s.area?'&amp;area='+encodeURIComponent(s.area):'')+'">Browse past topics '+icon('arrow')+'</a>':'';
    return '<div class="topic-summary quiet-schedule"><b>No featured topics yet</b>'+action+'</div>';
  }
  return '<div class="topic-summary"><div><b>'+text+'</b><small>'+
    (count?'See what’s proposed and why it matters. Check the minutes for outcomes.':
    'A calendar entry or draft can appear before a briefing is ready.')+'</small></div>'+action+'</div>';
}
function render() {
  current=read();
  const s=current, tokens=terms(s.q);
  const decisions=s.mode==='decisions' && !s.issue;
  const briefing=s.mode==='briefing';
  const documents=s.mode==='documents';
  const coverage=s.mode==='coverage', upcoming=s.period==='upcoming';
  $('coverage-view').hidden=!coverage;
  $('coverage').setAttribute('aria-current',coverage?'page':'false');
  $('upcoming-link').setAttribute('aria-current',upcoming?'page':'false');
  $('documents-view').hidden=!documents;
  $('explorer').hidden=!!s.issue || decisions || briefing || documents || coverage;
  $('briefing-view').hidden=!briefing;
  document.querySelector('.brief-tab').setAttribute('aria-current',briefing?'page':'false');
  $('decision-view').hidden=!decisions;
  $('issue-view').hidden=!s.issue;
  const warning=$('freshness');
  $('main-results').prepend(warning,$('alert-banner'));
  if (coverage) {
    if ($('detail').open) $('detail').close();
    for (const id of ['decision-view','issue-view','briefing-view','documents-view']) $(id).replaceChildren();
    if (s.places) renderPlaces(s);
    else if (s.videos) renderRecordings(s);
    else renderCoverage(s.tools,s.gaps);
    $('coverage-view').querySelector('.coverage-body').prepend(warning);
    return;
  }
  $('coverage-view').replaceChildren();
  if (documents) {
    if ($('detail').open) $('detail').close();
    for (const id of ['decision-view','issue-view','briefing-view']) $(id).replaceChildren();
    renderDocuments(s.area);
    $('documents-view').prepend(warning);
    return;
  }
  $('documents-view').replaceChildren();
  if (briefing) {
    $('issue-view').replaceChildren();
    $('decision-view').replaceChildren();
    if ($('detail').open) $('detail').close();
    renderBriefing();
    return;
  }
  $('briefing-view').replaceChildren();
  if (decisions) {
    $('issue-view').replaceChildren();
    renderDecisions(s,tokens);
    return;
  }
  $('decision-view').replaceChildren();
  if (s.issue) {
    renderIssue(s);
    ($('issue-warning')||$('issue-view')).prepend(warning);
    const record=meetings.find(m=>m.id===s.record && m.area===s.area);
    if (record) showRecord(record,[]);
    else if ($('detail').open) $('detail').close();
    return;
  }
  $('issue-view').replaceChildren();
  $('explorer').classList.toggle('upcoming-explorer',upcoming);
  $('explore-title').textContent=upcoming?'Upcoming meetings':'Explore public meetings';
  $('intro').textContent=upcoming?'Compare agenda status and local meeting times.':
    'Search agendas, follow local issues and check recorded votes.';
  $('stage-sort').hidden=!upcoming || s.mode==='timeline';
  $('query').value=s.q;
  $('query').setAttribute('aria-label',upcoming?'Search upcoming meetings':'Search the meeting archive');
  $('query').placeholder=upcoming?'Topic, city or date…':'Search a topic, person, project or ordinance…';
  if (upcoming) refreshPastLink();
  for (const key of ['from','to','sort','period','state']) $(key).value=s[key];
  for (const key of ['agendas','minutes','motions','featured']) $(key).checked=!!s[key];
  for (const btn of all('[data-mode]')) btn.setAttribute('aria-pressed',String(btn.dataset.mode===s.mode));
  const scope={...s,area:'',stage:''};
  const found=meetings.map(m=>search(m,tokens,scope)).filter(Boolean);
  const filtered=s.stage?found.filter(x=>agendaStage(x.m)===s.stage):found;
  cityOptions(filtered);
  const inArea=x=>!s.area || x.m.area===s.area;
  renderStages(s,found.filter(inArea));
  matches=filtered.filter(inArea);
  profile();
  const first=matches.at(-1)?.m.date, last=matches[0]?.m.date;
  if (s.sort==='stage') matches.sort(stageOrder);
  else if (s.sort==='asc') matches.reverse();
  const n=matches.length, total=Math.max(1,Math.ceil(n/perPage)), timeline=s.mode==='timeline';
  s.page=Math.min(s.page,total);
  const slice=matches.slice((s.page-1)*perPage,s.page*perPage);
  const trinidadEmpty=!n && people[s.member]?.area===trinidadArea && !upcoming && !(s.from && s.to && s.from>s.to);
  $('count').textContent=trinidadEmpty?'Named votes':plural(n,'meeting');
  const dissentOnly=dissentAreas.includes(people[s.member]?.area);
  $('description').textContent=s.q?'Results for “'+s.q+'”':n?stamp(first)+(first===last?'':' – '+stamp(last)):
    trinidadEmpty?'Trinidad City Council':dissentOnly?'No matching dissents':'No records in this range';
  $('context').innerHTML=timeline && n?'<p class="note">'+(tokens.length?
    'This timeline groups mentions by meeting date. Check the original documents to confirm that items concern the same case. A motion may cover only one step.':
    'Search for a project, topic or ordinance number to narrow this timeline.')+'</p>':'';
  $('context').insertAdjacentHTML('beforeend',featuredSummary(s,matches)+relatedDecisions(s,tokens));
  if (!upcoming && s.area===trinidadArea && !s.member) {
    const latest=meetings.find(m=>m.area===s.area && m.trinidadChecked && m.minutes);
    $('context').insertAdjacentHTML('beforeend','<p class="note">'+
      (latest?'The latest Trinidad minutes in Research are from '+esc(stamp(latest.date))+'. ':'')+
      'Some meetings have only an agenda. For missing minutes, check with the '+trinidadClerk()+'.</p>');
  }
  $('results').className=timeline && n?'chronology':'';
  $('results').innerHTML=n?slice.map(x=>card(x,tokens)).join(''):
    upcoming && !(s.from && s.to && s.from>s.to)?emptySchedule(s):
    trinidadEmpty?
      '<div class="empty"><h3>Check the official record</h3><p>For missing minutes, contact the '+trinidadClerk()+
      '. Some minutes list only a council result.</p>'+
      '<a href="?area='+trinidadArea+'&amp;minutes=1">Browse Trinidad minutes '+icon('arrow')+'</a></div>':
    people[s.member]?.area===springsArea && !(s.from && s.to && s.from>s.to)?
      '<div class="empty"><h3>No named dissents in this selection</h3><p>Try a wider search or read the '+link('city recaps',springsIndex)+'. The summaries cover selected actions only.</p></div>':
    dissentOnly && !(s.from && s.to && s.from>s.to)?
      '<div class="empty"><h3>No named dissents in this selection</h3><p>Check motion excerpts and the original minutes for other activity.</p>'+
      '<a href="?area='+people[s.member].area+'&amp;minutes=1">Browse '+esc(areaName(people[s.member].area))+' minutes '+icon('arrow')+'</a></div>':
    '<div class="empty"><h3>'+(s.from && s.to && s.from>s.to?'Check the date range':'No matching meetings')+
    '</h3><p>'+(s.from && s.to && s.from>s.to?'Choose a start date before the end date.':
    'Try fewer words or a wider date range. Some documents have no searchable text.')+'</p><button data-reset>Clear all filters</button></div>';
  $('position').textContent='Page '+s.page+' of '+total;
  $('prev').disabled=s.page===1; $('next').disabled=s.page===total;
  document.querySelector('.pages').hidden=n<=perPage;
  document.title=(s.q?s.q+' · ':'')+(upcoming?'Upcoming meetings · ':'')+(timeline?'Timeline · ':'')+'MeetingWatch Research';
  const record=meetings.find(m=>m.id===s.record);
  if (record) showRecord(record,tokens);
  else if ($('detail').open) $('detail').close();
}
function dialog(html,canCopy=false) {
  $('copy-record').hidden=!canCopy;
  $('content').innerHTML=html;
  if (!$('detail').open) $('detail').showModal();
  $('detail').scrollTop=0;
}
function showRecord(m,tokens) {
  const matched=search(m,tokens);
  const displayed=displayEntries(m.entries);
  const selected=current.topic?displayed.find(e=>e.topic?.key===current.topic):
    current.item && (displayed.find(e=>e.item===current.item || filesFor(m,e)?.label===current.item) ||
      (m.area===commissionerArea && displayed.find(e=>e.type==='minutes' && e.text.startsWith(current.item+'. '))));
  const filtered=matched && (matched.needed.length||current.member||current.issue);
  const active=selected?[selected]:filtered?displayed.filter(e=>matched.hits.includes(e.original||e) &&
    (!e.topic || matchesText(e.topic.search,matched.needed))):[];
  const entries=active.concat(displayed.filter(e=>!active.includes(e)));
  let html='<time>'+esc(when(m))+'</time><h2 id="heading">'+esc(title(m))+'</h2>'+timing(m)+badges(m)+sources(m);
  html+=recordingIndex(recordingFor(m))+decisionPath(m);
  if (m.agenda && m.source && !m.unconfirmed && m.minutes!==m.source+'#minutes') html+='<div class="source-links">'+link('Official source',m.source)+'</div>';
  if (m.upcoming && stageNote(m)) html+='<p class="note">'+esc(stageNote(m))+'</p>';
  else if (m.unconfirmed || m.status==='Canceled') html+='<p class="note">'+(m.unconfirmed?'The schedule could not be reconfirmed.':'The meeting was marked canceled.')+'</p>';
  if (m.archived) html+='<p>Agenda excerpts come from an archived MyTown agenda.</p>';
  html+=cardBriefing(m);
  if (current.topic && !selected) html+='<p class="note">The linked topic is unavailable in this copy. Check the meeting documents for updates.</p>';
  if (current.item && !selected) html+='<p class="note">This agenda item could not be identified. Check the original agenda.</p>';
  if (awaitingMinutes(m)) html+='<p class="note pending-outcome">Awaiting published minutes. '+
    '<a href="?view=decisions&amp;date='+m.date+'">Follow decisions for this meeting'+icon('arrow')+'</a></p>';
  if (!entries.length) {
    if (!m.upcoming) html+='<p class="note">This record has no searchable excerpts. Check the official source for details.</p>';
  }
  else if (m.upcoming && m.featured) html+='<p class="note">These are agenda proposals. Check the minutes after the meeting to see what happened.</p>';
  else if (verifiedDecisions(m).length) html+='<p class="note">Only exact matches show a result. An item without a verified outcome may still have been decided.</p>';
  else if (m.springsRecap) html+='<p class="note">At the Dais is a city summary. Only explicit dissents count. Check approved minutes for the full vote and final outcome.</p>';
  else if (!awaitingMinutes(m)) html+='<p class="note">Agendas describe proposals. Motion excerpts may cover procedural votes, amendments or several items together. Verify the surrounding text and final outcome in the original minutes.</p>';
  if (m.minutes && !m.motions.length) html+='<p>Minutes are linked. No motion excerpts are available for this record.</p>';
  if (m.minutesDraft) html+='<p class="note">These minutes are marked as a draft. Individual votes are withheld.</p>';
  else if (m.date>='2027-01-01' && m.motions.length && !m.votes &&
      ['co-city-salida','co-city-pueblo'].includes(m.area)) {
    html+='<p class="note">We couldn’t verify individual votes for this meeting. Open the minutes for the recorded result.</p>';
  }
  if (!m.upcoming && m.area===alamosaArea && !m.minutes && m.status==='Scheduled') {
    html+='<p class="note">No matching signed minutes in Research. Open the '+link('city meeting page',m.source)+
      ' and look for Minutes. The city may still label the PDF as a draft. We withhold votes from drafts.</p>';
  }
  if (m.trinidadChecked && m.minutes) {
    html+='<p class="note">Trinidad lists this PDF as minutes. MeetingWatch hasn’t verified formal approval. '+
      'Last checked '+esc(stamp(m.trinidadChecked))+'.</p>';
  } else if (!m.upcoming && m.area==='co-city-trinidad' && !m.minutes && m.status==='Scheduled') {
    html+='<p class="note">We haven’t found matching minutes. An agenda item to approve minutes doesn’t tell us how the council voted. '+
      'Check with the '+trinidadClerk()+' or see the '+link('records request instructions',
        'https://www.trinidad.co.gov/services/city_clerk/request_for_records.php')+'.</p>';
  }
  if (m.countySession && m.minutes) {
    html+='<p class="note">Open County minutes and choose <strong>Show minutes</strong> if the agenda appears. '+
      'These are the county’s item results. MeetingWatch hasn’t verified approval of the written minutes. '+
      'Last checked '+esc(stamp(m.countyChecked))+'.</p>';
  }
  if (!m.upcoming && m.area==='co-county-el-paso-county' && !m.minutes && m.status==='Scheduled') {
    html+='<p class="note">Looking for minutes? Open '+countyMinutesSearch()+
      ', check Minutes and search for “Commissioners” around '+esc(stamp(m.date))+
      '. Check the meeting type before using a result.</p>';
  }
  if (active.length && !selected) html+='<h3>Matching excerpts ('+active.length+')</h3>';
  entries.forEach((e,i)=>{
    if (active.length && i===active.length) html+='<h3>Other excerpts from this meeting</h3>';
    const vote=e.type==='minutes';
    const ref=e.text.match(/\b(?:ordinance|resolution)\s+(?:no\.?\s*)?\d{4}-\d{1,5}\b/i) ||
      (m.area==='co-city-manitou-springs' && e.text.match(/\bOrdinance No\. \d{4}\b/i));
    const t=e.topic;
    const caption=(chaffeeCall(m,e)||trinidadCall(m,e))?.title;
    html+='<div class="excerpt '+e.type+'"><div class="bar"><strong>'+(e.type==='recap'?recapLabel(m,e):
      vote?'Minutes'+(countyResult(m,e)||' · motion')+voteLabel(m,e):'Agenda · proposal'+(t?.agenda_item?' · '+esc(t.agenda_item):''))+'</strong>'+
      (e.item?(e===selected?'<b>Item '+esc(e.item)+'</b>':
        '<a class="item-link" href="'+esc(proposalUrl(m,e.item))+'">Item '+esc(e.item)+icon('arrow')+'</a>'):'')+
      (ref?'<button data-trace="'+esc(ref[0])+'">Trace '+esc(ref[0])+' '+icon('arrow')+'</button>':'')+'</div>'+
      (t?'<h4>'+marked(t.headline,tokens)+'</h4>'+topicSummary(t,tokens,true)+
        (t.shared?'<p class="note">Several topics cite this same passage. Check the full agenda for the details of this item.</p>':'')+
        '<div class="topic-label">Agenda excerpt</div>':'')+
      (caption?'<h4>'+marked(caption,tokens)+'</h4>':'')+
      marked(e.text,tokens)+countyVoteLink(m,e)+(vote && e.page && m.minutes?'<span class="page-link">'+link('PDF p. '+e.page,m.minutes+'#page='+e.page)+'</span>':'')+
      dissentLinks(m,e)+chaffeePanel(m,e)+trinidadPanel(m,e)+
      (t?.page && m.agenda?'<span class="page-link">'+link('Agenda p. '+t.page,m.agenda.split('#')[0]+'#page='+t.page)+'</span>':'')+
      '<div>'+contextLink(m,e,true)+'</div>'+supportingPanel(m,e,true);
    if (t && !e.issue) html+='<form class="mentions" data-area="'+esc(m.area)+'">'+
      '<label>Find mentions in '+esc(areaName(m.area))+'<input type="search" required maxlength="160" '+
      'placeholder="Keyword or phrase" value="'+esc(suggestedPhrase(e))+'"></label>'+
      '<button>Search timeline '+icon('arrow')+'</button>'+
      '<small>Check each match before connecting events. Use Save search on the timeline to follow updates in this browser. Desktop alerts require Research to stay open.</small></form>';
    html+='</div>';
  });
  dialog(html,true);
}
function jump() {
  if (current.mode==='decisions') {
    $('decision-results').scrollIntoView({block:'start'});
    return;
  }
  if (current.issue) {
    const topic=document.querySelector('.guide details[open]');
    if (topic && topic.getBoundingClientRect().bottom>innerHeight) topic.scrollIntoView({block:'start'});
    else window.scrollTo(0,0);
    return;
  }
  $('main-results').scrollIntoView({block:'start'});
}
function toggleFilters(open) {
  $('filters').classList.toggle('open',open);
  $('mobile').setAttribute('aria-expanded',String(open));
}
function dismiss() {
  if (current.record || new URL(location.href).searchParams.has('card')) update({page:current.page},false);
  else $('detail').close();
}
function findMentions(area,q) {
  if (!q.trim()) return;
  reset({q:q.trim(),area,period:'all',mode:'timeline',sort:'asc'});
  window.scrollTo(0,0);
}
function refreshPastLink() {
  const past=new URLSearchParams({period:'history'});
  const q=$('query').value.trim();
  if (q) past.set('q',q);
  for (const key of ['area','state']) if (current[key]) past.set(key,current[key]);
  $('past-link').href='?'+past;
}
function clearFilters() {
  reset(current.period==='upcoming'?{period:'upcoming',sort:'stage'}:{});
}
function bind() {
  $('content').addEventListener('submit',e=>{
    if (!e.target.matches('.mentions')) return;
    e.preventDefault();
    findMentions(e.target.dataset.area,e.target.querySelector('input').value);
  });
  $('finder').onsubmit=e=>{
    e.preventDefault();
    update({q:$('query').value.trim()});
  };
  $('query').oninput=()=>{
    if (!$('query').value && current.q) update({q:''});
    else if (current.period==='upcoming') refreshPastLink();
  };
  $('filters').onchange=e=>{
    const el=e.target;
    const q=$('query').value.trim();
    if (el.name==='city') update({area:el.value,q,member:'',choice:''});
    else if (el.id==='state') update({state:el.value,area:'',q,member:'',choice:''});
    else if (el.id==='period') update({period:el.value,sort:defaultSort({...current,period:el.value}),q});
    else update({[el.id]:el.type==='checkbox'?el.checked:el.value,q});
  };
  $('sort').onchange=()=>update({sort:$('sort').value});
  $('mobile').onclick=()=>toggleFilters(!$('filters').classList.contains('open'));
  $('apply').onclick=()=>{toggleFilters(false);jump();};
  $('reset').onclick=clearFilters;
  $('officials').onclick=officials;
  $('next').onclick=()=>{update({page:current.page+1});jump();};
  $('prev').onclick=()=>{update({page:current.page-1});jump();};
  $('close').onclick=dismiss;
  $('detail').oncancel=e=>{e.preventDefault();dismiss();};
  $('detail').onclick=e=>{if(e.target===$('detail') && e.clientX<$('detail').getBoundingClientRect().left) dismiss();};
  document.addEventListener('click',async e=>{
    const btn=e.target.closest('button');
    if (!btn) return;
    const d=btn.dataset;
    if ('saveUpcoming' in d) saveDialog();
    if ('toggleFeatured' in d) update({featured:!current.featured});
    if (d.mode && d.mode!==current.mode) update({mode:d.mode,sort:defaultSort({...current,mode:d.mode}),q:$('query').value.trim()});
    if ('member' in d) {
      if (d.member) reset({member:d.member,area:people[d.member].area,
        ...(d.motion?{q:d.motion,mode:'timeline',sort:'asc'}:{})});
      else update({member:'',choice:''});
      jump();
    }
    if ('choice' in d) update({choice:d.choice});
    if (d.term) reset({q:d.term,area:legacyCity(d.city),mode:'timeline',sort:'asc'});
    if ('reset' in d) clearFilters();
    if (d.open) update({record:d.open,topic:d.topic||'',decision:d.decision||'',page:current.page});
    if (d.mentions) findMentions(d.area,d.mentions);
    if (d.trace) {
      const m=meetings.find(x=>x.id===current.record);
      reset({q:d.trace,area:m.area,period:m.upcoming?'all':'history',mode:'timeline',sort:'asc'});
      window.scrollTo(0,0);
    }
    if (btn.classList.contains('copy')) {
      try {
        await navigator.clipboard.writeText(location.href);
        if (btn.dataset.copied) return;
        btn.dataset.copied='yes';
        const saved=btn.innerHTML;
        btn.textContent='Copied!';
        setTimeout(()=>{btn.innerHTML=saved;delete btn.dataset.copied;},1600);
      } catch { window.prompt('Copy this link',location.href); }
    }
  });
  window.addEventListener('popstate',render);
}

const archiveURL='https://raw.githubusercontent.com/jysc-curator/MeetingWatch/codex/meetingwatch-archive/research.json';
function showFreshness(backup) {
  const checked=new Date(indexedAt).toLocaleString('en-US',{dateStyle:'medium',timeStyle:'short'});
  $('asof').textContent='· Feed updated '+checked+' (your time)';
  const warning=$('freshness');
  if (warning) {
    warning.hidden=!backup;
    warning.textContent=backup?'The latest archive is unavailable. Showing the saved copy from '+checked+' (your time). Check official calendars for changes.':'';
  }
}
async function loadIndex() {
  // Pages builds before the archive job. Its bundled index can be one cycle older.
  for (const path of [archiveURL,'records.json']) {
    try {
      const response=await fetch(path,{cache:'no-cache',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(12000)});
      if (!response.ok) continue;
      const payload=await response.json();
      if (payload.schema!==1 || !payload.meetings?.length || !payload.areas || !day(payload.asOf)) continue;
      const version=Date.parse(payload.indexedAt||payload.asOf);
      if (!Number.isFinite(version)) continue;
      if (loaded && version<indexedAt) continue;
      if (loaded && version===indexedAt && asOf===payload.asOf) {
        showFreshness(path!==archiveURL);
        return true;
      }
      const rows=[...payload.upcoming,...payload.meetings];
      if (!rows.every(m=>day(m.date) && /^[0-9a-f]{16}$/.test(m.id) &&
          Object.hasOwn(payload.areas,m.area) && Array.isArray(m.agendaItems) && Array.isArray(m.motions))) continue;
      areas=payload.areas;
      cities=Object.keys(areas).sort((a,b)=>areas[a].city.localeCompare(areas[b].city));
      states=[...new Set(cities.map(id=>areas[id].state))].sort();
      people=payload.people||{};
      meetings=rows.map((m,i)=>makeIndex(m,i<payload.upcoming.length)).sort((a,b)=>b.date.localeCompare(a.date));
      issueIndex=buildIssues(meetings);
      const spending=issueIndex.get('co-city-pueblo/project-26-020')?.guide;
      $('spending-example').textContent=spending?'Pueblo sewer costs explained':'Pueblo sewer project';
      $('spending-example').dataset.guide=spending?.topics.some(t=>t.id==='cost')?'cost':'';
      $('zoning-example').hidden=!issueIndex.get('co-city-salida/ordinance-2026-18')?.guide?.topics.some(t=>t.id==='map');
      $('housing-example').hidden=!issueIndex.get('co-city-salida/ordinance-2026-28')?.guide;
      $('energy-example').textContent=issueIndex.get('co-city-salida/ordinance-2026-23')?.guide?
        'Salida energy code explained':'Salida energy code';
      indexedAt=version;
      coverageReport=payload.monitor;
      asOf=payload.asOf;
      $('state-filter').hidden=states.length<2;
      $('state').innerHTML='<option value="">All states</option>'+states.map(st=>'<option>'+esc(st)+'</option>').join('');
      showFreshness(path!==archiveURL);
      loaded=true;
      return true;
    } catch { /* The published bundle can be one archive update behind. */ }
  }
  if (loaded) showFreshness(true);
  return false;
}
// A card can publish before its Research snapshot. Only resolve an exact,
// unique match. Keep the original filters in this browser history entry.
function cardOrigin() {
  const url=new URL(location.href);
  const key=url.searchParams.get('card');
  if (key!==null) {
    const filters=new URLSearchParams(url.hash.slice(1));
    const back=new URLSearchParams();
    if (['history','upcoming'].includes(filters.get('view'))) back.set('view',filters.get('view'));
    for (const name of ['city','q','showRoutine']) {
      if (filters.has(name)) back.set(name,filters.get(name));
    }
    url.hash='';
    url.search='';
    url.searchParams.set('card',key);
    if (back.has('view')) history.replaceState({card:{key,filters:back.toString()}},'',url);
    else history.replaceState(history.state,'',url);
  }
  const from=history.state?.card;
  if (from) {
    // Always construct the destination locally. No arbitrary return URLs.
    const home=new URL('../',location.href);
    home.search=from.filters;
    if (/^[0-9a-f]{24}$/.test(from.key)) home.hash='card-'+from.key;
    $('cards').href=home.href;
    $('back-card').href=home.href;
    $('back-card').hidden=false;
    $('dialog-brand').hidden=true;
  }
  return key;
}
function openCard(key) {
  const matches=/^[0-9a-f]{24}$/.test(key)?meetings.filter(m=>m.cardKey===key):[];
  const [m]=matches;
  if (matches.length===1 && meetings.filter(row=>row.id===m.id).length===1) {
    const url=new URL(location.href);
    url.search=new URLSearchParams({period:m.upcoming?'upcoming':'all',area:m.area,record:m.id});
    history.replaceState(history.state,'',url);
    return true;
  }
  return false;
}
// A navigation hint only. This page has no access to the Firebase session.
function readerShortcut() {
  const arrived = location.hash === '#reader-tools';
  let show = arrived;
  if (arrived) history.replaceState(history.state, '', location.pathname + location.search);
  try {
    if (arrived) sessionStorage.setItem('mw.readerShortcut', '1');
    else show = sessionStorage.getItem('mw.readerShortcut') === '1';
  } catch { /* The initial shortcut still works with storage disabled. */ }
  if (show) {
    $('reader-settings').hidden = false;
    document.querySelector('header .badge').hidden = true;
  }
}

async function init() {
  readerShortcut();
  const key=cardOrigin();
  if (!await loadIndex()) {
    if (new URL(location.href).searchParams.get('view')==='places') {
      for (const button of all('header nav button')) button.hidden=true;
      window.addEventListener('popstate',render);
      render();
      return;
    }
    $('count').textContent='Archive unavailable';
    $('results').innerHTML='<p class="note">The archive could not load. <a href="">Retry</a> or <a id="live-cards" href="../">return to meeting cards</a>.</p>';
    $('live-cards').href=$('cards').href;
    return;
  }
  bind();
  bindIssues();
  bindWatches();
  const pending=key!==null && !openCard(key);
  render();
  if (pending) {
    dialog('<h2 id="heading">This card has no exact match yet</h2>'+
      '<p>The archive may still be updating, or the meeting details may have changed. Check the official links on the meeting card.</p>'+
      '<p><a href="">Try again</a> · <a href="'+esc($('cards').href)+'">Return to meeting cards</a></p>');
  }
  if (current.gaps && location.hash.startsWith('#source-')) $(location.hash.slice(1))?.scrollIntoView();
  if (!current.record && (current.guide || (location.hash==='#profile' && current.member))) jump();
}
// The offline guide checker also imports the evidence and indexing functions.
if (typeof document!=='undefined') init();
