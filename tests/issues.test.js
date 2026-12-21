'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

// Load the same deferred scripts as the static page, blocking network access.
function setup() {
  const env=vm.createContext({fetch:()=>new Promise(()=>{}),AbortSignal,URL});
  for (const file of ['explainers','housing','zoning','spending','issues','watchlist','county-decisions','salida-decisions','decisions','documents','briefing','recordings','places-map','places','coverage','research']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname,'../research',file+'.js'),'utf8'),env);
  }
  return env;
}
const salida='co-city-salida';
const chaffee='co-county-chaffee-county';
const pueblo='co-city-pueblo';
const ref=setup().issueReference;

function salidaFixture() {
  const e=setup(), id='0292e9735b1fd1f9', date='2026-09-01', now=new Date().toISOString();
  const file=vm.runInContext('salidaFile',e);
  const names=['Alisa Pappenfort','Suzanne Fontana','Aaron Stephens','Wayles Martin','Shelley Schreiner','Joey Rovinsky'];
  const ids=names.map(n=>salida+'-'+n.toLowerCase().replaceAll(' ','-'));
  const motion=vm.runInContext('rentalMotion',e)+' Voting Yea: '+names.map(n=>'Council Member '+n.split(' ')[1]).join(', ')+' MOTION PASSED';
  const proposal='8. Ordinance 2026-22 Rentals. Second reading and public hearing';
  const item={item:'8',measure:'Ordinance',ref:'2026-22',stage:'amended',proposal,agendaPages:[2],minutesPages:[2],
    motion,rollCall:{motion:0,yes:ids,no:[]}};
  const row={area:salida,id,date,session:'City Council Meeting',status:'Scheduled',source:'https://salidaco.portal.civicclerk.com/event/643/overview/files',
    minutes:file(1419),agenda:file(1402),agendaItems:[proposal],motions:[[2,motion]],votes:Object.fromEntries(ids.map(i=>[i,[[0,'Yes']]])),
    salidaReview:{event:643,record:id,day:date,checkedAt:now,listedAt:now,archiveAgenda:file(1402),
      files:{Agenda:1413,Minutes:1419,'Agenda Packet':1414},items:[item]}};
  const fresh={hidden:true};
  e.document={getElementById:()=>fresh};
  e.roster=Object.fromEntries(ids.map((id,i)=>[id,{area:salida,name:names[i]}]));
  vm.runInContext('people=roster;areas={"co-city-salida":{city:"Salida",kind:"city"}};indexedAt=Date.now()',e);
  const index=()=>{
    e.indexed=e.makeIndex(structuredClone(row),false);
    vm.runInContext('meetings=[indexed]',e);
    return e.indexed;
  };
  return {e,row,item,index,ids,fresh};
}

test('Salida keeps one combined decision and links the revised agenda for both votes and watches',()=>{
  const {e,index,ids,fresh}=salidaFixture(),m=index(),[d]=e.verifiedDecisions(m);
  assert.equal(e.proposalDecision(m,m.entries[0]),d);
  assert.equal(e.decisionVote(m,d,ids[0]),'Yes');
  assert.match(e.salidaDetail(m,d),/neither minimum/);
  const brief=e.briefDecision(m,d);
  assert.equal(brief.label,'Approved with changes 6–0');
  assert.ok(brief.path.includes('area=co-city-salida') && brief.path.endsWith('decision=ordinance-2026-22'));
  assert.match(brief.sources[1].url,/fileId=1413,plainText=false\)#page=2$/);
  const w={scope:e.decisionScope({area:salida,q:'ordinance 2026-22'}),seen:{},pending:[]};
  assert.equal(e.decisionRows(w).size,1);
  assert.equal(e.decisionRows({...w,scope:{...w.scope,area:''}}).size,0);
  assert.equal(e.decisionRows({...w,scope:{...w.scope,q:'resolution 2026-22'}}).size,0);
  assert.equal(e.compareDecisionWatch(w,true),0);
  fresh.hidden=false;
  assert.equal(e.decisionRows(w).size,0);
  fresh.hidden=true;
  assert.equal(e.compareDecisionWatch(w,false),0);
});

test('Salida hides broken reading, file, roll call and record bindings',()=>{
  for (const edit of [
    ({row})=>row.minutesDraft=true,({row})=>row.salidaReview.record='wrong',
    ({row})=>row.agendaItems[0]+=' changed',({row})=>row.salidaReview.files['Agenda Packet']=999,
    ({row})=>row.salidaReview.checkedAt='2020-01-01',({row})=>row.salidaReview.listedAt='2020-01-01',
    ({row})=>row.motions[0][0]=3,({row,ids})=>row.votes[ids[0]][0][1]='No',
    ({item})=>item.stage='second',({item})=>item.rollCall.yes.pop(),
    ({row,item})=>row.salidaReview.items.push({...item}),({row,item})=>item.motion=row.motions[0][1].replace('removing','keeping')
  ]) {
    const sample=salidaFixture();
    edit(sample);
    assert.equal(sample.e.verifiedDecisions(sample.index()).length,0,String(edit));
  }
});

test('Colorado Springs binds dissent to the city recap and keeps it out of minutes and verified decisions',()=>{
  const e=setup(), area='co-city-colorado-springs';
  e.roster=Object.fromEntries(['Donelson','Casey','Williams','Gold','Henjum','Rainey','Crow-Iverson','Risley','Leinweber']
    .map((name,i)=>['c'+i,{name,area,voteFrom:'2026-07-27',voteThrough:'2027-04-05'}]));
  vm.runInContext('people=roster;areas={"co-city-colorado-springs":{city:"Colorado Springs",kind:"city"}}',e);
  const date='2026-08-11',id='deadbeef12345678';
  const agenda='https://coloradosprings.legistar.com/View.ashx?M=A&ID=1351477&GUID=F0985FFB-6ED4-4E65-B541-FC36861EA0A6';
  const source='https://myemail.constantcontact.com/At-the-Dais-RECAP---August-10---11--2026.html?soid=1142057477326&aid=test';
  const text='Example ordinance (Postponed to August 25th 7-1; Opposed: Casey; Excused: Gold)';
  const m={id,area,date,agenda,status:'Scheduled',session:'City Council Meeting',motions:[],agendaItems:['Budget'],
    votes:{c3:[[0,'Yes']]},springsRecap:{day:date,record:id,agenda,regular:agenda,source,checked:'2026-08-12',
      items:[{text,members:['c1']}]}};
  const indexed=e.makeIndex(m,false),entry=indexed.entries.at(-1);
  assert.equal(entry.type,'recap');
  assert.equal(JSON.stringify(indexed.votes),'{"c1":[[0,"No"]]}');
  assert.equal(e.search(indexed,[],{member:'c1',period:'history'}).hits.length,1);
  assert.equal(e.search(indexed,[],{member:'c1',period:'history',minutes:true}),null);
  assert.equal(e.verifiedDecisions(indexed).length,0);
  const lead=e.briefPassage(indexed,entry);
  assert.equal(lead.sources[0].url,source);
  assert.equal(lead.group,'context');
  assert.match(lead.label,/Postponement only/);
  assert.equal(e.makeIndex(m,true).votes,undefined);
  for (const edit of [r=>r.draft=true,r=>r.unconfirmed=true,r=>r.status='Canceled',r=>r.minutes='new',
    r=>r.session='City Council Work Session',r=>r.agenda+='2',r=>r.id+='2',r=>r.springsRecap.day='2025-08-11',
    r=>r.springsRecap.checked=date,r=>r.springsRecap.source=source.replace('1142057477326','123'),
    r=>r.springsRecap.items[0].members=['c3'],r=>r.springsRecap.items[0].text=text.replace('7-1','8-1'),
    r=>r.springsRecap.items.push(r.springsRecap.items[0]),r=>delete r.springsRecap]) {
    const row=structuredClone(m);
    edit(row);
    const checked=e.makeIndex(row,false);
    assert.ok(!checked.votes && !checked.springsRecap && checked.entries.length===1);
  }
  e.roster.c1.voteThrough='2026-08-10';
  assert.equal(e.makeIndex(m,false).votes,undefined);
});

function pilot(edit=()=>{}) {
  const e=setup();
  // Selected public excerpts, including the same-number resolution on Aug 18.
  e.fixture=structuredClone(require('./salida_2026_23.json'));
  edit(e.fixture.meetings,e.fixture.people);
  return vm.runInContext(`
    areas={'co-city-salida':{city:'Salida',kind:'city'}};
    people=fixture.people;
    meetings=fixture.meetings.map(row=>makeIndex(row,false));
    issueIndex=buildIssues(meetings);
    current={guide:'fontana'};
    issueIndex`,e);
}
test('only the reviewed Salida ordinance gets context and both verified roll calls',()=>{
  const index=pilot();
  const guide=index.get(salida+'/ordinance-2026-23').guide;
  assert.equal(index.get(salida+'/resolution-2026-23').guide,undefined);
  assert.equal(guide.steps.map(s=>s.votes.get(salida+'-suzanne-fontana')).join('/'),'No/No');
  assert.equal(guide.steps.map(s=>s.votes.get(salida+'-aaron-stephens')).join('/'),'No/Yes');
  assert.equal(guide.steps.map(s=>s.votes.size).join('/'),'6/6');
  assert.match(guide.questions,/q8sn4PRtohE&amp;t=2768s/);
  assert.match(guide.topics[0].body,/fileId=1418,plainText=false\)#page=115/);
  assert.match(guide.steps[1].source,/1431,plainText=false\)#page=2/);
});
test('source changes, incomplete minutes or different votes suppress the explanation',()=>{
  for (const edit of [
    rows=>rows.pop(),
    ([m])=>m.date='2026-09-14',
    ([m])=>m.minutes='https://example.org/minutes',
    ([m])=>m.motions[0][1]=m.motions[0][1].replace('PASSED','FAILED'),
    ([,m])=>m.agendaItems[0]='Ordinance 2026-23 Riverwalk grant',
    ([m])=>delete m.votes[salida+'-aaron-stephens'],
    ([m])=>m.votes[salida+'-suzanne-fontana'][0][1]='Yes',
    ([m])=>m.motions.push([...m.motions[0]]),
    (_,roster)=>delete roster[salida+'-suzanne-fontana']
  ]) {
    const item=pilot(edit).get(salida+'/ordinance-2026-23');
    assert.ok(item);
    assert.equal(item.guide,undefined,String(edit));
  }
});

