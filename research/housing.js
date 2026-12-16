'use strict';

// Reviewed roll calls from the published minutes and recording, independent of
// the archive's per-motion vote parser. Never append these to m.votes.
function housingGuide(item) {
  const packet=(label,n)=>link(label,salidaFile(1487)+'#page='+n,'file');
  const recording=(label,t)=>link(label,'https://www.youtube.com/watch?v=LjgcuAs1j_I&t='+t+'s');
  const consent=link('Minutes · pp. 1–2',salidaFile(1471)+'#page=1','file');
  const motion=recording('Amended motion · 36:25',2185);
  const rollCall=recording('Roll call · 37:00',2220);
  const first={id:'c9047f1ff3b5db72',event:658,date:'2026-11-17',agenda:1455,excerpt:'dc00de',file:1471,
    stage:'Consent agenda',column:'Group',result:'Advanced 6–0',source:consent};
  const final={id:'bdadd20ba7406a12',event:659,date:'2026-12-15',agenda:1485,number:9,excerpt:'1o8bt3a',
    stage:'Final vote',column:'Final',result:'Approved as amended 6–0',source:rollCall};
  if (item.events.some(({m})=>m.id!==first.id && m.id!==final.id)) return;
  const steps=[first,final].filter(step=>reviewedEvent(item,step));
  if (!steps.length) return;
  const hasFirst=steps.includes(first), hasFinal=steps.includes(final);
  const ids=salidaMembers.map(name=>item.area+'-'+name);
  const members=ids.every(id=>people[id]?.area===item.area &&
    item.area+'-'+plain(people[id].name).replaceAll(' ','-')===id)?ids:[];
  // Both source records independently name all six members voting yes.
  for (const step of steps) step.votes=new Map(members.map(id=>[id,'Yes']));
  const parties={seller:'City of Salida',buyer:'Chaffee Housing Authority',sites:'233 E. First Street and 102 D Street'};
  const proposal='The '+parties.seller+' proposed selling '+parties.sites+' to the '+parties.buyer+'.';
  const openQuestion=hasFinal?'The records reviewed do not confirm a grant award, completed sale or final price.':
    'The final outcome is unconfirmed pending review.';
  const topics=[];
  if (hasFinal) topics.push(
    {id:'price',title:'Did the city sell the land for $1.2 million?',body:`
      <p><b>The vote gave the city administrator room to negotiate.</b> It did not establish a closing price.</p>
      <table aria-label="Proposed and authorized prices">
        <thead><tr><th scope="col">What the figure means</th><th scope="col">Amount</th></tr></thead>
        <tbody><tr><th scope="row">Appraisal and proposed price</th><td>$1.5 million</td></tr>
          <tr><th scope="row">Lowest price council authorized</th><td>$1.2 million</td></tr>
          <tr><th scope="row">Amount paid at closing</th><td>Unconfirmed</td></tr></tbody>
      </table>
      <p>The written proposal used the higher figure. During the meeting, council added permission to go lower. The buyer would still need a Proposition 123 land banking grant to complete the purchase.</p>
      <div class="source-links">${packet('Contract · pp. 59–60',59)}${motion}</div>
      ${guideTerm('salida-land-banking')}`},
    {id:'homes',title:'Who are the 19 apartments for?',body:`
      <p>The plan calls for <b>19 rental apartments</b> at First and D, with 15 one-bedroom and four two-bedroom units. It also includes about 1,600 square feet of community space for the city.</p>
      <p>Staff described a target of 60% to 80% of area median income. The target helps explain whom the project aims to serve. It does not establish any household’s eligibility or monthly rent.</p>
      <div class="source-links">${packet('Design and rent targets · pp. 50–51',50)}${packet('Community space · p. 61',61)}</div>
      ${guideTerm('salida-ami')}`},
    {id:'property',title:'Why transfer these two properties?',body:`
      <p>The city acquired the roughly 0.46-acre site in 2022. According to city staff, a court order requires affordable housing and allows related improvements and other municipal uses. That obligation follows the land.</p>
      <p>The <b>Chaffee Housing Authority</b> is the proposed buyer and future property manager. Trellis Housing Partners is the developer. Using grant money for the purchase would let the city put the net sale proceeds back into construction.</p>
      <div class="source-links">${packet('Staff report · pp. 49–51',49)}${packet('Sale conditions · p. 54',54)}${packet('Parcels · p. 56',56)}</div>`},
    {id:'funding',title:'What happens to the money if construction stalls?',body:`
      <p>The proposed contract puts the city’s net proceeds in a restricted account. The city would make those funds available to the project within 30 days after a building permit is issued, subject to the broker fee terms.</p>
      <p>If construction has not started within ten years of closing, the agreement calls for the land to return to the city. It counts the first building permit as the start. The city would have to budget and pay back its net proceeds for the return to take effect.</p>
      <div class="source-links">${packet('Contract · pp. 60–61',60)}${packet('Broker fee · p. 66',66)}</div>
      ${guideTerm('salida-closing')}`}
  );
  topics.push({id:'decision',title:'What did the council actually vote on?',body:`
    ${hasFirst?`<p><b>November 17.</b> Members approved the first reading in one vote covering several items. Two South Ark property transfers were in the same group under separate ordinances, 2026-26 and 2026-27.</p>
      <div class="source-links">${consent}</div>${guideTerm('salida-consent')}`:
      '<p>The November record is missing or has changed. The first reading needs review.</p>'}
    ${hasFinal?`<p><b>December 15.</b> Council voted separately to approve the transfer with the lower negotiating limit. The city recording supplies the motion and roll call. December minutes were unavailable at review.</p>
      <div class="source-links">${link('Agenda item 9 · p. 2',salidaFile(1485)+'#page=2','file')}${motion}${rollCall}</div>
      <p><b>What to check next.</b> ${openQuestion} Look for a grant decision, a recorded deed and a building permit before reporting that the project has moved forward.</p>`:
      '<p><b>Final outcome unconfirmed.</b> The December record is missing or has changed. Check the city files before reporting a final vote.</p>'}
    <div class="source-links">${link('December meeting files','https://salidaco.portal.civicclerk.com/event/659/overview/files')}</div>`});
  return {
    reviewed:'2026-12-16', title:'First & D housing', parties, steps, members, topics, indexedVotes:false,
    openQuestion,
    summary:(hasFinal?'Salida authorized the sale of '+parties.sites+' to the '+parties.buyer+
      ' for affordable housing. The sale depends on grant funding.':proposal)+' '+openQuestion,
    timeline:'The excerpts below show proposals. The guide above cites the records used to verify each vote.',
    voteSummary:(steps.length===2?'The first vote covered several items together. The final vote concerned this sale alone. ':
      'Only one step currently matches its reviewed evidence. ')+
      'These results are separate from the minutes-only profile totals.',
    rollCall:(hasFirst?consent:'')+(hasFinal?rollCall:'')
  };
}
