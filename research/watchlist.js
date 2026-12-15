'use strict';
// This file is loaded before research.js. No saved watch is sent to a server.
const watchKey='meetingwatch.research.watches.v1';
// Older previews must never interpret an exact-reference watch as a city-wide search.
const issueWatchKey='meetingwatch.research.issues.v1';
let watches=[], watchError='', checking=false, lastCheck=0;
function readWatches() {
  try {
    const searches=JSON.parse(localStorage.getItem(watchKey)||'[]');
    const issues=JSON.parse(localStorage.getItem(issueWatchKey)||'[]');
    if (!Array.isArray(searches) || !Array.isArray(issues) ||
        !issues.every(w=>w?.scope?.issue && w.saved)) throw Error();
    const list=[...issues,...searches];
    if (!Array.isArray(list) || !list.every(w=>w && typeof w.name==='string' &&
        typeof w.scope?.q==='string' && w.seen && Array.isArray(w.pending))) throw Error();
    watches=list;
    watchError='';
  } catch { watchError='This browser cannot read the watchlist. Check site storage permissions.'; }
}
function hasWatches() {
  readWatches();
  return watches.length>0;
}
function persist() {
  try {
    const issues=watches.filter(w=>w.scope.issue);
    const searches=watches.filter(w=>!w.scope.issue);
    for (const [key,list] of [[issueWatchKey,issues],[watchKey,searches]]) {
      const data=JSON.stringify(list);
      if (!list.length) localStorage.removeItem(key);
      else if (localStorage.getItem(key)!==data) localStorage.setItem(key,data);
    }
    watchError='';
    updateBadge();
    return true;
  } catch {
    readWatches();
    watchError='Unable to save changes. Check available space and site storage permissions.';
    updateBadge();
    return false;
  }
}
function matchScope(w) {
  return w.includeFuture?{...w.scope,period:'all'}:w.scope;
}
function watchTitle(s) {
  if (s.issue) return issueName(s.issue)+' · '+areaName(s.area);
  return [s.q,people[s.member]?.name,s.choice,areaName(s.area)||s.state].filter(Boolean).join(' · ')||'All jurisdictions';
}
function scopeText(s) {
  return [watchTitle(s),{history:'Past',upcoming:'Today and upcoming',all:'All dates'}[s.period],
    s.from && 'From '+s.from,s.to && 'To '+s.to,s.agendas && 'Agenda text',s.minutes && 'Minutes link',
    s.motions && 'Motion excerpts'].filter(Boolean).join(' · ');
}
// Compare the matched passages, so unrelated agenda edits do not flag a topic.
// A fingerprint is a compact change detector, never an identity or a credential.
function fingerprint({m,hits},s) {
  const data=JSON.stringify([m.date,m.status,!!m.unconfirmed,!!m.draft,
    !s.q && !s.member ? [m.agenda,m.minutes] : null,hits.map(e=>e.text)]);
  return textHash(data);
}
function textHash(data) {
  let code=2166136261;
  for (let i=0;i<data.length;i++) code=Math.imul(code^data.charCodeAt(i),16777619);
  return (code>>>0).toString(36);
}
function compareWatch(w,baseline=false) {
  if (w.version>indexedAt) return 0;
  if (w.scope.issue) return compareIssueWatch(w,baseline);
  const scope=matchScope(w), tokens=terms(scope.q);
  let added=0;
  for (const m of meetings) {
    const found=search(m,tokens,scope);
    if (!found) continue;
    const value=fingerprint(found,scope);
    if (!baseline && w.seen[m.id]!==value && !w.pending.includes(m.id)) {
      w.pending.push(m.id);
      added++;
    }
    w.seen[m.id]=value;
  }
  w.version=indexedAt;
  return added;
}
function updateBadge() {
  issueWatchStatus();
  const total=watches.reduce((n,w)=>n+w.pending.length,0);
  $('unread').hidden=!total;
  $('unread').textContent=total||'';
  $('alert-banner').innerHTML=total?'<button class="note" data-watches>'+icon('bell')+
    total+' new or updated '+(total===1?'match':'matches')+' in your watchlist '+icon('arrow')+'</button>':'';
}
function checkWatches() {
  if (!hasWatches() || watchError) { updateBadge(); return; }
  const added=watches.reduce((n,w)=>n+(w.paused?0:compareWatch(w)),0);
  if (!persist() || !added) return;
  try {
    if (localStorage.getItem(watchKey+'.desktop')==='on' && Notification.permission==='granted') {
      const note=new Notification('MeetingWatch Research',{body:'New or updated records match your watchlist.',tag:watchKey});
      note.onclick=()=>{window.focus();showWatches();};
    }
  } catch { /* In-page alerts work independently of desktop support. */ }
}
function saveDialog() {
  readWatches();
  if (watchError) { showWatches(); return; }
  if ($('query').value.trim()!==current.q) update({q:$('query').value.trim()});
  const {record,page,...scope}=current;
  if (watches.some(w=>JSON.stringify(scope)===JSON.stringify(w.scope))) {
    showWatches('This search is already saved.');
    return;
  }
  const future=scope.period==='history' && !scope.member && !scope.minutes && !scope.motions;
  dialog('<h2 id="heading">Save search</h2><p>'+esc(scopeText(scope))+'</p>'+
    '<form id="save-form"><label for="watch-name">Watchlist name</label>'+
    '<input id="watch-name" maxlength="100" required value="'+esc(watchTitle(scope).slice(0,100))+'">'+
    (future?'<label><input type="checkbox" id="include-future" checked> Also alert me about upcoming meetings</label>':'')+
    '<p class="note">You’ll see new matches and changes to matching excerpts on your next visit or while Research is open. Date and document filters still apply. Saved only in this browser.</p>'+
    '<button class="primary">'+icon('bookmark')+' Add to watchlist</button></form>');
  $('save-form').onsubmit=e=>{
    e.preventDefault();
    readWatches();
    if (watchError) { showWatches(); return; }
    const w={scope,name:$('watch-name').value.trim()||watchTitle(scope),includeFuture:!!$('include-future')?.checked,seen:{},pending:[]};
    compareWatch(w,true);
    watches.unshift(w);
    showWatches(persist()?'Saved. Current matches are marked as seen.':'');
  };
}
function watchRow(w,i) {
  const notices=w.scope.issue?issueNotices(w,i):w.pending.map(id=>{
    const m=meetings.find(r=>r.id===id);
    if (!m) return '<p>A previous match is unavailable in this index.</p>';
    const hit=search(m,terms(w.scope.q),matchScope(w));
    const first=hit?.hits[0];
    return '<button class="notice" data-notice="'+m.id+'" data-index="'+i+'">'+
      '<strong>'+esc(when(m))+' · '+esc(title(m))+'</strong><span>'+
      (first?excerpt(first.text,hit.needed,135):esc(hit?m.status:'The record has changed since this match.'))+'</span></button>';
  }).join('');
  return '<section class="watch"><h3><button data-view="'+i+'">'+esc(w.name)+icon('arrow')+'</button></h3>'+
    '<p>'+(w.scope.issue?'Tracking the exact reference across all dates':esc(scopeText(w.scope)))+(w.includeFuture?' · Also watching upcoming':'')+'</p>'+notices+
    '<div class="actions">'+(w.pending.length?'<button data-seen="'+i+'">Mark all seen</button>':'')+
    '<button data-pause="'+i+'">'+(w.paused?'Resume alerts':'Pause alerts')+'</button>'+
    '<button data-remove="'+i+'">Remove</button></div></section>';
}
function showWatches(message='') {
  let desktop='';
  try {
    if ('Notification' in window && Notification.permission!=='denied' && !watchError) {
      const on=localStorage.getItem(watchKey+'.desktop')==='on' && Notification.permission==='granted';
      desktop='<button id="desktop" data-on="'+on+'">'+(on?'Disable':'Enable')+' desktop alerts</button>';
    }
  } catch { /* Optional feature. */ }
  dialog('<h2 id="heading">Your watchlist</h2>'+
    '<p>Saved only in this browser. Clearing site data removes your searches. We check when you visit and every 15 minutes while Research is open. New records appear after archive updates.</p>'+
    (watchError||message?'<p class="note" role="status">'+esc(watchError||message)+'</p>':'')+
    (watches.length?'<div class="actions"><button id="check-now" '+(checking?'disabled':'')+'>'+(checking?'Checking…':'Check now')+'</button>'+desktop+'</div>'+
      watches.map(watchRow).join(''):'<p class="note">Use Save search to follow a topic, jurisdiction or official. You can save a search even before the first match.</p>'));
}
async function refreshWatches(manual=false) {
  if (checking || !watches.length || (!manual && Date.now()-lastCheck<60000)) return;
  checking=true;
  if (manual) showWatches();
  const before=indexedAt, ok=await loadIndex();
  checking=false;
  lastCheck=Date.now();
  if (ok) {
    checkWatches();
    if (before!==indexedAt && $('detail').open) {
      $('detail').addEventListener('close',()=>{if (!$('detail').open) render();},{once:true});
    }
    if (before!==indexedAt && !$('detail').open) {
      const draft=$('query').value;
      render();
      $('query').value=draft;
    }
  }
  if ($('detail').open && $('check-now')) showWatches(ok && $('freshness')?.hidden?
    'Checked the index dated '+stamp(asOf)+'.':'The latest archive is unavailable. Showing previously saved records.');
}
function bindWatches() {
  $('save').onclick=saveDialog;
  $('watchlist').onclick=()=>showWatches();
  checkWatches();
  lastCheck=Date.now();
  document.addEventListener('click',async e=>{
    const btn=e.target.closest('button');
    if (!btn) return;
    const d=btn.dataset;
    if ('watches' in d) showWatches();
    if (btn.id==='check-now') await refreshWatches(true);
    if (btn.id==='desktop') {
      try {
        const on=d.on!=='true';
        if (on && await Notification.requestPermission()!=='granted') {
          showWatches('Desktop alerts were not enabled. New matches still appear here.');
          return;
        }
        localStorage.setItem(watchKey+'.desktop',on?'on':'off');
        showWatches(on?'Desktop alerts are on while this page is open.':'Desktop alerts are off.');
      } catch { showWatches('Desktop alerts are unavailable.'); }
    }
    if ('view' in d) { reset(watches[d.view].scope); jump(); }
    if ('notice' in d) {
      const w=watches[d.index];
      w.pending=w.pending.filter(id=>id!==d.notice);
      persist();
      reset({...matchScope(w),record:d.notice});
    }
    if ('review' in d) reviewIssue(watches[d.review],d.id);
    if ('seen' in d) {
      const w=watches[d.seen];
      if (w.scope.issue) compareWatch(w,true);
      else w.pending=[];
      persist();
      showWatches();
    }
    if ('pause' in d) {
      const w=watches[d.pause];
      w.paused=!w.paused;
      if (!w.paused) compareWatch(w,true);
      persist();
      showWatches(w.paused?'Paused. Changes during the pause will be skipped.':'Alerts resumed.');
    }
    if ('remove' in d && confirm('Remove this saved search and its alerts?')) {
      watches.splice(Number(d.remove),1);
      persist();
      showWatches();
    }
  });
  setInterval(()=>refreshWatches(),15*60*1000);
  document.addEventListener('visibilitychange',()=>{if (!document.hidden) refreshWatches();});
  window.addEventListener('storage',e=>{
    if (e.key!==watchKey && e.key!==issueWatchKey && e.key!==null) return;
    readWatches();
    updateBadge();
    if ($('detail').open && $('check-now')) showWatches();
  });
}