function housing(edit=()=>{}) {
  const e=setup();
  const data=structuredClone(require('./salida_2026_28.json'));
  edit(data.meetings[0],data.upcoming[0],data);
  e.fixture=data;
  e.roster=require('./salida_2026_23.json').people;
  return vm.runInContext(`
    areas={'co-city-salida':{city:'Salida',kind:'city'}};
    people=roster;
    meetings=[...fixture.meetings.map(m=>makeIndex(m,false)),...fixture.upcoming.map(m=>makeIndex(m,true))];
    issueIndex=buildIssues(meetings);
    current={guide:'price'};
    issueIndex`,e);
}
const house=salida+'/ordinance-2026-28';
test('housing uses distinct evidence for the group vote, amended price and roll call',()=>{
  const index=housing();
  const g=index.get(house).guide;
  assert.equal(index.get(salida+'/ordinance-2026-26').guide,undefined);
  assert.equal(index.get(salida+'/ordinance-2026-27').guide,undefined);
  assert.equal(g.steps[0].stage,'Consent agenda');
  assert.equal(g.steps[1].result,'Approved as amended 6–0');
  assert.equal(g.indexedVotes,false);
  assert.equal(g.steps[1].votes.size,6);
  assert.ok(index.get(house).events.every(({m})=>!m.votes));
  const price=g.topics.find(t=>t.id==='price').body;
  assert.match(price,/\$1\.5 million[\s\S]*\$1\.2 million[\s\S]*Unconfirmed/);
  assert.match(price,/LjgcuAs1j_I&amp;t=2185s/);
  assert.match(g.rollCall,/LjgcuAs1j_I&amp;t=2220s/);
});
test('moving into history and unrelated South Ark edits preserve the housing evidence',()=>{
  const index=housing((first,last,data)=>{
    first.agendaItems[0]+=' Revision';
    last.agendaItems[2]='9. '+last.agendaItems[2];
    data.meetings.push(data.upcoming.pop());
  });
  assert.equal(index.get(house).guide.steps.length,2);
});
test('withhold just the unverified step on missing or changed housing evidence',()=>{
  for (const edit of [
    (a,b,d)=>d.upcoming.pop(),
    (a,b)=>b.agendaItems[2]+=' Revised',
    (a,b)=>b.minutes='https://example.org/new-minutes',
    (a,b)=>b.source='https://example.org/unrelated',
    (a,b)=>b.motions.push([2,'moved to approve Ordinance 2026-28. Motion failed']),
    (a,b)=>b.status='Canceled'
  ]) {
    const g=housing(edit).get(house).guide;
    assert.equal(g.steps.length,1,String(edit));
    assert.match(g.summary,/unconfirmed/);
    assert.doesNotMatch(JSON.stringify(g),/1\.2 million|Approved as amended|LjgcuAs1j_I/);
  }
  const g=housing(first=>first.minutes=null).get(house).guide;
  assert.equal(g.steps.length,1);
  assert.equal(g.steps[0].stage,'Final vote');
  assert.equal(housing((a,b)=>{a.minutes=null;b.draft=true;}).get(house).guide,undefined);
});

function zoning(edit=()=>{}) {
  const e=setup();
  e.fixture=structuredClone(require('./salida_2026_18.json'));
  edit(...e.fixture.meetings);
  return vm.runInContext(`
    areas={'co-city-salida':{city:'Salida',kind:'city'}};
    meetings=fixture.meetings.map(m=>makeIndex(m,false));
    issueIndex=buildIssues(meetings);
    current={guide:'map'};
    issueIndex`,e);
}
const zone=salida+'/ordinance-2026-18';
test('map evidence stays separate from Museum Day, project approvals and individual votes',()=>{
  const index=zoning();
  const g=index.get(zone).guide;
  assert.equal(index.get(salida+'/resolution-2026-18').guide,undefined);
  assert.equal(g.steps[0].result,'Advanced 6–0');
  assert.equal(g.steps[1].result,'Map approved');
  assert.equal(g.members.length,0);
  assert.equal(g.indexedVotes,false);
  const topic=id=>g.topics.find(t=>t.id===id).body;
  assert.match(topic('map'),/page=159[\s\S]*page=152/);
  assert.match(topic('homes'),/2022[\s\S]*44 homes[\s\S]*fileId=251[\s\S]*ordinance-2022-21/);
  assert.match(topic('uses'),/16-2-70\(f\)/);
  assert.equal(zoning(m=>m.motions[1][1]+=' Updated').get(zone).guide.steps.length,2);
});
test('changed primary evidence withholds the affected part of the zoning guide',()=>{
  for (const change of [
    m=>m.motions[0][1]=m.motions[0][1].replace('PASSED','FAILED'),
    m=>m.motions.shift(), m=>m.motions[0][0]=4,
    m=>m.minutes=null, m=>m.agendaItems[0]+=' Amended', m=>m.draft=true
  ]) {
    const g=zoning(change).get(zone).guide;
    assert.equal(g.steps.length,1,String(change));
    assert.match(g.summary,/unconfirmed/);
    assert.doesNotMatch(JSON.stringify(g),/Map approved|505 Oak|44 homes|page=152/);
  }
  const g=zoning((_,m)=>m.minutes=null).get(zone).guide;
  assert.equal(g.steps.length,1);
  assert.equal(g.steps[0].result,'Map approved');
  assert.doesNotMatch(JSON.stringify(g),/6–0|the date of the first reading/);
  assert.match(g.topics.find(t=>t.id==='decision').body,/first reading needs review/);
  assert.equal(zoning((m,n)=>{m.minutes=n.minutes=null;}).get(zone).guide,undefined);
});
test('a changed background report only removes the historical claim',()=>{
  const g=zoning((m,n,o,report)=>report.agendaItems[0]+=' Revised').get(zone).guide;
  assert.ok(g.topics.some(t=>t.id==='map'));
  assert.ok(!g.topics.some(t=>t.id==='homes'));
  const updated=zoning((m,n,o)=>o.agendaItems[0]+=' Revised').get(zone).guide;
  assert.doesNotMatch(updated.topics.find(t=>t.id==='homes').body,/data-issue=/);
});

const sewer=pueblo+'/project-26-020';
function spending(edit=()=>{}) {
  const e=setup();
  e.fixture=structuredClone(require('./pueblo_26_020.json'));
  edit(e.fixture.meetings);
  return vm.runInContext(`
    areas={'co-city-pueblo':{city:'Pueblo',kind:'city'}};
    meetings=fixture.meetings.map(m=>makeIndex(m,false));
    issueIndex=buildIssues(meetings);
    current={guide:'cost'};
    issueIndex`,e);
}
test('the contract and funding must reconcile to the penny',()=>{
  const e=setup();
  const cents={contract:49361860,reserve:9872300,allocation:59234160,change:8439265,
    left:1433035,amendment:7705000,transfer:6271965,total:65506125};
  assert.equal(e.sewerBalance(cents),true);
  for (const [key,value] of Object.entries(cents)) {
    assert.equal(e.sewerBalance({...cents,[key]:value+1}),false,key);
  }
  assert.equal(e.sewerBalance({...cents,total:cents.total+cents.transfer}),false);
  assert.equal(e.sewerBalance({...cents,total:cents.total+cents.reserve}),false);
});
test('Pueblo labels the separate award, group vote, two increases and unknown payments',()=>{
  const index=spending();
  const g=index.get(sewer).guide;
  assert.equal(index.get(pueblo+'/project-25-012').guide,undefined);
  assert.equal(g.steps[0].result,'Approved 6–1');
  assert.equal(g.steps[1].result,'Group approved 6–1');
  assert.equal(g.members.length,0);
  assert.match(g.summary,/655,061\.25.*62,719\.65.*payments remain unconfirmed/);
  const topic=id=>g.topics.find(t=>t.id===id).body;
  for (const n of ['493,618.60','84,392.65','77,050.00','161,442.65','32.7%','10.6%']) assert.ok(topic('cost').includes(n));
  for (const n of ['592,341.60','98,723.00','14,330.35','62,719.65','655,061.25']) assert.ok(topic('funding').includes(n));
  assert.match(topic('decision'),/fileId=6102,plainText=false\)#page=8/);
  assert.match(topic('decision'),/clip\/1016.*entrytime=1948.*entrytime=2307/);
  assert.equal(spending(([m])=>m.agendaItems[0]+=' Updated').get(sewer).guide.steps.length,2);
});
test('revisit the project when a reviewed source changes, without exposing stale totals',()=>{
  for (const edit of [
    rows=>rows.shift(), ([m])=>m.minutes='https://example.org/new',
    ([m])=>m.agendaItems[1]=m.agendaItems[1].replace('62,719.65','62,719.66'),
    ([m])=>m.source=m.source.replace('puebloco','salidaco'),
    ([m])=>m.motions.push([2,'Project No. 26-020 motion failed']),
    ([,m])=>m.minutes=null, ([,m])=>m.agenda=m.agenda.replace('puebloco','salidaco')
  ]) {
    const g=spending(edit).get(sewer).guide;
    assert.equal(g.steps.length,1,String(edit));
    assert.doesNotMatch(JSON.stringify(g),/655,061|161,442|32\.7%|10\.6%|14,330/);
    if (g.steps[0].date==='2026-04-13') assert.doesNotMatch(JSON.stringify(g),/Group approved|77,050|62,719|clip\/1016/);
    else assert.doesNotMatch(JSON.stringify(g),/493,618|16304|Councilor Gomez/);
  }
  assert.equal(spending(rows=>rows.push({...rows[0],id:'eeeeeeeeeeeeeeee'})).get(sewer).guide,undefined);
  assert.equal(spending(rows=>rows.forEach(m=>m.draft=true)).get(sewer).guide,undefined);
});

