'use strict';

const salidaMembers=['suzanne-fontana','aaron-stephens','wayles-martin','alisa-pappenfort','joey-rovinsky','shelley-schreiner'];
const guidePortals=new Map([['co-city-salida','salidaco'],['co-city-pueblo','puebloco']]);
const guideFile=(portal,file)=>'https://'+portal+'.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+file+',plainText=false)';
const salidaFile=file=>guideFile('salidaco',file);

// A definition stays with its source and jurisdiction. Only include it in a
// guide that has checked its applicability to the decision under review.
const guideTerms={
  'salida-consent':{term:'Consent agenda',definition:'Council takes one vote on several items together. A member can ask to discuss an item separately.',file:1471,page:1},
  'salida-land-banking':{term:'Land banking',definition:'Here, a housing authority seeks grant money to buy land for future affordable housing.',file:1487,page:50},
  'salida-ami':{term:'Area median income (AMI)',definition:'The income halfway up the local income range. Housing programs use a percentage of this figure as a benchmark.',file:1487,page:51},
  'salida-closing':{term:'Closing',definition:'The step when the parties complete the sale and transfer ownership.',file:1487,page:63}
};
function guideTerm(id) {
  const {term,definition,file,page}=guideTerms[id];
  return '<p class="definition"><b>'+esc(term)+'</b> · '+esc(definition)+' '+
    link('p. '+page,salidaFile(file)+'#page='+page,'file')+'</p>';
}

// Match the reviewed record separately from the editorial text. A newly
// indexed motion or a replacement document needs review before reuse.
function reviewedEvent(item,step) {
  const portal=guidePortals.get(item.area);
  if (!portal) return;
  const row=item.events.find(({m})=>m.id===step.id);
  if (!row) return;
  const {m,hits}=row;
  if (m.area!==item.area || m.date!==step.date || m.status!=='Scheduled' || m.unconfirmed || m.draft) return;
  if ((m.minutes||null)!==(step.file?guideFile(portal,step.file):null)) return;
  if (step.event && m.source!=='https://'+portal+'.portal.civicclerk.com/event/'+step.event+'/overview/files') return;
  const agenda=hits.filter(e=>e.type==='agenda');
  if (step.agenda) {
    if (m.agenda!==guideFile(portal,step.agenda) || agenda.length!==1) return;
    const text=plain(agenda[0].text);
    // A briefing can omit the number printed in front of the agenda item.
    const prefix=step.number+'. ';
    if (textHash(step.number && text.startsWith(prefix)?text.slice(prefix.length):text)!==step.excerpt) return;
  } else if (agenda.length) return;
  // A motion without a source link is excluded from the public index, but
  // its presence is enough to require another review of the recorded action.
  const motions=m.entries.filter(e=>e.type==='minutes' && issueReference(m.area,e.text)===item.slug);
  if (step.motion) {
    if (m.upcoming || motions.length!==1 || motions[0].page!==step.page ||
        textHash(plain(motions[0].text))!==step.motion) return;
  } else if (motions.length) return;
  return {m,entry:motions[0]};
}

