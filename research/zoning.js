'use strict';

// Schematic of the same block on packet pages 159 and 152. Keep the two
// sources beside the diagrams so readers can inspect the actual boundaries.
function oakBlock(updated) {
  const fill=updated?'#ffc5c7':'#ac70c3';
  return `<svg viewBox="0 0 200 116" aria-hidden="true" focusable="false">
    <rect width="200" height="116" fill="#e9eeeb"/>
    <path d="M0 58H44 M44 0V116" fill="none" stroke="white" stroke-width="23"/>
    <text transform="translate(49 82) rotate(-90)" font-size="13" fill="#334a47">Oak St</text>
    <rect x="56" y="8" width="132" height="100" fill="${fill}"/>
    ${updated?`<defs><pattern id="pd-lines" width="13" height="13" patternUnits="userSpaceOnUse">
      <path d="M0 13L13 0" stroke="#008b90" stroke-width="1.5"/></pattern></defs>
      <rect x="56" y="8" width="132" height="100" fill="url(#pd-lines)" stroke="#008b90" stroke-width="2"/>`:''}
    <rect x="67" y="40" width="110" height="37" rx="5" fill="white"/>
    <text text-anchor="middle" x="122" y="56" font-size="16" font-weight="700" fill="#143a37">${updated?'MN + PD':'PD'}</text>
    <text text-anchor="middle" x="122" y="70" font-size="12" fill="#334a47">Dreamers Cir</text>
  </svg>`;
}