test('scope each number to its document type and local format',()=>{
  assert.equal(ref(salida,'2. Ordinance No. 2026–23 A grant'),'ordinance-2026-23');
  assert.equal(ref(salida,'Resolution 2026-23 Appointments'),'resolution-2026-23');
  assert.equal(ref(salida,'Ordinance 2026-230 Grant'),'ordinance-2026-230');
  assert.equal(ref('co-city-manitou-springs','Second Reading and Public Hearing of Ordinance No. 0926'),'ordinance-0926');
  assert.equal(ref('tx-city-salida','Ordinance 2026-23'),'');
  assert.equal(ref(chaffee,'Resolution 2026-23'),'');
  assert.equal(ref(chaffee,'Board of Health Resolution 2026-23'),'');
});
test('skip incidental mentions, conflicting labels, grouped subjects and partial IDs',()=>{
  for (const text of ['Repeal of Ordinance 2026-23','Ordinance 2026-23A','Ordinance 2026-23-10',
    'Ordinance 2026-23.4','Ordinance 2026-23 and Ordinance 2026-24',
    'Ordinance 2026-23 A Resolution adopting fees','Ordinance 2026-23 or Resolution 2026-23']) {
    assert.equal(ref(salida,text),'',text);
  }
  assert.equal(ref(pueblo,'Project No. 26-020 (WW2608)'),'project-26-020');
  assert.equal(ref(pueblo,'Project No. 26-020 and Project No. 26-021'),'');
});
test('link supporting texts only within one government and exclude conflicting headings',()=>{
  const e=setup();
  const record=(area,date,body)=>({area,date,agenda:'https://example.org/agenda',entries:[
    {text:body,search:body.toLowerCase(),type:'agenda'}]});
  const items=e.buildIssues([
    record(salida,'2026-04-17','Ordinance 2026-01 Adoption of building code'),
    record(salida,'2026-02-01','Ordinance 2026-01 Update the building code'),
    record(chaffee,'2026-02-01','Ordinance 2026-01 County permits'),
    record(salida,'2026-03-01','Resolution 2026-01 Airport board appointments'),
    record(salida,'2026-05-01','Resolution 2026-01 Council handbook'),
    {...record(salida,'2026-05-01','Resolution 2026-02 Permit'),agenda:null}
  ]);
  assert.equal(items.size,2);
  assert.equal(items.get(salida+'/ordinance-2026-01').events[0].m.date,'2026-02-01');
  assert.equal(items.get(chaffee+'/ordinance-2026-01').events.length,1);
});
test('a proposed hearing, a failed motion and a listed hearing remain distinct',()=>{
  const e=setup();
  const stage=(type,text)=>e.issueStage({type,text}).join(' ');
  const proposal='Approve on first reading and set second reading and public hearing for September 15, 2026';
  assert.match(stage('agenda',proposal),/First reading Hearing date proposed/);
  assert.doesNotMatch(stage('agenda',proposal),/Motion passed|Second reading/);
  assert.match(stage('minutes',proposal+'. Motion failed'),/Motion failed/);
  assert.match(stage('agenda','Second Reading and Public Hearing of Ordinance No. 0926'),/Second reading Public hearing listed/);
});
test('highlight changed figures without rewriting numbers or interpreting source markup',()=>{
  const e=setup();
  const [a,b]=e.changedWords('Pay $5,000.00 to ABC','Pay $9,000.50 to <img>');
  assert.match(a,/<del>\$5,000\.00<\/del>/);
  assert.match(b,/<ins>\$9,000\.50<\/ins>/);
  assert.doesNotMatch(b,/<img>/);
  assert.equal(e.money('Up to $1.2 million or $123,456.78').join('|'),'$1.2 million|$123,456.78');
  assert.equal(e.mentionedDates('September 15, 2026 or 12/01/2026').length,2);
});
test('watch baselines survive an older archive and several revisions until review',()=>{
  const e=setup();
  const w={scope:e.issueScope(salida,'ordinance-2026-23'),pending:[],seen:{}};
  const set=(amount,tick)=>{
    const source={area:salida,id:'1234567890abcdef',city:'Salida',date:'2026-12-15',agenda:'https://example.org',
      entries:[{text:'Ordinance 2026-23 Grant $'+amount,type:'agenda'}]};
    e.source=source;
    vm.runInContext('issueIndex=buildIssues([source]); indexedAt='+tick,e);
  };
  set(100,1);
  e.compareWatch(w,true);
  set(200,2);
  assert.equal(e.compareWatch(w),1);
  set(300,3);
  assert.equal(e.compareWatch(w),0);
  assert.equal(w.pending.length,1);
  assert.match(w.saved[w.pending[0]].hits[0].text,/\$100/);
  set(100,1);
  e.compareWatch(w);
  assert.equal(w.pending.length,1);
  set(300,3);
  e.compareWatch(w,true);
  assert.equal(w.pending.length,0);
});

function decisionPilot(filters={}) {
  const e=setup();
  const file=vm.runInContext('puebloFile',e);
  const date='2026-11-23', id='d'.repeat(16), event=1801;
  const checkedAt=new Date().toISOString();
  const d={item:'R1',measure:'Ordinance',number:11323,yes:5,no:2,title:'Airport lease',summary:'Approved terms.',
    agendaPages:[2],minutesPages:[5]};
  const m={area:pueblo,id,date,status:'Scheduled',session:'Council Meeting',decisionStatus:'verified',
    source:'https://puebloco.portal.civicclerk.com/event/1801/overview/files',agenda:file(10),minutes:file(12),
    motions:[[5,'Motion']],decisionReview:{record:id,day:date,event,automatic:true,checkedAt,listedAt:checkedAt,
      archiveAgenda:file(10),files:{Agenda:11,Minutes:12},decisions:[d]}};
  const fresh={hidden:true}, member=pueblo+'-test-6';
  const keys=Array.from({length:7},(_,i)=>pueblo+'-test-'+i);
  const ballot=(no=[5,6])=>{
    const names=no.map(i=>keys[i]);
    d.rollCall={motion:0,yes:keys.filter(id=>!names.includes(id)),no:names};
    m.votes=Object.fromEntries(keys.map(id=>[id,[[0,names.includes(id)?'No':'Yes']]]));
  };
  ballot();
  e.document={getElementById:()=>fresh};
  e.meeting=m;
  e.roster=Object.fromEntries(keys.map((id,i)=>[id,{name:'Test '+i,area:pueblo}]));
  vm.runInContext("meetings=[meeting];people=roster;areas={'co-city-pueblo':{city:'Pueblo',kind:'city'}};indexedAt=5",e);
  const w={scope:e.decisionScope({q:'',member:'',choice:'',split:false,decisionDate:'',...filters}),pending:[],seen:{}};
  const check=(baseline=false)=>e.compareWatch(w,baseline);
  return {e,w,d,m,member,fresh,ballot,check};
}

test('2027 decision ballots require a current roster check tied to the meeting and minutes',()=>{
  const {e,m,d}=decisionPilot();
  m.date=m.decisionReview.day='2027-01-11';
  assert.equal(e.decisionBallot(m,d),null);
  m.voteCheck={day:m.date,minutes:m.minutes,through:'2027-12-31'};
  for(const person of Object.values(e.roster)) Object.assign(person,{termEndYear:2027,voteThrough:m.voteCheck.through});
  assert.equal(e.decisionBallot(m,d),d.rollCall);
  const index=()=>e.makeIndex({...m,agendaItems:[]},false);
  assert.ok(index().votes);
  m.voteCheck.minutes='different';
  assert.equal(e.decisionBallot(m,d),null);
  assert.equal(index().votes,undefined);
  m.voteCheck.minutes=m.minutes;
  e.roster[d.rollCall.no[0]].termEndYear=2026;
  assert.equal(e.decisionBallot(m,d),null);
  e.roster[d.rollCall.no[0]].termEndYear=2029;
  m.date=m.voteCheck.day='2028-01-03';
  assert.equal(e.decisionBallot(m,d),null);
});

