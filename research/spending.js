'use strict';

// Enter each independently reviewed amount in cents. The two paths to the
// total must reconcile. Neither represents disbursements to the contractor.
function sewerBalance({contract,reserve,allocation,change,left,amendment,transfer,total}) {
  const values=[contract,reserve,allocation,change,left,amendment,transfer,total];
  if (!values.every(n=>Number.isSafeInteger(n) && n>=0)) return false;
  return contract+reserve===allocation && reserve-change===left &&
    left+transfer===amendment && contract+change+amendment===total &&
    allocation+transfer===total;
}

function sewerGuide(item) {
  const pdf=(label,file,page)=>link(label,guideFile('puebloco',file)+'#page='+page,'file');
  const packet=(label,page)=>pdf(label,7479,page);
  const video=(label,seconds)=>link(label,'https://pueblo.granicus.com/player/clip/1016?view_id=2&entrytime='+seconds);
  const april={id:'f286641069f43f15',event:1492,date:'2026-04-13',agenda:6008,excerpt:'19ssucu',file:6102,
    stage:'Contract award',result:'Approved 6–1',source:pdf('Minutes · p. 8',6102,8)};
  const december={id:'e7c31b498d70e074',event:1680,date:'2026-12-14',agenda:7478,excerpt:'l9u94v',
    stage:'Amendment · Consent agenda',result:'Group approved 6–1',source:video('Vote · 38:27',2307)};
  if (item.events.some(({m})=>m.id!==april.id && m.id!==december.id)) return;
  const steps=[april,december].filter(s=>reviewedEvent(item,s));
  if (!steps.length) return;
  const award=steps.includes(april), updated=steps.includes(december);
  const amounts={contract:49361860,reserve:9872300,allocation:59234160,change:8439265,left:1433035,
    amendment:7705000,transfer:6271965,total:65506125};
  if (!sewerBalance(amounts)) return;
  const {contract,reserve,allocation,change,left,amendment,transfer,total}=amounts;
  const usd=cents=>(cents/100).toLocaleString('en-US',{style:'currency',currency:'USD'});
  const percent=(increase,base)=>(100*increase/base).toFixed(1)+'%';
  const finance=packet('Funding breakdown · p. 26',26);
  const terms=packet('Amendment · p. 33',33);
  const topics=[];
  if (award && updated) {
    topics.push({id:'cost',title:'How did the contract reach '+usd(total)+'?',body:`
      <table class="ledger" aria-label="Carl Sitter Parkway contract changes in 2026">
        <thead><tr><th scope="col">Work authorized in 2026</th><th scope="col">Amount</th></tr></thead>
        <tbody>
          <tr><th scope="row"><span>April 13</span>Original award</th><td>${usd(contract)}</td></tr>
          <tr><th scope="row"><span>October 29</span>Change order 1</th><td>+ ${usd(change)}</td></tr>
          <tr><th scope="row"><span>December 14</span>Amendment 1</th><td>+ ${usd(amendment)}</td></tr>
        </tbody>
        <tfoot><tr><th scope="row">Revised total</th><td>${usd(total)}</td></tr></tfoot>
      </table>
      <p>The contract grew by <b>${usd(total-contract)}</b> (${percent(total-contract,contract)}). Pueblo had already set aside ${usd(reserve)} for unexpected costs. That left <b>${usd(transfer)}</b> to cover beyond the original ${usd(allocation)} budget (${percent(transfer,allocation)}).</p>
      <p>Staff reported the October change in December. The amendment lists both increases separately, even though each is numbered 1.</p>
      <div class="source-links">${april.source}${finance}${terms}</div>`},
    {id:'funding',title:'Why transfer only '+usd(transfer)+' for '+usd(amendment)+' of work?',body:`
      <p>In April, council approved a transfer of <b>${usd(allocation)}</b> from “Projects to be Determined” into the sewer project account, WW2608. That covered the contract plus a contingency, money set aside for unexpected costs.</p>
      <p>The October change used ${usd(change)} of the ${usd(reserve)} reserve. The balance covered part of the December amendment.</p>
      <div class="funding-split">
        <b>How Pueblo covered the ${usd(amendment)} amendment</b>
        <svg viewBox="0 0 ${amendment} 10" preserveAspectRatio="none" aria-hidden="true">
          <rect width="${left}" height="10" fill="#b36a27"/>
          <rect x="${left}" width="${transfer}" height="10" fill="var(--teal)"/>
        </svg>
        <p><span>Remaining reserve</span><b>${usd(left)}</b></p>
        <p><span>Otero Blvd. Extension · WW1402</span><b>${usd(transfer)}</b></p>
      </div>
      <table class="ledger" aria-label="Funding transferred into the sewer project">
        <thead><tr><th scope="col">Transfers into WW2608</th><th scope="col">Amount</th></tr></thead>
        <tbody>
          <tr><th scope="row"><span>April 13</span>Original award and reserve</th><td>${usd(allocation)}</td></tr>
          <tr><th scope="row"><span>December 14</span>Additional funding</th><td>+ ${usd(transfer)}</td></tr>
        </tbody>
        <tfoot><tr><th scope="row">Total funding</th><td>${usd(total)}</td></tr></tfoot>
      </table>
      <p>Adding the transfers to the contract would count the same dollars twice. The records reviewed do not say whether moving funds affected the Otero project’s schedule.</p>
      <div class="source-links">${pdf('April transfer · pp. 632–633',6009,632)}${finance}${packet('December transfer · §2',27)}</div>`});
  }
  if (updated) topics.push({id:'work',title:'Why did the sewer work involve a water main?',body:`
    <p>Wastewater staff said an existing water main was in the path of the sewer lines. Crews had to remove and replace part of it. Staff reported the work had already happened and the cost exceeded their authority to approve a change order.</p>
    <p>The contractor’s estimate shows <b>$67,000</b> for materials, equipment and labor plus a <b>15% markup of $10,050</b>. Together they explain the ${usd(amendment)} amendment. The attached form lists November 24 as its effective date. Council voted December 14.</p>
    <div class="source-links">${packet('Staff account · p. 25',25)}${terms}${packet('Itemized estimate · p. 35',35)}</div>`});
  if (award) topics.push({id:'award',title:'Who won the contract and what did it cover?',body:`
    <p>Pueblo hired <b>Tony J. Beltramo &amp; Sons, Inc.</b> for the sewer line on Carl Sitter Parkway between Cedarweed Boulevard and Jerry Murphy Road. Work included sewer mains, manholes and surface repairs.</p>
    <p>The winning bid of ${usd(contract)} was the lowest of three. The other bids were $549,797 and $624,302. They covered the original scope, so comparing them with the cost of later work could be misleading.</p>
    <div class="source-links">${pdf('Scope · p. 632',6009,632)}${pdf('Route · p. 636',6009,636)}${pdf('Bid comparison · p. 637',6009,637)}</div>`});
  const openQuestion='Actual payments remain unconfirmed.';
  topics.push({id:'paid',title:'How much has Pueblo actually paid?',body:`
    <p><b>${openQuestion}</b> ${updated?'The December packet describes a final cost and uses the same figure for bonds. Its signature page is blank. ':''}A council authorization, estimate or bond amount cannot establish how much money changed hands.</p>
    <p>In Pueblo’s public expense reports, searches for WW2608 and “Sitter” did not identify a project payment. That leaves the amount unknown, including whether any balance remains.</p>
    <p><b>What to check next.</b> Look for the project ledger, paid invoices and final settlement for project 26-020, account WW2608. Match each payment to the project because the contractor may have other city work.</p>
    <div class="source-links">${updated?packet('Amendment · pp. 33–34',33):''}${link('Pueblo expense reports','https://puebloco.opengov.com/transparency')}</div>`},
  {id:'decision',title:'Did council vote on the sewer project twice?',body:`
    ${award?`<p><b>April 13 · Q1.</b> Council voted separately on the award and original transfer. Resolution 16304 passed 6–1. The minutes list Councilor Gomez as voting no and Councilor Ruiz-Gomez as voting yes. They give no reason for Gomez’s vote.</p>
      <div class="source-links">${april.source}${pdf('Resolution · pp. 634–635',6009,634)}</div>`:
      '<p>The April record is missing or has changed. The award needs review.</p>'}
    ${updated?`<p><b>December 14 · M2.</b> Council passed a group of items 6–1, including the amendment and transfer. That vote alone cannot tell us whether anyone opposed this particular item.</p>
      <p>December minutes were unavailable at review. In the city video index, choose M2 for the reading and O for the group vote. The chair announces the result at about 39:00.</p>
      <div class="source-links">${pdf('Agenda · p. 2',7478,2)}${video('M2 · 32:28',1948)}${december.source}</div>`:
      '<p>The December record is missing or has changed. The amendment and updated total need review.</p>'}
    <div class="source-links">${link('December meeting files','https://puebloco.portal.civicclerk.com/event/1680/overview/files')}</div>`});
  return {
    reviewed:'2026-12-16',title:'Carl Sitter Parkway sewer',steps,topics,openQuestion,members:[],indexedVotes:false,
    summary:(award && updated?'Council authorized a revised contract total of '+usd(total)+'. Pueblo needed '+usd(transfer)+' beyond the original budget. ':
      updated?'Council approved a '+usd(amendment)+' water main amendment. The original award needs review. ':
      'Council awarded a '+usd(contract)+' sewer contract. The December outcome is unconfirmed pending review. ')+openQuestion,
    voteSummary:(award?'April’s vote covered the award and its funding. ':'')+
      (updated?'December’s tally covers the full consent agenda.':'The December decision needs review.'),
    timeline:'These agenda excerpts describe proposals. The guide cites the evidence for each decision.'
  };
}
