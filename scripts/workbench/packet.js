'use strict';
// Only the local rehearsal loads this script. The ordinary studio never sees these decisions.
const sampleNames={original:'Original copy',moved:'Moved page',figure:'Changed figure',missing:'Missing evidence'};
const stepNames={start:'Started',hold:'Placed on hold',approve:'Approved in practice',restore:'Restored original'};
function pageButton(name,label) {
  return '<button data-packet="page" data-id="'+name+'">'+icon('file')+'<span>'+label+'</span></button>';
}
function evidenceCard(name) {
  const hit=data.pages[name].hit;
  return '<section class="sample"><div class="eyebrow">'+(name==='original'?'Reviewed city record':'Simulated replacement')+'</div>'+
    '<h3>'+(hit?'PDF page '+hit.page+' <small>· printed '+hit.printed+'</small>':'No supporting passage')+'</h3>'+
    (hit?'<p>'+esc(hit.quote)+'</p>':'<p>The licensing figures could not be verified anywhere in this test copy.</p>')+
    pageButton(name,hit?'Inspect PDF page '+hit.page:'Inspect missing passage')+'</section>';
}
function packetForm(name) {
  const missing=name==='missing', changed=name==='figure';
  return '<section class="decision"><h3>Record a practice decision</h3><p id="read-count"></p>'+
    (missing?'<p>The citation must stay on hold until supporting evidence returns.</p>':
      '<label>Decision<select id="packet-choice"><option value="approve">'+
      (changed?'Approve corrected figures':'Approve moved citation')+'</option><option value="hold">Keep on hold</option></select></label>'+
      '<div class="practice-fields"><label>Replacement PDF page<input inputmode="numeric" id="packet-page" autocomplete="off"></label>'+
      (changed?'<label>Licenses approved<input inputmode="numeric" id="licenses" autocomplete="off"></label>'+
      '<label>Applications in process<input inputmode="numeric" id="applications" autocomplete="off"></label>':'')+'</div>')+
    '<label class="reason" '+(missing?'':'hidden')+'>What needs checking?<textarea id="hold-reason" rows="2" maxlength="400"></textarea></label>'+
    '<label class="confirm"><input type="checkbox" disabled id="compare-confirm"> I compared both pages and checked the proposed decision.</label>'+
    '<p id="practice-error" role="alert"></p><button class="primary" disabled data-packet="decide">Approve in practice</button></section>';
}
function practiceReady() {
  const box=$('#compare-confirm');
  if (!box) return;
  const hold=data.case==='missing' || $('#packet-choice').value==='hold';
  const opened=document.querySelectorAll('.sample [data-receipt]').length;
  $('#read-count').textContent=opened+' of 2 pages opened. '+(opened===2?'Check the evidence before saving.':'Open both page images to confirm.');
  box.disabled=opened!==2;
  $('.reason').hidden=!hold;
  if ($('.practice-fields')) $('.practice-fields').hidden=hold;
  const button=$('[data-packet=decide]');
  button.textContent=hold?'Save practice hold':'Approve in practice';
  button.disabled=box.disabled || !box.checked || (hold?!$('#hold-reason').value.trim():
    [...document.querySelectorAll('.practice-fields input')].some(el=>!el.value.trim()));
}
function showPacketReview() {
  const name=data.case, original=name==='original', hit=data.pages[name].hit;
  const descriptions={
    moved:'The page text and image match. Check the new PDF position before approving the link.',
    figure:'The number of licenses changed in this simulation. Verify both counts before correcting the practice summary.',
    missing:'The earlier count cannot be carried forward. Record why the citation should stay on hold.'
  };
  const starts=['moved','figure','missing'].map((id,i)=>'<section class="sample"><div class="eyebrow">Test 0'+(i+1)+'</div>'+
    '<h3>'+sampleNames[id]+'</h3><p>'+descriptions[id]+'</p>'+
    '<button data-packet="start" data-id="'+id+'">Start test '+icon('arrow')+'</button></section>').join('');
  const rows=data.history.map(e=>'<div class="practice-record"><small>'+stamp(e.at)+'</small><b>'+sampleNames[e.case]+
    ' · '+stepNames[e.kind]+'</b>'+(e.page?' · PDF '+esc(e.page):'')+
    (e.approved?' · '+esc(e.approved)+' approved, '+esc(e.pending)+' in process':'')+
    (e.note?'<p>'+esc(e.note)+'</p>':'')+'</div>').join('');
  $('#tools').hidden=false;
  $('.private').textContent=data.recovered?'Recovered practice':'Offline practice';
  document.title='Packet practice · MeetingWatch';
  $('#main').innerHTML='<div class="hero"><div class="eyebrow">Salida · October 19, 2026 · Offline practice</div>'+
    '<h1>Review a replacement packet</h1><p>Short-term rental licenses · Practice changes stay here. The city record, saved reviews and reader guide are untouched.</p></div>'+
    '<div class="row practice-state"><h2 tabindex="-1">'+(original?'Original active':sampleNames[name]+' · '+({pending:'Awaiting review',held:'On hold',approved:'Practice approved'})[data.status])+'</h2>'+
    (original?'':'<button data-packet="restore">'+icon('undo')+'End test &amp; restore original</button>')+'</div>'+
    (data.citation?'<section class="practice-citation"><div><b>'+(original?'Reviewed citation':'Simulation only · Approved practice citation')+'</b>'+
       '<p>'+hit.approved+' new licenses approved · '+hit.pending+' applications in process</p></div>'+
       pageButton(name,'Open cited page '+hit.page)+'</section>':
       '<div class="note"><b>Citation withheld</b> · '+(data.status==='held'?esc(data.history[0].note):'Compare both copies before deciding.')+'</div>')+
    (original?'<h3>Choose one test</h3><div class="samples starts">'+starts+'</div>':
       '<p class="case-note">'+descriptions[name]+'</p><div class="samples">'+evidenceCard('original')+evidenceCard(name)+'</div>'+
       (data.status==='pending'?packetForm(name):'<p class="case-note">End the test to return to the reviewed copy. Your decision stays in practice history.</p>'))+
    '<details class="record"><summary>Practice history ('+data.history.length+')'+icon('down')+'</summary>'+
      (rows||'<p>Nothing recorded yet.</p>')+'</details>'+
    '<div class="row practice-foot"><b>'+(data.backup?'Backup verified':'Backup needs attention')+'</b>'+
    '<button data-packet="packetBackup">Check backup</button><button data-packet="stopPrompt">Stop practice</button></div>';
  practiceReady();
}
async function packetResponse(result,id) {
  if (result.locked) return lockDesk();
  if (result.packetImage) {
    const bytes=Uint8Array.from(atob(result.packetImage),v=>v.charCodeAt(0));
    const bmp=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
    if (!key || sequence!==id) {bmp.close(); return;}
    const name=result.pageCase, hit=data.pages[name].hit;
    dialog((name==='original'?'Original':'Practice copy')+' · PDF '+(hit?.page || 60),
      '<p>'+(hit?esc(hit.quote):'This test page omits the licensing evidence.')+'</p>'+
      '<button data-packet="zoom">Enlarge page</button><div class="page-scan"><canvas aria-label="Saved page image"></canvas></div>'+
      '<button class="primary" data-action="close">Return to comparison</button>');
    const canvas=$('.page-scan canvas');
    canvas.width=bmp.width;
    canvas.height=bmp.height;
    canvas.getContext('2d').drawImage(bmp,0,0);
    bmp.close();
    const button=$('.sample [data-id="'+name+'"]');
    if (button) {
      button.dataset.receipt=result.receipt;
      button.querySelector('span').textContent='Reopen page '+(hit?.page || 60);
      practiceReady();
    }
    $('#modal').scrollTop=0;
    return;
  }
  if (result.revision===data?.revision && result.backup===data.backup && $('.practice-state')) return;
  data=result;
  showPacketReview();
  $('.practice-state h2').focus({preventScroll:true});
  window.scrollTo(0,0);
}
document.addEventListener('input',event=>{
  if (!event.target.closest('.decision')) return;
  $('#practice-error').textContent='';
  if (event.target!==$('#compare-confirm')) $('#compare-confirm').checked=false;
  practiceReady();
});
document.addEventListener('click',event=>{
  const b=event.target.closest('[data-packet]');
  if (!b || busy || !data) return;
  const action=b.dataset.packet, input={revision:data.revision,case:data.case};
  if (action==='zoom') {
    b.textContent=$('.page-scan').classList.toggle('zoom')?'Fit to window':'Enlarge page';
    return;
  }
  if (action==='stopPrompt') return dialog('Stop packet practice?','<p>All practice tabs will disconnect. Saved exercise decisions stay on this computer. Unsaved notes will be lost.</p>','stop','Stop practice');
  if (action==='page') return load('packetPage',{...input,pageCase:b.dataset.id});
  if (action==='start') input.case=b.dataset.id;
  if (action==='decide') return load($('#packet-choice')?.value || 'hold',{...input,
    receipts:Array.from(document.querySelectorAll('.sample [data-receipt]'),b=>b.dataset.receipt),
    confirmed:$('#compare-confirm').checked,page:$('#packet-page')?.value.trim(),approved:$('#licenses')?.value.trim(),
    pending:$('#applications')?.value.trim(),note:$('#hold-reason').value.trim()});
  return load(action,input);
});