test('decision watches use one identity per measure, ignore repeated checks and keep the last reviewed tally',()=>{
  const {e,w,m,d,check,ballot}=decisionPilot();
  assert.equal(check(true),0);
  d.rollCall.yes.reverse();
  d.minutesPages.push(6);
  m.decisionReview.checkedAt=new Date().toISOString();
  m.decisionReview.files.Agenda=13;
  assert.equal(check(),0);
  const another={...d,number:11324,item:'R2',rollCall:null};
  m.decisionReview.decisions.unshift(another);
  d.yes=6;d.no=1;ballot([6]);
  assert.equal(check(),2);
  assert.equal(check(),0);
  d.yes=7;d.no=0;ballot([]);
  assert.equal(check(),0);
  assert.match(e.decisionNotices(w,0),/Tally 5–2 → 7–0/);
  assert.match(e.decisionNotices(w,0),/New match/);
  e.markDecisionsSeen(w);
  assert.equal(check(),0);
  assert.equal(w.pending.length,0);
});
test('a verified change outside the saved filters still reaches the original watcher once',()=>{
  const {w,e,check,ballot,d}=decisionPilot({member:pueblo+'-test-6',choice:'No',q:'airport',split:true});
  check(true);
  ballot([4,5]);
  assert.equal(check(),1);
  assert.match(e.decisionNotices(w,0),/Recorded vote No → Yes · No longer matches/);
  e.markDecisionsSeen(w);
  d.title='New airport terms';
  assert.equal(check(),0);
  ballot();
  assert.equal(check(),1);
  assert.match(e.decisionNotices(w,0),/New match/);
  ballot([4,5]);
  assert.equal(check(),0);
  assert.equal(w.pending.length,0);
});
test('an individual watch excludes other measures in the meeting and ignores the previous search',()=>{
  const {e,w,m,d,check}=decisionPilot();
  w.scope=e.decisionScope({record:m.id,decision:String(d.number),q:'housing',choice:'Yes',split:true},true);
  check(true);
  const other={...d,rollCall:null,number:11500,summary:'Mentions ordinance 11323'};
  m.decisionReview.decisions.push(other);
  assert.equal(check(),0);
  other.summary='Changed wording on 11323';
  assert.equal(check(),0);
  d.summary='Corrected';
  assert.equal(check(),1);
  assert.match(e.decisionNotices(w,0),/Updated decision/);
  assert.equal(w.pending[0],m.id+':11323');
});
test('unverified sources, older archives and unnamed ballots cannot replace a vote or clear an alert',()=>{
  const {e,w,m,d,member,fresh,check}=decisionPilot({member:pueblo+'-test-6'});
  check(true);
  d.summary='Updated terms';
  assert.equal(check(),1);
  const original=JSON.stringify(w);
  const review=m.decisionReview;
  for (const change of [()=>{fresh.hidden=false;},()=>{m.decisionStatus='unavailable';},
    ()=>{m.decisionReview=null;},()=>{m.votes[member]=[[0,'Yes']];},
    ()=>{m.decisionReview={...review,listedAt:'2020-01-01T00:00:00Z'};},
    ()=>vm.runInContext('indexedAt=3',e)]) {
    change();
    assert.equal(check(),0);
    assert.doesNotMatch(e.decisionNotices(w,0),/Updated terms|Airport lease/);
    e.markDecisionsSeen(w);
    assert.equal(JSON.stringify(w),original);
    fresh.hidden=true; m.decisionStatus='verified'; m.decisionReview=review; m.votes[member]=[[0,'No']];
    vm.runInContext('indexedAt=5',e);
  }
  assert.equal(check(),0);
  assert.match(e.decisionNotices(w,0),/Updated decision/);
  d.summary='Approved terms.';
  assert.equal(check(),0);
  assert.equal(w.pending.length,0);
});
test('a pending date can be watched before publication while failed checks recover silently',()=>{
  for (const status of ['pending','unavailable']) {
    const {w,m,check}=decisionPilot({decisionDate:'2026-11-23'});
    m.decisionStatus=status;
    const r=m.decisionReview;
    delete m.decisionReview;
    check(true);
    m.decisionStatus='verified';
    m.decisionReview=r;
    assert.equal(check(),status==='pending'?1:0);
    assert.equal(check(),0);
    assert.equal(w.pending.length,status==='pending'?1:0);
  }
});
test('date, split, exact item and keyword filters use the same matching rules as the decisions page',()=>{
  for (const filter of [{decisionDate:'2026-11-09'},{q:'R10'},{q:'housing'},{member:pueblo+'-test-6',choice:'Yes'}]) {
    const {check}=decisionPilot(filter);
    assert.equal(check(),0);
  }
  const {e,w,d,check,ballot}=decisionPilot({split:true,q:'airport R1'});
  check(true);
  d.summary='Revised <img src=x>';
  d.title='Airport <img src=x>';
  assert.equal(check(),1);
  assert.doesNotMatch(e.decisionNotices(w,0),/<img/);
  e.markDecisionsSeen(w);
  d.no=0;d.yes=7;ballot([]);
  assert.equal(check(),1);
  assert.match(e.decisionNotices(w,0),/No longer matches/);
});

function briefingFixture() {
  const pilot=decisionPilot({member:pueblo+'-test-6',choice:'No',q:'airport'});
  const {e,w,m}=pilot;
  e.location={href:'https://meetingwatch.test/research/?view=briefing&q=private#private'};
  w.name='Confidential tip';
  m.agendaItems=[];
  e.tracking=[w];
  vm.runInContext('watches=tracking;indexedAt=Date.now();meetings=[makeIndex(meeting,false)]',e);
  return pilot;
}
test('one public vote from overlapping watches, no private labels or acknowledgments',()=>{
  const {e,w,d,m,check}=briefingFixture();
  check(true);
  const exact={name:'Embargo',scope:e.decisionScope({record:m.id,decision:String(d.number)},true),
    seen:{},pending:[]};
  e.tracking.push(exact);
  e.compareWatch(exact,true);
  d.summary='Revised terms';
  check();
  e.compareWatch(exact);
  const saved=JSON.stringify(e.tracking);
  const {groups}=e.briefingData();
  assert.equal(groups.changes.length,1);
  assert.equal(groups.decisions.length,0);
  const row=groups.changes[0];
  assert.equal(row.names.size,2);
  const text=e.briefText(row);
  assert.match(text,/Approved 5–2/);
  assert.match(text,/decision=11323/);
  assert.match(text,/fileId=12,plainText=false\)#page=5/);
  assert.doesNotMatch(text,/Confidential|Embargo|private|member=|choice=|&q=/);
  assert.equal(JSON.stringify(e.tracking),saved);
});
test('a correction stays visible when it stops matching the selected official vote',()=>{
  const {e,ballot,check}=briefingFixture();
  check(true);
  ballot([4,5]);
  vm.runInContext('meetings=[makeIndex(meeting,false)]',e);
  check();
  const {groups}=e.briefingData();
  assert.equal(groups.changes.length,1);
  assert.match(e.briefText(groups.changes[0]),/Test 6 · Recorded vote No → Yes/);
});
test('stale, unverified, paused and older views withhold decision leads',()=>{
  const {e,m,w,fresh,check}=briefingFixture();
  check(true);
  assert.equal(e.briefingData().groups.decisions.length,1);
  w.paused=true;
  assert.equal(e.briefingData().groups.decisions.length,0);
  assert.equal(e.briefingData().preview,false);
  w.paused=false;
  fresh.hidden=false;
  assert.equal(e.briefingData().held,true);
  fresh.hidden=true;
  w.version+=100000;
  assert.equal(e.briefingData().groups.decisions.length,0);
  w.version=0;
  m.decisionReview.checkedAt='2020-01-01T00:00:00Z';
  assert.equal(e.briefingData().groups.decisions.length,0);
  vm.runInContext('indexedAt=Date.now()-3*86400000',e);
  assert.equal(e.briefingData().held,true);
});
test('unread meeting and issue watches merge by topic, not just by meeting or source text',()=>{
  const {e}=briefingFixture();
  const id='1'.repeat(16);
  e.planning={id,area:pueblo,status:'Scheduled',session:'Council Meeting',date:'2026-12-28',
    agenda:'https://example.org/file.pdf',time:'5:30 PM',motions:[],agendaItems:['Project No. 26-020 Sewer'],
    featured:['Sewer project','New funding'].map((headline,i)=>({key:'a'.repeat(16),position:0,
      headline,agenda_item:'R'+i,page:3}))};
  const search={name:'Desk A',scope:{period:'upcoming',q:'sewer'},seen:{},pending:[id]};
  const issue={name:'Desk B',scope:e.issueScope(pueblo,'project-26-020'),seen:{},saved:{},pending:[id]};
  e.tracking.splice(0,1,search,issue);
  vm.runInContext('meetings=[makeIndex(planning,true)];issueIndex=buildIssues(meetings)',e);
  const {groups}=e.briefingData();
  assert.equal(groups.upcoming.length,2);
  assert.equal(groups.upcoming[0].names.size,2);
  assert.notEqual(groups.upcoming[0].path,groups.upcoming[1].path);
  assert.match(e.briefText(groups.upcoming[0]),/On the agenda/);
  assert.match(e.briefText(groups.upcoming[0]),/file.pdf#page=3/);
  assert.doesNotMatch(e.briefText(groups.upcoming[0]),/Approved|Desk A/);
  assert.equal(groups.decisions.length,0);
});
test('pending dates, missing evidence and cancellations do not create outcomes',()=>{
  const {e,w,m}=briefingFixture();
  w.scope.decisionDate=m.date;
  vm.runInContext("meetings[0].decisionStatus='pending';delete meetings[0].decisionReview",e);
  assert.equal(e.briefingData().pendingDates[0],m.date);
  assert.equal(e.briefingData().groups.decisions.length,0);
  w.scope={period:'all',q:'airport'};
  w.pending=[m.id];
  assert.equal(e.briefingData().waiting,1);
  vm.runInContext("meetings[0].status='Canceled'",e);
  const {groups}=e.briefingData();
  assert.equal(groups.changes.length,1);
  assert.match(e.briefText(groups.changes[0]),/Meeting canceled/);
});

const proposal='R1 An Ordinance approving a lease for 430 Skyway Street - Introduced November 9, 2026';
test('a joined Pueblo passage keeps two items, separate source links and the original watch fingerprint',()=>{
  const {e,m,d}=decisionPilot();
  d.proposal=proposal;
  const neighbor=proposal.replace('R1 ','R10 ').replace('430','431');
  m.agendaItems=[neighbor+' '+proposal];
  const indexed=e.makeIndex(m,false);
  const [first,second]=indexed.entries;
  assert.equal(first.item,'R10');
  assert.equal(second.item,'R1');
  assert.equal(e.proposalDecision(indexed,first),undefined);
  assert.equal(e.proposalDecision(indexed,second),d);
  const html=e.proposalOutcome(indexed,second,true);
  assert.match(html,/Approved 5–2/);
  assert.match(html,/fileId=11,plainText=false\)#page=2/);
  assert.match(html,/fileId=12,plainText=false\)#page=5/);
  assert.match(html,/decision=11323/);
  for (const q of ['r1','"item r1"','430','skyway']) {
    const scope={period:'all',q};
    const found=e.search(indexed,e.terms(q),scope);
    assert.equal(found.hits.length,q==='skyway'?2:1);
    assert.equal(e.fingerprint(found,scope),e.fingerprint({m,hits:[{text:m.agendaItems[0]}]},scope));
  }
});
test('a matching number, address, shared passage or similar subject alone cannot establish an outcome',()=>{
  for (const change of [
    ({m})=>m.agendaItems.push(proposal),
    ({m})=>m.agendaItems[0]=proposal.replace('430','431'),
    ({m})=>m.agendaItems[0]=proposal.replace('November 9','October 26'),
    ({m})=>m.agendaItems[0]=proposal.replace('R1 ','R10 '),
    ({m})=>m.featured=[{position:0,key:'b'.repeat(16),headline:'Airport',agenda_item:'R10'}],
    ({m})=>m.decisionReview.record='f'.repeat(16),
    ({m})=>m.decisionReview.listedAt='2020-01-01',
    ({m})=>m.decisionReview.decisions.push({...m.decisionReview.decisions[0],number:11400}),
    ({m})=>m.archived=true,
    ({d})=>d.measure='Resolution',
    ({d})=>d.minutesPages=[],
    ({d})=>delete d.proposal,
    ({fresh})=>fresh.hidden=false
  ]) {
    const p=decisionPilot(),{m,d,e}=p;
    m.agendaItems=[proposal];
    d.proposal=proposal;
    change(p);
    const indexed=e.makeIndex(m,false);
    for (const hit of indexed.entries) assert.equal(e.proposalDecision(indexed,hit),undefined,String(change));
  }
});
test('agenda searches and decision watches share a single result only while the original wording agrees',()=>{
  const {e,m,d}=briefingFixture();
  d.proposal=proposal;
  m.agendaItems=[proposal];
  e.tracking.push({name:'Tip',scope:{period:'all',q:'Skyway'},pending:[],seen:{}});
  vm.runInContext('meetings=[makeIndex(meeting,false)]',e);
  let {groups}=e.briefingData();
  assert.equal(groups.decisions.length,1);
  assert.equal(groups.decisions[0].names.size,2);
  assert.equal(groups.context.length,0);
  m.agendaItems=[proposal.replace('430','431')];
  vm.runInContext('meetings=[makeIndex(meeting,false)]',e);
  groups=e.briefingData().groups;
  assert.equal(groups.decisions[0].names.size,1);
  assert.match(groups.context[0].path,/&item=R1$/);
  assert.doesNotMatch(e.briefText(groups.context[0]),/Approved|11323/);
});

test('packet links belong to a single current city passage and a numeric page',()=>{
  const e=setup(), warning={hidden:true};
  e.document={getElementById:()=>warning};
  const passage='9. Housing proposal';
  const m={id:'a'.repeat(16),area:salida,status:'Scheduled',date:'2026-12-15',
    source:'https://salidaco.portal.civicclerk.com/event/659/overview/files',
    agenda:'https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1485,plainText=false)',
    agendaItems:[passage],entries:[{type:'agenda',text:passage}]};
  const group={position:0,label:'9',passage,files:[{page:49,title:'Map <img>'},{page:'2',title:'Bad'}]};
  const s=m.supporting={record:m.id,date:m.date,source:m.source,agenda:m.agenda,packet:1487,
    checkedAt:new Date().toISOString(),items:[group]};
  const [g]=e.supportingGroups(m);
  assert.equal(g.files.length,1);
  assert.equal(g.files[0].url,m.agenda.replace('1485','1487')+'#page=49');
  assert.match(e.supportingPanel(m,m.entries[0],true),/Map &lt;img&gt;/);
  for (const patch of [{record:'other'},{packet:'javascript:'},{date:'2026-12-16'},{items:[group,group]},
    {agenda:'different'},{checkedAt:new Date(Date.now()-49*3600000).toISOString()}]) {
    assert.equal(e.supportingGroups({...m,supporting:{...s,...patch}}).length,0);
  }
  assert.equal(e.supportingGroups({...m,agendaItems:['9. Revised']}).length,0);
  warning.hidden=false;
  assert.equal(e.supportingGroups(m).length,0);
});

test('Pueblo keeps later signed evidence separate from the earlier vote and withdraws it on replacement',()=>{
  const e=setup(), fresh={hidden:true}, now=new Date().toISOString();
  e.document={getElementById:()=>fresh};
  const make=(id,date,event,agenda,packet,label,start)=>{
    const passage=label+' An Ordinance approving Hangar Lease Agreement templates at 430 and 449 Skyway Street';
    const m={id,area:pueblo,session:'Council Meeting',date,status:'Scheduled',
      source:'https://puebloco.portal.civicclerk.com/event/'+event+'/overview/files',
      agenda:'https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+(agenda-1)+',plainText=false)',
      agendaItems:[passage],entries:[{type:'agenda',text:passage}]};
    const files=[{page:start,title:'Background paper'},{page:start+5,title:'Signed tally'},{page:start+6,title:'Veto letter'},
      {page:start+9,title:'Lease template · 430 Skyway Street'},{page:start+35,title:'Lease template · 449 Skyway Street'},
      {page:start+60,title:'Proposed edits · 430 Skyway Street'}];
    m.supporting={record:id,date,source:m.source,agenda:m.agenda,packet,event,currentAgenda:agenda,
      checkedAt:now,listedAt:now,pages:670,agendaPages:5,items:[{label,position:0,passage,files,start,end:start+110,agendaPage:4}]};
    return m;
  };
  const nov=make('172d5997ac201232','2026-11-23',1691,7450,7464,'R11',437);
  const dec=make('e7c31b498d70e074','2026-12-14',1680,7483,7486,'S1',340);
  e.records=[nov,dec];
  vm.runInContext('meetings=records',e);
  const panel=()=>e.supportingPanel(nov,nov.entries[0],true);
  assert.match(panel(),/readopted it 6–1/);
  assert.match(panel(),/fileId=7486,plainText=false\)#page=345/);
  assert.match(panel(),/fileId=7450,plainText=false\)#page=4/);
  assert.match(panel(),/430 Skyway Street.*Proposed edits.*449 Skyway Street/);
  assert.equal(dec.decisionReview,undefined);
  dec.supporting.listedAt='2020-01-01';
  assert.doesNotMatch(panel(),/6–1/);
  dec.supporting.listedAt=now;
  dec.supporting.packet=7484;
  assert.doesNotMatch(panel(),/6–1/);
  assert.match(panel(),/fileId=7464/);
  nov.decisionReview={files:{Agenda:7451}};
  assert.equal(panel(),'');
  nov.decisionReview.files.Agenda=7450;
  nov.supporting.items[0].end=455;
  assert.equal(panel(),'');
});

