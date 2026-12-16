'use strict';

// A guide is a dated reading of specific public records. Never attach one by
// number alone. Keep the source excerpts and watchlist fingerprints untouched.
function reviewedGuide(item,index) {
  if (item.area!=='co-city-salida' || item.slug!=='ordinance-2026-23') return;
  const steps=[
    {id:'fda9c15ce0edd21a',date:'2026-08-18',file:1401,page:3,motion:'tf2o17',
      stage:'First reading',result:'Advanced 4–2',no:['suzanne-fontana','aaron-stephens']},
    {id:'2a58cefaf7a247d4',date:'2026-09-15',file:1431,page:2,motion:'1190ioh',
      stage:'Final vote',result:'Adopted 5–1',no:['suzanne-fontana']}
  ];
  const members=['suzanne-fontana','aaron-stephens','wayles-martin','alisa-pappenfort','joey-rovinsky','shelley-schreiner'];
  const packet=file=>'https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+file+',plainText=false)';
  if (item.events.length!==steps.length) return;
  for (const [i,step] of steps.entries()) {
    const {m,hits}=item.events[i];
    const motions=hits.filter(e=>e.type==='minutes');
    const [entry]=motions;
    if (m.id!==step.id || m.date!==step.date || m.upcoming || m.status==='Canceled' ||
        m.minutes!==packet(step.file) || motions.length!==1 || entry.page!==step.page ||
        textHash(plain(entry.text))!==step.motion) return;
    const agenda=hits.filter(e=>e.type==='agenda');
    if (i===0 && (m.agenda!==packet(1396) || agenda.length!==1 || textHash(plain(agenda[0].text))!=='oqcbnc')) return;
    if (i===1 && agenda.length) return; // A newly indexed source needs review.
    const votes=Object.entries(m.votes||{}).flatMap(([id,rows])=>
      rows.filter(([index])=>index===entry.index).map(([,vote])=>[id,vote]));
    step.votes=new Map(votes);
    if (votes.length!==members.length || !members.every(name=>{
      const id=item.area+'-'+name;
      return people[id]?.area===item.area && plain(people[id].name).replaceAll(' ','-')===name &&
        step.votes.get(id)===(step.no.includes(name)?'No':'Yes');
    })) return;
    step.minutes=m.minutes+'#page='+step.page;
  }
  const video=(label,seconds)=>link(label,'https://www.youtube.com/watch?v=q8sn4PRtohE&t='+seconds+'s');
  const page=(label,n)=>link(label,packet(1418)+'#page='+n,'file');
  const concerns='Fontana questioned whether Eagle County’s cost estimates fit Salida and how long buyers would wait to recover higher upfront costs.';
  const questions=video('Construction costs · 46:08',2768)+video('Payback period · 48:15',2895);
  return {
    reviewed:'2026-12-15', steps, members:members.map(name=>item.area+'-'+name),
    title:'Building energy rules',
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
  const {steps,members,topics,reviewed,rollCall}=item.guide;
  const sections=topics.map(t=>`
    <details name="guide-topic" data-topic="${t.id}"${current.guide===t.id?' open':''}>
      <summary>${esc(t.title)}</summary>
      <div class="answer">${t.body}</div>
    </details>`).join('');
  const stages=steps.map(step=>`
    <div class="vote-step">
      <div><time datetime="${step.date}">${stamp(step.date)}</time> · ${esc(step.stage)}</div>
      <div class="bar"><b>${esc(step.result)}</b>${link('Minutes · p. '+step.page,step.minutes,'file')}</div>
    </div>`).join('');
  const rows=members.map(id=>`<tr><th scope="row">${guideProfile(item,id,people[id].name)}</th>
    ${steps.map(step=>'<td>'+step.votes.get(id)+'</td>').join('')}</tr>`).join('');
  return `<section class="guide" aria-labelledby="guide-title">
    <div class="guide-head bar"><h2 id="guide-title">${icon('book')} Help me understand</h2>
      <small>Research pilot · Reviewed ${stamp(reviewed)}</small></div>
    <div class="guide-body">
      <div class="topics">${sections}</div>
      <div class="vote-panel">
        <h3>How the council voted</h3>${stages}
        <p>Fontana voted no both times. Stephens voted no on advancing the proposal and yes after the public hearing.</p>
        <details name="guide-topic" data-topic="votes"${current.guide==='votes'?' open':''}><summary>See all six council members</summary>
          <table aria-label="Votes on the first reading and final adoption">
            <thead><tr><th scope="col">Voting history</th><th scope="col">First</th><th scope="col">Final</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
          <div class="source-links">${rollCall}</div>
        </details>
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