// Keep the last reviewed source passages only for explicitly followed issues.
// This preserves a real before-and-after even across multiple background checks.
function snapshotIssue(scope) {
  const item=issueIndex.get(scope.area+'/'+scope.issue);
  const saved={};
  for (const {m,hits} of item?.events||[]) {
    const row={};
    for (const k of ['id','date','area','city','status','agenda','minutes','source','archive','archived','draft','unconfirmed']) {
      if (m[k]) row[k]=m[k];
    }
    if (m.upcoming) { row.upcoming=true; row.time=m.time; }
    saved[m.id]={m:row,hits:hits.map(({type,text,page})=>({type,text,page}))};
  }
  return saved;
}
function compareIssueWatch(w,baseline) {
  const now=snapshotIssue(w.scope);
  if (baseline || !w.saved) {
    w.saved=now;
    w.pending=[];
  }
  const previous=new Set(w.pending);
  const ids=new Set([...Object.keys(now),...Object.keys(w.saved)]);
  w.pending=[...ids].filter(id=>JSON.stringify(w.saved[id])!==JSON.stringify(now[id]));
  w.version=indexedAt;
  return w.pending.filter(id=>!previous.has(id)).length;
}
function followIssue(item) {
  readWatches();
  if (watchError || watches.some(w=>w.scope.area===item.area && w.scope.issue===item.slug)) {
    showWatches();
    return;
  }
  const scope=issueScope(item.area,item.slug);
  const w={scope,name:item.name+' · '+areaName(item.area),seen:{},pending:[]};
  compareWatch(w,true);
  watches.unshift(w);
  showWatches(persist()?'Following this issue. Future changes will be compared with the excerpts saved today.':'');
}
function describeChange(before,after,id) {
  if (!before) return 'New matching meeting';
  if (!after) {
    const m=meetings.find(m=>m.id===id);
    if (m?.status==='Canceled') return 'Meeting marked canceled';
    return m?'Reference no longer matched':'Meeting missing from latest index';
  }
  const changes=[];
  if (before.m.date!==after.m.date || (before.m.upcoming && after.m.upcoming && before.m.time!==after.m.time)) changes.push('Meeting date or time changed');
  if (before.m.upcoming && !after.m.upcoming) changes.push('Now in history');
  if (before.m.status!==after.m.status || before.m.unconfirmed!==after.m.unconfirmed) changes.push('Schedule status changed');
  if (before.m.draft!==after.m.draft) changes.push('Draft status changed');
  const passages=row=>row.hits.map(e=>e.text).join(' ');
  const values=(row,fn)=>[...new Set(fn(passages(row)))].sort().join('|');
  if (values(before,money)!==values(after,money)) changes.push('Amounts differ');
  if (values(before,mentionedDates)!==values(after,mentionedDates)) changes.push('Dates in text differ');
  if (before.hits.some(e=>e.type==='minutes')!==after.hits.some(e=>e.type==='minutes')) {
    changes.push(after.hits.some(e=>e.type==='minutes')?'Motion added':'Motion no longer matched');
  }
  if (!changes.length) changes.push(passages(before)!==passages(after)?'Wording changed':'Source or record details changed');
  return changes.join(' · ');
}
function issueNotices(w,i) {
  if (w.version>indexedAt) return '<p>Waiting for the latest archive before comparing changes.</p>';
  const latest=snapshotIssue(w.scope);
  return w.pending.map(id=>{
    const before=w.saved[id], after=latest[id];
    const row=after||before;
    if (!row) return '';
    return '<button class="notice" data-review="'+i+'" data-id="'+esc(id)+'"><strong>'+esc(when(row.m))+
      ' · '+esc(describeChange(before,after,id))+'</strong><span>Review evidence '+icon('arrow')+'</span></button>';
  }).join('');
}
function reviewIssue(w,id) {
  const before=w.saved[id], after=snapshotIssue(w.scope)[id];
  const currentMeeting=meetings.find(m=>m.id===id);
  const summary=describeChange(before,after,id);
  const show=(row,e)=>row?{m:row.m,e}:null;
  let content='';
  if (!after) {
    content='<p class="note">The reference is missing from the latest results. Check the official source before drawing conclusions.</p>';
    if (currentMeeting) content+=issueBadges(currentMeeting)+sources(currentMeeting);
  }
  for (const type of ['agenda','minutes']) {
    const prev=before?.hits.filter(e=>e.type===type)||[];
    const next=after?.hits.filter(e=>e.type===type)||[];
    // Match identical excerpts first so inserting a new item does not shift every comparison.
    const removed=prev.filter(e=>{
      const j=next.findIndex(n=>n.text===e.text);
      if (j===-1) return true;
      next.splice(j,1);
      return false;
    });
    if (removed.length===1 && next.length===1) {
      content+=comparePanels(show(before,removed[0]),show(after,next[0]),true);
    } else {
      for (const e of removed) content+=comparePanels(show(before,e),null,true);
      for (const e of next) content+=comparePanels(null,show(after,e),true);
    }
  }
  if (!content && before && after) content=comparePanels(show(before,before.hits[0]),show(after,after.hits[0]),true);
  dialog('<button data-watches>← Watchlist</button><h2 id="heading">'+esc(w.name)+'</h2><h3>'+esc(summary)+'</h3>'+
    '<p>Compared with your last review in this browser. Changes in available excerpts can also reflect indexing or source availability.</p>'+
    content+'<div class="actions"><button class="primary" id="reviewed">Mark seen</button>'+
    issueLink(w.scope.area,w.scope.issue,'Open issue')+'</div>');
  $('reviewed').onclick=()=>{
    if (!watches.includes(w)) {showWatches('The watchlist changed in another tab.');return;}
    if (after) w.saved[id]=after; else delete w.saved[id];
    compareWatch(w);
    persist();
    showWatches();
  };
}
