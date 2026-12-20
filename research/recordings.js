'use strict';

// Only build public player URLs. Indexes and item offsets must belong to this meeting.
function recordingFor(m) {
  const r=m?.recording;
  if (!r || m.upcoming || m.status!=='Scheduled' || m.draft || m.unconfirmed || m.cityNotice ||
      m.agendaUnavailable || !$('freshness').hidden || !recentCheck(indexedAt,2) || !recentCheck(r.checkedAt,2) ||
      !m.time || !m.source || !['id','area','session','time','date','source','agenda','countySession'].every(
        k=>r[k]===(m[k]??null)) || !Array.isArray(r.points) || r.points.length>120) return;
  const id=r.media;
  const pueblo=m.area==='co-city-pueblo', springs=m.area==='co-city-colorado-springs';
  const county=m.area==='co-county-el-paso-county', salida=m.area==='co-city-salida';
  if (!salida && (!Number.isSafeInteger(id) || id<1 || id>=1e9)) return;
  let url, suffix, provider;
  if (pueblo || springs) {
    if (pueblo && (m.session!=='Council Meeting' ||
        !/^https:\/\/puebloco\.portal\.civicclerk\.com\/event\/[1-9]\d*\/overview\/files$/.test(m.source))) return;
    if (springs && (!['City Council Meeting','City Council Work Session'].includes(m.session) ||
        !m.source.startsWith('https://coloradosprings.legistar.com/'))) return;
    url='https://'+(pueblo?'pueblo':'coloradosprings')+'.granicus.com/player/clip/'+id+'?view_id='+(pueblo?4:1);
    suffix='&entrytime=';
    provider='Granicus';
  } else if (county) {
    if (m.countyRetained || m.countyChecked!==asOf || m.session!=='Board of County Commissioners' ||
        !['Board','Land use'].includes(m.countySession) ||
        !/^https:\/\/www\.agendasuite\.org\/iip\/elpaso\/meeting\/details\/[1-9]\d*$/.test(m.source)) return;
    url='https://play.champds.com/elpasococo/event/'+id;
    suffix='/s/';
    provider='CHAMP';
  } else if (m.area==='co-county-chaffee-county') {
    if (m.source!=='https://chaffeecoco.portal.civicclerk.com/event/'+id+'/overview/files' || r.points.length) return;
    url='https://chaffeecoco.portal.civicclerk.com/event/'+id+'/media';
    provider='CivicClerk';
  } else if (salida) {
    if (typeof id!=='string' || !/^[-_A-Za-z0-9]{11}$/.test(id) ||
        !['City Council Meeting','City Council Work Session'].includes(m.session) ||
        !/^https:\/\/salidaco\.portal\.civicclerk\.com\/event\/[1-9]\d*\/overview\/files$/.test(m.source)) return;
    url='https://www.youtube.com/watch?v='+id;
    suffix='&t=';
    provider='YouTube';
  } else return;
  const valid=n=>Number.isInteger(n) && n>=0;
  const points=[];
  for (const p of r.points) {
    if (!valid(p?.at) || p.at>=86400 || r.points.some(x=>x!==p && x?.at===p.at)) continue;
    let name,caption;
    if (p.group || p.chapter) {
      const value=p.group||p.chapter;
      if (typeof value!=='string' || value.length>100 || (p.chapter && !salida) ||
          (p.group && !/consent/i.test(value)) || p.label || p.passage) continue;
      name=p.group?'Group · '+value:value;
    } else {
      if (salida || typeof p.passage!=='string' || !p.passage || typeof p.label!=='string' ||
          r.points.some(x=>x!==p && x?.label===p.label)) continue;
      if (county) {
        if (!valid(p.motion) || m.motions[p.motion]?.[1]!==p.passage ||
            !/^\d{1,3}(?:\.(?:[a-z]{1,3}|\d{1,3})){0,2}$/.test(p.label) || !p.passage.startsWith(p.label+'. ')) continue;
      } else if (!valid(p.position) || m.agendaItems[p.position]!==p.passage ||
          (pueblo?!/^[A-Z]\d{1,3}$/.test(p.label)||!p.passage.startsWith(p.label+' '):!/^\d{1,2}[A-Z]?\.[A-Z]$/.test(p.label))) continue;
      name='Item '+p.label;
      caption=p.passage.replace(/^(?:[A-Z]\d+|\d+(?:\.[a-z\d]+)*\.|\d+[A-Z]?\.[A-Z]\.)\s+/,'')
        .replace(/ MOTION (?:CARRIED(?: TO DENY)?|DENIED)$/,'');
    }
    points.push({...p,name,caption,url:url+suffix+p.at+(salida?'s':'')});
  }
  return {m,provider,url,points};
}
function videoTime(n) {
  const seconds=String(n%60).padStart(2,'0'), minutes=Math.floor(n/60);
  return (minutes>=60?Math.floor(minutes/60)+':'+String(minutes%60).padStart(2,'0'):minutes)+':'+seconds;
}
function fullRecording(m) {
  return link('Full recording',recordingFor(m)?.url,'play');
}
function itemRecording(m,e) {
  if (!m.recording || !e || e.topic?.shared) return '';
  const point=recordingFor(m)?.points.find(p=>p.passage===e.text &&
    (e.type==='minutes'?p.motion===e.index:e.type==='agenda' && p.position!==undefined));
  return point?'<div class="video-jump">'+link('Watch '+point.name+' · '+videoTime(point.at),point.url,'play')+'</div>':'';
}
function decisionRecording(m,d) {
  const video=recordingFor(m);
  if (!video) return '';
  const point=video.points.find(p=>p.label===d.item &&
    (p.motion!==undefined?p.motion===d.rollCall?.motion:p.passage===d.proposal));
  return point?link('Watch item · '+videoTime(point.at),point.url,'play'):link('Full recording',video.url,'play');
}
function recordingIndex(video,expanded=false) {
  if (!video?.points.length) return '';
  return '<details class="video-index"'+(expanded?' open':'')+'><summary>'+
    plural(video.points.length,'video timestamp')+' · '+video.provider+'</summary>'+
    '<p>Markers show where a section starts. A group marker can cover several items. Check the minutes for individual results.</p>'+
    video.points.map(p=>'<a href="'+esc(p.url)+'" target="_blank" rel="noopener noreferrer">'+
      '<span>'+icon('play')+videoTime(p.at)+'</span><span><b>'+esc(p.name)+'</b>'+
      (p.caption?' · '+esc(briefShort(p.caption,135)):'')+'</span></a>').join('')+'</details>';
}