function zoningGuide(item,index) {
  const source=(label,file,n)=>link(label,salidaFile(file)+'#page='+n,'file');
  const packet=(label,n)=>source(label,1364,n);
  const first={id:'d8611c8b76871a03',event:653,date:'2026-06-16',agenda:1339,excerpt:'1lp87s',file:1369,
    stage:'First reading',result:'Advanced 6–0',source:source('Minutes · pp. 1–2',1369,1)};
  const final={id:'9bffc9bab4c9b162',event:641,date:'2026-07-07',agenda:1363,excerpt:'ocuzq4',file:1384,
    page:3,motion:'c7d74q',stage:'Final vote',result:'Map approved',source:source('Minutes · pp. 2–3',1384,2)};
  if (item.events.some(({m})=>m.id!==first.id && m.id!==final.id)) return;
  const steps=[first,final].filter(step=>reviewedEvent(item,step));
  if (!steps.length) return;
  const hasFirst=steps.includes(first), hasFinal=steps.includes(final);
  const topics=[];
  const openQuestion=hasFinal?'The record does not establish any new use or extra homes for this site.':
    'The July outcome is unconfirmed pending review.';
  if (hasFinal) {
    topics.push({id:'map',title:'What changed at 505 Oak Street?',body:`
      <p>Look just east of Oak Street for <b>Dreamers Circle</b>. Both maps show a planned development (PD). The update also shows which neighborhood zoning rules apply underneath it.</p>
      <div class="zone-compare">
        <figure>${oakBlock(false)}<figcaption><b>Before · PD</b>Purple showed a planned development. The base district was missing.</figcaption></figure>
        <figure>${oakBlock(true)}<figcaption><b>Update · MN + PD</b>Pink shows Mixed-Use Neighborhood. Teal stripes keep the planned development visible.</figcaption></figure>
      </div>
      <p class="source-note">Simplified diagrams of the July packet maps. Use the originals for boundaries.</p>
      <div class="source-links">${packet('Earlier map · p. 159',159)}${packet('Updated proposal · p. 152',152)}${packet('Staff list · p. 146',146)}</div>
      <p>The proposed map says June 16${hasFirst?', the date of the first reading':''}. Council approved the update on July 7. The printed date alone cannot establish when the new map took legal effect.</p>
      <div class="source-links">${packet('Ordinance §2 · p. 149',149)}${final.source}</div>`},
    {id:'uses',title:'Could an owner open a shop or add more homes?',body:`
      <p><b>The map alone cannot answer that.</b> The base district describes the general mix of housing and businesses the city wants here. The planned development overlay adds rules for this particular site.</p>
      <p>Before the correction, a reader had to look elsewhere to identify the base district. Now the map points to the MN rules. In both cases, an owner would still need to check the approved development plan and any amendments for the lot.</p>
      <p>For a proposed shop, ask city planners whether the plan allows that use on that lot. For more homes, ask how many units the plan authorizes and whether an amendment is needed.</p>
      <p class="definition"><b>Chapter 16</b> · Salida’s land use code. In the edition effective December 22, 2025, §16-2-50(a) describes MN and §16-2-70(f) explains how the approved plan applies.</p>
      <div class="source-links">${link('MN · code p. 23','https://www.cityofsalida.com/media/20556#page=32','file')}${link('PD · code p. 39','https://www.cityofsalida.com/media/20556#page=48','file')}${packet('Staff report · pp. 145–146',145)}</div>
      <div class="source-links">${source('2025 draft · MN p. 87',1090,87)}${source('2025 draft · PD p. 103',1090,103)}</div>`});
    const original=index.get(item.area+'/ordinance-2022-21');
    const report=index.get(item.area+'/resolution-2023-50');
    if (report && reviewedEvent(report,{id:'d2c8fe7cbdd36c7c',date:'2023-11-21',event:196,agenda:250,excerpt:'1swctx'})) {
      const related=original && reviewedEvent(original,{id:'48530961945efa3e',date:'2022-12-06',event:203,agenda:268,excerpt:'fqgwud'});
      topics.push({id:'homes',title:'When did the city approve the 44-home plan?',body:`
        <p>City staff traced the approval to <b>December 6, 2022</b>, under Ordinance 2022-21. Their 2023 report described 44 homes on 18 lots across 2.09 acres and identified Dreamers Circle in the agreement.</p>
        <p>Those numbers describe the earlier project. The July 2026 vote replaced the citywide zoning map. These records do not tell us how many homes were completed or whether a later amendment changed the plan.</p>
        <div class="source-links">${source('Project history · p. 205',251,205)}${source('Dreamers Circle · p. 208',251,208)}
          ${related?issueLink(item.area,original.slug,'2022 hearing timeline'):''}</div>`});
    }
    topics.push({id:'city',title:'Where else did the map change?',body:`
      <p>Salida’s 2025 map left the base district hidden for some developments. Staff listed <b>12 developments</b> where the update adds that information. For example, Holman Court shows R2, a medium-density residential district. Starbuck Circle stays purple because staff identified no separate base district.</p>
      <p>The map also marks dedicated parkland in green and corrects street labels, including Chase and Trenton. An updated park label alone cannot tell us when the city acquired the land.</p>
      <div class="source-links">${packet('Changes · pp. 145–147',145)}${packet('Street example · p. 163',163)}${packet('Park example · p. 166',166)}</div>`});
  }
  topics.push({id:'decision',title:'What did council vote on?',body:`
    ${hasFirst?`<p><b>June 16.</b> Six members voted yes on a group of consent items. That moved the map to a public hearing.</p><div class="source-links">${first.source}</div>`:
      '<p>The first reading needs review because the June record is missing or has changed.</p>'}
    ${hasFinal?`<p><b>July 7.</b> The minutes record no comments during the hearing. Pappenfort moved to approve the ordinance, Martin seconded it, and the motion passed. The next motion was about Museum Day, a separate resolution with the same number.</p>
      <div class="source-links">${final.source}${packet('Map replacement · p. 149',149)}</div>`:
      '<p>The July record is missing or has changed. The final decision needs review.</p>'}`});
  return {
    reviewed:'2026-12-16',title:'Zoning map corrections',steps,topics,openQuestion,members:[],indexedVotes:false,
    summary:hasFinal?'At 505 Oak Street, the updated map shows Mixed-Use Neighborhood beneath the existing planned development. '+openQuestion:
      'Council scheduled a hearing on corrections to the zoning map. '+openQuestion,
    timeline:'The agenda describes the proposal. Check each set of minutes for the action taken.',
    voteSummary:(hasFirst?'The first vote covered several items. ':'')+
      (hasFinal?'The July minutes list names without labeling individual votes. Only the outcome is shown.':openQuestion)
  };
}