function packetFixture() {
  const {e,index,fresh}=salidaFixture(), m=index(), now=new Date().toISOString();
  const passage=m.agendaItems[0];
  const group={position:0,label:'8',passage,start:49,end:58,agendaPage:2,
    files:[{page:49,title:'Action form'},{page:55,title:'Proposed ordinance'},{page:56,title:'Proposed code changes'}]};
  const s=m.supporting={record:m.id,date:m.date,source:m.source,agenda:m.agenda,packet:1414,event:643,
    checkedAt:now,listedAt:now,currentAgenda:1413,pages:65,agendaPages:3,items:[group]};
  return {e,m,s,group,fresh};
}

test('Salida packet links use the current agenda, bound pages and separate vote',()=>{
  const {e,m,group,fresh}=packetFixture();
  const [g]=e.supportingGroups(m);
  assert.ok(g.revised && g.agenda.endsWith('fileId=1413,plainText=false)#page=2'));
  assert.equal(g.files.length,3);
  assert.match(g.files[1].url,/fileId=1414,plainText=false\)#page=55$/);
  const [decision]=e.verifiedDecisions(m);
  assert.match(e.packetOutcome(m,g,decision),/Approved with changes 6–0/);
  assert.match(e.salidaDetail(m,decision),/Updated agenda/);
  group.files[1].page=59;
  assert.equal(e.supportingGroups(m).length,0);
  assert.equal(e.verifiedDecisions(m).length,1);
  group.files[1].page=55;
  fresh.hidden=false;
  assert.equal(e.supportingGroups(m).length,0);
});

test('Salida packet links reject mismatches and ambiguous destinations',()=>{
  for (const edit of [
    ({s})=>s.listedAt='2020-01-01',({s})=>s.checkedAt='2020-01-01',
    ({s})=>s.packet=1234,({s})=>s.event=644,({s})=>s.currentAgenda=999,
    ({group})=>group.agendaPage=4,({group})=>group.files[1].page=49,({group})=>group.end=66,
    ({m})=>m.agendaItems.push('8. Another title'),({m})=>m.draft=true,
    ({s,group})=>s.items.push({...group,label:'9',position:1,start:55})
  ]) {
    const fixture=packetFixture();
    edit(fixture);
    assert.equal(fixture.e.supportingGroups(fixture.m).length,0,String(edit));
  }
});

test('upcoming Salida cards need a single matching topic even with a separate item number',()=>{
  const {e,m,group}=packetFixture();
  const evidence=group.passage.slice(3);
  group.topic='a'.repeat(16);
  group.passage=m.agendaItems[0]=m.entries[0].text=evidence;
  m.upcoming=true;
  m.featured=m.entries[0].topics=[{key:group.topic,agenda_item:'8'}];
  assert.equal(e.supportingGroups(m).length,1);
  m.featured[0].shared=true;
  assert.equal(e.supportingGroups(m).length,0);
  m.featured[0].shared=false;
  m.featured[0].agenda_item='9';
  assert.equal(e.supportingGroups(m).length,0);
});

test('county coverage notices follow the affected records and selected date',()=>{
  const e=setup();
  const area='co-county-el-paso-county', record='abcdef123456abcd';
  const finding={area,record,kind:'document',code:'incomplete'};
  e.report={version:1,findings:[finding,{...finding,code:'unmatched'},{...finding,record:'other'}]};
  vm.runInContext('coverageReport=report',e);
  const rows=[{id:record,area,date:'2026-12-10'}];
  assert.match(e.countyCheckNotice(rows,''),/1 county meeting/);
  assert.equal(e.countyCheckNotice(rows,'2026-12-08'),'');
  e.report.findings=[];
  assert.equal(e.countyCheckNotice(rows,''),'');
});