function renderRecordings(s) {
  document.title='Meeting recordings · MeetingWatch Research';
  const videos=meetings.map(recordingFor).filter(Boolean);
  const needed=terms(s.q);
  const rows=[];
  for (const video of videos) {
    const m=video.m;
    if (s.area && m.area!==s.area) continue;
    const about=plain([title(m),m.date,when(m),video.provider].join(' '));
    const remaining=needed.filter(t=>!includesTerm(about,t));
    const points=video.points.filter(p=>matchesText(plain([p.name,p.caption].join(' ')),remaining));
    if (remaining.length && !points.length) continue;
    rows.push({...video,points,expand:!!remaining.length});
  }
  function card(v) {
    const {m}=v;
    return '<article class="video-card"><div class="bar"><div><time>'+esc(when(m))+'</time>'+
      '<h2>'+esc(title(m))+'</h2></div><div class="video-actions">'+
      link('Full recording',v.url,'play')+'<a href="?period=history&amp;record='+m.id+'">Meeting record'+icon('arrow')+'</a>'+
      '</div></div>'+(v.points.length?recordingIndex(v,v.expand):'<div class="video-only">'+v.provider+
        ' · Full recording only in MeetingWatch</div>')+'</article>';
  }
  const options=cities.filter(id=>id===s.area || videos.some(v=>v.m.area===id)).map(id=>
    '<option value="'+esc(id)+'"'+(id===s.area?' selected':'')+'>'+esc(areaName(id))+'</option>').join('');
  const total=rows.reduce((n,r)=>n+r.points.length,0);
  const unavailable=!$('freshness').hidden || !recentCheck(indexedAt,2);
  $('coverage-view').innerHTML='<div class="hero"><div class="wrap"><div class="topic-label">Research · '+stamp(asOf)+'</div>'+
    '<h1>Meeting recordings</h1><p>Open a meeting or jump to a topic using the official video index.</p>'+
    '<form class="video-search" method="get"><input type="hidden" name="view" value="recordings">'+
    '<input name="q" type="search" aria-label="Search video markers" maxlength="120" value="'+esc(s.q)+
    '" placeholder="Search a topic, item or date"><select name="area" aria-label="Jurisdiction">'+
    '<option value="">All jurisdictions</option>'+options+'</select><button>Search</button></form></div></div>'+
    '<div class="wrap coverage-body video-body">'+archiveNotice()+
    '<div class="bar video-total"><b>'+plural(rows.length,'recording')+' · '+plural(total,'timestamp')+'</b>'+
    (s.q||s.area?'<a href="?view=recordings">Clear filters</a>':'')+
    '<a href="?view=coverage&amp;show=gaps">Sources &amp; gaps'+icon('arrow')+'</a></div>'+
    '<p class="coverage-note">Search covers indexed agenda items, motions and chapter names. It does not search spoken words. '+
    'Recordings open on the publisher’s site. Use the time shown if playback starts at the beginning.</p>'+
    (rows.length?rows.map(card).join(''):'<div class="empty"><h2>'+
      (unavailable?'Recording checks are out of date':'No matching recordings')+'</h2><p>'+
      (unavailable?'Links return with a current archive. ':'Only selected meetings have matched recordings. ')+
      '<a href="?period=history">Browse past meetings</a> for official sources.</p></div>')+'</div>';
}