function reviewedGuide(item,index) {
  if (item.area==='co-city-pueblo' && item.slug==='project-26-020' && typeof sewerGuide==='function') return sewerGuide(item);
  if (item.area!=='co-city-salida') return;
  if (item.slug==='ordinance-2026-18' && typeof zoningGuide==='function') return zoningGuide(item,index);
  if (item.slug==='ordinance-2026-28' && typeof housingGuide==='function') return housingGuide(item);
  if (item.slug!=='ordinance-2026-23') return;
  const steps=[
    {id:'fda9c15ce0edd21a',date:'2026-08-18',file:1401,page:3,motion:'tf2o17',
      agenda:1396,excerpt:'oqcbnc',column:'First',
      stage:'First reading',result:'Advanced 4–2',no:['suzanne-fontana','aaron-stephens']},
    {id:'2a58cefaf7a247d4',date:'2026-09-15',file:1431,page:2,motion:'1190ioh',
      column:'Final',stage:'Final vote',result:'Adopted 5–1',no:['suzanne-fontana']}
  ];
  const members=salidaMembers;
  if (item.events.length!==steps.length) return;
  for (const step of steps) {
    const record=reviewedEvent(item,step);
    if (!record) return;
    const {m,entry}=record;
    const votes=Object.entries(m.votes||{}).flatMap(([id,rows])=>
      rows.filter(([index])=>index===entry.index).map(([,vote])=>[id,vote]));
    step.votes=new Map(votes);
    if (votes.length!==members.length || !members.every(name=>{
      const id=item.area+'-'+name;
      return people[id]?.area===item.area && plain(people[id].name).replaceAll(' ','-')===name &&
        step.votes.get(id)===(step.no.includes(name)?'No':'Yes');
    })) return;
    step.source=link('Minutes · p. '+step.page,m.minutes+'#page='+step.page,'file');
  }
  const video=(label,seconds)=>link(label,'https://www.youtube.com/watch?v=q8sn4PRtohE&t='+seconds+'s');
  const page=(label,n)=>link(label,salidaFile(1418)+'#page='+n,'file');
  const concerns='Fontana questioned whether Eagle County’s cost estimates fit Salida and how long buyers would wait to recover higher upfront costs.';
  const questions=video('Construction costs · 46:08',2768)+video('Payback period · 48:15',2895);
  return {
    reviewed:'2026-12-15', steps, members:members.map(name=>item.area+'-'+name),
    title:'Building energy rules',
    timeline:'The August vote set a hearing date. The September vote approved the ordinance after the public hearing.',
    voteSummary:'Fontana voted no both times. Stephens voted no on advancing the proposal and yes after the public hearing.',
    indexedVotes:true,
    summary:'Salida’s “Electric Preferred” rule makes it easier to meet the energy code with all-electric systems in new buildings. Builders can still use gas or propane with extra efficiency measures. Existing homes and businesses can keep their current systems.',
    speaker:'co-city-salida-suzanne-fontana', concerns, questions,
    rollCall:video('Watch the vote · 1:16:22',4582),
    topics:[
      {id:'builders',title:'What changes for a new home?',body: `
        <p>Imagine two similar new homes. One runs entirely on electricity. The other has a gas furnace. Under one way of meeting the residential code, both used to require one extra package of energy upgrades. The home with gas now needs two.</p>
        <table aria-label="Additional efficiency packages under residential code R401.2.5, option 1">
          <thead><tr><th scope="col">New home</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
          <tbody><tr><th scope="row">All-electric</th><td>1 package</td><td>1 package</td></tr>
          <tr><th scope="row">Mixed fuel</th><td>1 package</td><td><b>2 packages</b></td></tr></tbody>
        </table>
        <p>For the mixed-fuel home, at least one package must improve how well the walls, roof or windows keep heat in or out. Other ways to meet the code have different rules.</p>
        <div class="source-links">${page('Residential rules · p. 115',115)}${page('City overview · pp. 123–124',123)}</div>`},
      {id:'scope',title:'Who is affected? Can I keep my gas stove?',body: `
        <p><b>Yes.</b> The city says existing homes and businesses can keep their gas and propane systems, including stoves and furnaces.</p>
        <p>For new construction, builders, contractors and buyers choosing gas or propane need to plan for extra efficiency measures. Those could include better air sealing or a more efficient heating system. Commercial buildings have their own requirements.</p>
        <div class="source-links">${page('City guidance · p. 124',124)}${page('Commercial rules · p. 112',112)}${video('Staff explanation · 14:03',843)}</div>`},
      {id:'code',title:'What are Chapter 18 and the IECC?',body: `
        <p><b>Chapter 18</b> contains Salida’s building and construction rules. This ordinance changes § 18-13-30, the section where Salida makes local changes to the energy code.</p>
        <p>The <b>International Energy Conservation Code (IECC)</b> is a model set of minimum energy standards for buildings, covering things like insulation, windows and heating. Adopting it “by reference” makes that published standard part of the local rules.</p>
        <div class="source-links">${page('Local amendment · p. 112',112)}${link('Code Council introduction · p. iii','https://shop.iccsafe.org/media/wysiwyg/material/3800S21-TOC.pdf#page=2','file')}</div>
        <p>Salida already used the 2021 edition. In 2024 the city backed an electric preference. In May 2026 Chaffee County adopted it in Ordinance 2026-01. Salida then voted on whether to follow the county, which handles building inspections for the city.</p>
        <div class="source-links">${page('City staff history · p. 109',109)}</div>
        ${index.get('co-county-chaffee-county/ordinance-2026-01')?.search.includes('international energy conservation code')?
          issueLink('co-county-chaffee-county','ordinance-2026-01','See the county’s earlier meetings'):''}`},
      {id:'debate',title:'Why did people disagree?',body: `
        <p><b>In favor.</b> City staff said the change would give builders consistent rules across the city and county. Supporters argued that more efficient buildings could reduce emissions as the electric grid gets cleaner.</p>
        <div class="source-links">${page('City goals · p. 123',123)}${page('Staff analysis · p. 126',126)}${video('Case for adoption · 58:17',3497)}</div>
        <p><b>Concerns.</b> Speakers questioned whether the extra work would raise home prices and whether favoring electricity would limit people’s practical choice of fuel.</p>
        <div class="source-links">${video('Public hearing · 34:33',2073)}${video('Council discussion · 59:08',3548)}</div>
        <p><b>Still uncertain.</b> The hearing did not establish one cost or payback period for a Salida household. The estimates depend on the home, the equipment and future utility rates.</p>`},
      {id:'fontana',title:'What did Suzanne Fontana say?',body: `
        <p>At the September 15 hearing, <b>Fontana raised concerns about affordability.</b> ${concerns}</p>
        <div class="source-links">${questions}</div>
        <p>Staff addressed Fontana by name in this exchange. The minutes record her two no votes without specifying why she voted that way.</p>
        <p class="source-note">This summary uses automated captions from the city recording. Speaker labels are incomplete. Check the video before quoting.</p>
        ${guideProfile(item,'co-city-salida-suzanne-fontana','See Fontana’s two votes')}`}
    ]
  };
}