test('card details respect withheld topics and leave watch evidence unchanged',()=>{
  const e=setup();
  const m={status:'Scheduled',featured:[{}],cardBriefing:{overview:'<img>',routine:['<script>'],topics:1}};
  assert.match(e.cardBriefing(m),/&lt;img&gt;/);
  for (const change of [{unconfirmed:true},{draft:true},{status:'Canceled'},{featured:[]},{featured:[{},{}]}])
    assert.equal(e.cardBriefing({...m,...change}),'');
  const entries=[{type:'agenda',text:'Original passage'}];
  assert.equal(e.fingerprint({m,hits:entries},{}),
    e.fingerprint({m:{...m,cardBriefing:null},hits:entries},{}));
});

test('county links cannot migrate to a shared headline or a different state',()=>{
  const e=setup();
  e.document={getElementById:()=>({hidden:true})};
  const passage='7. Zoning request', topic={key:'b'.repeat(16)};
  const m={id:'a'.repeat(16),area:'co-county-el-paso-county',status:'Scheduled',date:'2026-12-10',
    source:'https://www.agendasuite.org/iip/elpaso/meeting/details/2713',
    agenda:'https://www.agendasuite.org/iip/elpaso/file/getfile/10',
    agendaItems:[passage],entries:[{type:'agenda',text:passage,topics:[topic]}]};
  m.supporting={record:m.id,date:m.date,source:m.source,agenda:m.agenda,checkedAt:new Date().toISOString(),
    items:[{position:0,label:'7',item:9842,topic:topic.key,passage,files:[{file:57341,title:'Memo'}]}]};
  assert.equal(e.supportingGroups(m)[0].files[0].url,'https://www.agendasuite.org/iip/elpaso/file/getfile/57341');
  assert.equal(e.supportingGroups({...m,area:'tx-county-el-paso-county'}).length,0);
  topic.shared=true;
  assert.equal(e.supportingGroups(m).length,0);
});

