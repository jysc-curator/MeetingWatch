'use strict';
const $ = s => document.querySelector(s);
const studio = location.pathname === '/studio';
// Each studio tab holds its own session in memory. Reader links carry no credentials.
let key = '', lastActivity = 0;
const esc = text => String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const icon = id => '<svg aria-hidden="true"><use href="#'+id+'"/></svg>';
const day = iso => new Date(iso+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'});
const zone = 'co-city-salida/ordinance-2026-18';
const rental = 'co-city-salida/ordinance-2026-22';
let outcomes = ['',''];
const params = new URLSearchParams(location.search);
let issue = params.get('issue') || zone;
let reviewer = studio && (params.get('view') === 'review' || document.body.classList.contains('packet-practice'));
let data, selected, followingOnly = false, sequence = 0, busy = false, polling = false, timer;
let checked = new Set(), following = new Set();
try { following = new Set(JSON.parse(localStorage.getItem('trial-following') || '[]')); } catch {}
const states = {available:'Available', unrequested:'On request', queued:'Queued', working:'Preparing',
  review:'In review', returned:'Needs changes', paused:'Paused', insufficient_evidence:'Source missing', exhausted:'On hold',
  source_review:'Check sources'};
function label(a) {
  if (a.checking) return 'Checking city';
  if (a.verificationHold) return 'Verification on hold';
  if (a.testing) return 'Test active';
  if (a.updated) return 'Updated';
  return a.partial && a.state==='unrequested' ? 'Update needed' : states[a.state];
}
const status = a => '<span class="status '+a.state+(a.testing?' practice-status':'')+'">'+label(a)+'</span>';
function meta(a) {
  const [area,type] = a.key.split('/');
  return [area.endsWith('pueblo') ? 'Pueblo' : 'Salida',
    type.replace('ordinance-', 'Ordinance ').replace('project-', 'Project ')];
}
function toast(message) {
  clearTimeout(timer);
  $('#notice').textContent = message;
  $('#notice').hidden = false;
  timer = setTimeout(()=>$('#notice').hidden = true, 3500);
}
function syncUrl() {
  const url = new URL(location.href);
  url.searchParams.set('issue',issue);
  if (reviewer) url.searchParams.set('view','review');
  else url.searchParams.delete('view');
  history.replaceState(null,'',url);
}
function lockDesk(message='') {
  if (!studio || !$('#main')) return;
  key = '';
  sequence++;
  data = selected = null;
  busy = polling = followingOnly = false;
  checked.clear();
  outcomes = ['',''];
  $('#modal').close();
  $('#modal').replaceChildren();
  delete $('#modal').dataset.startToken;
  $('#tools').hidden = $('#notice').hidden = $('#error').hidden = true;
  for (const selector of ['#issues','#mobile','#note','#count','#notice','#error']) $(selector).textContent='';
  $('#mobile').disabled = false;
  document.body.removeAttribute('aria-busy');
  document.body.classList.add('locked');
  document.title = 'Reviewer sign-in · MeetingWatch';
  const instructions = location.port==='8770' ? 'Press Enter for saved research' : 'Type port '+location.port+' and press Enter';
  $('#main').innerHTML = '<form class="signin" autocomplete="off"><div class="heading">'+
    '<span class="eyebrow">Private workspace · '+location.port+'</span><h1>Reviewer sign-in</h1></div>'+
    '<div class="entry"><div id="session-status" role="status"></div><p>Open <b>Reviewer code.cmd</b> in the MeetingWatch <b>scripts</b> folder on this computer. '+
    instructions+' to get a code.</p><label for="desk-code">One-time code</label>'+
    '<input id="desk-code" type="password" autocomplete="one-time-code" maxlength="32" required spellcheck="false" aria-describedby="access-note">'+
    '<div id="access-note" role="alert"></div><button class="primary">Sign in '+icon('arrow')+'</button>'+
    '<small>Use the code within 5 minutes. This tab locks after 15 minutes of inactivity or when you reload it.</small></div>'+
    '<a href="/?issue='+encodeURIComponent(issue)+'">'+icon('book')+'Read approved guides without signing in</a></form>';
  $('#access-note').textContent = message;
  if (document.body.classList.contains('packet-practice')) {
    $('.signin a').remove();
    $('.signin h1').textContent='Packet practice sign-in';
  }
  $('#desk-code').focus({preventScroll:true});
}
async function session(action, code) {
  const headers = {'Content-Type':'application/json'};
  if (key) headers['X-Trial-Desk'] = key;
  const response = await fetch('/reviewer',{method:'POST',headers,signal:AbortSignal.timeout(6000),
    keepalive:action==='signOut',body:JSON.stringify({action,code})});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Check that the updated workspace is running.');
  return result;
}
document.addEventListener('submit',async event=>{
  if (!event.target.matches('.signin')) return;
  event.preventDefault();
  if (!studio || key || busy) return;
  busy = true;
  const id = ++sequence, input = $('#desk-code');
  $('.signin button').disabled = true;
  try {
    const request = session('signIn',input.value);
    input.value = '';
    const result = await request;
    if (id!==sequence) return;
    key = result.session;
    lastActivity = Date.now();
    busy = false;
    document.body.classList.remove('locked');
    choose(issue);
  } catch (error) {
    if (id===sequence) lockDesk(error.name==='Error' ? error.message : 'Could not reach the workspace. Reopen it and get a new code.');
  }
});
async function checkAccess(action='check') {
  if (!key) return;
  const token = key;
  try {
    await session(action);
  } catch {
    if (token===key) lockDesk('Reviewer access ended. Get a new code to continue.');
  }
}
async function signOut(all) {
  const ending = session(all ? 'signOutAll' : 'signOut');
  lockDesk();
  $('#session-status').textContent = 'Signing out…';
  const id = sequence;
  try {
    await ending;
    if (all) trialTabs?.postMessage('checkAccess');
    if (id===sequence) $('#session-status').textContent = all ? 'Signed out of all reviewer tabs.' : 'You’re signed out.';
  } catch {
    if (id===sequence) lockDesk('This tab is locked. Could not confirm sign-out with the workspace.');
  }
}
function sidebar() {
  $('.private').textContent = data.recovered ? 'Recovery copy' : data.library ? 'Private library' : 'Private trial';
  const rows = data.rows, n = rows.filter(a=>['review','source_review','insufficient_evidence'].includes(a.state)).length;
  for (const k of following) if (!rows.some(r=>r.key===k)) following.delete(k);
  $('#tools').hidden = !key;
  $('#count').hidden = !n;
  $('#count').textContent = n;
  for (const id of ['reader','reviewer']) {
    $('[data-action="'+id+'"]').setAttribute('aria-pressed', (id==='reviewer')===reviewer);
  }
  $('#list-label').textContent = reviewer ? 'Review desk' : 'Issues';
  $('#filter').hidden = reviewer || !following.size;
  $('#filter').textContent = followingOnly ? 'All issues' : 'Following ('+following.size+')';
  const visible = rows.filter(a=>!followingOnly || following.has(a.key));
  $('#issues').innerHTML = visible.map(a=>'<button class="issue" data-action="choose" data-id="'+a.key+
    '" aria-pressed="'+(issue===a.key)+'">'+icon(a.icon)+'<span><b>'+a.title+'</b><small>'+meta(a).join(' · ')+
    '</small>'+status(a)+'</span>'+(following.has(a.key) ? icon('bell') : '')+'</button>').join('');
  $('#mobile').innerHTML = visible.map(a=>'<option value="'+a.key+'" '+(issue===a.key?'selected':'')+
    '>'+a.title+' · '+label(a)+'</option>').join('');
  $('#note').innerHTML = reviewer ?
    (data.library?'Approved guides and saved reviews survive a restart. ':'Approval shares a draft only inside this trial. ')+
    '<a href="/?issue='+issue+'" target="_blank" rel="noopener">Open reader view '+icon('external')+'</a>' :
    'Follow an issue to keep it in your list on this browser. Status updates appear here while the trial is open.';
  if (reviewer && data.protection) {
    $('#note').insertAdjacentHTML('beforeend','<button data-action="limits">Request limits '+icon('arrow')+'</button>');
  }
}
function hero(a) {
  const [city,number] = meta(a);
  return '<div class="hero"><div class="eyebrow">'+city+', CO · City Council</div><h1>'+a.title+
    '</h1><div class="sub">'+number+'<span>·</span>'+status(a)+'</div>'+
    (reviewer ? '' : '<button class="follow" data-action="follow" aria-pressed="'+following.has(issue)+'">'+
    icon(following.has(issue)?'check':'bell')+(following.has(issue)?'Following':'Follow')+'</button>')+'</div>';
}
const holds = {
  manual:['Requests paused by the reviewer','You can still read approved answers. New requests can resume when the reviewer reopens the queue.'],
  full:['The review queue is full','Please try again after a review is completed. Approved answers are still available.'],
  busy:['Many requests just arrived','Please wait up to a minute. The request button returns automatically when space opens.'],
  empty:['Daily allowance used','New work can resume after midnight UTC. Approved answers are still available.'],
  unknown:['New work is on hold','The free allowance could not be verified. You can still read approved answers.']
};
function progress(a) {
  if (a.state==='available') return '';
  if (issue===rental && data.sources?.later?.held.length && !data.sources.count) return '';
  if (issue===rental && data.sources?.count) {
    if (reviewer || data.sources.city?.problem) return '';
    const n = Object.keys(a.sections).length;
    const reason = a.state==='source_review' ? 'A meeting document changed' : 'A meeting document could not be verified';
    return '<div class="banner"><div class="message">'+icon('change')+'<div><strong>'+reason+'</strong><p>'+
      (n ? 'The overview and affected answers are on hold. '+n+' verified '+(n===1?'answer remains':'answers remain')+' available.' :
        'The guide is on hold until its sources can be verified.')+'</p></div></div></div>';
  }
  const info = {
    unrequested: a.partial ? ['A source has changed','The earlier housing figures need another check. Four answers remain available.'] :
      ['Request an explanation','Ask for a plain-language guide to this decision. One review serves everyone.'],
    queued:['Request received','This issue is in the shared queue. You can come back to it at any time.'],
    working:['Preparing the guide','Collecting the saved meeting records and source links for review.'],
    review:['Waiting for review',key?'Open the Reviewer tab to check the draft.':'A reviewer will check the answers and sources before release.'],
    returned:['The draft needs changes','A reviewer returned the draft. It will stay private until approved.'],
    paused:holds[a.reason] || ['New work is paused','The local work allowance is unavailable. You can still read approved answers.'],
    insufficient_evidence:['A source is missing','The 2023 staff report is unavailable in this trial. The history and overview are on hold.'],
    exhausted:['Preparation stopped','This version reached its attempt limit. A reviewer needs to check the request.']
  }[a.state];
  let button = '';
  if (a.state==='unrequested') button = reviewer ? '<button data-action="reader">Go to reader '+icon('arrow')+'</button>' :
    '<button class="primary" data-action="request">'+(a.partial?'Request update':'Request explanation')+icon('arrow')+'</button>';
  if (a.state==='review' && key) button = '<button data-action="reviewer">Review draft '+icon('arrow')+'</button>';
  const step = ['queued','working','review'].indexOf(a.state);
  const steps = step<0 ? '' : '<ol class="steps">'+['Queued','Preparing','Review','Available'].map((s,i)=>
    '<li class="'+(i<=step?'done':'')+'">'+s+'</li>').join('')+'</ol>';
  return '<div class="banner"><div class="message">'+icon(a.partial?'change':'book')+'<div><strong>'+info[0]+
    '</strong><p>'+info[1]+'</p></div>'+button+'</div>'+steps+'</div>';
}
function answer(name, s) {
  // Only template markup and server-escaped paragraphs reach this container.
  if (name!=='overview') {
    const body = document.createElement('template');
    body.innerHTML = s.body;
    body.content.querySelectorAll('button').forEach(b=>b.remove());
    return '<div class="answer">'+body.innerHTML+'</div>';
  }
  const decisions = !s.amendments ? '' : '<div class="dispositions">'+s.amendments.map(row=>
    '<div class="'+(row.result==='Removed'?'removed':'kept')+'"><small>Amendment '+row.number+'</small><b>'+esc(row.name)+'</b><span>'+esc(row.result)+'</span></div>').join('')+'</div>';
  if (s.exercise) return '<div class="answer"><p><b>Fictional exercise</b> · Both amendments are kept in this version. '+
    'The real council removed the minimum-night proposal.</p><p>'+esc(s.body)+'</p>'+decisions+
    '<small>Links in these answers open the actual records for comparison.</small></div>';
  const record = !s.motion ? '' : '<details class="record"><summary>Read the motion and roll calls '+icon('down')+'</summary>'+
    '<blockquote>“'+esc(s.motion)+'”</blockquote>'+s.steps[1].source+
    '<table><thead><tr><th>Member</th><th>Aug 4</th><th>Sep 1</th></tr></thead><tbody>'+
    Object.keys(s.steps[0].votes).sort().map(name=>'<tr><th>'+esc(name)+'</th>'+
      s.steps.map(step=>'<td>'+esc(step.votes[name])+'</td>').join('')+'</tr>').join('')+
    '</tbody></table></details>';
  return '<div class="answer"><p>'+esc(s.body)+'</p>'+decisions+'<div class="votes">'+s.steps.map(step=>
    '<div><small>'+day(step.date)+' · '+esc(step.stage)+'</small><strong>'+esc(step.result)+'</strong>'+
    step.source+'</div>').join('')+'</div><p>'+esc(s.voteSummary)+'</p>'+record+'</div>';
}
function reader(a) {
  const all = a.sections, ids = Object.keys(all).filter(id=>id!=='overview');
  const rank = ['residency','nights','context','readings','map','price','cost','builders','homes','uses','funding','scope','city','decision'];
  const order = name => rank.includes(name)?rank.indexOf(name):100;
  ids.sort((x,y)=>order(x)-order(y));
  let html = progress(a);
  if (all.overview) html+='<section class="intro"><div class="row"><h2>'+(all.overview.exercise?'Simulated outcome':'What happened')+'</h2><small>Reviewed '+
    day(a.reviewed)+'</small></div>'+answer('overview',all.overview)+'</section>';
  if (ids.length) html+='<div class="row heading"><h2>Questions &amp; answers</h2><small>'+ids.length+' available</small></div>'+
    ids.map((id,i)=>'<details class="question" data-id="'+id+'" '+(!i?'open':'')+'><summary>'+
      esc(all[id].title)+icon('down')+'</summary>'+answerUpdates(id)+answer(id,all[id])+
      '<small>Reviewed '+day(a.section_reviews[id])+'</small></details>').join('');
  if (a.partial && issue===zone) html+='<p class="muted">The overview and project history are withheld until their evidence is confirmed.</p>';
  if (!ids.length && issue===rental && !data.sources?.count && !data.sources?.later?.held.length) html+='<section class="intro"><h2>Questions for this guide</h2><ul>'+
    '<li>How did the residency proposal change the paperwork for a license?</li>'+
    '<li>Did a minimum number of rental nights make it into the final vote?</li>'+
    '<li>What did the council decide at each reading?</li></ul><small>August 4 and September 1, 2026 · Six official files</small></section>';
  if (!ids.length && a.icon==='home') html+='<section class="intro"><h2>Questions for this guide</h2><ul>'+
    '<li>What did the council authorize for First and D?</li><li>How does the proposed price compare with the negotiating limit?</li>'+
    '<li>What still has to happen before a sale can close?</li></ul><small>Saved meeting records · November and December 2026</small></section>';
  return html;
}

const documents = {
  1402:'Earlier agenda',
  1386:'August agenda', 1387:'August packet', 1398:'August minutes',
  1413:'September agenda', 1414:'September packet', 1419:'September minutes',
  251:'2023 staff report', 1090:'2025 code draft', 1339:'June agenda', 1363:'July agenda',
  1364:'July zoning packet', 1369:'June minutes', 1384:'July minutes', 1396:'August agenda',
  1401:'August minutes', 1418:'Energy packet', 1431:'September minutes', 1455:'November agenda',
  1471:'November minutes', 1485:'December agenda', 1487:'Housing packet', 6008:'April agenda',
  6009:'April award packet', 6102:'April minutes', 7478:'December agenda', 7479:'Amendment packet'
};
function cite(url) {
  const u = new URL(url);
  let name = u.hostname.replace('www.','');
  const page = u.hash.match(/page=(\d+)/)?.[1], file = url.match(/fileId=(\d+)/)?.[1];
  if (file) name = documents[file] || 'File '+file;
  if (page) name += ' · p. '+page;
  const t = parseInt(u.searchParams.get('t') || u.searchParams.get('entrytime'));
  if (t) name = 'Recording · '+Math.floor(t/60)+':'+String(t%60).padStart(2,'0');
  return '<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+icon('file')+esc(name)+icon('external')+'</a>';
}
function evidence(s) {
  let change = '';
  if (data.motion) {
    change = '<div class="delta"><span class="eyebrow">Council record · Sep 1</span><h3>Check both amendments</h3>'+
      '<p class="after">“'+esc(data.motion.quote)+'”</p>'+data.draft.sections.overview.steps[1].source+
      '<p>Page 55 says 10 nights. Pages 49 and 56 say 12. Check the motion before describing either figure.</p>'+
      (data.motion.needsEdit?'<p class="before">The overview gives only the tally. Edit it to explain what council kept and removed.</p>':'')+'</div>';
  }
  if (data.change) {
    const c = data.change;
    change = '<div class="delta"><span class="eyebrow">Simulated change</span><h3>2023 staff report</h3>'+
      '<small>Original · page 205</small><p class="before">'+esc(c.before)+'</p><small>Trial revision</small><p class="after">'+
      esc(c.after)+'</p><p>The revision omits the home and lot counts. Remove both before approving.</p>'+cite(c.url)+'</div>';
  }
  return '<div class="evidence">'+change+'<h3>Source links</h3><small>Original records · opens a new tab</small>'+
    '<div class="citations">'+s.sources.filter(url=>url!==data.change?.url).map(cite).join('')+'</div></div>';
}
function review(a) {
  const draft = data.draft, returned = a.state==='returned';
  if (!draft) return reader(a);
  const ids = data.motion ? ['overview','residency','nights','context','readings'] : Object.keys(draft.sections);
  if (!ids.includes(selected)) selected = ids[0];
  const s = draft.sections[selected], complete = ids.every(id=>checked.has(id)) && (!data.motion || outcomes.every(Boolean));
  const confirm = (!s.amendments || returned) ? '' : '<fieldset><legend>Confirm the final motion</legend>'+
    s.amendments.map((row,i)=>'<label>'+esc(row.name)+'<select data-outcome="'+i+'"><option value="">Select outcome</option>'+
      ['Kept','Removed'].map(v=>'<option '+(outcomes[i]===v?'selected':'')+'>'+v+'</option>').join('')+
      '</select></label>').join('')+'</fieldset>';
  const note = draft.note ? '<div class="note"><strong>Reviewer note</strong><p>'+esc(draft.note)+'</p></div>' : '';
  const buttons = returned ? '<button class="primary" data-action="reopen">Reopen draft</button>' :
    '<button class="danger" data-action="return">Return draft</button><button class="primary" data-action="approve" '+
    (complete?'':'disabled')+'>Approve guide '+icon('check')+'</button>';
  return '<div class="row review-tools"><div><h2>Review draft</h2><small>'+checked.size+' of '+ids.length+
    ' sections checked</small></div><div class="buttons">'+buttons+'</div></div>'+note+
    '<div class="section-tabs">'+ids.map(id=>'<button data-action="section" data-id="'+id+
    '" aria-pressed="'+(id===selected)+'">'+(checked.has(id)?icon('check'):'')+
    (id==='overview'?'Overview':id[0].toUpperCase()+id.slice(1))+'</button>').join('')+'</div>'+
    '<div class="columns"><section class="draft"><div class="row"><span class="eyebrow">Private draft</span>'+
    (returned?'':'<button data-action="edit">'+icon('edit')+' Edit text</button>')+'</div><h3>'+esc(s.title)+'</h3>'+
    answer(selected,s)+confirm+(returned?'':'<label class="verify"><input type="checkbox" id="verify" '+
    (s.amendments && (data.motion.needsEdit || !outcomes.every(Boolean))?'disabled ':'')+(checked.has(selected)?'checked':'')+
    '>I checked this section against its sources.</label>')+'</section>'+evidence(s)+'</div>';
}
function changedPassage(text, other) {
  if (!other) return esc(text);
  const words = text.split(' '), compare = other.split(' ');
  let start = 0, end = 0;
  const limit = Math.min(words.length,compare.length);
  while (start<limit && words[start]===compare[start]) start++;
  while (end<limit-start && words.at(-1-end)===compare.at(-1-end)) end++;
  const stop = words.length-end;
  return words.map((word,i)=>i>=start && i<stop ? '<mark>'+esc(word)+'</mark>' : esc(word)).join(' ');
}
function sourceAlert(row) {
  const simulated = ['motion','missing'].includes(row.scenario);
  const page = [1413,1419].includes(row.file) ? 2 : row.changed?.[0];
  const source = file => cite('https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+
    file+',plainText=false)'+(page?'#page='+page:''));
  let text = '<div class="inspection"><span class="eyebrow">'+esc(row.label)+'</span><h3>'+esc(row.reason)+'</h3>'+
    '<div class="citations">'+source(row.file)+(row.found && row.file!==row.found ? source(row.found) : '')+'</div>';
  if (simulated) text+='<p><b>Simulation.</b> The link opens the actual city record.</p>';
  if (row.changed) text+='<p>'+(row.changed.length?'Extracted text differs on cited '+(row.changed.length>1?'pages ':'page ')+
    row.changed.join(', ')+'.':'Cited text matches. Check the original pages for visual edits.')+'</p>';
  if (row.before) {
    const part = row.file===1413?'Item 8':'The motion';
    if (row.before===row.after) text+='<p><b>'+part+' has the same wording.</b></p><blockquote>'+esc(row.before)+'</blockquote>';
    else text+='<p><b>'+part+(row.after?' changed.':' could not be matched uniquely.')+'</b></p>'+
      '<small>Reviewed wording</small><blockquote>'+changedPassage(row.before,row.after)+'</blockquote>'+
      (row.after?'<small>'+(simulated?'Simulated wording':'Observed wording')+'</small><blockquote class="altered">'+
        changedPassage(row.after,row.before)+'</blockquote>':'');
  }
  return text+'</div>';
}
const tests = {
  earlier:['Earlier agenda','Compare two official agendas. Three answers stay available while you check the citation.'],
  motion:['Changed motion','Practice reviewing a fictional vote. The guide stays hidden until you approve the revised explanation or end the test.'],
  missing:['Missing minutes','See what happens when the final vote cannot be verified. No approval is possible.']
};
function currentGuide(a) {
  const {scenario,count,city,later} = data.sources;
  const test = tests[scenario];
  const original = !count && a.state==='available';
  const restored = original && data.updates?.[0]?.version===a.version;
  let title, detail, control='';
  if (city?.problem) {
    title=city.checking?'Checking Salida’s records':'City verification on hold';
    detail=city.checking?'Checking two council meetings and six documents. This page will update automatically.':
      'We couldn’t verify the city records. The approved copy is preserved. Current answers are on hold.';
  } else if (test) {
    title='Test active · '+test[0];
    detail=a.change ? 'This approved test edition is showing in all tabs of this trial.' :
      scenario==='missing' ? 'The guide is on hold in all tabs for this missing-file exercise.' :
      'Affected answers are on hold in all tabs until review or restoration.';
    if (reviewer) control='<button data-action="rollback">'+icon('undo')+'End test &amp; restore original</button>';
    else if (key) control='<button data-action="reviewer">Go to reviewer '+icon('arrow')+'</button>';
  } else if (later?.held.length && !count) {
    title='Answers on hold';
    detail='A later record needs review. '+later.held.map(k=>topics[k]).join(' · ')+'.';
  } else if (original) {
    title=restored?'Original guide restored':'Original guide active';
    detail=restored?'All six files match. The original is back in every tab of this trial. No further action needed.':
      'All six saved files match the approved guide. No test is running.';
  } else if (a.change) {
    title='Updated guide active';
    detail=a.change.summary;
  } else {
    title=count?(city?'Documents need review':'Saved sources need attention'):'Original guide awaiting approval';
    detail=count?(city?'Answers that rely on changed or unverified records are on hold.':
      'Check the saved documents before starting a test.'):'Tests are available after the guide is approved.';
  }
  const date = city && !test ? (city.problem || (count && !a.change) ?
    (city.lastMatch?'Last full match with the original · '+stamp(city.lastMatch):'') :
    'Checked with Salida · '+stamp(city.last)) : '';
  const note = city && !reviewer ? [date,city.enabled?'':'Automatic checks off',
    city.problem && city.next?'Next attempt · '+stamp(city.next):''].filter(Boolean).join(' · ') : '';
  return '<section class="current-guide '+(test?'testing':original || a.change?'ready':'waiting')+
    '" tabindex="-1" aria-label="Current guide"><div class="guide-description" role="status">'+icon(test?'flask':original || a.change?'check':'file')+
    '<div><h2>'+esc(title)+'</h2><p>'+esc(detail)+'</p>'+(note?'<small>'+esc(note)+'</small>':'')+'</div></div>'+control+'</section>';
}
function scenarioDialog() {
  const options = Object.entries(tests).map(([id,[name,description]])=>{
    const saved = data.editions?.some(e=>e.change?.scenario===id);
    return '<label><input type="radio" name="exercise" value="'+id+'"><span><b>'+name+'</b><small>'+
      (saved?'Already approved. Starting this test will immediately show the saved test edition.':description)+
      '</small></span></label>';
  }).join('');
  dialog('Choose a test','<p>Browse the options here. Only starting a test changes the guide in all tabs of this trial.</p>'+
    '<fieldset class="test-options"><legend>Practice scenarios</legend>'+options+'</fieldset>'+
    (data.editions?'<p>To read a saved version without starting a test, cancel and open <b>Approved editions</b>.</p>':'')+
    '<p>You can end the test from the reviewer workspace. The public site stays unchanged.</p>',
    'inspect','Start test in all tabs');
  $('#modal').dataset.startToken=data.sources.token;
  $('#modal [data-action=inspect]').disabled=true;
}
function cityPanel(city) {
  if (!city) return '';
  const link=(event,day)=>'<a href="https://salidaco.portal.civicclerk.com/event/'+event+
    '/overview/files" target="_blank" rel="noopener noreferrer">'+day+' meeting '+icon('external')+'</a>';
  const notices=(city.notices || []).map(n=>'<div class="inspection"><b>Attachment needs review</b><p>'+
    esc(n.day)+' · '+esc(n.kind)+(n.file?' · File '+n.file:'')+'</p>'+
    (n.file?'<a target="_blank" rel="noopener noreferrer" href="https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+
      n.file+',plainText=false)">Open city file '+icon('external')+'</a>':'')+'</div>').join('');
  const item=(label,time)=>time?'<div><dt>'+label+'</dt><dd>'+stamp(time)+'</dd></div>':'';
  return '<section class="city-check"><h3>City records · Salida</h3><p>'+
    (!city.enabled?'Automatic checks are off. ':city.checking?'Checking the city now. ':'Automatic checks run while this workspace is open. ')+
    (city.problem && !city.checking?esc(city.problem)+'.':'')+'</p>'+
    '<dl>'+item('Last attempt',city.last)+item('Last match with original',city.lastMatch)+
    item('Next check',city.checking?null:city.next)+'</dl>'+
    '<div class="citations">'+link(642,'Aug 4')+link(643,'Sep 1')+'</div>'+notices+'</section>';
}
const topics={overview:'Overview',residency:'Proof of residency',nights:'Minimum nights',
  context:'Staff reasoning',readings:'Two readings'};
const decisionLabels={pending:'Awaiting review',unchanged:'No change',hold:'On hold',update:'Update approved'};
const laterFile = row=>'<a target="_blank" rel="noopener noreferrer" href="https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+
  row.file+',plainText=false)">File '+row.file+' '+icon('external')+'</a>';
function answerUpdates(name) {
  const info=data.sources?.later;
  if (!info || data.sources.scenario!=='observed') return '';
  return info.updates.filter(row=>row.topics.includes(name)).map(row=>
    '<div class="later-reader"><b>Later record · '+day(row.day)+'</b><p>'+esc(row.note)+'</p>'+laterFile(row)+
    '</div><small>Original September decision</small>').join('');
}
function packetComparison(item) {
  const links=item.links.map(r=>'<a target="_blank" rel="noopener noreferrer" href="'+
    'https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId='+r.file+',plainText=false)#page='+r.page+'">'+
    esc(r.label)+' · PDF '+r.page+(r.printed?' (printed '+r.printed+')':'')+icon('external')+'</a>').join('');
  return '<details class="packet"><summary>'+esc(item.title)+icon('down')+'</summary>'+
    '<div><span class="eyebrow">Agenda change</span><p>'+esc(item.change)+'</p>'+
    '<span class="eyebrow">Relevance to 2026-22</span><p>'+esc(item.context)+'</p>'+
    '<div class="packet-pages">'+links+'</div>'+
    '<small>Compared December 16, 2026. Links use the PDF page position. Check the file before recording a decision.</small></div></details>';
}
function packetStatus(check) {
  if (!check) return '<p class="muted">Packet listings only. PDF checks are off.</p>';
  const matches=check.rows.filter(row=>row.status==='matched').length;
  const alert=!check.checking && matches<check.rows.length;
  const rows=check.rows.map(row=>'<div class="packet-result '+row.status+'">'+
    '<b>'+day(row.day)+'</b><span>'+esc(row.reason)+'</span>'+
    (row.file?laterFile(row):'<a target="_blank" rel="noopener noreferrer" href="https://salidaco.portal.civicclerk.com/event/'+
      row.event+'/overview/files">City listing '+icon('external')+'</a>')+'</div>').join('');
  return '<section class="packet-check"><div class="row"><h3>October packet PDFs</h3><b>'+
    (check.checking?'Checking files':matches+' of '+check.rows.length+' match')+'</b></div>'+rows+
    (alert?'<p class="note">For unverified packets, page links and related reviews are paused. Check the city file and wait for a verified match or a new comparison.</p>':'')+
    '<small>'+(check.last?'Last check '+stamp(check.last)+' · ':'')+
    (!check.enabled?'Automatic PDF checks off':check.next?'Next '+stamp(check.next):'Waiting for first check')+'</small></section>';
}
function laterPanel(info) {
  if (!info || data.sources.scenario!=='observed') return '';
  const issueNote=info.problem || (info.gaps || info.truncated ? 'Some later records could not be checked.' : '');
  const approved=info.updates.map(r=>'<div class="later-update"><b>'+day(r.day)+' · '+r.topics.map(k=>topics[k]).join(' · ')+
    '</b><p>'+esc(r.note)+'</p>'+laterFile(r)+' · Reviewed '+stamp(r.at)+'</div>').join('');
  if (!reviewer) return '<div class="later-reader"><b>September 1 decision</b> · This guide describes the vote on that date. '+
    'Later records are checked separately.'+(issueNote?' '+esc(issueNote):'')+
    (info.pending?' Later documents are awaiting review.':'')+approved+'</div>';
  const rows=info.records.map((r,i)=>{
    const status=r.problem || (r.reason==='Earlier minutes' && r.status==='pending'?'Reference only':decisionLabels[r.status]);
    return '<div class="later-row"><div><b>'+day(r.day)+' · '+esc(r.kind)+'</b><small>'+
      esc(r.reason || 'Text unavailable')+' · '+esc(status)+'</small>'+(r.prior && r.prior!==r.file?'<small>Replaced file '+r.prior+'</small>':'')+
      (r.evidence===null?'<small>Review paused until the packet is verified</small>':'')+
      (r.evidence===null && r.kind==='Agenda Packet'?'':laterFile(r))+'</div>'+(r.canReview?'<button data-action="impact" data-id="'+i+'">'+
      (r.status==='pending'?'Review impact':'Revisit decision')+'</button>':'')+'</div>';
  }).join('');
  const history=info.history.map(r=>'<div class="later-update"><b>'+decisionLabels[r.decision]+' · '+day(r.day)+
    '</b><small>'+stamp(r.at)+' · '+laterFile(r)+'</small><p>'+esc(r.note)+'</p>'+
    r.topics.map(k=>topics[k]).join(' · ')+'</div>').join('');
  return '<section class="monitor later"><div class="row"><h2>Later council records</h2><b>'+
    (info.pending?info.pending+' to review':'No pending changes')+'</b></div>'+
    '<p>'+info.meetings+' meeting'+(info.meetings===1?'':'s')+' · '+info.checked+' document'+(info.checked===1?'':'s')+
    ' searched · '+info.packets+' packet listing'+(info.packets===1?'':'s')+'</p>'+
    '<p class="muted">A reference to earlier minutes does not establish a new vote. '+
    (info.packetCheck?'Other packets are checked by listing only.':'')+'</p>'+
    (issueNote?'<p class="note">'+esc(issueNote)+'</p>':'')+
    '<small>'+(info.last?'Last search '+stamp(info.last)+' · ':'')+(info.next?'Next '+stamp(info.next):'Automatic search off')+'</small>'+
    (info.held.length?'<p><b>On hold</b> · '+info.held.map(k=>topics[k]).join(' · ')+'</p>':'')+
    packetStatus(info.packetCheck)+
    (info.packetCheck && location.port==='8770'?'<details class="packet-try"><summary>Practice a packet replacement '+icon('down')+'</summary>'+
      '<p>Use the separate offline exercise to test a moved page, a changed figure or missing evidence. These decisions stay out of this review queue.</p>'+
      '<p>Start <b>Open packet practice.cmd</b> in the scripts folder. In <b>Reviewer code.cmd</b>, type <b>8772</b>.</p>'+
      '<a href="http://127.0.0.1:8772/studio?view=review" target="_blank" rel="noopener noreferrer">Open packet practice '+icon('external')+'</a></details>':'')+
    (info.comparisons?.length?'<section class="packet-notes"><h3>October packet comparisons</h3>'+
      info.comparisons.map(packetComparison).join('')+'</section>':'')+
    approved+'<details '+(info.pending || info.held.length?'open':'')+'><summary>Review records ('+info.records.length+')'+icon('down')+
    '</summary>'+rows+'</details>'+(history?'<details><summary>Review history ('+info.history.length+')'+icon('down')+
    '</summary>'+history+'</details>':'')+'</section>';
}
function impactDialog(index) {
  const later=data.sources.later, row=later.records[index];
  const comparison=later.comparisons?.find(item=>item.event===row.event);
  dialog('Does this change the guide?','<div class="impact"><p><b>'+day(row.day)+' · '+esc(row.kind)+'</b><br>'+
    '<span class="impact-file">'+esc(row.name)+' · '+laterFile(row)+'</span></p>'+
    (row.excerpt?'<blockquote>'+esc(row.excerpt)+'</blockquote>':'')+
    (comparison?packetComparison(comparison):'')+
    '<p class="impact-help">Open the official file and compare it with the September decision. '+(row.hash?'':later.packetCheck?.rows.some(r=>
      r.event===row.event && r.status==='matched')?'The PDF matches the reviewed file. An update still requires a separate record with verified text. ':
      'The daily check covers the listing only. ')+
    'A new decision replaces the previous assessment for this record and keeps its history.</p>'+
    '<label>Impact<select id="impact"><option value="">Choose an outcome</option><option value="unchanged">No effect on the guide</option>'+
    '<option value="hold">Hold affected answers</option>'+
    (row.hash && !row.duplicate?'<option value="update">Approve a dated update</option>':'')+'</select></label>'+
    '<fieldset hidden><legend>Affected answers</legend>'+Object.entries(topics).map(([id,title])=>
      '<label><input type="checkbox" value="'+id+'">'+title+'</label>').join('')+'</fieldset>'+
    '<label><span id="reason-label">Reason for review · reviewer history only</span><textarea id="impact-note" rows="3" maxlength="600"></textarea></label>'+
    '<p id="effect"></p><label><input type="checkbox" id="official-checked">I checked the official file and confirmed this assessment.</label></div>',
    'assess','Save assessment');
  const form=$('.impact');
  Object.assign(form.dataset,{record:row.record,evidence:row.evidence,revision:later.revision,token:data.sources.token,version:data.active.version});
  const confirm=$('#official-checked'), select=$('#impact');
  function validate(){
    $('#modal [data-action=assess]').disabled=confirm.disabled || !confirm.checked || !select.value || !$('#impact-note').value.trim() ||
      (select.value!=='unchanged' && !form.querySelector('fieldset input:checked'));
  }
  let visibleToReaders=false;
  form.addEventListener('input',e=>{
    if (e.target!==confirm) confirm.checked=false;
    const update=select.value==='update', hold=select.value==='hold';
    if (visibleToReaders!==update) {
      // Do not carry a private rationale over to reader-facing copy.
      $('#impact-note').value='';
      visibleToReaders=update;
    }
    form.querySelector('fieldset').hidden=!update && !hold;
    $('#reason-label').textContent=update?'Dated explanation · visible to local readers':'Reason for review · reviewer history only';
    $('#effect').textContent=update?'This adds a dated explanation above the original answers. The historical vote stays intact.':
      hold?'The overview and selected answers will be hidden until reviewed.':'';
    $('#modal [data-action=assess]').textContent=update?'Approve update':'Save assessment';
    validate();
  });
  validate();
}
function sourcePanel(a) {
  const {scenario,count,report,city} = data.sources;
  const approved = !!a.change, testing = scenario!=='observed';
  const affected = a.withheld.map(k=>({overview:'Overview',residency:'Proof of residency',nights:'Minimum nights',
    context:'Staff reasoning',readings:'Two readings'})[k]);
  const practice = !count && a.state==='available' ? '<section class="practice"><div><h3>Practice scenarios</h3>'+
    '<p>Try a change without affecting the public site.</p></div><button data-action="scenarios">'+
    icon('flask')+'Choose a test</button></section>' : '';
  return '<section class="monitor"><div class="row"><h2>'+(testing?'Test review':'Source review')+'</h2><b>'+
    (city?.checking?'Checking…':approved?(testing?'Test approved':'Replacement approved'):(report.length-count)+' of '+report.length+' verified')+
    '</b></div>'+cityPanel(city)+'<p class="muted">'+(city?.checking?'':approved?esc(a.change.summary):count?
      (data.replacement?'Check the evidence below before approving the revised guide.':'Approval is on hold until the records can be verified.'):
      'The six original files are checked locally every 10 seconds.')+'</p>'+
    (approved ? '' :
      count ? (city?.problem?'':report.filter(row=>row.status!=='verified').map(sourceAlert).join(''))+
      '<p><b>On hold</b> · '+affected.join(' · ')+'</p>'+
      (data.replacement?'<button class="primary" data-action="replacement">'+
        (data.replacement.kind==='citation'?'Review citation update':'Review revised explanation')+icon('arrow')+'</button>' : '')+
      (data.archive?'<button data-action="archive">'+icon('book')+' View original copy</button>':'') : '')+
    '<details><summary>All meeting documents '+icon('down')+'</summary>'+
    report.map(r=>'<div class="inventory"><span>'+esc(r.label)+'</span><small>File '+r.file+
      (r.found && r.file!==r.found?' → '+r.found:'')+' · '+esc(r.status)+'</small></div>').join('')+'</details></section>'+
    laterPanel(data.sources.later)+practice;
}
const stamp = iso => new Date(iso).toLocaleString('en-US',{dateStyle:'medium',timeStyle:'medium'});
function editions(a) {
  if (!data.updates?.length) return '';
  const history = reviewer && data.editions ? '<details class="library"><summary>Approved editions · '+data.editions.length+
    icon('down')+'</summary><p class="muted">View any copy without changing the active guide.</p>'+data.editions.map((e,i)=>'<div class="inventory"><div><b>'+
      (i===0?'Original guide':e.change.kind==='decision'?'Fictional decision':'Citation update')+
      (a.version===e.version?' · Current':'')+'</b><br><small>'+
      (e.change?stamp(e.change.at):day(e.reviewed))+'</small></div><button data-action="edition" data-id="'+i+
      '">View copy</button></div>').join('')+'</details>' : '';
  return '<section class="timeline">'+history+'<details><summary>Guide history'+icon('down')+'</summary>'+
    data.updates.map(row=>'<div><small>'+stamp(row.at)+'</small><p>'+esc(row.summary)+'</p></div>').join('')+
    '<div><small>'+day(data.firstReview)+'</small><p>Original guide reviewed against six official records.</p></div></details></section>';
}
function replacementDialog() {
  const edit = data.replacement, motion = edit.kind==='decision';
  const sections = edit.sections;
  const ids = ['overview','readings','residency','nights','context'].filter(k=>sections[k]);
  const source=data.sources.report.find(row=>row.status==='changed');
  const changes = motion ? '<div class="inspection"><b>Fictional motion</b><blockquote class="altered">'+
    changedPassage(source.after,source.before)+'</blockquote></div>'+
    '<h3>Revised explanation</h3><p>'+esc(sections.overview.body)+'</p>'+
    '<button class="suggest" data-action="rewrite">Use revised explanation</button>'+
    '<label>Explain the fictional outcome<textarea id="explanation" maxlength="600" rows="4"></textarea></label>'+
    '<fieldset><legend>Confirm the simulated motion</legend>'+sections.overview.amendments.map(row=>
      '<label>'+esc(row.name)+'<select class="disposition"><option value="">Select outcome</option>'+
      '<option>Kept</option><option>Removed</option></select></label>').join('')+'</fieldset>' :
    '<div class="inspection"><b>Item 8 · Matching text on page 2</b><blockquote>'+esc(source.after)+'</blockquote></div>';
  const checks = ids.map(k=>{
    const s=sections[k], ref=s.sources.find(url=>url.includes('fileId='+source.found+','));
    return '<div class="edition-check"><b>'+(k==='overview'?'Overview':esc(s.title))+'</b>'+
      (k==='overview'?(motion?'<p>Both amendments kept in this exercise.</p>':'<p>'+esc(s.body)+'</p>'+cite(ref)):answer(k,s))+
      '<label><input class="section-check" type="checkbox" value="'+k+'"> I checked this section</label></div>';
  }).join('');
  dialog(motion?'Review a changed decision':'Review a citation update',
    '<div class="release"><p>'+esc(edit.summary)+'</p>'+changes+'<h3>Check '+ids.length+' affected sections</h3>'+checks+
    '<label><input id="confirm-source" type="checkbox"> '+(motion?'I checked the revised text against the simulated motion.':
      'I verified the same agenda item, wording and page in the replacement file.')+'</label>'+
    '<p>The previous edition stays in the local review desk.</p></div>','release',motion?'Approve simulation':'Approve updated citation');
  $('#modal').scrollTop=0;
  validateRelease();
}
function validateRelease() {
  const content=$('#explanation');
  const ready = $('#confirm-source').checked && !$('.section-check:not(:checked)') &&
    (!content || (content.value.trim() && [...document.querySelectorAll('.disposition')].every(s=>s.value)));
  $('#modal [data-action=release]').disabled=!ready;
}
function archivedDialog(edition) {
  dialog('Reviewed copy · '+day(edition.reviewed),
    '<div class="note">Read-only preview. The active guide stays the same in every tab. Links open the city’s files as served today.</div>'+
    (edition.change?'<p>'+esc(edition.change.summary)+'</p>':'')+reader({...edition,state:'available'}));
  $('#modal').scrollTop=0;
}
function storage() {
  if (!data.library) return '';
  const info = data.library;
  const example = issue!==rental ? '<span>Saved example · No live source checks</span>' : '';
  if (!reviewer) return example ? '<div class="storage">'+example+'</div>' : '';
  const warning = info.pending ? 'History save pending' : !info.backup ? 'Backup needs attention' : '';
  return '<div class="storage'+(warning?' warning':'')+'"><button data-action="settings">'+
    icon(warning?'change':'check')+(warning || 'Saved on this computer · Backup verified')+'</button>'+example+'</div>';
}
function render() {
  const a = data.active;
  sidebar();
  $('#main').innerHTML = hero(a)+storage()+(data.sources?currentGuide(a):'')+(reviewer && data.sources?.report ? sourcePanel(a) : '')+
    (!reviewer?laterPanel(data.sources?.later):'')+
    (a.change && !reviewer?'<div class="note"><b>'+(a.change.kind==='decision'?'Private simulation':'Citation updated')+
      ' · '+stamp(a.change.at)+'</b><p>'+esc(a.change.summary)+'</p></div>':'')+
    editions(a)+(reviewer ? review(a) : reader(a));
  document.title=(reviewer?'Reviewer':'Reader')+' · '+($('.current-guide h2')?.textContent || a.title)+' · MeetingWatch';
  if (issue===rental && !data.sources) $('.hero').insertAdjacentHTML('afterend','<div class="scenario">'+icon('file')+
    ' Official meeting records · Checked Dec 16, 2026 · Private trial</div>');
  if (issue===zone && data.mode!=='original') {
    $('.hero').insertAdjacentHTML('afterend','<div class="scenario">'+icon('change')+' Trial scenario · '+
      (data.mode==='missing'?'Staff report unavailable':'Simulated revision to the 2023 staff report')+'</div>');
  }
}
function dialog(title, contents, submit, label) {
  const m = $('#modal');
  m.innerHTML = '<div class="row"><h2 id="dialog-title">'+title+'</h2><button aria-label="Close" data-action="close">'+
    icon('close')+'</button></div>'+contents+'<p role="alert" id="problem"></p>'+
    (submit?'<div class="buttons"><button data-action="close">Cancel</button><button class="primary" data-action="'+submit+'">'+label+'</button></div>':'');
  if (!m.open) m.showModal();
}
function queueControls() {
  const manual = data.manual ?? data.paused;
  const status = manual?'Requests paused':data.paused?'No allowance available':'Worker enabled';
  return '<div class="row"><span>'+status+'</span>'+
    (manual || !data.paused?'<button data-action="'+(manual?'resume':'pause')+'">'+
      (manual?'Resume requests':'Pause requests')+'</button>':'')+'</div>';
}
function limitsDialog() {
  const p = data.protection, t = p.totals;
  const row = (name,count)=>'<div class="inventory"><span>'+name+'</span><b>'+count+'</b></div>';
  const status = p.reason!=='open'?holds[p.reason]:p.pending>=p.maxPending?holds.full:p.retryAfter?holds.busy:null;
  dialog('Request limits','<div class="limits"><div class="limit-meter"><div class="row"><b>Daily preparation</b>'+
    '<strong>'+(p.reason==='unknown'?'Unverified':p.used+' of '+p.daily+' used')+'</strong></div>'+
    (p.reason==='unknown'?'':'<progress aria-label="Attempts used today" value="'+p.used+'" max="'+p.daily+'"></progress>')+
    '<small>Local simulation · Paid AI disconnected</small></div>'+
    (status?'<p><b>'+status[0]+'</b><br>'+status[1]+'</p>':'')+
    '<p>Each preparation or retry uses one attempt. The daily limit resets at midnight UTC. Reading a guide or joining an existing request uses none.</p>'+
    row('Open jobs, including reviews',p.pending+' of '+p.maxPending)+row('Attempts per version',p.maxAttempts+' max')+
    row('Submissions across all readers',p.burst+' per minute')+
    '<div class="row session"><h3>This session</h3><button data-action="counts">'+icon('change')+'Refresh counts</button></div>'+
    row('Submitted',t.submitted)+row('New jobs',t.queued)+row('Joined existing work',t.shared)+
    row('Already approved',t.reused)+row('Held back',t.blocked)+row('Over the request limit',t.limited)+
    '<p>Counts include explicit requests only. No reader names, searches or page views are recorded.</p>'+
    queueControls()+'</div>');
}
function controls() {
  const info = data.library;
  const saved = info && reviewer ? '<h3>Saved on this computer</h3><p>'+info.count+' approved editions across all issues, including any approved tests. Last saved '+
    stamp(info.saved)+'. Drafts and draft notes disappear when you stop.</p>'+
    (info.pending?'<p role="alert">The latest history could not be saved. Check disk space and folder access before closing.</p>':'')+
    '<div class="row"><b>'+(info.backup?'Backup verified':'Backup out of date')+'</b><button data-action="backup">Check backup</button></div>'+
    '<p class="backup-scope">'+(!info.backup?'Check the backup before relying on it for recovery.':
      info.includesLater?'Includes guides, later records and '+info.assessments+' saved assessment'+
      (info.assessments===1?'':'s')+', including any private reasons and holds.':'Guide editions and history only. No later records in this backup.')+
      '</p><p>Keep a separate copy of the private folder. The backup is on this computer.</p><hr>' : '';
  dialog('Trial controls',saved+'<p>Changes apply to all tabs in this workspace. Nothing is published.</p>'+
    '<div class="row"><b>Reviewer access</b><button data-action="signOutPrompt">Sign out all tabs</button></div>'+
    '<p>Each tab locks after 15 minutes of inactivity or 8 hours total. Save drafts before leaving. The reader link stays open.</p>'+
    (data.sources?.scenario && data.sources.scenario!=='observed'?
      '<div class="note">To finish the rental test and keep your history, close this window. In Reviewer, choose <b>End test &amp; restore original</b>.</div>':'')+
    '<h3>505 Oak staff report</h3><div class="options">'+[['original','Original report'],['revised','Revised excerpt'],['missing','Missing report']].map(
      ([id,name])=>'<button data-action="source" data-id="'+id+'" aria-pressed="'+(data.mode===id)+'">'+name+'</button>').join('')+
    '</div><p>Changing a source cancels pending reviews for that version.</p><h3>Shared queue</h3>'+queueControls()+
    (reviewer && data.protection?'<button class="limits-link" data-action="limits">Request limits '+icon('arrow')+'</button>':'')+
    '<hr><div class="row"><a target="_blank" rel="noopener" href="/?issue='+
    issue+'">Reader link '+icon('external')+'</a>'+(info?'':'<button class="danger" data-action="restart">Reset entire trial</button>')+
    '<button class="danger" data-action="stopPrompt">'+(info?'Stop workspace':'Stop trial')+'</button></div>');
}
function edit() {
  const s = data.draft.sections[selected];
  dialog('Edit section','<p>Only the prose changes. The evidence, tables and diagrams stay attached.</p>'+
    ((data.change && selected==='homes') || (data.motion && selected==='overview')?
      '<button class="suggest" data-action="suggest">'+icon('edit')+' Use suggested correction</button>':'')+
    '<label>Heading<input id="title" maxlength="200" value="'+esc(s.title)+'"></label>'+
    s.lines.map((line,i)=>'<label>Paragraph '+(i+1)+'<textarea class="line" rows="4" maxlength="3000">'+esc(line)+'</textarea></label>').join(''),
    'save','Save draft');
}
function problem(message) {
  if ($('#modal').open) $('#problem').textContent = message;
  else if ($('#practice-error')) {
    $('#practice-error').textContent=message;
    $('#practice-error').scrollIntoView({block:'nearest'});
  }
  else {
    $('#error').hidden = false;
    $('#error').textContent = message+' ';
    $('#error').insertAdjacentHTML('beforeend','<button data-action="refresh">Refresh</button>');
  }
}
function accept(result, force) {
  const impact=$('#modal[open] .impact');
  if (impact && !$('#official-checked').disabled) {
    const later=result.sources?.later, prior=impact.dataset;
    const row=later?.records?.find(r=>r.record===prior.record);
    if (!row?.canReview || prior.evidence!==row.evidence || prior.revision!==later.revision ||
        prior.version!==result.active.version || prior.token!==result.sources.token) {
      impact.querySelectorAll('.packet,.impact-file,blockquote,#effect').forEach(el=>el.remove());
      impact.querySelectorAll('select,input').forEach(el=>el.disabled=true);
      $('#official-checked').checked=false;
      $('#impact-note').readOnly=true;
      $('#modal [data-action=assess]').disabled=true;
      $('.impact-help').replaceWith($('#problem'));
      $('#problem').textContent='The evidence or review status changed. Copy any notes you need, then close this window and check the latest record.';
      $('#modal').scrollTop=0;
    }
  }
  const same = data && data.run===result.run && data.active.key===result.active.key &&
    data.active.version===result.active.version && data.draft?.revision===result.draft?.revision;
  if (!same) {
    checked.clear();
    outcomes = ['',''];
    if (data?.active.version!==result.active.version) selected = null;
  }
  if (same && !force && JSON.stringify(data)===JSON.stringify(result)) return;
  const mainChanged = !same || force || data.active.state!==result.active.state || data.active.reason!==result.active.reason ||
    data.updates?.length!==result.updates?.length ||
    JSON.stringify(data.sources)!==JSON.stringify(result.sources) || JSON.stringify(data.library)!==JSON.stringify(result.library);
  data = result;
  if (mainChanged) render(); else sidebar();
}
async function load(action='view', extra={}, force=false) {
  if (studio && !key) return;
  if (busy || (polling && !force && action==='view')) return;
  const write = action!=='view', id = ++sequence;
  busy = write || force;
  polling = !busy;
  if (busy) {
    $('#mobile').disabled = true;
    document.body.setAttribute('aria-busy','true');
  }
  const headers = {'Content-Type':'application/json'};
  if (reviewer || (write && action!=='request')) headers['X-Trial-Desk'] = key;
  try {
    const response = await fetch('/trial',{method:'POST',headers,signal:AbortSignal.timeout(6000),
      body:JSON.stringify({issue,action,run:data?.run,version:data?.active?.version,revision:data?.draft?.revision,...extra})});
    if (response.status===503 && response.headers.has('Retry-After')) {
      throw new Error('The local workspace is busy. Wait a few seconds, then refresh to check the current status.');
    }
    const result = await response.json();
    if (id!==sequence) return;
    if (response.status===403 && key) return lockDesk('Reviewer access ended. Get a new code to continue.');
    if (response.status===429 && action==='request') {
      toast(result.error);
      setTimeout(()=>load('view',{},true),0);
      return;
    }
    if (response.status===409 && ['inspect','rollback'].includes(action)) {
      $('#modal').close();
      toast('The trial changed. Your action was skipped.');
      setTimeout(()=>load('view',{},true),0);
      return;
    }
    if (response.status===503 && data?.packetPractice) return lockDesk(result.error || 'Verify the saved exercise before continuing.');
    if (!response.ok) throw new Error(result.error || 'Refresh to reconnect to the trial.');
    if (write) $('#modal').close();
    if (result.stopped) {
      key = '';
      clearInterval(refreshTimer);
      document.body.innerHTML=data.packetPractice?
        '<main class="wrap"><h2>Packet practice stopped</h2><p>The exercise and history are saved on this computer.</p></main>':data.library?
        '<main class="wrap"><h2>Workspace stopped</h2><p>Your approved editions are on this computer. Reopen the same library and reload this page to continue.</p></main>':
        '<main class="wrap"><h2>Local trial stopped</h2><p>Your temporary workspace is closed. You can close this tab.</p></main>';
      return;
    }
    if (result.packetPractice || result.packetImage) {
      if (write || force) $('#error').hidden=true;
      await packetResponse(result,id);
      if (action==='packetBackup') toast(result.backup?'Backup verified':'Could not update the backup. Check disk space.');
      return;
    }
    if (!reviewer) {
      for (const field of ['draft','change','motion','remaining','protection','editions','archive','replacement']) delete result[field];
      if (result.sources) {delete result.sources.report; delete result.sources.token;}
    }
    if (force || write || !data) $('#error').hidden = true;
    accept(result, force || write);
    if (!write && $('#modal[open] .limits')) {
      const scroll = $('#modal').scrollTop;
      limitsDialog();
      $('#modal').scrollTop = scroll;
      $('#modal [data-action=counts]').focus({preventScroll:true});
    }
    if (write) {
      if (action==='backup') {
        controls();
        toast(result.library.backup?'Backup verified':'Backup failed. Check disk space and folder access.');
        return;
      }
      if (['inspect','release','rollback','assess'].includes(action) && $('.current-guide')) {
        trialTabs?.postMessage('refresh');
        $('.current-guide').focus({preventScroll:true});
        $('.current-guide').scrollIntoView({block:'nearest'});
      }
      const messages = {request:'Request recorded',save:'Draft saved. Check the sections again.',approve:'Approved for local readers',
        return:'Draft returned for changes',reopen:'Draft reopened',reset:'Trial reset',pause:'Work paused',resume:'Work resumed',
        source:'Trial source updated',inspect:result.sources?.scenario==='observed'?'Test ended':'Test started in all trial tabs',
        release:result.sources?.scenario==='observed'?'Approved for this private trial':'Test approved. End the test to return to the original.',
        rollback:'Test ended. Original restored in all trial tabs.'};
      if (result.library && action==='save') messages.save='Draft saved for this session. Approve to keep it.';
      if (action==='assess') messages.assess='Assessment saved in the private library';
      if (result.library && action==='approve') messages.approve='Approved and saved on this computer';
      if (result.requestOutcome) messages.request={queued:'Request queued',shared:'Joined the existing request',
        reused:'The approved guide is ready',blocked:'No new work started. Check the guide status.'}[result.requestOutcome];
      if (result.paused) messages.resume='Manual pause lifted. The allowance is still unavailable.';
      toast(messages[action]);
    }
  } catch(e) {
    if (id===sequence) problem(e.name==='TypeError'||e.name==='TimeoutError' ?
      'Local workspace unavailable. Any visible answers are from the last successful check.' : e.message);
  } finally {
    if (id===sequence && $('#mobile')) {
      busy = false;
      polling = false;
      $('#mobile').disabled = false;
      document.body.removeAttribute('aria-busy');
    }
  }
}

function choose(id, role=reviewer) {
  if (busy) return;
  issue = id;
  reviewer = role;
  if (role) followingOnly = false;
  checked.clear();
  selected = null;
  syncUrl();
  window.scrollTo(0,0);
  $('#main').innerHTML = '<p role="status">Opening issue…</p>';
  load('view',{},true);
}
document.addEventListener('click', e=>{
  const b = e.target.closest('[data-action]');
  if (!b || busy) return;
  const {action,id} = b.dataset;
  switch (action) {
    case 'reader': return choose(issue,false);
    case 'reviewer': return choose(issue,true);
    case 'signOut': return signOut(false);
    case 'signOutPrompt': return dialog('Sign out all reviewer tabs?',
      '<p>This cancels unused codes and closes access to drafts and controls in every reviewer tab here. Unsaved edits will be lost. Readers can keep reading.</p>',
      'signOutAll','Sign out all tabs');
    case 'signOutAll': return signOut(true);
    case 'refresh': return choose(issue);
    case 'choose': return choose(id);
    case 'section': selected=id; render(); return;
    case 'close': return $('#modal').close();
    case 'settings': return controls();
    case 'limits': return limitsDialog();
    case 'counts': return load('view',{},true);
    case 'scenarios': return scenarioDialog();
    case 'impact': return impactDialog(Number(id));
    case 'assess': return load('assess',{...$('.impact').dataset,decision:$('#impact').value,note:$('#impact-note').value,
      confirmed:$('#official-checked').checked,topics:$('#impact').value==='unchanged'?[]:
        Array.from(document.querySelectorAll('.impact fieldset input:checked'),input=>input.value)});
    case 'inspect': {
      const choice = $('.test-options input:checked');
      if (choice) return load('inspect',{scenario:choice.value,token:$('#modal').dataset.startToken});
      return;
    }
    case 'archive': return archivedDialog(data.archive);
    case 'edition': return archivedDialog(data.editions[Number(id)]);
    case 'replacement': return replacementDialog();
    case 'rewrite':
      $('#explanation').value=data.replacement.sections.overview.body;
      $('#explanation').dispatchEvent(new Event('input',{bubbles:true}));
      return;
    case 'release': return load('release',{token:data.sources.token,confirmed:$('#confirm-source').checked,
      checked:[...document.querySelectorAll('.section-check:checked')].map(c=>c.value),
      outcomes:[...document.querySelectorAll('.disposition')].map(s=>s.value),
      rewrite:!!$('#explanation')?.value.trim(),explanation:$('#explanation')?.value});
    case 'rollback':
      // Older, still-running local servers end an unapproved replay via the original check.
      if (!data.sources.rollback) return load('inspect',{scenario:'observed',token:data.sources.token});
      return load('rollback',{token:data.sources.token});
    case 'edit': return edit();
    case 'return': return dialog('Return for changes',
      '<label>Private note<textarea id="reason" rows="4" maxlength="500" placeholder="What needs to be corrected?"></textarea></label>'+
      '<p>The draft stays private. Readers see only its status.</p>','reject','Return draft');
    case 'reject': return load('return',{reason:$('#reason').value});
    case 'approve': return load('approve',{checked:[...checked],outcomes});
    case 'save': return load('save',{name:selected,title:$('#title').value,lines:Array.from(document.querySelectorAll('.line'),e=>e.value)});
    case 'suggest':
      $('#title').value = (data.change || data.motion).suggestion.title;
      document.querySelectorAll('.line').forEach((e,i)=>e.value=(data.change || data.motion).suggestion.lines[i]);
      return;
    case 'source': return load('source',{mode:id});
    case 'restart': return dialog('Reset the entire trial?','<p>This clears local edits, queued work, reviews and edition history in every tab. The published guides stay unchanged.</p>'+
      (data.protection?'<p>Request limits and attempts already used carry over.</p>':''),'reset','Reset entire trial');
    case 'stopPrompt': return data.library ?
      dialog('Stop this workspace?','<p>All tabs will disconnect. Approved editions and saved assessments stay on this computer. Any active test ends. Pending requests, drafts and draft notes will be discarded.</p>'+
        (data.library.pending?'<p role="alert">Recent history is still unsaved.</p>':''),'stop','Stop workspace') :
      dialog('Stop this local trial?','<p>This closes the server for all trial tabs and discards temporary edits and reviews. Published guides stay unchanged.</p>','stop','Stop trial');
    case 'backup': return load('backup');
    case 'stop': return load('stop');
    case 'pause': case 'resume': case 'request': case 'reopen': case 'reset': return load(action);
    case 'follow':
      if (following.has(issue)) following.delete(issue); else following.add(issue);
      if (!following.has(issue)) followingOnly=false;
      try { localStorage.setItem('trial-following',JSON.stringify([...following])); }
      catch { toast('Following for this tab only'); }
      render(); return;
    case 'filter':
      followingOnly=!followingOnly;
      if (followingOnly && !following.has(issue)) return choose([...following][0]);
      sidebar();
  }
});
document.addEventListener('input',e=>{
  if (!e.target.closest('.release')) return;
  if (e.target.id==='explanation' || e.target.classList.contains('disposition')) {
    $('#confirm-source').checked=false;
    document.querySelectorAll('.section-check').forEach(c=>c.checked=false);
  }
  validateRelease();
});
document.addEventListener('change',e=>{
  if (e.target.name==='exercise') $('#modal [data-action=inspect]').disabled=false;
  if (e.target.id==='mobile') choose(e.target.value);
  if (e.target.hasAttribute('data-outcome')) {
    outcomes[Number(e.target.dataset.outcome)] = e.target.value;
    checked.delete('overview');
    $('#verify').checked = false;
    $('#verify').disabled = data.motion.needsEdit || !outcomes.every(Boolean);
    $('[data-action=approve]').disabled = true;
  }
  if (e.target.id==='verify') {
    if (e.target.checked) checked.add(selected); else checked.delete(selected);
    const next = [...document.querySelectorAll('.section-tabs button')].map(b=>b.dataset.id).find(id=>!checked.has(id));
    if (e.target.checked && next) selected=next;
    render();
    const target = next ? $('.section-tabs [aria-pressed=true]') : $('[data-action=approve]');
    target.focus({preventScroll:true});
    if (target.getBoundingClientRect().top<0) target.scrollIntoView({block:'center'});
  }
});
if (!/^co-city-(salida\/ordinance-2026-(18|22|23|28)|pueblo\/project-26-020)$/.test(issue)) issue=zone;
// Let background tabs update their titles too. Each tab reads its own role's view.
const trialTabs = 'BroadcastChannel' in window ? new BroadcastChannel('meetingwatch-private-trial') : null;
if (trialTabs) trialTabs.onmessage = event => {
  if (event.data==='checkAccess') return checkAccess();
  if (!busy && !$('#modal')?.open && $('#main')) load();
};
if (studio) {
  lockDesk();
  // Polls never renew a session, even when a dialog is open. Only deliberate input counts.
  for (const event of ['pointerdown','keydown','input','wheel']) {
    document.addEventListener(event,e=>{
      if (key && e.isTrusted && Date.now()-lastActivity >= 15000) {
        lastActivity = Date.now();
        checkAccess('activity');
      }
    },{passive:true});
  }
  setInterval(()=>{
    if (key && (!reviewer || $('#modal').open || document.hidden || !$('#error').hidden)) checkAccess();
  },4000);
  window.addEventListener('pagehide',()=>{
    if (key) session('signOut').catch(()=>{});
    lockDesk();
  });
} else load('view',{},true);
const refreshTimer=setInterval(()=>{ if (!document.hidden && (!$('#modal').open || $('#modal .impact')) && !busy) load(); },1600);
document.addEventListener('visibilitychange',()=>{
  if (document.hidden || !$('#modal')) return;
  if ($('#modal').open || !reviewer) checkAccess();
  if (!$('#modal').open || $('#modal .impact')) load();
});