function guideProfile(item,id,label) {
  return '<button class="guide-profile" data-member="'+esc(id)+'" data-motion="'+esc(item.name)+'">'+
    esc(label)+icon('arrow')+'</button>';
}

function renderGuide(item) {
  const {steps,members,topics,reviewed,rollCall,voteSummary,indexedVotes}=item.guide;
  const missing=current.guide && !topics.some(t=>t.id===current.guide) &&
    !(current.guide==='votes' && members.length);
  const sections=topics.map(t=>`
    <details name="guide-topic" data-topic="${t.id}"${current.guide===t.id?' open':''}>
      <summary>${esc(t.title)}</summary>
      <div class="answer">${t.body}</div>
    </details>`).join('');
  const stages=steps.map(step=>`
    <div class="vote-step">
      <div><time datetime="${step.date}">${stamp(step.date)}</time> · ${esc(step.stage)}</div>
      <div class="bar"><b>${esc(step.result)}</b>${step.source}</div>
    </div>`).join('');
  const rows=members.map(id=>`<tr><th scope="row">${indexedVotes?guideProfile(item,id,people[id].name):esc(people[id].name)}</th>
    ${steps.map(step=>'<td>'+step.votes.get(id)+'</td>').join('')}</tr>`).join('');
  return `<section class="guide" aria-labelledby="guide-title">
    <div class="guide-head bar"><h2 id="guide-title">${icon('book')} Help me understand</h2>
      <small>Research pilot · Reviewed ${stamp(reviewed)}</small></div>
    <div class="guide-body">
      <div class="topics">${missing?'<p class="note">The linked section is unavailable for these records. Other reviewed sections are still available.</p>':''}${sections}</div>
      <div class="vote-panel">
        <h3>How the council voted</h3>${stages}
        <p>${esc(voteSummary)}</p>
        ${members.length?`<details name="guide-topic" data-topic="votes"${current.guide==='votes'?' open':''}><summary>See all six council members</summary>
          <table aria-label="Council votes on ${esc(item.name)}">
            <thead><tr><th scope="col">${indexedVotes?'Voting history':'Member'}</th>${steps.map(step=>'<th scope="col">'+esc(step.column)+'</th>').join('')}</tr></thead>
            <tbody>${rows}</tbody>
          </table>
          <div class="source-links">${rollCall}</div>
        </details>`:''}
      </div>
    </div>
  </section>`;
}

// Keep the most recently opened question in Share links and across record dialogs.
function bindGuide() {
  const panels=all('.guide details');
  for (const panel of panels) panel.ontoggle=()=>{
    if (!panel.isConnected) return;
    const topic=panels.find(el=>el.open)?.dataset.topic||'';
    if (topic===current.guide) return;
    document.querySelector('.guide .topics > .note')?.remove();
    const url=new URL(location.href);
    if (topic) url.searchParams.set('guide',topic);
    else url.searchParams.delete('guide');
    current.guide=topic;
    history.replaceState({},'',url);
  };
}

function guideVote(item,m,id) {
  const guide=item.guide;
  const step=guide.steps.find(s=>s.id===m.id);
  if (!step?.votes.has(id)) return '';
  const remarks=id===guide.speaker && step===guide.steps.at(-1);
  return `<div class="vote-context">
    <b>${esc(guide.title)} · ${esc(step.stage)} · ${esc(step.result)}</b>
    ${remarks?'<p>At the hearing, '+esc(guide.concerns)+'</p><div class="source-links">'+guide.questions+'</div>':''}
    ${issueLink(item.area,item.slug,'Understand this vote',remarks?'fontana':'votes')}
  </div>`;
}