test('a featured city passage keeps its documents, timeline, search and original watch fingerprint',()=>{
  const e=setup();
  e.document={getElementById:()=>({hidden:true})};
  vm.runInContext("areas={'co-city-salida':{city:'Salida',kind:'city',zone:'America/Denver'}}",e);
  const passage='9. Ordinance 2026-28 Transfer of property';
  const m={area:salida,city:'Salida',session:'City Council Meeting',status:'Scheduled',date:'2026-12-15',
    id:'a'.repeat(16),source:'https://salidaco.portal.civicclerk.com/event/659/overview/files',
    agenda:'https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1485,plainText=false)',
    agendaItems:['8. Another transfer',passage],motions:[]};
  const before=e.makeIndex(m,false);
  m.featured=[{key:'b'.repeat(16),passage,position:1,agenda_item:'9',headline:'First and D',
    why_it_matters:'Funding for affordable housing'}];
  m.supporting={record:m.id,date:m.date,source:m.source,agenda:m.agenda,packet:1487,
    checkedAt:new Date().toISOString(),items:[{label:'9',position:1,passage,files:[{title:'Map',page:49}]}]};
  const after=e.makeIndex(m,false), scope={period:'history',q:''};
  assert.equal(e.search(before,[],{...scope,featured:true}),null);
  assert.equal(e.search(after,['affordable'],{...scope,featured:true}).hits.length,1);
  assert.equal(e.fingerprint(e.search(before,[],scope),scope),e.fingerprint(e.search(after,[],scope),scope));
  assert.equal(e.buildIssues([after]).get(salida+'/ordinance-2026-28').events.length,1);
  assert.equal(e.supportingGroups(after)[0].path,'?period=all&record='+m.id+'&item=9');
  assert.match(e.supportingPanel(after,e.displayEntries(after.entries)[1],true),/#page=49/);
  for (const change of [{draft:true},{unconfirmed:true},{agendaItems:[passage,'9. Replacement']},
                       {agendaItems:[passage,passage]}]) {
    const revised=e.makeIndex({...m,...change},false);
    assert.equal(revised.featured,undefined);
    assert.equal(e.search(revised,['affordable'],scope),null);
  }
});

test('Springs distinguishes missing listings from inaccessible calendars and separates archived sessions',()=>{
  const e=setup();
  const id='co-city-colorado-springs';
  vm.runInContext(`areas={'co-city-colorado-springs':{city:'Colorado Springs',state:'CO',kind:'city',
    zone:'America/Denver',calendarCheck:'error',scheduleChecks:{expanded:null,events:null,city:0,mytown:0}}};
    meetings=[{area:'co-city-colorado-springs',upcoming:true,unconfirmed:true}];`,e);
  const warning=e.calendarWarning([id]);
  assert.match(warning,/Legistar unavailable/);
  assert.match(warning,/No matching council dates/);
  assert.match(warning,/coloradosprings.gov\/calendar/);
  assert.match(warning,/1 unconfirmed date/);
  vm.runInContext('areas["co-city-colorado-springs"].scheduleChecks.city=null',e);
  assert.doesNotMatch(e.calendarWarning([id]),/No matching/);
  assert.match(e.when({area:id,date:'2026-10-26',time:'5:30 PM',archived:true}),/5:30 PM MT/);
  assert.match(e.stageNote({cityNotice:true,status:'Scheduled'}),/Check Legistar/);
});

test('readiness groups count each date once and never promote a retained agenda or a cancellation',()=>{
  const e=setup();
  const ready={upcoming:true,status:'Scheduled',agenda:'https://example.org/a.pdf',agendaItems:[]};
  const rows=[ready,{...ready,draft:true},{...ready,unconfirmed:true,draft:true},
    {...ready,status:'Canceled'},{...ready,agenda:null}];
  assert.deepEqual({...e.stageCounts(rows)},{ready:1,draft:1,calendar:1,unconfirmed:1,canceled:1});
  assert.equal(e.agendaStage({...ready,agenda:'javascript:alert(1)'}),'calendar');
  assert.match(e.stageNote(ready),/Searchable text is unavailable/);
  assert.match(e.stageNote({...ready,agendaUnavailable:true}),/could not retrieve/);
  assert.match(e.stageNote(rows[2]),/could not be rechecked/);
  const stages=rows.map(m=>({m:{...m,date:'2027-01-05'}})).reverse().sort(e.stageOrder);
  assert.deepEqual(stages.map(x=>e.agendaStage(x.m)),['ready','draft','calendar','unconfirmed','canceled']);
});

test('coverage separates calendar-only records, votes, motions and held links from actual outcomes',()=>{
  const e=setup();
  e.document={getElementById:()=>({hidden:false})};
  e.record={area:pueblo,status:'Scheduled',agendaItems:['R1 An Ordinance'],minutes:'https://example.org',
    motions:[[1,'Motion']],votes:{p1:[[0,'No']]},date:'2026-12-01',supporting:{items:[{}]},
    decisionReview:{decisions:[{}]},featured:[{}]};
  const r=vm.runInContext(`
    areas={'co-city-pueblo':{city:'Pueblo',kind:'city'}};
    people={p1:{area:record.area},p2:{area:'co-city-salida'}};
    meetings=[{upcoming:true,area:record.area,date:'2027-01-05',status:'Scheduled'},record];
    jurisdictionCoverage(record.area)`,e);
  assert.equal(r.stages.calendar,1);
  assert.equal(r.past,1);
  assert.equal(r.motions,1);
  assert.equal(r.votes,1);
  assert.equal(r.officials,1);
  assert.equal(r.decisions,0);
  assert.equal(r.documents,0);
  assert.equal(e.coverageTable([r],true).match(/>Held</g).length,2);
});

function countyOutcomeFixture() {
  const e=setup(),area='co-county-el-paso-county',id='a'.repeat(16),date='2026-07-23',checked='2026-12-18';
  const source='https://www.agendasuite.org/iip/elpaso/meeting/details/2706';
  const agenda='https://www.agendasuite.org/iip/elpaso/file/getfile/54524';
  const subject='Test rezoning (Parcel No. 6115011001) (P-26-001)',choices='YNYYN',time='9:00 AM';
  const item={vote:8518,item:'7',itemId:9350,reference:'439/2026',status:'MOTION CARRIED TO DENY',choices,subject};
  const row={area,id,date,status:'Scheduled',source,agenda,session:'Board of County Commissioners',time,
    minutes:source+'#minutes',countySession:'Land use',countyChecked:checked,agendaItems:['7. '+subject],
    motions:[[null,'7. '+subject+' '+item.status]],countyVotes:[8518],
    countyRollCalls:{8518:{index:0,checked,tally:[3,2,0],choices}},
    countyDecisions:{record:id,date,session:'Land use',time,agenda,source,checked,items:[item]},
    votes:Object.fromEntries([...choices].map((value,i)=>['c'+i,[[0,value==='Y'?'Yes':'No']]]))};
  const fresh={hidden:true};
  e.document={getElementById:()=>fresh};
  e.roster=Object.fromEntries(Array.from({length:5},(_,i)=>
    ['c'+i,{name:'Example '+i,area,district:i+1,voteThrough:'2027-01-11'}]));
  vm.runInContext('people=roster; areas={"co-county-el-paso-county":{city:"El Paso County",kind:"county"}}; indexedAt=Date.now()',e);
  const index=()=>{
    e.indexed=e.makeIndex(structuredClone(row),false);
    vm.runInContext('meetings=[indexed]',e);
    return e.indexed;
  };
  return {e,row,item,index,area,fresh};
}

test('county results join only matching public records, votes and proposals',()=>{
  const {e,row,index,fresh}=countyOutcomeFixture(),m=index();
  const [d]=e.verifiedDecisions(m);
  assert.equal(e.proposalDecision(m,m.entries[0]),d);
  assert.equal(vm.runInContext('resultLabel',e)(d),'Request denied 3–2');
  assert.equal(d.file,'P-26-001');
  assert.equal(d.parcel,'6115011001');
  assert.equal(e.decisionVote(m,d,'c0'),'Yes');
  assert.equal(e.decisionVote(m,d,'c1'),'No');
  const brief=e.briefDecision(m,d);
  assert.match(brief.label,/Request denied/);
  assert.match(brief.body,/supported denial/);
  assert.equal(brief.sources.length,3);
  assert.match(brief.sources[0].url,/agendaitem\/details\/9350$/);
  assert.match(brief.sources[2].url,/voting\/details\/8518$/);
  for (const change of [r=>r.id+='x',r=>r.time='8:00 AM',r=>r.countySession='Board',r=>r.unconfirmed=true,
    r=>r.draft=true,r=>r.minutesDraft=true,r=>r.archived=true,r=>r.status='Canceled',r=>r.agenda+='0',
    r=>r.motions[0][1]+=' changed',r=>r.countyVotes[0]=999,r=>delete r.votes,r=>r.countyRollCalls[8518].tally=[2,3,0],
    r=>r.countyDecisions.items[0].choices='YYNYN',r=>r.countyDecisions.items[0].status='MOTION CARRIED',
    r=>r.countyDecisions.items[0].itemId='../bad',r=>r.countyDecisions.items.push({...r.countyDecisions.items[0]})]) {
    const copy=structuredClone(row);
    change(copy);
    assert.equal(e.verifiedDecisions(e.makeIndex(copy,false)).length,0);
  }
  assert.equal(e.verifiedDecisions(e.makeIndex(row,true)).length,0);
  row.agendaItems.push(row.agendaItems[0]);
  const repeated=index();
  assert.equal(e.proposalDecision(repeated,repeated.entries[0]),undefined);
  fresh.hidden=false;
  assert.equal(e.verifiedDecisions(m).length,0);
  fresh.hidden=true;
  vm.runInContext('indexedAt-=3*86400000',e);
  assert.equal(e.verifiedDecisions(m).length,0);
});

test('county decision watches isolate Pueblo, hold conflicts and report a change of action at the same tally',()=>{
  const {e,row,item,index,area}=countyOutcomeFixture();
  index();
  const make=filters=>({scope:e.decisionScope({q:'',member:'',choice:'',split:true,decisionDate:'',...filters}),seen:{},pending:[]});
  const city=make({}),county=make({area});
  assert.equal(e.decisionRows(city).size,0);
  assert.equal(e.decisionRows(county).size,1);
  assert.equal(e.compareWatch(county,true),0);
  const replace=status=>{
    row.motions[0][1]='7. '+item.subject+' '+status;
    item.status=status;
    index();
  };
  replace('MOTION DENIED');
  assert.equal(e.decisionRows(county).size,0);
  assert.equal(e.compareWatch(county,false),0);
  assert.equal(Object.keys(county.seen).length,1);
  replace('MOTION CARRIED');
  assert.equal(e.compareWatch(county,false),1);
  assert.equal(e.compareWatch(county,false),0);
  assert.match(e.decisionNotices(county,0),/Motion passed 3–2/);
  assert.equal(e.decisionRows(city).size,0);
});

test('county names need the five districts, matching link, vote groups, count and eligible date',()=>{
  const e=setup(), area='co-county-el-paso-county';
  e.roster=Object.fromEntries(Array.from({length:5},(_,i)=>
    ['c'+i,{name:'Example '+i,area,district:i+1,voteThrough:'2027-01-11'}]));
  vm.runInContext('people=roster',e);
  const source='https://www.agendasuite.org/iip/elpaso/meeting/details/17';
  const m={area,date:'2027-01-11',status:'Scheduled',source,countySession:'Board',
    minutes:source+'#minutes',countyChecked:'2027-01-15',motions:[[null,'5.a. Motion']],countyVotes:[23],
    countyRollCalls:{23:{index:0,checked:'2027-01-15',tally:[2,1,1],choices:'YYNSA'}},
    votes:{c0:[[0,'Yes']],c1:[[0,'Yes']],c2:[[0,'No']]}};
  assert.ok(e.validVotingRecord(m));
  for(const edit of [r=>r.countyVotes=[24],r=>r.countyRollCalls[23].index=1,
    r=>r.countyRollCalls[23].tally=[3,0,1],r=>r.votes.c3=[[0,'Yes']],r=>delete r.votes.c2,
    r=>r.date='2027-01-12',r=>r.minutes='https://example.org',r=>r.draft=true,r=>r.unconfirmed=true,
    r=>r.countySession='Informal',r=>r.countyRollCalls[23].choices='YNYSA']) {
    const row=structuredClone(m);
    edit(row);
    assert.equal(e.validVotingRecord(row),false);
  }
  e.roster.c1.district=1;
  assert.equal(e.validVotingRecord(m),false);
});

test('Manitou names require a matching record, full roster, exact motion, page and named No votes',()=>{
  const e=setup(), area='co-city-manitou-springs';
  e.roster=Object.fromEntries(Array.from({length:7},(_,i)=>
    ['c'+i,{name:'Example '+i,area,voteFrom:'2026-01-07',voteThrough:'2028-01-03'}]));
  vm.runInContext('people=roster',e);
  const source='https://manitouspringsco.portal.civicclerk.com/event/11/overview/files';
  const minutes='https://manitouspringsco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=73,plainText=false)';
  const id='0123456789abcdef', date='2026-11-02', quote='Example named dissent';
  const m={id,area,date,status:'Scheduled',source,minutes,session:'City Council Special Meeting',
    motions:[[8,quote]],votes:{c0:[[0,'No']]},manitouDissents:{record:id,day:date,source,minutes,
    checked:'2026-12-15',items:[{index:0,page:8,quote,members:['c0']}]}};
  assert.ok(e.validVotingRecord(m));
  for (const edit of [r=>r.minutesDraft=true,r=>r.draft=true,r=>r.unconfirmed=true,r=>r.upcoming=true,
    r=>r.id='invalid',r=>r.date='2026-01-06',r=>r.minutes+='1',r=>r.source+='1',r=>delete r.manitouDissents,
    r=>r.votes.c0[0][1]='Yes',r=>r.motions[0][0]=4,r=>r.motions[0][1]='Replacement',
    r=>r.manitouDissents.items[0].members=['c1'],r=>r.votes.c1=[[0,'Yes']],
    r=>r.manitouDissents.items[0].index=1,r=>r.manitouDissents.checked='2026-10-10']) {
    const row=structuredClone(m);
    edit(row);
    assert.equal(e.validVotingRecord(row),false);
  }
  e.roster.c5.voteThrough='2026-11-01';
  assert.equal(e.validVotingRecord(m),false);
});

test('Alamosa requires a signed revision, consecutive pages and an unambiguous named dissent',()=>{
  const e=setup(),area='co-city-alamosa';
  e.roster=Object.fromEntries(['Michael Carson','Jan Vigil','Jackie Vigil','Liz Hensley','Ty Coleman','Mark Martinez','Dawn Krebs']
    .map((name,i)=>['c'+i,{area,name,voteFrom:'2026-01-01',voteThrough:'2027-10-31'}]));
  vm.runInContext('people=roster',e);
  const host='https://cityofalamosa.community.diligentoneplatform.com';
  const source=host+'/Portal/MeetingInformation.aspx?Org=Cal&id=177';
  const minutes=host+'/document/26511/?lastModified=639330654084100000';
  const id='abcdef012345abcd',date='2026-11-18';
  function record(person,speaker) {
    const quote='Example motion. Carried 5 to 1 with Councilor '+speaker+' casting the no vote.';
    return {id,area,source,date,minutes,signedMinutes:true,session:'City Council Regular Meeting',status:'Scheduled',
      motions:[[2,quote]],votes:{[person]:[[0,'No']]},alamosaDissents:{record:id,day:date,source,minutes,
      checked:'2026-12-18',items:[{page:2,endPage:3,index:0,quote,members:[person]}]}};
  }
  assert.ok(e.validVotingRecord(record('c1','Jan Vigil')));
  assert.ok(e.validVotingRecord(record('c2','Jackie Vigil')));
  assert.equal(e.validVotingRecord(record('c2','Vigil')),false);
  assert.equal(e.validVotingRecord(record('c2','Carson')),false);
  const m=record('c0','Carson');
  assert.ok(e.validVotingRecord(m));
  for (const edit of [r=>r.minutesDraft=true,r=>r.source+='9',r=>r.signedMinutes=false,r=>r.draft=true,
    r=>r.minutes+='#other',r=>r.session='City Council Work Session',r=>r.motions[0][0]=1,
    r=>r.alamosaDissents.items[0].endPage=4,r=>r.votes.c3=[[0,'Yes']],r=>r.votes.c0=[[0,'Yes']]]) {
    const row=structuredClone(m);
    edit(row);
    assert.equal(e.validVotingRecord(row),false);
  }
  e.roster.c0.voteThrough='2026-11-17';
  assert.equal(e.validVotingRecord(m),false);
});

test('Chaffee checks the exact result, eligible commissioner districts, motion pages and nonvoter',()=>{
  const e=setup(),area='co-county-chaffee-county';
  e.roster=Object.fromEntries(['Lucrezi','Armstrong','Wood'].map((name,i)=>
    ['c'+i,{area,name,district:i+1,voteFrom:'2026-01-01',voteThrough:'2027-01-11'}]));
  vm.runInContext('people=roster',e);
  const source='https://chaffeecoco.portal.civicclerk.com/event/21/overview/files';
  const minutes='https://chaffeecoco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=89,plainText=false)';
  const quote='The motion carried unanimously with Commissioners Armstrong and Lucrezi voting FOR the motion. Commissioner Wood did not vote because he was ineligible.';
  const id='abcdef1234567890',date='2026-06-16';
  const m={id,area,date,source,minutes,status:'Scheduled',session:'Board of County Commissioners',
    motions:[[4,quote]],votes:{c0:[[0,'Yes']],c1:[[0,'Yes']]},
    chaffeeRollCalls:{record:id,day:date,source,minutes,checked:'2026-06-20',
      items:[{index:0,page:4,endPage:5,quote,choices:'YYX',outcome:'nonvoter'}]}};
  assert.ok(e.validVotingRecord(m));
  for (const edit of [r=>r.votes.c2=[[0,'No']],r=>r.draft=true,r=>r.unconfirmed=true,
    r=>r.minutesDraft=true,r=>r.id='changed',r=>r.motions[0][0]=3,r=>r.motions[0][1]='Changed',
    r=>r.minutes+='#other',r=>r.source+='1',r=>delete r.chaffeeRollCalls,
    r=>r.chaffeeRollCalls.items[0].choices='YXY',r=>r.chaffeeRollCalls.items[0].outcome='carried',
    r=>r.chaffeeRollCalls.items[0].endPage=7,r=>r.chaffeeRollCalls.checked=date]) {
    const row=structuredClone(m);
    edit(row);
    assert.equal(e.validVotingRecord(row),false);
  }
  e.roster.c0.voteThrough='2026-06-15';
  assert.equal(e.validVotingRecord(m),false);
});

test('Trinidad binds named votes to the checked minutes, original term and exact choices',()=>{
  const e=setup(), area='co-city-trinidad';
  e.roster=Object.fromEntries(['Michaels','Peters','Ruscetti','Shew','Trujillo','Vanore','Williamson'].map((name,i)=>
    ['c'+i,{name,area,voteFrom:[3,6].includes(i)?'2020-01-07':'2026-01-07',voteThrough:'2027-12-31'}]));
  vm.runInContext('people=roster',e);
  const date='2023-06-06',id='deadbeef12345678',checked='2026-12-17';
  const source='https://www.trinidad.co.gov/government/agendas___minutes/2023.php';
  const minutes='https://cms2.revize.com/revize/trinidadco/Minutes.pdf?t=2345';
  const quote='The motion carried with all Council members voting aye except Councilmember Williamson who cast a dissenting vote.';
  const m={id,area,date,source,minutes,session:'City Council Regular Meeting',status:'Scheduled',trinidadChecked:checked,
    motions:[[1,quote]],votes:{c6:[[0,'No']]},trinidadVotes:{record:id,day:date,minutes,checked,
      items:[{index:0,page:1,endPage:2,quote,yes:[],no:['Williamson'],linked:{Williamson:'c6'}}]}};
  assert.ok(e.validVotingRecord(m));
  for (const edit of [r=>delete r.trinidadVotes,r=>r.draft=true,r=>r.minutesDraft=true,r=>r.upcoming=true,
    r=>r.unconfirmed=true,r=>r.source+='2',r=>r.minutes+='2',r=>r.id='changed',r=>r.trinidadChecked='2026-12-18',
    r=>r.motions[0][1]='replacement',r=>r.votes.c3=[[0,'Yes']],r=>r.votes.c6=[[0,'Yes']],
    r=>r.trinidadVotes.items[0].no=['Shew'],r=>r.trinidadVotes.items[0].linked.Williamson='c0',
    r=>r.trinidadVotes.items[0].endPage=3]) {
    const row=structuredClone(m);
    edit(row);
    assert.equal(e.validVotingRecord(row),false);
  }
  e.roster.c6.voteFrom='2024-01-03';
  assert.equal(e.validVotingRecord(m),false);
});

test('full packets stay bound to a current meeting and outside item evidence',()=>{
  const e=setup(), fresh={hidden:true};
  e.document={getElementById:()=>fresh};
  vm.runInContext("indexedAt=Date.now();asOf='2026-12-20'",e);
  const file=n=>'https://chaffeecoco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+n+',plainText=false)';
  const p={id:'a'.repeat(16),date:'2026-12-14',time:'9:00 AM',area:chaffee,session:'BOCC Work Session',
    source:'https://chaffeecoco.portal.civicclerk.com/event/42/overview/files',agenda:file(1)};
  const row={...p,status:'Scheduled',agendaItems:['Budget'],fullPacket:{...p,file:2,checkedAt:new Date().toISOString()}};
  assert.equal(e.meetingPacket(row),file(2));
  assert.equal(e.supportingGroups(row).length,0);
  for (const k of Object.keys(p)) assert.equal(e.meetingPacket({...row,[k]:p[k]+'x'}),'');
  for (const patch of [{file:1},{file:'2'},{file:-1},{checkedAt:'2020-01-01'}])
    assert.equal(e.meetingPacket({...row,fullPacket:{...row.fullPacket,...patch}}),'');
  for (const k of ['draft','archived','unconfirmed','agendaUnavailable'])
    assert.equal(e.meetingPacket({...row,[k]:true}),'');
  fresh.hidden=false;
  assert.equal(e.meetingPacket(row),'');
  fresh.hidden=true;
  vm.runInContext('indexedAt-=3*86400000',e);
  assert.equal(e.meetingPacket(row),'');
});

test('recordings bind the item, meeting and date, and hide stale or offline markers',()=>{
  const e=setup(), fresh={hidden:true};
  e.document={getElementById:()=>fresh};
  vm.runInContext("indexedAt=Date.now();asOf='2026-12-20'",e);
  const b={area:'co-city-colorado-springs',id:'a'.repeat(16),date:'2026-11-09',time:'9:00 AM',
    session:'City Council Work Session',source:'https://coloradosprings.legistar.com/Calendar.aspx',agenda:null,countySession:null};
  const passage='7.A. An ordinance to dissolve the district';
  const video={...b,checkedAt:new Date().toISOString(),media:2735,points:[{at:3459,label:'7.A',position:0,passage}]};
  const m={...b,status:'Scheduled',recording:video,agendaItems:[passage]};
  const entry={type:'agenda',text:passage};
  assert.match(e.itemRecording(m,entry),/entrytime=3459.*57:39/);
  assert.equal(e.videoTime(3729),'1:02:09');
  assert.equal(e.itemRecording(m,{...entry,topic:{shared:true}}),'');
  assert.equal(e.itemRecording({...m,agendaItems:['withdrawn']},entry),'');
  assert.equal(e.fullRecording({...m,time:'5:30 PM'}),'');
  assert.equal(e.fullRecording({...m,unconfirmed:true}),'');
  assert.equal(e.fullRecording({...m,recording:{...video,media:'javascript:test'}}),'');
  assert.equal(e.fullRecording({...m,recording:{...video,checkedAt:'2020-01-01'}}),'');
  assert.equal(e.itemRecording({...m,recording:{...video,points:[...video.points,{at:3459,group:'Consent calendar'}]}},entry),'');
  fresh.hidden=false;
  assert.equal(e.fullRecording(m),'');
  fresh.hidden=true;
  vm.runInContext('indexedAt-=3*86400000',e);
  assert.equal(e.fullRecording(m),'');
});

test('a group marker is never a jump to an individual county decision',()=>{
  const e=setup();
  e.document={getElementById:()=>({hidden:true})};
  vm.runInContext("indexedAt=Date.now();asOf='2026-12-20'",e);
  const b={area:'co-county-el-paso-county',id:'a'.repeat(16),date:'2026-12-10',time:'9:00 AM',agenda:null,
    session:'Board of County Commissioners',source:'https://www.agendasuite.org/iip/elpaso/meeting/details/1',countySession:'Land use'};
  const passage='7. Land use application MOTION CARRIED';
  const m={...b,countyChecked:'2026-12-20',status:'Scheduled',motions:[[null,passage]],
    recording:{...b,media:179,checkedAt:new Date().toISOString(),points:[
      {at:469,group:'Land Use Consent Calendar'},{at:521,label:'7',motion:0,passage}]}};
  assert.match(e.recordingIndex(e.recordingFor(m)),/Group · Land Use Consent Calendar/);
  assert.match(e.decisionRecording(m,{item:'5.a',rollCall:{motion:1}}),/Full recording/);
  assert.match(e.decisionRecording(m,{item:'7',rollCall:{motion:0}}),/event\/179\/s\/521/);
  assert.equal(e.fullRecording({...m,countyRetained:true}),'');
});

test('the place directory separates monitored bodies from candidates and has all map points',()=>{
  const e=setup();
  const rows=vm.runInContext('placeDirectory',e), maps=vm.runInContext('placeMaps',e);
  assert.equal(rows.length,14);
  assert.equal(rows.filter(p=>p.status==='active').length,8);
  assert.equal(new Set(rows.map(p=>p.id)).size,14);
  assert.equal(new Set(rows.map(p=>p.code)).size,14);
  for (const p of rows) {
    const point=maps[p.state][p.code];
    assert.ok(maps.US[p.state] && point[0]>0 && point[0]<760 && point[1]>0 && point[1]<480);
    assert.equal(new URL(p.source).protocol,'https:');
    const params=new URL(e.placeURL(p.state,p.id),'https://example.org').searchParams;
    params.set('state','ZZ');
    const scope=e.placeScope(params);
    assert.equal(scope.state,p.state);
    assert.equal(scope.area,p.id);
    assert.equal(scope.mode,'coverage');
    if (p.status==='candidate') assert.equal(e.placeHealth(p),'candidate');
  }
  const input=new URL('https://example.org?view=places&state=constructor&area=__proto__');
  assert.equal(e.placeScope(input.searchParams).state,'');
  assert.equal(e.placeScope(input.searchParams).area,'');
});

test('calendar warnings preserve monitoring and backups mark updates interrupted without erasing history',()=>{
  const e=setup(), freshness={hidden:true};
  e.document={getElementById:()=>freshness};
  const p=vm.runInContext("placeDirectory.find(p=>p.id==='co-city-colorado-springs')",e);
  e.source={state:'CO',city:p.name,calendarCheck:'error'};
  vm.runInContext("loaded=true;indexedAt=Date.now();areas={'co-city-colorado-springs':source}",e);
  assert.equal(e.placeHealth(p),'active');
  assert.match(e.placeDetails(p),/Calendar check failed/);
  freshness.hidden=false;
  assert.equal(e.placeHealth(p),'paused');
  assert.ok(e.placeDetails(p).includes(p.source));
  freshness.hidden=true;
  vm.runInContext('indexedAt-=3*86400000',e);
  assert.equal(e.placeHealth(p),'paused');
  vm.runInContext('indexedAt=Date.now();source.state="TX"',e);
  assert.equal(e.placeHealth(p),'paused');
  assert.doesNotMatch(e.placeDetails(p),/period=upcoming/);
  assert.equal(e.placeHealth({...p,status:'building'}),'building');
});
